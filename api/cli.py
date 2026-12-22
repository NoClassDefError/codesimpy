"""Resident line-delimited JSON service for the VS Code extension."""

import argparse
import queue
import sys
import threading
import warnings
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
import orjson

from .. import systems as _systems
from ..core import Compliance, NetlistSystem, System
from ..core.rl_grid import _MODEL_CACHE
from ..registry import discover
from .output_json_factory import OutputJsonFactory


# Built-in systems only; a CLI instance also knows the systems of its user workspace.
SYSTEM_CLASSES = {name: getattr(_systems, name) for name in _systems.__all__}

# Bytecode cache location before any workspace redirected it (PYTHONPYCACHEPREFIX or None).
_DEFAULT_PYCACHE_PREFIX = sys.pycache_prefix


def outputDirectory(workspace: str | None) -> Path | None:
    """Where generated files go for a user workspace: ``<workspace>/codegen``."""
    return Path(workspace).resolve() / "codegen" if workspace else None


def usePycacheFor(workspace: str | None) -> None:
    """Keep bytecode caches of later imports (user files included) in the workspace.

    Without this they would land next to the sources, i.e. inside site-packages
    for codesimpy itself and across the user's own folders.
    """
    directory = outputDirectory(workspace)
    sys.pycache_prefix = str(directory / "__pycache__") if directory else _DEFAULT_PYCACHE_PREFIX


