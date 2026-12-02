"""Resident line-delimited JSON service for the VS Code extension."""

import argparse
import json
import queue
import sys
import threading
import warnings
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from .. import systems as _systems
from ..core import System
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
        self.modelKey = ""
        self.operatingPoint = None
        self.running = True
        self.correcting = False  # an RMS+Delta correction runs after its response was sent
        # Heavy descriptor parts (by identity) the extension already received.
        self.sentDescriptorParts: dict[str, Any] = {}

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
                    method = json.loads(line).get("method")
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
                request = json.loads(line)
                self.dispatch(request)
                if not self.running:
                    break
            except Exception as error:
                self.outputJsonFactory.writeError(
                    request.get("id") if isinstance(request, dict) else None,
                    error,
                )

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
            snapshotFile, descriptor = self.loadModel(params)
            self.outputJsonFactory.writeResponse(requestId, {
                "systemName": self.systemName,
                "parameters": self.system.outputJsonFactory.editableParameters(),
                "options": self.options,
                "descriptor": self.responseDescriptor(descriptor),
                "snapshotFile": str(snapshotFile),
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
            self.runSmallSignal(requestId, params)
        elif method == "interaction.run":
            self.runInteraction(requestId, params)
        elif method == "rms.run":
            System.stopRequest.clear()
            self.runRMS(requestId, params)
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
        modelKey = json.dumps(
            self.outputJsonFactory.jsonSafe({
                "systemName": systemName,
                "parameters": parameters,
                "options": modelOptions,
            }), sort_keys=True,
        )
        if self.system is None or modelKey != self.modelKey:
            entry = self.registry.systems.get(systemName)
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
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                self.system = systemClass(self.parameters)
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

    def responseDescriptor(self, descriptor: Any) -> Any:
        """Leave out heavy descriptor parts the extension already holds unchanged.

        Signals and RMS results can be hundreds of MB for small output steps.
        A part identical (same object) to the one in a previous response is
        dropped and listed in ``omittedFields``; the extension restores it from
        its cached snapshot.
        """
        if not isinstance(descriptor, dict):
            return descriptor
        trimmed, omitted = dict(descriptor), []
        for key in ("signals", "rmsSimulation"):
            value = descriptor.get(key)
            if value and value is self.sentDescriptorParts.get(key):
                trimmed.pop(key)
                omitted.append(key)
            else:
                self.sentDescriptorParts[key] = value
        if omitted:
            trimmed["omittedFields"] = omitted
        return trimmed

    def resetModel(self) -> None:
        self.sentDescriptorParts = {}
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

    def getOperatingPoint(self):
        if self.operatingPoint is None:
            self.operatingPoint = self.system.initialize(
                self.options["StartTime_s"],
                ResidualTolerance=self.options["ResidualTolerance"],
            )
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
        # The extension discards its signals when the run starts.
        self.sentDescriptorParts.pop("signals", None)
        self.system.outputJsonFactory.beginSimulation(requestId)
        self.outputJsonFactory.writeEvent(
            "simulation.started", requestId,
            systemName=self.systemName, sampleCount=time_s.size,
        )
        try:
            simulation = self.system.simulate(
                time_s, InitialState=operatingPoint["state"],
                SolverSettings=self.options["SolverSettings"],
                Breakpoints_s=self.options["Breakpoints_s"],
                saveSnapshot=False,
            )
            simulation["initialization"] = operatingPoint["initialization"]
            snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot(simulation)
            self.outputJsonFactory.writeEvent(
                "simulation.completed", requestId,
                systemName=self.systemName,
            )
            # The signals already reached the extension as streamed chunks; leave
            # them out of the response (listed in omittedFields) instead of resending.
            if isinstance(descriptor, dict) and descriptor.get("signals"):
                self.sentDescriptorParts["signals"] = descriptor["signals"]
            self.outputJsonFactory.writeResponse(requestId, {
                "descriptor": self.responseDescriptor(descriptor), "snapshotFile": str(snapshotFile),
            })
        finally:
            self.system.outputJsonFactory.endSimulation()

    def runSmallSignal(self, requestId: Any, params: dict[str, Any]) -> None:
        self.loadModel(params, saveSnapshot=False)
        analysis = self.system.smallSignal.analyze(self.getOperatingPoint())
        snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot()
        self.outputJsonFactory.writeResponse(requestId, {
            "descriptor": self.responseDescriptor(descriptor),
            "snapshotFile": str(snapshotFile),
            "unstablePoleCount": analysis["unstablePoleCount"],
        })

    def runInteraction(self, requestId: Any, params: dict[str, Any]) -> None:
        self.loadModel(params, saveSnapshot=False)
        self.system.smallSignal.analyze(self.getOperatingPoint())
        self.runInteractionAnalysis(params)
        snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot()
        self.outputJsonFactory.writeResponse(requestId, {
            "descriptor": self.responseDescriptor(descriptor), "snapshotFile": str(snapshotFile),
        })

    def runRMS(self, requestId: Any, params: dict[str, Any]) -> None:
        """RMS (phasor) simulation from the EMT operating point, optionally with the RMS+Delta correction.

        The response is sent after the RMS run. The correction follows, with its descriptor
        in an ``rms.corrected`` event; a stop or any new request ends it.
        """
        def status(message: str) -> None:
            print(f"[rms] {message}", file=sys.stderr, flush=True)

        self.loadModel(params, saveSnapshot=False)
        operatingPoint = self.getOperatingPoint()
        solverSettings = {}
        if params.get("maxStep_s") is not None:
            maxStep_s = float(params["maxStep_s"])
            if not np.isfinite(maxStep_s) or maxStep_s <= 0:
                raise ValueError("maxStep_s must be a positive number")
            solverSettings["max_step"] = maxStep_s
        time_s = self.outputTime()
        factory = self.system.outputJsonFactory
        status("compiling the RMS model (first run of a model only)")
        started = perf_counter()
        self.system.rlGrid.rms
        status(f"RMS model ready ({perf_counter() - started:.1f} s); simulating")
        # The extension replaces its RMS result with a live one when the run starts.
        self.sentDescriptorParts.pop("rmsSimulation", None)
        factory.beginSimulation(requestId, kind="rms")
        self.outputJsonFactory.writeEvent(
            "rms.started", requestId,
            systemName=self.systemName, sampleCount=time_s.size,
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
        status(f"simulation finished ({rms['simulationTime_s']:.1f} s); saving the result")
        self.system.outputMatFactory.latestRMSResult = rms
        self.system.outputMatFactory.latestRMSCorrected = None
        factory.latestRMS = factory.serializeRMS(rms)
        snapshotFile, descriptor = self.system.outputMatFactory.saveSnapshot()
        # Set before the response, so that a request sent in reply to it ends the correction.
        self.correcting = bool(params.get("correction")) and not System.stopRequest.is_set()
        self.outputJsonFactory.writeResponse(requestId, {
            "descriptor": self.responseDescriptor(descriptor), "snapshotFile": str(snapshotFile),
        })
        if not self.correcting:
            return
        try:
            status("computing the RMS+Δ correction in the background (a new run ends it)")
            corrected = self.system.correctRMS(
                rms, cutoff_Hz=cutoff_Hz, progress=lambda message: status(f"RMS+Δ: {message}"))
            status(f"RMS+Δ finished ({corrected['simulationTime_s']:.1f} s); saving the result")
            self.system.outputMatFactory.latestRMSCorrected = corrected
            factory.latestRMS = factory.serializeRMS(rms, corrected)
            _, descriptor = self.system.outputMatFactory.saveSnapshot()
            self.outputJsonFactory.writeEvent(
                "rms.corrected", requestId, descriptor=self.responseDescriptor(descriptor))
            status("RMS+Δ done")
        except InterruptedError:
            status("RMS+Δ correction stopped; the RMS result is kept")
        except Exception as error:  # the request was already answered
            status(f"RMS+Δ correction failed: {error}")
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