class CLI:
    def __init__(self, workspace: str | None = None) -> None:
        usePycacheFor(workspace)
        self.registry = discover(workspace)
        self.outputJsonFactory = OutputJsonFactory()
        self.system = None
        self.systemName = ""
        self.parameters: dict[str, Any] = {}
        self.options: dict[str, Any] = {}
        self.modelKey = b""
        self.operatingPoint = None
        self.running = True
        self.correcting = False  # an RMS+Delta correction runs after its response was sent
        # Heavy descriptor parts (by identity) the extension already received.

    @classmethod
    def run(cls) -> None:
        # The protocol is UTF-8 JSON lines. Without this, Python uses the
        # locale encoding (e.g. GBK on Chinese Windows) and fails on symbols
        # such as "∂" or "Δ" in labels.
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
        parser = argparse.ArgumentParser(prog="python -m codesimpy.api.cli")
        parser.add_argument("--workspace", help="folder scanned for @system classes")
        arguments = parser.parse_args()
        cls(arguments.workspace).serve()

    def serve(self) -> None:
        # stdin is read on its own thread so that "simulation.stop" reaches a running
        # simulation (it sets System.stopRequest at once; the request itself is answered
        # in turn, after the simulation returned).
        lines: queue.Queue[str | None] = queue.Queue()

        def readStdin() -> None:
            for line in sys.stdin:
                try:
                    method = orjson.loads(line).get("method")
                    # A new request also ends a running RMS+Delta correction.
                    if method == "simulation.stop" or (self.correcting and method != "layout.save"):
                        System.stopRequest.set()
                except (ValueError, AttributeError):
                    pass  # reported when the line is dispatched
                lines.put(line)
            lines.put(None)

        threading.Thread(target=readStdin, name="stdin", daemon=True).start()
        while self.running:
            line = lines.get()
            if line is None:
                break
            request = None
            try:
                request = orjson.loads(line)
                self.dispatch(request)
                if not self.running:
                    break
            except Exception as error:
                self.outputJsonFactory.writeError(
                    request.get("id") if isinstance(request, dict) else None,
                    error,
                )

    @staticmethod
    def status(scope: str, message: str) -> None:
        """One progress line for the CodeSim output channel (stderr; stdout is the protocol)."""
        print(f"[{scope}] {message}", file=sys.stderr, flush=True)

    def dispatch(self, request: dict[str, Any]) -> None:
        requestId = request.get("id")
        method = request["method"]
        params = request.get("params", {})
        if method == "getSystems":
            self.outputJsonFactory.writeResponse(requestId, list(self.registry.systems))
        elif method == "workspace.set":
            self.setWorkspace(params.get("path"))
            self.outputJsonFactory.writeResponse(requestId, self.registry.describe())
        elif method == "workspace.get":
            self.outputJsonFactory.writeResponse(requestId, self.registry.describe())
        elif method == "model.load":
            # Topology and diagram only; model.compile (or a run) builds the model.
            self.loadModel(params, saveSnapshot=False)
            snapshotFile, descriptor = self.system.outputMatFactory.loadTopology()
            self.outputJsonFactory.writeResponse(requestId, {
                "systemName": self.systemName,
                "parameters": self.system.outputJsonFactory.editableParameters(),
                "options": self.options,
                "descriptor": self.responseDescriptor(descriptor),
                "snapshotFile": str(snapshotFile),
                # New parameter values are only substituted: the built model stays usable.
                "compiled": "rms" in _MODEL_CACHE.get(self.system.rlGrid._structureKey(), {}) if _MODEL_CACHE else False,
            })
        elif method == "model.compile":
            System.stopRequest.clear()
            self.loadModel(params, saveSnapshot=False)
            try:
                self.compileModel()
            except InterruptedError:
                self.status("compile", "stopped; the finished steps are kept")
                _, descriptor = self.system.outputMatFactory.loadTopology()
                self.outputJsonFactory.writeResponse(requestId, {
                    "descriptor": self.responseDescriptor(descriptor), "snapshotFile": "",
                    "compiled": False, "stopped": True,
                })
                return
            finally:
                System.stopRequest.clear()
            started = perf_counter()
            self.status("result", "restoring saved results and writing the snapshot")
            snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot(
                powerFlow=self.system.outputJsonFactory._powerFlowCache is not None)
            self.status("result", f"snapshot ready ({perf_counter() - started:.2f} s)")
            self.outputJsonFactory.writeResponse(requestId, {
                "descriptor": self.responseDescriptor(descriptor), "snapshotFile": str(snapshotFile),
                "compiled": True, "stopped": False,
            })
        elif method == "powerFlow.run":
            System.stopRequest.clear()
            self.loadModel(params, saveSnapshot=False)
            self.compileModel(("powerflow",))  # does not need the reduced EMT model
            started = perf_counter()
            self.status("powerflow", "solving with the analytic network and symbolic device Jacobians")
            powerFlow = self.system.outputJsonFactory.serializePowerFlow()
            residual = "n/a" if powerFlow["residual"] is None else f"{powerFlow['residual']:.2e}"
            self.status("powerflow", f"{'converged' if powerFlow['converged'] else 'NOT CONVERGED'}: residual {residual}, "
                        f"{perf_counter() - started:.2f} s" + ("" if powerFlow["converged"] else f"; {powerFlow['message']}"))
            if any(bus["V"] > 1e-6 for bus in powerFlow["buses"].values()):
                energized = [item for item in powerFlow["buses"].items() if item[1]["V"] > 1e-6]  # ground is 0
                low, high = (pick(energized, key=lambda item: item[1]["V"]) for pick in (min, max))
                names = self.system.network["busNames"]
                self.status("powerflow", "bus voltage " + " to ".join(
                    f"{bus['V']:.4f} pu ({names[int(busId.split('-')[1]) - 1]})" for busId, bus in (low, high))
                    + f"; losses {sum(flow['loss'] for flow in powerFlow['connections'].values()):.4f} pu")
            compiled = "_modelEntry" in self.system.rlGrid.__dict__
            if compiled:
                snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot()
            else:  # nothing to restore before the model is compiled
                snapshotFile, descriptor = self.system.outputMatFactory.loadTopology()
            self.outputJsonFactory.writeResponse(requestId, {
                "descriptor": self.responseDescriptor(descriptor), "snapshotFile": str(snapshotFile),
            })
        elif method == "model.reset":
            self.resetModel()
            self.outputJsonFactory.writeResponse(requestId, {"reset": True})
        elif method == "layout.save":
            if self.system is None:
                raise RuntimeError("load a system before saving its layout")
            snapshotFile, _ = self.system.outputMatFactory.saveSnapshot(layout=params["layout"])
            self.outputJsonFactory.writeResponse(requestId, {"snapshotFile": str(snapshotFile)})
        elif method == "simulation.stop":
            self.outputJsonFactory.writeResponse(requestId, {"stopped": True})
        elif method == "simulation.start":
            System.stopRequest.clear()
            self.runSimulation(requestId, params)
        elif method == "smallSignal.run":
            System.stopRequest.clear()
            self.runSmallSignal(requestId, params)
        elif method == "interaction.run":
            System.stopRequest.clear()
            self.runInteraction(requestId, params)
        elif method == "rms.run":
            System.stopRequest.clear()
            self.runRMS(requestId, params)
        elif method == "compliance.plan":
            self.runCompliance(requestId, params, run=False)
        elif method == "compliance.run":
            System.stopRequest.clear()
            self.runCompliance(requestId, params, run=True)
        elif method == "server.shutdown":
            self.outputJsonFactory.writeResponse(requestId, {"shutdown": True})
            self.running = False
        else:
            raise KeyError(f"unknown method: {method}")

    def loadModel(self, params: dict[str, Any], *, saveSnapshot: bool = True):
        systemName = params.get("systemName", self.systemName)
        parameters = params.get("parameters", {})
        options = params.get("options", {})
        modelOptions = {
            name: value for name, value in options.items()
            if name not in ("RunTimeDomain", "RunSmallSignal", "RunInteractionAnalysis")
        }
        modelKey = orjson.dumps(
            {"systemName": systemName, "parameters": parameters, "options": modelOptions},
            default=OutputJsonFactory.jsonSafe,
            option=orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_NON_STR_KEYS | orjson.OPT_SORT_KEYS,
        )
        # A system built again (new parameters, edited file) keeps the compliance report of the old one.
        previousCompliance = (self.system.outputJsonFactory.latestCompliance
                              if self.system is not None and systemName == self.systemName else {})
        entry = self.registry.systems.get(systemName)
        stamp = getattr(entry.cls, "_fileStamp", None) if entry is not None else None
        if stamp is not None and Path(entry.cls._filename).exists() \
                and Path(entry.cls._filename).stat().st_mtime_ns != stamp:
            # The .cir file was saved since its class was built (built-in netlists are read once,
            # at import): read it again, so edited cards and elements take effect.
            entry.cls = type(entry.cls.__name__, (NetlistSystem,), {"__module__": entry.cls.__module__},
                             netlistFile=entry.cls._filename)
            self.system = None
        if self.system is None or modelKey != self.modelKey:
            if entry is None:
                raise KeyError(f"unknown system: {systemName!r}")
            systemClass = entry.cls
            runtimeOptionNames = {
                "StartTime_s", "EndTime_s", "OutputStep_s", "SolverSettings",
                "ResidualTolerance", "Breakpoints_s",
            }
            unknownOptions = set(modelOptions) - runtimeOptionNames
            if unknownOptions:
                raise KeyError(
                    "model settings must be supplied as parameters: "
                    + ", ".join(sorted(unknownOptions))
                )
            self.parameters = systemClass.defaultParameters(parameters)
            self.options = {
                "StartTime_s": 0.0,
                "EndTime_s": self.parameters["validationTime_s"],
                "OutputStep_s": self.parameters["outputStep_s"],
                "SolverSettings": {},
                "ResidualTolerance": self.parameters["residualTolerance"],
                "Breakpoints_s": self.parameters["breakpoints_s"],
            }
            self.options.update({
                name: value for name, value in modelOptions.items()
                if value is not None
            })
            # Build warnings (e.g. reduced buses) only reach stderr otherwise; send them to the
            # extension, which shows them as notifications.
            started = perf_counter()
            self.status("model", f"constructing {systemName} ({entry.source}{': ' + entry.file if entry.file else ''})")
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                self.system = systemClass(self.parameters)
                if previousCompliance:
                    self.system.outputJsonFactory.latestCompliance = previousCompliance
            grid, network = self.system.rlGrid, np.asarray(self.system.network["A"])
            self.status("model", f"topology ready ({perf_counter() - started:.2f} s): {network.shape[0]} bus(es), "
                        f"{network.shape[1]} branch(es), {len(self.system.stateNames)} state(s), "
                        f"{len(self.system.referenceNames)} reference(s)"
                        + (f", {len(grid.floatingNodes)} bus(es) to reduce" if grid.floatingNodes else ""))
            for warning in caught:
                print(f"warning: {warning.message}", file=sys.stderr, flush=True)
            if caught:
                self.outputJsonFactory.writeEvent(
                    "model.warnings", None, systemName=systemName,
                    warnings=[str(warning.message) for warning in caught],
                )
            self.system.outputMatFactory.preserveExisting = True
            self.applyOutputDirectory()
            self.systemName = systemName
            self.modelKey = modelKey
            self.operatingPoint = None
        return self.system.outputMatFactory.saveSnapshot() if saveSnapshot else (None, None)

    def compileModel(self, stages: tuple[str, ...] = ("emt", "linearization", "powerflow", "rms")) -> None:
        """Build the missing ``stages`` of the loaded system, reporting progress and warnings."""
        grid = self.system.rlGrid
        known = len(_MODEL_CACHE)
        fresh = "_modelEntry" not in grid.__dict__
        started = last = perf_counter()

        def progress(message: str) -> None:
            nonlocal last
            if System.stopRequest.is_set():
                raise InterruptedError("compile stopped")
            now = perf_counter()
            self.status("compile", f"{message} [+{now - last:.2f} s]")
            last = now

        self.status("compile", f"{len(self.system.stateNames)} states; stages: {', '.join(stages)}")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            self.system.compile(progress, stages=stages)
        if fresh and "emt" in stages and len(_MODEL_CACHE) == known:
            self.status("compile", "same structure as a compiled model: parameters substituted, model reused")
        for warning in caught:
            print(f"warning: {warning.message}", file=sys.stderr, flush=True)
        if caught:
            self.outputJsonFactory.writeEvent(
                "model.warnings", None, systemName=self.systemName,
                warnings=[str(warning.message) for warning in caught],
            )
        self.status("compile", f"ready ({perf_counter() - started:.2f} s)")

    def responseDescriptor(self, descriptor: Any, *, simulationData: bool = False) -> Any:
        """Leave the samples out of a reply, listed in ``omittedFields``.

        They can be hundreds of MB, more than one message the extension can read. The
        waveforms reach it as chunks streamed while a run runs, and otherwise from the
        snapshot files (``<model>-snapshot.json`` and ``.mat``), which it reads itself; a
        part it is not sent, it keeps. ``simulationData`` (time and reference traces) is
        kept in the reply to the run that produced it.
        """
        if not isinstance(descriptor, dict):
            return descriptor
        heavy = [key for key in ("signals", "rmsSignals", *(() if simulationData else ("simulationData",)))
                 if key in descriptor]
        trimmed = {key: value for key, value in descriptor.items() if key not in heavy}
        omitted = sorted({*descriptor.get("omittedFields", []), *heavy})
        if omitted:
            trimmed["omittedFields"] = omitted
        return trimmed

    def resetModel(self) -> None:
        self.system = None
        self.systemName = ""
        self.parameters = {}
        self.options = {}
        self.modelKey = ""
        self.operatingPoint = None

    def setWorkspace(self, path: str | None) -> None:
        """Rescan the user workspace (``None``: built-in systems only)."""
        if path is not None and not Path(path).is_dir():
            raise NotADirectoryError(f"workspace is not a directory: {path}")
        previous = self.registry.systems.get(self.systemName)
        usePycacheFor(path)
        self.registry = discover(path)
        current = self.registry.systems.get(self.systemName)
        # Workspace files were re-imported, so a loaded user system is stale.
        if self.system is not None and (
            current is None or current.source == "workspace"
            or previous is None or current.cls is not previous.cls
        ):
            self.resetModel()
        self.applyOutputDirectory()

    def applyOutputDirectory(self) -> None:
        """Write snapshots to ``<workspace>/codegen`` when a user workspace is selected.

        Without one the factory keeps its default, next to the codesimpy package
        (which is inside site-packages for an installed package).
        """
        directory = outputDirectory(self.registry.workspace)
        if self.system is not None and directory is not None:
            self.system.outputMatFactory.outputDirectory = directory

    def getOperatingPoint(self, stages: tuple[str, ...] = ("emt", "linearization", "powerflow")):
        self.compileModel(stages)
        if self.operatingPoint is None:
            started = perf_counter()
            self.status("init", f"solving the operating point at t = {self.options['StartTime_s']:g} s")
            self.operatingPoint = self.system.initialize(
                self.options["StartTime_s"],
                ResidualTolerance=self.options["ResidualTolerance"],
            )
            info = self.operatingPoint["initialization"]
            self.status("init", f"operating point found ({perf_counter() - started:.2f} s): power-flow residual "
                        f"{info['powerFlow']['residualInfNorm']:.2e}, state residual {info['residualInfNorm']:.2e}, "
                        f"{info['output']['nfev']} evaluation(s)")
        return self.operatingPoint

    def outputTime(self) -> np.ndarray:
        """Output grid from the runtime options, including every breakpoint."""
        time_s = np.arange(
            self.options["StartTime_s"], self.options["EndTime_s"],
            self.options["OutputStep_s"], dtype=float,
        )
        time_s = np.unique(np.r_[
            time_s, self.options["EndTime_s"],
            np.asarray(self.options["Breakpoints_s"], dtype=float),
        ])
        return time_s[
            (time_s >= self.options["StartTime_s"])
            & (time_s <= self.options["EndTime_s"])
        ]

    def runSimulation(self, requestId: Any, params: dict[str, Any]) -> None:
        self.loadModel(params, saveSnapshot=False)
        operatingPoint = self.getOperatingPoint()
        time_s = self.outputTime()
        solver = {**self.system.solverSettings, **(self.options["SolverSettings"] or {})}
        self.status("emt", f"simulating {time_s[0]:g} to {time_s[-1]:g} s, {time_s.size} samples; "
                    + ", ".join(f"{key}={value}" for key, value in solver.items())
                    + f"; breakpoints {list(self.options['Breakpoints_s'])}")
        started = perf_counter()
        # "stream": false sends no chunks; the extension reads the waveforms from the snapshot.
        streaming = params.get("stream", True) is not False
        if streaming:
            self.system.outputJsonFactory.beginSimulation(requestId)
        self.outputJsonFactory.writeEvent(
            "simulation.started", requestId,
            systemName=self.systemName, sampleCount=time_s.size, streaming=streaming,
        )
        try:
            simulation = self.system.simulate(
                time_s, InitialState=operatingPoint["state"],
                SolverSettings=self.options["SolverSettings"],
                Breakpoints_s=self.options["Breakpoints_s"],
                saveSnapshot=False,
                # Streamed runs report progress from their chunks; the others need these lines.
                progress=None if streaming else lambda message: self.status("emt", message),
            )
            self.status("emt", f"simulation finished ({perf_counter() - started:.1f} s) at t = "
                        f"{simulation['time_s'][-1]:g} s; saving the result")
            simulation["initialization"] = operatingPoint["initialization"]
            snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot(simulation)
            self.outputJsonFactory.writeEvent(
                "simulation.completed", requestId,
                systemName=self.systemName,
            )
            # The signals already reached the extension as streamed chunks (responseDescriptor).
            self.outputJsonFactory.writeResponse(requestId, {
                "descriptor": self.responseDescriptor(descriptor, simulationData=True),
                "snapshotFile": str(snapshotFile),
            })
        finally:
            self.system.outputJsonFactory.endSimulation()

    def runSmallSignal(self, requestId: Any, params: dict[str, Any]) -> None:
        self.loadModel(params, saveSnapshot=False)
        operatingPoint = self.getOperatingPoint()
        started = perf_counter()
        self.status("smallsignal", "building the state matrix and its eigenvalues")
        analysis = self.system.smallSignal.analyze(operatingPoint)
        self.status("smallsignal", f"{len(self.system.stateNames)} modes, {analysis['unstablePoleCount']} unstable "
                    f"({perf_counter() - started:.2f} s); saving the result")
        snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot()
        self.outputJsonFactory.writeResponse(requestId, {
            "descriptor": self.responseDescriptor(descriptor),
            "snapshotFile": str(snapshotFile),
            "unstablePoleCount": analysis["unstablePoleCount"],
        })

    def runInteraction(self, requestId: Any, params: dict[str, Any]) -> None:
        self.loadModel(params, saveSnapshot=False)
        operatingPoint = self.getOperatingPoint()
        started = perf_counter()
        self.status("interaction", "small-signal model, then modal interaction analysis")
        self.system.smallSignal.analyze(operatingPoint)
        self.runInteractionAnalysis(params)
        self.status("interaction", f"finished ({perf_counter() - started:.2f} s); saving the result")
        snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot()
        self.outputJsonFactory.writeResponse(requestId, {
            "descriptor": self.responseDescriptor(descriptor), "snapshotFile": str(snapshotFile),
        })

    def runCompliance(self, requestId: Any, params: dict[str, Any], *, run: bool) -> None:
        """``compliance.plan`` (run=False): the generated test cases, as the ``compliance`` field of
        the system descriptor (``Compliance.plan`` with ``results``). ``compliance.run``: simulate
        them (``params["cases"]``: ids, default all), streaming a ``compliance.case`` event per case.

        Settings come from the ``.compliance`` / ``.ctest`` cards of the system's netlist;
        ``params["parameters"]`` (the editor's .param values) apply to every case. Stopped by
        ``simulation.stop``: the reply then has ``summary.stopped`` and the finished cases.
        """
        self.loadModel(params, saveSnapshot=False)  # checks the system and its parameters
        factory = self.system.outputJsonFactory
        if not run and not getattr(type(self.system), "compliance", None):
            # The cards were removed: no plan.
            factory.latestCompliance = {}
            snapshotFile, snapshot = self.system.outputMatFactory.saveSnapshot()
            self.outputJsonFactory.writeResponse(requestId, {
                "descriptor": self.responseDescriptor(snapshot), "snapshotFile": str(snapshotFile), "cases": 0})
            return
        compliance = Compliance(type(self.system), params.get("parameters", {}))
        # ``cardsKey``: the extension's key of the cards this plan comes from (it tells when the plan is out of date).
        plan = {**compliance.plan(), "cardsKey": params.get("cardsKey")}
        # Earlier results are kept for the cases the new plan has unchanged (all but the source knots).
        previous = {case["id"]: case for case in factory.latestCompliance.get("cases", [])}
        definition = lambda case: orjson.dumps({key: value for key, value in case.items() if key != "source"},
                                               option=orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_SORT_KEYS)
        unchanged = {case["id"] for case in plan["cases"]
                     if case["id"] in previous and definition(previous[case["id"]]) == definition(case)}
        kept = [result for result in factory.latestCompliance.get("results", []) if result["case"] in unchanged]
        if not run:
            # The plan is the snapshot's ``compliance`` field, with the results kept.
            factory.latestCompliance = {**plan, "results": kept}
            snapshotFile, snapshot = self.system.outputMatFactory.saveSnapshot()
            self.outputJsonFactory.writeResponse(requestId, {
                "descriptor": self.responseDescriptor(snapshot), "snapshotFile": str(snapshotFile),
                "cases": len(plan["cases"]), "notImplemented": plan["notImplemented"]})
            return
        selected = params.get("cases")
        cases = [case for case in plan["cases"] if not selected or case["id"] in selected]
        unknown = set(selected or ()) - {case["id"] for case in plan["cases"]}
        if unknown:
            raise KeyError(f"unknown compliance case(s): {', '.join(sorted(unknown))}")
        started = perf_counter()
        self.status("compliance", f"{plan['declaration']['standard']}: {len(cases)} case(s); "
                    f"{len(plan['notImplemented'])} test(s) not implemented")
        self.outputJsonFactory.writeEvent("compliance.started", requestId, systemName=self.systemName,
                                          count=len(cases), cases=[case["id"] for case in cases])

        def progress(case: dict[str, Any], result: dict[str, Any]) -> None:
            index = next(k for k, item in enumerate(cases) if item is case)
            failed = [item["name"] for item in result["criteria"] if not item["passed"]]
            self.status("compliance", f"[{index + 1}/{len(cases)}] {case['id']}: "
                        + ("passed" if result["passed"] else f"FAILED ({', '.join(dict.fromkeys(failed))})")
                        + f" [{perf_counter() - started:.1f} s]")
            self.outputJsonFactory.writeEvent("compliance.case", requestId, index=index, **result)

        results = compliance.run(cases, progress)
        if selected:  # a part of the plan: the kept results of the other cases stay
            ran = {result["case"] for result in results}
            results = [*(result for result in kept if result["case"] not in ran), *results]
        descriptor = {**compliance.report(results, self.system.outputMatFactory.outputDirectory),
                      "cardsKey": plan["cardsKey"]}
        summary = descriptor["summary"]
        # The report is part of the system snapshot (``compliance``), shown and restored with it.
        factory.latestCompliance = descriptor
        snapshotFile, snapshot = self.system.outputMatFactory.saveSnapshot()
        self.status("compliance", f"{summary['passed']} passed, {summary['failed']} failed"
                    + (", stopped" if summary["stopped"] else "") + f" ({perf_counter() - started:.1f} s); "
                    f"report {descriptor['files'][0]}")
        self.outputJsonFactory.writeResponse(requestId, {
            "descriptor": self.responseDescriptor(snapshot), "snapshotFile": str(snapshotFile),
            "summary": summary, "reportFiles": descriptor["files"], "stopped": False,
        })

    def runRMS(self, requestId: Any, params: dict[str, Any]) -> None:
        """RMS (phasor) simulation from the EMT operating point, optionally with the RMS+Delta correction.

        The response is sent after the RMS run. The correction follows, with its descriptor
        in an ``rms.corrected`` event; a stop or any new request ends it.
        """
        self.loadModel(params, saveSnapshot=False)
        operatingPoint = self.getOperatingPoint(("emt", "linearization", "powerflow", "rms"))
        solverSettings = {}
        if params.get("maxStep_s") is not None:
            maxStep_s = float(params["maxStep_s"])
            if not np.isfinite(maxStep_s) or maxStep_s <= 0:
                raise ValueError("maxStep_s must be a positive number")
            solverSettings["max_step"] = maxStep_s
        time_s = self.outputTime()
        factory = self.system.outputJsonFactory
        self.status("rms", f"simulating {time_s[0]:g} to {time_s[-1]:g} s, {time_s.size} samples")
        # The extension replaces its RMS result with a live one when the run starts.
        factory.heldRMS = None
        # "stream": false sends no chunks; the extension reads the waveforms from the snapshot.
        streaming = params.get("stream", True) is not False
        if streaming:
            factory.beginSimulation(requestId, kind="rms")
        self.outputJsonFactory.writeEvent(
            "rms.started", requestId,
            systemName=self.systemName, sampleCount=time_s.size, streaming=streaming,
        )
        try:
            rms = self.system.simulateRMS(
                time_s, InitialState=operatingPoint["state"],
                SolverSettings=solverSettings,
                Breakpoints_s=self.options["Breakpoints_s"],
                ResidualTolerance=self.options["ResidualTolerance"],
            )
        finally:
            factory.endSimulation()
        cutoff_Hz = float(params.get("cutoff_Hz") or 1000.0)
        if params.get("correction") and not cutoff_Hz > 0:
            raise ValueError("cutoff_Hz must be positive")
        self.status("rms", f"simulation finished ({rms['simulationTime_s']:.1f} s); saving the result")
        self.system.outputMatFactory.latestRMSResult = rms
        self.system.outputMatFactory.latestRMSCorrected = None
        factory.latestRMS = factory.serializeRMS(rms)
        factory.heldRMS = (rms, None)  # streamed as rms.chunk: not sent again
        snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot()
        # Set before the response, so that a request sent in reply to it ends the correction.
        self.correcting = bool(params.get("correction")) and not System.stopRequest.is_set()
        self.outputJsonFactory.writeResponse(requestId, {
            "descriptor": self.responseDescriptor(descriptor), "snapshotFile": str(snapshotFile),
        })
        if not self.correcting:
            return
        try:
            self.status("rms", "computing the RMS+Δ correction in the background (a new run ends it)")
            corrected = self.system.correctRMS(
                rms, cutoff_Hz=cutoff_Hz, progress=lambda message: self.status("rms", f"RMS+Δ: {message}"))
            self.status("rms", f"RMS+Δ finished ({corrected['simulationTime_s']:.1f} s); saving the result")
            self.system.outputMatFactory.latestRMSCorrected = corrected
            factory.latestRMS = factory.serializeRMS(rms, corrected)
            snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot()
            # The corrected waveforms are not streamed: the extension reads them from the files.
            self.outputJsonFactory.writeEvent(
                "rms.corrected", requestId, descriptor=self.responseDescriptor(descriptor),
                snapshotFile=str(snapshotFile))
            self.status("rms", "RMS+Δ done")
        except InterruptedError:
            self.status("rms", "RMS+Δ correction stopped; the RMS result is kept")
        except Exception as error:  # the request was already answered
            self.status("rms", f"RMS+Δ correction failed: {error}")
        finally:
            self.correcting = False
            System.stopRequest.clear()

    def runInteractionAnalysis(self, params: dict[str, Any] | None = None):
        """Modal interaction analysis of the loaded system: one block per unit device plus the
        network/source block (see ``SmallSignalAnalyzer.devicePartition``). Optional
        ``maskedIndices`` (one-based modal rows, columns) gives the reduced eigenvalues."""
        params = params or {}
        analysis = self.system.smallSignal.interactionAnalysis(params.get("maskedIndices"))
        self.system.outputMatFactory.latestInteractionResult = analysis
        self.system.outputJsonFactory.latestInteractionAnalysis = (
            self.system.outputJsonFactory.serializeInteractionAnalysis(analysis)
        )
        return analysis


if __name__ == "__main__":
    CLI.run()
