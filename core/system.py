"""Shared construction, initialization, and time-domain workflow."""

from __future__ import annotations

from abc import ABC
from collections.abc import Callable, Iterable, Mapping
import builtins
import hashlib
import importlib
import linecache
import pickle
import sys
import threading
import types
import warnings
from time import perf_counter
from typing import Any

import numpy as np
import sympy as sp
from scipy.integrate import solve_ivp
from scipy.optimize import brentq, least_squares, root
from scipy.sparse import csc_matrix, identity
from scipy.sparse.linalg import splu

from .device import Device
from .rl_grid import _MODEL_CACHE, RLGrid
from .small_signal_analyzer import SmallSignalAnalyzer
from .symbolic import _NATIVE, compileNative
from .transient_voltage_analyzer import TransientVoltageAnalyzer


class System(ABC):
    """Base class for a complete CodeSim network model.

    Public time values are seconds; ``RLGrid`` equations use normalized time
    ``tau = wBase * t``. Python dictionaries replace MATLAB structs/maps/tables.
    """

    #: Set (e.g. by the CLI on a stop request) to end a running :meth:`simulate` or
    #: :meth:`simulateRMS` early; the result then ends at the last finished sample.
    stopRequest = threading.Event()

    def __init__(
        self, name: str, network: Mapping[str, Any], devices: Mapping[str, Any],
        base: Mapping[str, Any],
        referenceMap: Mapping[str, float | Callable[[float], float]],
    ) -> None:
        A = np.asarray(network["A"], dtype=float)
        L = np.asarray(network["L"], dtype=float).reshape(-1)
        R = np.asarray(network["R"], dtype=float).reshape(-1)
        Vdev, Idev = list(devices["Vdev"]), list(devices["Idev"])
        busNames = list(network["busNames"])
        self.name = str(name)
        self.network = network
        self.devices = devices
        self.base = dict(base)
        self.solverSettings = {
            "method": "RK45",
            "max_step": 5e-3 / (2 * np.pi * self.base["frequency_Hz"]),
            "rtol": 1e-6,
            "atol": 1e-9,
        }
        # Settings of simulateRMS (netlists: .options rmsmethod= rmsreltol= rmsabstol= rmsmaxstep=).
        self.rmsSolverSettings = {"method": "RK45", "max_step": 1e-2, "rtol": 1e-7, "atol": 1e-9}
        self.parameters: dict[str, Any] = {}
        self.parameterNames: list[str] = []
        self.eventStartTime_s: float | None = None  # None disables event detection.
        self.eventDirection = 0.0  # -1: falling, 0: either, +1: rising crossing.
        self.eventName = "event"  # Label recorded in the simulation result.
        self.eventTime_s = np.inf  # Exact detected time; inf means not triggered.
        # Output signals (calculateSignals): angle reference bus (retained-bus index; None:
        # the first infinite bus) and extra system-level signals {name: f(time_s, state, net)}.
        self.referenceBusIndex: int | None = None
        self.probes: dict[str, Callable[[Any, Any, dict[str, Any]], Any]] = {}
        self.retainedNodeIndices = [i for i, device in enumerate(Vdev) if device is not None]
        self.busNames = [str(busNames[i]) for i in self.retainedNodeIndices]
        self.rlGrid = RLGrid(
            A, L, R, self.base["Vbase"], self.base["Sbase"],
            Vdev, Idev, self.name, busNames,
        )
        self.referenceNames = [str(symbol) for symbol in self.rlGrid.u]
        self.stateNames = [str(symbol) for symbol in self.rlGrid.x]
        self.referenceMap = dict(referenceMap)
        self.getReference()
        self.smallSignal = SmallSignalAnalyzer(self)
        self.transientVoltage = TransientVoltageAnalyzer(self)
        from ..api.output_json_factory import OutputJsonFactory
        from ..api.output_mat_factory import OutputMatFactory
        self.outputJsonFactory = OutputJsonFactory(self)  # JSON interface to the extension
        self.outputMatFactory = OutputMatFactory(self)  # MAT data log of the results

    def setReference(self, name: str, value: float | Callable[[float], float]) -> None:
        self.referenceMap[name] = value

    def getReference(self, time_s: float | None = None, source: Any = None):
        source = self.referenceMap if source is None else source
        if isinstance(source, Mapping):
            entries = [source[name] for name in self.referenceNames]
        else:
            entries = list(source)
        if time_s is None:
            return entries
        return np.asarray([entry(time_s) if callable(entry) else entry for entry in entries], dtype=float)

    def compile(
        self, progress: Any = None, *,
        stages: Iterable[str] = ("emt", "linearization", "powerflow", "rms"),
    ) -> bool:
        """Build the symbolic model; False if every requested stage was built before.

        Constructing a system only sets up its topology. Stages: ``"emt"`` (bus reduction,
        EMT equations; reduction warnings and errors appear here), ``"linearization"`` (EMT
        Jacobian, also of the operating point), ``"powerflow"`` (device power-flow equations
        and Jacobians) and ``"rms"``. The other methods build what they need. Parameter values
        are only substituted: a system of the same structure reuses the built model.
        ``progress(message)`` is called with every step; an exception it raises ends the build.
        """
        grid, stages = self.rlGrid, tuple(stages)
        unknown = set(stages) - {"emt", "linearization", "powerflow", "rms"}
        if unknown:
            raise ValueError(f"unknown compile stage(s): {', '.join(sorted(unknown))}")
        previous, built = grid.progress, False
        steps = (("emt", "bus reduction and EMT equations"), ("linearization", "linearization of the EMT equations"),
                 ("powerflow", "power-flow equations and their linearization"), ("rms", "RMS model"))
        if progress is not None:
            grid.progress = progress
        try:
            self._loadStoredModel()
            for number, (stage, title) in enumerate(steps, 1):
                if stage not in stages:
                    continue
                started = perf_counter()
                if stage == "emt":
                    ready = "_modelEntry" in grid.__dict__
                elif stage == "linearization":
                    ready = "AFunction" in grid._modelEntry
                elif stage == "powerflow":
                    ready = False  # looks up every device; nothing to build for a known device
                else:
                    ready = "rms" in grid._modelEntry
                if ready:
                    continue
                grid.progress(f"step {number}/4: {title}")
                try:
                    if stage == "emt":
                        grid._modelEntry
                    elif stage == "linearization":
                        grid.A_core
                    elif stage == "powerflow":
                        grid.solvePowerFlow(self.getReference(0.0), buildOnly=True)
                    else:
                        grid.rms
                except InterruptedError:
                    raise
                except Exception as error:
                    # The EMT equations are needed by everything, the other stages are not.
                    if stage == "emt":
                        raise
                    warnings.warn(f"{self.name}: {title} could not be built: {error}", stacklevel=2)
                    continue
                built = built or stage != "powerflow"
                grid.progress(f"step {number}/4 done ({perf_counter() - started:.2f} s)")
            self._storeModel()
            # Machine code of the model and its Jacobian for the simulations (compileNative keeps it
            # per process), so that a run does not start with a long compile.
            # The Jacobian is compiled sparse: the simulations use only its nonzeros.
            natives = [(title, key, sparse) for stage, title, key, sparse in (
                ("emt", "the model", "fFunction", False), ("linearization", "the Jacobian", "AFunction", True))
                if stage in stages and key in grid._modelEntry
                and sparse not in _NATIVE.get(grid._modelEntry[key], {})]
            for title, key, sparse in natives:
                started = perf_counter()
                grid.progress(f"compiling {title} to machine code (Numba)")
                try:
                    compileNative(grid._modelEntry[key], len(grid.x), len(grid.u), sparse=sparse)
                except RuntimeError as error:  # the simulation uses SciPy's finite differences or fails there
                    warnings.warn(f"{self.name}: {error}", stacklevel=2)
                    continue
                grid.progress(f"{title} compiled ({perf_counter() - started:.2f} s)")
        finally:
            grid.progress = previous
        return built

    def _loadStoredModel(self) -> None:
        """Put the model stored by :meth:`_storeModel` into the model cache, if there is one.

        The file is ``<outputMatFactory.outputDirectory>/<name>-model-<hash>.pkl``; the hash is that
        of ``RLGrid._structureKey()``, so a system that differs only in parameter values uses it.
        Generated (lambdify) functions are stored as their source and compiled again here.
        """
        grid = self.rlGrid
        if "_modelEntry" in grid.__dict__:
            return
        key = grid._structureKey()
        name = "".join(c if c.isalnum() or c in "-_" else "_" for c in self.name)
        self._modelFile = (self.outputMatFactory.outputDirectory
                           / f"{name}-model-{hashlib.sha256(repr(key).encode()).hexdigest()[:32]}.pkl")
        if key in _MODEL_CACHE:
            grid.progress("using the model compiled earlier in this session")
            return
        if not self._modelFile.is_file():
            grid.progress(f"no stored model {self._modelFile} (structure changed or never saved); building it")
            return
        grid.progress(f"loading the stored model {self._modelFile.name} "
                      f"({self._modelFile.stat().st_size / 2**20:.1f} MB)")

        class Unpickler(pickle.Unpickler):
            def persistent_load(self, stored):
                source, names, functionName = stored
                filename = f"<lambdifygenerated-stored-{hashlib.sha256(source.encode()).hexdigest()[:16]}>"
                linecache.cache[filename] = (len(source), None, source.splitlines(True), filename)
                namespace = {"__builtins__": builtins, **{
                    name: importlib.import_module(value[1]) if isinstance(value, tuple) and value[0] == "__module__"
                    else value for name, value in names.items()}}
                exec(compile(source, filename, "exec"), namespace)
                return namespace[functionName]

        limit = sys.getrecursionlimit()
        sys.setrecursionlimit(max(limit, 200000))  # SymPy trees are deep
        try:
            with self._modelFile.open("rb") as file:
                entry = Unpickler(file).load()
            _MODEL_CACHE[key] = entry
            grid.progress(f"loaded the stored model {self._modelFile.name} ({', '.join(entry['storedStages'])})")
        except Exception as error:  # a damaged or outdated file is rebuilt
            warnings.warn(f"{self.name}: stored model {self._modelFile.name} not used: {error}", stacklevel=3)
        finally:
            sys.setrecursionlimit(limit)

    def _storeModel(self) -> None:
        """Write the built model (see :meth:`_loadStoredModel`) when it has stages the file lacks."""
        grid = self.rlGrid
        if "_modelEntry" not in grid.__dict__ or not hasattr(self, "_modelFile"):
            return
        entry = grid._modelEntry
        stages = tuple(stage for stage, item in (("EMT", "f"), ("linearization", "AFunction"), ("RMS", "rms"))
                       if item in entry)
        if entry.get("storedStages") == stages:
            return

        class Pickler(pickle.Pickler):
            def persistent_id(self, item):
                code = getattr(item, "__code__", None)
                if not (isinstance(item, types.FunctionType) and code.co_filename.startswith("<lambdifygenerated")):
                    return None
                names = {name: ("__module__", value.__name__) if isinstance(value, types.ModuleType) else value
                         for name in code.co_names if name != "__builtins__"
                         for value in [item.__globals__.get(name, builtins)] if value is not builtins}
                return "".join(linecache.cache[code.co_filename][2]), names, item.__name__

        grid.progress("saving the compiled model")
        limit = sys.getrecursionlimit()
        sys.setrecursionlimit(max(limit, 200000))
        temporary = self._modelFile.with_suffix(".tmp")
        try:
            entry["storedStages"] = stages
            self._modelFile.parent.mkdir(parents=True, exist_ok=True)
            with temporary.open("wb") as file:
                Pickler(file, protocol=pickle.HIGHEST_PROTOCOL).dump(entry)
            temporary.replace(self._modelFile)
            grid.progress(f"compiled model saved: {self._modelFile}")
        except Exception as error:
            entry.pop("storedStages", None)
            temporary.unlink(missing_ok=True)
            warnings.warn(f"{self.name}: compiled model not saved: {error}", stacklevel=3)
        finally:
            sys.setrecursionlimit(limit)

    def initialize(
        self, time_s: float = 0.0, *, Reference: Any = None,
        ResidualTolerance: float = 1e-4,
    ) -> dict[str, Any]:
        reference = self.getReference(time_s) if Reference is None else np.asarray(Reference, dtype=float)
        self.compile(stages=("emt",))
        self.rlGrid.refreshParameters()
        state, info = self.rlGrid.getOperatingPoints(reference)
        if info["exitflag"] <= 0 or info["residualInfNorm"] >= ResidualTolerance or not np.isfinite(state).all():
            raise RuntimeError(
                f"initialization failed: exitflag={info['exitflag']}, residual={info['residualInfNorm']:.3e}"
            )
        powerFlow = info.get("powerFlow")
        if powerFlow and (powerFlow["exitflag"] <= 0 or powerFlow["residualInfNorm"] >= ResidualTolerance):
            raise RuntimeError("power-flow initialization failed")
        state = np.real(state).reshape(-1)
        theta = self.rlGrid.angleStateIndices
        state[theta] = (state[theta] + np.pi) % (2 * np.pi) - np.pi  # angles in [-pi, pi)
        return {
            "state": state, "reference": np.asarray(reference).reshape(-1),
            "time_s": float(time_s), "initialization": info,
        }

    def scanPQ(
        self, branchIndex: int, voltage_pu: Any, delta_deg: Any, *,
        Direction: str = "from", Time_s: float = 0.0, Reference: Any = None,
        ResidualTolerance: float = 1e-4,
    ) -> dict[str, Any]:
        """Scan the line-facing subsystem power surface.

        ``branchIndex`` remains one-based to match existing CodeSim models.
        """
        started = perf_counter()
        if self.rlGrid.attached:
            raise NotImplementedError("scanPQ does not support several current devices on a bus "
                                      "or current devices on a bus without a voltage device")
        A = np.asarray(self.network["A"], dtype=float)
        branch = int(branchIndex) - 1
        voltage_pu = np.asarray(voltage_pu, dtype=float).reshape(-1)
        delta_deg = np.asarray(delta_deg, dtype=float).reshape(-1)
        direction = Direction.lower()
        incidence = A[:, branch]
        positive, negative = np.flatnonzero(incidence > 0), np.flatnonzero(incidence < 0)
        if np.count_nonzero(incidence) != 2 or not positive.size or not negative.size:
            raise ValueError("the scanned branch must join one from bus and one to bus")
        fromNode, toNode = int(positive[0]), int(negative[0])
        systemNode, scanNode = {
            "from": (fromNode, toNode), "to": (toNode, fromNode)
        }[direction]

        remaining = np.delete(A, branch, axis=1)
        component = np.zeros(A.shape[0], dtype=bool); component[systemNode] = True
        while True:
            touched = np.any(remaining[component] != 0, axis=0)
            adjacent = np.any(remaining[:, touched] != 0, axis=1) if touched.any() else component.copy()
            expanded = component | adjacent
            if np.array_equal(expanded, component): break
            component = expanded
        if component[scanNode]:
            raise ValueError("the scanned branch must separate two subsystems when removed")
        componentNodes = np.flatnonzero(component)
        systemLocalIndex = int(np.flatnonzero(componentNodes == systemNode)[0])
        internalBranches = np.asarray([
            i for i in range(A.shape[1]) if i != branch and np.any(A[component, i] != 0)
        ], dtype=int)
        Z = np.asarray(self.network["R"], dtype=float).reshape(-1) + 1j * np.asarray(self.network["L"], dtype=float).reshape(-1)
        componentA = A[np.ix_(componentNodes, internalBranches)]
        Y = componentA @ np.diag(1 / Z[internalBranches]) @ componentA.T

        reference = self.getReference(Time_s) if Reference is None else np.asarray(Reference, dtype=float).reshape(-1)
        operatingPoint = self.initialize(Time_s, Reference=reference, ResidualTolerance=ResidualTolerance)
        powerFlow = operatingPoint["initialization"]["powerFlow"]
        originalVdev, originalIdev = list(self.devices["Vdev"]), list(self.devices["Idev"])
        activeNodes = np.asarray([i for i, device in enumerate(originalVdev) if device is not None], dtype=int)
        deviceCells = [originalVdev[i] for i in activeNodes] + [originalIdev[i] for i in activeNodes]
        deviceNodes = np.r_[activeNodes, activeNodes]
        deviceIndices = np.arange(len(deviceCells))
        keep = component[deviceNodes]
        deviceCells = [device for device, retained in zip(deviceCells, keep) if retained]
        deviceNodes, deviceIndices = deviceNodes[keep], deviceIndices[keep]
        nodeLookup = {node: i for i, node in enumerate(componentNodes)}
        deviceLocalNodes = np.asarray([nodeLookup[int(node)] for node in deviceNodes], dtype=int)
        P, Q, V, theta = sp.symbols("P Q V theta", real=True)
        deviceFunctions = []
        for device in deviceCells:
            powerScale = device.Outputscale / device.Inputscale
            localVoltage = V / device.Outputscale if device.type == "Voltage" else device.Inputscale * V
            equation = sp.Matrix(device.getPowerFlowEquations(localVoltage, theta, P / powerScale, Q / powerScale))
            equation = equation.subs({symbol: reference[self.rlGrid.u.index(symbol)] for symbol in device.uref})
            deviceFunctions.append(sp.lambdify((P, Q, V, theta), equation, "numpy"))

        nodeCount, deviceCount = componentNodes.size, len(deviceCells)
        initialVoltage, initialTheta = np.ones(nodeCount), np.zeros(nodeCount)
        retainedLookup = {node: i for i, node in enumerate(self.retainedNodeIndices)}
        for local, original in enumerate(componentNodes):
            if int(original) in retainedLookup:
                index = retainedLookup[int(original)]
                initialVoltage[local], initialTheta[local] = powerFlow["V"][index], powerFlow["theta"][index]
        initialGuess = np.r_[initialVoltage, initialTheta,
                             powerFlow["Pdevice"][deviceIndices], powerFlow["Qdevice"][deviceIndices]]

        def subsystemResidual(z: np.ndarray, scanVoltage: complex) -> np.ndarray:
            magnitude, angle = z[:nodeCount], z[nodeCount:2 * nodeCount]
            active = z[2 * nodeCount:2 * nodeCount + deviceCount]
            reactive = z[2 * nodeCount + deviceCount:]
            voltage = magnitude * np.exp(1j * angle)
            current = Y @ voltage
            current[systemLocalIndex] += (voltage[systemLocalIndex] - scanVoltage) / Z[branch]
            devicePower = np.zeros(nodeCount, complex)
            np.add.at(devicePower, deviceLocalNodes, active + 1j * reactive)
            mismatch = voltage * np.conj(current) - devicePower
            parts = [mismatch.real, mismatch.imag]
            for i, function in enumerate(deviceFunctions):
                node = deviceLocalNodes[i]
                parts.append(np.asarray(function(active[i], reactive[i], magnitude[node], angle[node]), dtype=float).reshape(-1))
            return np.concatenate(parts)

        deltaGrid, voltageGrid = np.meshgrid(delta_deg, voltage_pu)
        power = np.full(voltageGrid.shape, np.nan + 1j * np.nan)
        exitflag = np.zeros(voltageGrid.shape, dtype=int)
        residualInfNorm = np.full(voltageGrid.shape, np.inf)
        guess = initialGuess.copy()
        for index in np.ndindex(voltageGrid.shape):
            scanVoltage = voltageGrid[index] * np.exp(1j * np.deg2rad(deltaGrid[index]))
            solution = root(lambda z: subsystemResidual(z, scanVoltage), guess, method="hybr", options={"xtol": 1e-10, "maxfev": 20_000})
            norm = float(np.linalg.norm(solution.fun, np.inf))
            residualInfNorm[index] = norm; exitflag[index] = 1 if solution.success else -1
            if solution.success and norm < ResidualTolerance and np.isfinite(solution.x).all():
                magnitude, angle = solution.x[:nodeCount], solution.x[nodeCount:2 * nodeCount]
                componentVoltage = magnitude * np.exp(1j * angle)
                lineCurrent = (componentVoltage[systemLocalIndex] - scanVoltage) / Z[branch]
                power[index] = scanVoltage * np.conj(lineCurrent); guess = solution.x
            else:
                guess = initialGuess.copy()
        busNames = list(self.network["busNames"])
        return {
            "branchIndex": branchIndex, "direction": direction,
            "systemBus": str(busNames[systemNode]), "scanBus": str(busNames[scanNode]),
            "systemBusIndices": (componentNodes + 1).tolist(),
            "systemBusNames": [str(busNames[i]) for i in componentNodes],
            "voltage_pu": voltageGrid, "delta_deg": deltaGrid,
            "activePower_pu": power.real, "reactivePower_pu": power.imag,
            "converged": np.isfinite(power), "exitflag": exitflag,
            "residualInfNorm": residualInfNorm, "reference": reference,
            "time_s": Time_s, "initialization": operatingPoint["initialization"],
            "scanTime_s": perf_counter() - started,
        }

    def simulate(
        self, time_s: Any, *, InitialState: Any = None,
        SolverSettings: Mapping[str, Any] | None = None,
        Breakpoints_s: Any = (),
        ReferenceMap: Any = None, saveSnapshot: bool = True,
        progress: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        started = perf_counter()
        time_s = np.asarray(time_s, dtype=float).reshape(-1)
        if self.eventStartTime_s is not None:
            self.eventTime_s = np.inf
        references = self.getReference(source=ReferenceMap)
        initialization = None
        if InitialState is None:
            point = self.initialize(time_s[0], Reference=self.getReference(time_s[0], references))
            InitialState, initialization = point["state"], point["initialization"]
        solverSettings = dict(self.solverSettings)
        solverSettings.update(SolverSettings or {})
        reserved = {"args", "dense_output", "events", "t_eval"} & solverSettings.keys()
        if reserved:
            raise ValueError(
                f"solver settings managed by System: {', '.join(sorted(reserved))}"
            )
        self.rlGrid.refreshParameters()
        streamed: dict[str, Any] = {}
        state, time_s, events = self.integrate(
            time_s, InitialState, references, solverSettings, Breakpoints_s, streamed, progress,
        )
        # Reuse the network signals of the streamed chunks when they cover every sample.
        if streamed and len(streamed["referenceTrace"]) == time_s.size:
            networkSignals = streamed
        else:
            networkSignals = self.calculateNetworkSignals(time_s, state, references)
        signals = self.calculateSignals(time_s, state, networkSignals)
        result = {
            "time_s": time_s, "state": state, "stateNames": self.stateNames,
            "signals": signals, "referenceNames": self.referenceNames,
            "referenceTrace": networkSignals["referenceTrace"],
            "initialization": initialization, "events": events,
            "parameters": self.parameters,
            "simulationTime_s": perf_counter() - started,
        }
        if self.eventName == "faultClearing":
            result["clearingTime_s"] = self.eventTime_s
        if saveSnapshot:
            _, result["frontendDescriptor"] = self.outputMatFactory.saveSnapshot(result)
        return result

    def integrate(
        self, time_s: Any, initialState: Any, references: Any,
        solverSettings: Mapping[str, Any], breakpoints_s: Any = (),
        streamedNetworkSignals: dict[str, Any] | None = None,
        progress: Callable[[str], None] | None = None,
    ):
        """Integrate over ``time_s``; returns ``(state, time_s, events)``.

        While streaming, every chunk needs its network signals; with ``streamedNetworkSignals``
        (a dict) they are joined into it, covering the returned ``time_s``, so the caller need
        not compute them again. ``progress`` receives a status line about every 2 s.
        """
        time_s = np.asarray(time_s, dtype=float).reshape(-1)
        initialState = np.asarray(initialState, dtype=float).reshape(-1).copy()
        # The model is 2*pi-periodic in the angle states: keep them in [-pi, pi) at every
        # restart of the solver and in the stored samples (never inside a solver step).
        theta = self.rlGrid.angleStateIndices
        initialState[theta] = (initialState[theta] + np.pi) % (2 * np.pi) - np.pi
        state = np.empty((time_s.size, initialState.size)); state[0] = initialState
        currentState, currentTime = initialState.copy(), time_s[0]
        events = {"name": [], "time_s": [], "state": []}
        chunkStart = 0
        wBase = 2 * np.pi * self.base["frequency_Hz"]
        chunkNetworkSignals: list[dict[str, Any]] = []
        # The solver evaluates the model ~10 times per step: f and the Jacobian below are the
        # Numba versions of the generated functions.
        grid = self.rlGrid
        stateCount, referenceCount = len(grid.x), len(grid.u)
        fNative = compileNative(grid._modelEntry["fFunction"], stateCount, referenceCount)
        parameters = grid.parameterMap["parameterValues"]

        def derivative(t: float, value: np.ndarray) -> np.ndarray:
            if self.stopRequest.is_set():
                raise InterruptedError
            return wBase * fNative(value, self.getReference(t, references), parameters)[:, 0]

        def emitChunk(start: int, stop: int) -> None:
            chunkTime = time_s[start:stop]
            chunkState = state[start:stop]
            networkSignals = self.calculateNetworkSignals(
                chunkTime, chunkState, references
            )
            chunkNetworkSignals.append(networkSignals)
            signals = self.calculateSignals(chunkTime, chunkState, networkSignals)
            self.outputJsonFactory.writeSimulationChunk(
                chunkTime, chunkState, signals
            )

        eventPending = self.eventStartTime_s is not None
        # Every chunk end restarts solve_ivp, streaming or not: about 40 per run. A restart
        # re-evaluates the Jacobian and re-selects the step size; one long Radau call keeps
        # a stale Jacobian and small steps after a transient (CIGRE4: 22637 steps in one
        # call after the fault vs 11972 restarted). Streamed chunks end at the same samples,
        # so a run gives the same result with and without streaming.
        chunkSize = max(1, int(self.outputJsonFactory.chunkSize), time_s.size // 40)
        boundaries = np.unique(np.r_[
            np.asarray(breakpoints_s, dtype=float).reshape(-1),
            [self.eventStartTime_s] if eventPending else [],
            time_s[chunkSize - 1::chunkSize], time_s[-1],
        ])
        boundaries = boundaries[np.isfinite(boundaries) & (boundaries > currentTime) & (boundaries <= time_s[-1])]
        nextOutput = 1
        userSettings = set(solverSettings)
        ANative = None
        n = initialState.size
        # Implicit methods use the symbolic linearization instead of finite differences.
        if (str(solverSettings.get("method", "RK45")).upper() in ("RADAU", "BDF", "LSODA")
                and "jac" not in solverSettings):
            try:
                linearization = self.rlGrid.A_core
            except ValueError:  # unresolved derivative of a user device
                linearization = None
            if linearization is not None:
                # The Jacobian is sparse: only its nonzeros are computed, in the CSC pattern Mp, Mi
                # that also holds the diagonal (for mu/h I - J) and the rotation below.
                ANative, jacobianRows, jacobianColumns = compileNative(
                    grid._modelEntry["AFunction"], stateCount, referenceCount, sparse=True)
                # A_core is the Jacobian of f_init: f with the branch rows in the rotating frame,
                # i.e. without a constant rotation of the branch currents, (2k, 2k+1) = -1 and
                # (2k+1, 2k) = 1.
                even = np.arange(0, self.rlGrid.branchStateCount, 2)
                rows = np.r_[jacobianRows, even, even + 1, np.arange(n)]
                columns = np.r_[jacobianColumns, even + 1, even, np.arange(n)]
                pattern = csc_matrix((np.ones(rows.size), (rows, columns)), shape=(n, n))
                pattern.sum_duplicates()
                pattern.sort_indices()
                Mp, Mi = pattern.indptr.astype(np.int64), pattern.indices.astype(np.int64)
                # Position of every entry above in the pattern (data = position + 1).
                pattern.data = np.arange(1.0, Mi.size + 1)
                located = np.asarray(pattern[rows, columns]).reshape(-1).astype(np.int64) - 1
                position = located[:jacobianRows.size]
                rotation = np.zeros(Mi.size)
                rotation[located[jacobianRows.size:jacobianRows.size + 2 * even.size]] = np.repeat([-1.0, 1.0], even.size)
                diagonal = located[-n:]
                denseJacobian = str(solverSettings.get("method")).upper() == "LSODA"  # LSODA takes no sparse matrix

                def jacobian(t: float, value: np.ndarray):
                    data = rotation + np.bincount(position, ANative(
                        value, self.getReference(t, references), parameters), minlength=Mi.size)
                    matrix = csc_matrix((wBase * data, Mi, Mp), shape=(n, n))
                    return matrix.toarray() if denseJacobian else matrix
                solverSettings = {**solverSettings, "jac": jacobian}

        # Radau runs in the compiled integrator (core/solver.py: SciPy's Radau without the ~1 ms
        # of Python per step) when every reference is a constant or a table (``knots``) and the
        # Jacobian is known. Other methods, settings or references use solve_ivp.
        solver = None
        if (ANative is not None
                and str(solverSettings.get("method")).upper() == "RADAU"
                and userSettings <= {"method", "rtol", "atol", "max_step", "first_step"}
                and np.ndim(solverSettings.get("rtol", 1e-3)) == 0
                and all(not callable(entry) or hasattr(entry, "knots") for entry in references)):
            from . import solver
            rtol = max(float(solverSettings.get("rtol", 1e-3)), 100 * solver.EPS)
            nativeSettings = (
                np.full(n, rtol),
                np.broadcast_to(solverSettings.get("atol", 1e-6), n).astype(float),
                float(solverSettings.get("max_step", np.inf)),
            )
            newtonTolerance = max(10 * solver.EPS / rtol, min(0.03, rtol ** 0.5))
            # The references as one table: constants become single knots.
            tables = [entry.knots() if callable(entry) else (np.zeros(1), np.full(1, float(entry)))
                      for entry in references]
            refStart = np.cumsum([0] + [len(xs) for xs, _ in tables]).astype(np.int64)
            refX = np.concatenate([np.asarray(xs, dtype=float) for xs, _ in tables] + [np.zeros(0)])
            refY = np.concatenate([np.asarray(ys, dtype=float) for _, ys in tables] + [np.zeros(0)])
            # Fill-reducing column order of the LU factorization of mu/h I - J, from the pattern
            # alone (minimum degree on A^T + A; the matrix is made diagonally dominant for SuperLU).
            ordering = csc_matrix((np.ones(Mi.size), Mi, Mp), shape=(n, n)) + (n + 1) * identity(n, format="csc")
            order = np.argsort(splu(ordering, permc_spec="MMD_AT_PLUS_A").perm_c).astype(np.int64)
            jacobianPattern = (rotation, position, Mp, Mi, diagonal, order)
            # Solver state (y, f(y), J values in the pattern, dense output Q, y_old) and the record of
            # up to 256 steps per call (t, t_old, y, y_old, Q): Python sees the steps for events and
            # stop requests between calls.
            solverArrays = (np.empty(n), np.empty(n), np.empty(Mi.size), np.zeros((n, 3)), np.empty(n))
            stepRecord = (np.empty(256), np.empty(256), np.empty((256, n)), np.empty((256, n)), np.empty((256, n, 3)))
            outputTimes = np.ascontiguousarray(time_s)

        started = reported = perf_counter()
        for boundary in boundaries:
            if self.stopRequest.is_set():
                break
            if progress and perf_counter() - reported > 2:
                reported = perf_counter()
                progress(f"t = {currentTime:.4g} of {time_s[-1]:g} s "
                         f"({int(100 * (currentTime - time_s[0]) / (time_s[-1] - time_s[0]))}%, "
                         f"{'Numba Radau' if solver is not None else 'SciPy'}), {reported - started:.1f} s elapsed")
            while currentTime < boundary:
                eventActive = eventPending and self.eventStartTime_s <= currentTime
                if solver is not None:
                    # Restart from (currentTime, currentState) towards the boundary.
                    s = np.zeros(solver.SCALARS)
                    s[[solver.TIME, solver.RESTART, solver.NEWTON_TOL, solver.OUT_INDEX, solver.FIRST_STEP]] = (
                        currentTime, 1, newtonTolerance, nextOutput, solverSettings.get("first_step") or 0)
                    solverArrays[0][:] = currentState
                    eventFound = None
                    eventOld = self.eventHandler(currentTime, currentState) if eventActive else 0.0
                    status = solver.CONTINUE
                    while status == solver.CONTINUE and eventFound is None and not self.stopRequest.is_set():
                        status = solver.radauRun(
                            fNative, ANative, parameters, refX, refY, refStart, wBase, *jacobianPattern,
                            *nativeSettings, float(boundary), s, *solverArrays, outputTimes, state, *stepRecord)
                        stepT, stepTOld, stepY, stepYOld, stepQ = (array[:int(s[solver.STEPS])] for array in stepRecord)
                        if not np.isfinite(stepY).all():
                            raise FloatingPointError(f"simulation produced nonfinite states at {s[solver.TIME]:.9g} s")
                        stopOutput = int(s[solver.OUT_INDEX])
                        state[nextOutput:stopOutput, theta] = (state[nextOutput:stopOutput, theta] + np.pi) % (2 * np.pi) - np.pi
                        nextOutput = stopOutput
                        # Terminal event as in solve_ivp: sign change of the event function between the
                        # ends of a step, located with brentq on that step's dense output.
                        for k in range(stepT.size if eventActive else 0):
                            eventNew = self.eventHandler(stepT[k], stepY[k])
                            up, down = eventOld <= 0 <= eventNew, eventOld >= 0 >= eventNew
                            if ((up and self.eventDirection > 0) or (down and self.eventDirection < 0)
                                    or ((up or down) and self.eventDirection == 0)):
                                def dense(t, k=k):
                                    x = (t - stepTOld[k]) / (stepT[k] - stepTOld[k])
                                    return stepYOld[k] + stepQ[k] @ np.array([x, x * x, x * x * x])
                                eps = np.finfo(float).eps
                                eventTime = brentq(lambda t: self.eventHandler(t, dense(t)),
                                                   stepTOld[k], stepT[k], xtol=4 * eps, rtol=4 * eps)
                                eventFound = (eventTime, dense(eventTime))
                                # Samples after the event are computed again from it.
                                nextOutput = min(nextOutput, int(np.searchsorted(time_s, eventTime, side="right")))
                                break
                            eventOld = eventNew
                    if self.stopRequest.is_set():  # keep the samples finished so far
                        break
                    if status == solver.TOO_SMALL_STEP:
                        raise RuntimeError(f"simulation integration failed at {s[solver.TIME]:.9g} s: "
                                           "Required step size is less than spacing between numbers.")
                    eventHit = eventFound is not None
                    currentTime, currentState = (
                        (float(eventFound[0]), eventFound[1]) if eventHit
                        else (float(s[solver.TIME]), solverArrays[0].copy()))
                else:
                    scipyEvent = None
                    if eventActive:
                        def scipyEvent(t, value):
                            return self.eventHandler(t, value)
                        scipyEvent.terminal = True
                        scipyEvent.direction = self.eventDirection

                    try:
                        solution = solve_ivp(
                            derivative, (currentTime, float(boundary)), currentState,
                            dense_output=True, events=scipyEvent, **solverSettings,
                        )
                    except InterruptedError:  # stopRequest: keep the samples finished so far
                        break
                    if not solution.success:
                        raise RuntimeError(
                            f"simulation integration failed at {solution.t[-1]:.9g} s: "
                            f"{solution.message}"
                        )
                    if not np.isfinite(solution.y).all():
                        raise FloatingPointError(
                            f"simulation produced nonfinite states at {solution.t[-1]:.9g} s"
                        )

                    # After a terminal event, the last point is the event.
                    currentTime = float(solution.t[-1])
                    currentState = solution.y[:, -1].copy()
                    eventHit = eventActive and solution.t_events[0].size > 0
                    stopOutput = int(np.searchsorted(time_s, currentTime, side="right"))
                    if stopOutput > nextOutput:
                        targets = time_s[nextOutput:stopOutput]
                        samples = solution.sol(targets).T
                        samples[:, theta] = (samples[:, theta] + np.pi) % (2 * np.pi) - np.pi
                        state[nextOutput:stopOutput] = samples
                        nextOutput = stopOutput
                currentState[theta] = (currentState[theta] + np.pi) % (2 * np.pi) - np.pi
                if not eventHit:
                    break
                self.eventTime_s = currentTime
                eventPending = False
                events["name"].append(self.eventName)
                events["time_s"].append(currentTime)
                events["state"].append(currentState.copy())

            if self.outputJsonFactory.streaming:
                while nextOutput - chunkStart >= chunkSize:
                    emitChunk(chunkStart, chunkStart + chunkSize)
                    chunkStart += chunkSize

        if self.stopRequest.is_set():
            time_s, state = time_s[:nextOutput], state[:nextOutput]
        if self.outputJsonFactory.streaming and chunkStart < time_s.size:
            emitChunk(chunkStart, time_s.size)
        if streamedNetworkSignals is not None and chunkNetworkSignals:
            # The chunks are contiguous from the first sample to the last one kept.
            streamedNetworkSignals.update({
                key: np.concatenate([chunk[key] for chunk in chunkNetworkSignals])
                if isinstance(value, np.ndarray) else value
                for key, value in chunkNetworkSignals[0].items()
            })
        return state, time_s, events

    # ------------------------------------------------------------------ RMS
    _RMS_ALGEBRAIC_TOLERANCE = 1e-10

    def _solveRMSAlgebraic(self, rms, xs, reference, guesses) -> tuple[np.ndarray, Any]:
        """Newton solution ``z`` of the bus voltages and implicit states, ``0 = [v - Z y_rms, g_rms]``.

        ``xs``, ``reference`` and each guess are 1-D, or 2-D with one row per sample (then only
        the first guess is used). Returns ``z`` and the residual norm (per sample).
        """
        Z, tear = rms["Z"], rms["Z"].shape[0]
        outputs = Z.shape[1]
        batch = np.ndim(xs) == 2
        arguments = list(np.hstack([xs, reference]).T) if batch else [*np.asarray(xs).tolist(), *np.asarray(reference).tolist()]

        def residual(z):
            values = rms["Y"](*(z.T if batch else z.tolist()), *arguments)
            if batch:
                values = np.column_stack([np.broadcast_to(value, len(z)) for value in values])
                return np.hstack([z[:, :tear] - values[:, :outputs] @ Z.T, values[:, outputs:]])
            values = np.array(values, dtype=float)
            values[outputs - tear:outputs] = z[:tear] - Z @ values[:outputs]
            return values[outputs - tear:]

        def jacobian(z):
            values = rms["dY"](*(z.T if batch else z.tolist()), *arguments)
            size = z.shape[-1]
            if batch:
                values = np.column_stack([np.broadcast_to(value, len(z)) for value in values])
            values = np.asarray(values, dtype=float).reshape(*z.shape[:-1], -1, size)
            matrix = np.empty((*z.shape[:-1], size, size))
            matrix[..., :tear, :] = np.eye(tear, size) - Z @ values[..., :outputs, :]
            matrix[..., tear:, :] = values[..., outputs:, :]
            return matrix

        best, bestNorm = None, np.inf
        with np.errstate(all="ignore"):
            for guess in guesses[:1] if batch else guesses:
                z = np.array(guess, dtype=float)
                if not z.shape[-1]:
                    return z, np.zeros(len(z)) if batch else 0.0
                value = residual(z)
                norm = np.abs(value).max(axis=-1)
                for _ in range(40):
                    active = norm > self._RMS_ALGEBRAIC_TOLERANCE
                    if not np.any(active):
                        break
                    try:
                        step = np.linalg.solve(jacobian(z), value[..., None])[..., 0]
                    except np.linalg.LinAlgError:
                        break
                    if batch:  # full steps; samples that do not converge are left to the caller
                        z = np.where(active[:, None], z - step, z)
                        value = residual(z)
                        norm = np.abs(value).max(axis=-1)
                        continue
                    scale = 1.0
                    while scale > 1e-4:  # backtracking line search
                        trial = z - scale * step
                        trialValue = residual(trial)
                        trialNorm = np.abs(trialValue).max()
                        if np.isfinite(trialNorm) and trialNorm < (1 - 1e-4 * scale) * norm:
                            break
                        scale /= 2
                    else:
                        break
                    z, value, norm = trial, trialValue, trialNorm
                if batch or norm <= self._RMS_ALGEBRAIC_TOLERANCE:
                    return z, norm if batch else float(norm)
                if norm < bestNorm:
                    best, bestNorm = z, norm
            for guess in ([best] if best is not None else []) + list(guesses):
                try:
                    solution = least_squares(residual, guess, jac=jacobian, xtol=1e-14, ftol=1e-14, gtol=1e-14)
                except (ValueError, np.linalg.LinAlgError):  # nonfinite residual or Jacobian
                    continue
                norm = float(np.linalg.norm(solution.fun, np.inf))
                if norm < bestNorm:
                    best, bestNorm = solution.x, norm
                if norm <= 1e3 * self._RMS_ALGEBRAIC_TOLERANCE:
                    break
        return best, float(bestNorm)

    def simulateRMS(
        self, time_s: Any, *, InitialState: Any = None,
        SolverSettings: Mapping[str, Any] | None = None,
        Breakpoints_s: Any = (), ReferenceMap: Any = None,
        ResidualTolerance: float = 1e-6,
    ) -> dict[str, Any]:
        """Simulate the RMS (phasor) model in the global DQ frame rotating at 1 pu.

        Differential states (each device's ``thetaIndices`` and
        ``rmsDynamicIndices``) are integrated. At every evaluation Newton solves
        the bus voltages (and the few implicit fast states) from the current
        balance, the other states follow from formulas (``RLGrid.rms``), so
        ``0 = F_a`` holds. Solver settings: ``rmsSolverSettings``, then ``SolverSettings``. The
        initial state is the EMT operating point: at ``t = 0`` the DQ and
        alpha-beta frames coincide. States are DQ-frame quantities, and frame
        angles are measured relative to the DQ frame; magnitudes, powers and
        relative angles are directly comparable with :meth:`simulate`.
        """
        started = perf_counter()
        time_s = np.asarray(time_s, dtype=float).reshape(-1)
        if self.eventStartTime_s is not None:
            raise NotImplementedError("simulateRMS does not support state-triggered events")
        references = self.getReference(source=ReferenceMap)
        initialization = None
        if InitialState is None:
            point = self.initialize(time_s[0], Reference=self.getReference(time_s[0], references))
            InitialState, initialization = point["state"], point["initialization"]
        self.rlGrid.refreshParameters()
        rms = self.rlGrid.rms
        d, a = rms["differentialIndices"], rms["algebraicIndices"]
        wBase = 2 * np.pi * self.base["frequency_Hz"]
        x0 = np.asarray(InitialState, dtype=float).reshape(-1).copy()
        branches = self.rlGrid.branchStateCount
        fastDevices = a[a >= branches]
        implicit = rms["Z"].shape[0]  # z: tear-bus voltages, then implicit states
        outputs = rms["Z"].shape[1]
        # Initial guess from the EMT outputs [ib, vn, deviceCurrent, v_floating, ...].
        emt = self.rlGrid.g_core(x0, self.getReference(time_s[0], references))
        offsets = [2 * self.rlGrid.b + 2 * node + (2 * self.rlGrid.n if node >= self.rlGrid.n else 0)
                   for node in rms["tear"]]
        z = np.array([emt[offset + k] for offset in offsets for k in range(2)]
                     + [x0[index] if index >= 0 else 0.0 for index in rms["implicit"]])
        z, norm0 = self._solveRMSAlgebraic(rms, x0[d], self.getReference(time_s[0], references), [z])
        if norm0 > ResidualTolerance:
            raise RuntimeError(f"RMS initialization failed: residual {norm0:.3e}")
        initialAlgebraic = z.copy()
        failure = {"message": ""}
        intervalStart = time_s[0]
        last = {"z": z.copy(), "xd": x0[d].copy(), "reference": np.asarray(self.getReference(time_s[0], references), dtype=float)}

        def solveAlgebraic(t, xd, reference):
            z, norm = self._solveRMSAlgebraic(rms, xd, reference, [last["z"], initialAlgebraic])
            if norm > ResidualTolerance:
                # Continuation from the last solution, with shorter and shorter moves.
                position, move, z = 0.0, 0.5, last["z"]
                while position < 1 and move > 1e-3:
                    target = min(1.0, position + move)
                    trial, norm = self._solveRMSAlgebraic(
                        rms, last["xd"] + target * (xd - last["xd"]),
                        last["reference"] + target * (reference - last["reference"]), [z])
                    if norm > ResidualTolerance:
                        move /= 2
                    else:
                        position, z = target, trial
                if position < 1:
                    raise RuntimeError(f"RMS algebraic solve failed at t = {t:.6g} s (residual {norm:.3e})")
            last.update(z=z, xd=np.array(xd), reference=reference)
            return z

        def derivative(t, xd):
            if self.stopRequest.is_set():
                raise InterruptedError
            reference = np.asarray(self.getReference(t, references), dtype=float)
            try:
                z = solveAlgebraic(t, xd, reference)
            except RuntimeError as error:
                # A trial point of a too long step may have no solution: reject the step
                # (LSODA cannot, and the first point of an interval must have one).
                if settings["method"] == "LSODA" or t == intervalStart:
                    raise
                failure["message"] = str(error)
                return np.full(d.size, np.nan)
            inputs = [*xd.tolist(), *reference.tolist()]
            linear = rms["N"][branches:] @ np.array(rms["Y"](*z.tolist(), *inputs)[:outputs], dtype=float)
            return wBase * np.array(rms["X"](*linear.tolist(), *z[implicit:].tolist(), *inputs)[:d.size], dtype=float)

        settings = dict(self.rmsSolverSettings)
        settings.update(SolverSettings or {})

        def jacobian(t, xd):
            # Slow rows of the linearization with the fast states eliminated.
            reference = np.asarray(self.getReference(t, references), dtype=float)
            z = solveAlgebraic(t, xd, reference)
            inputs = [*xd.tolist(), *reference.tolist()]
            linear = rms["N"] @ np.array(rms["Y"](*z.tolist(), *inputs)[:outputs], dtype=float)
            fast = np.array(rms["X"](*linear[branches:].tolist(), *z[implicit:].tolist(), *inputs)[d.size:], dtype=float)
            value = np.empty(x0.size)
            value[d], value[:branches], value[fastDevices] = xd, linear[:branches], fast
            A = rms["A"](value, reference)
            return wBase * (A[np.ix_(d, d)] - A[np.ix_(d, a)] @ np.linalg.solve(A[np.ix_(a, a)], A[np.ix_(a, d)]))

        if str(settings["method"]).upper() in ("RADAU", "BDF", "LSODA"):
            settings.setdefault("jac", jacobian)
        breakpoints = np.unique(np.asarray(Breakpoints_s, dtype=float).reshape(-1))
        boundaries = np.r_[time_s[0], breakpoints[(breakpoints > time_s[0]) & (breakpoints < time_s[-1])], time_s[-1]]
        streaming = self.outputJsonFactory.streaming
        if streaming:
            # Integrate chunk by chunk so finished samples can be streamed.
            chunkSize = max(1, int(self.outputJsonFactory.chunkSize), time_s.size // 40)
            boundaries = np.unique(np.r_[
                boundaries, time_s[np.arange(chunkSize - 1, time_s.size, chunkSize)],
            ])
        state = np.empty((time_s.size, x0.size))
        residualNorm = np.zeros(time_s.size)
        xd = x0[d].copy()
        chunkStart = nextOutput = 0
        chunkNetworkSignals: list[dict[str, Any]] = []

        def emitChunk(start: int, stop: int) -> None:
            chunkTime, chunkState = time_s[start:stop], state[start:stop]
            networkSignals = self.calculateNetworkSignals(chunkTime, chunkState, references)
            chunkNetworkSignals.append(networkSignals)
            self.outputJsonFactory.writeSimulationChunk(
                chunkTime, chunkState,
                self.calculateSignals(chunkTime, chunkState, networkSignals),
            )

        theta = self.rlGrid.angleStateIndices
        thetaInDifferential = np.flatnonzero(np.isin(d, theta))
        for start, stop in zip(boundaries[:-1], boundaries[1:]):
            xd[thetaInDifferential] = (xd[thetaInDifferential] + np.pi) % (2 * np.pi) - np.pi
            intervalStart = start
            failure["message"] = ""
            try:
                solution = solve_ivp(derivative, (start, stop), xd, dense_output=True, **settings)
            except InterruptedError:  # stopRequest: keep the samples finished so far
                time_s, state, residualNorm = time_s[:nextOutput], state[:nextOutput], residualNorm[:nextOutput]
                break
            if not solution.success:
                raise RuntimeError(f"RMS integration failed at {solution.t[-1]:.9g} s: "
                                   f"{solution.message} {failure['message']}")
            xd = solution.y[:, -1].copy()
            inside = np.flatnonzero((time_s >= start) & (time_s <= stop))
            if inside.size:
                # All samples of the interval at once; start from the solution at the solver steps.
                nodes = []
                for t, value in zip(solution.t, solution.y.T):
                    nodes.append(solveAlgebraic(t, value, np.asarray(self.getReference(t, references), dtype=float)))
                end = dict(last)
                nodes = np.array(nodes)
                xs = solution.sol(time_s[inside]).T
                reference = np.array([self.getReference(t, references) for t in time_s[inside]], dtype=float)
                guess = np.column_stack([np.interp(time_s[inside], solution.t, column) for column in nodes.T]
                                        or [np.empty((inside.size, 0))])
                z, norm = self._solveRMSAlgebraic(rms, xs, reference, [guess])
                for k in np.flatnonzero(~(norm <= ResidualTolerance)):
                    step = max(int(np.searchsorted(solution.t, time_s[inside[k]], side="right")) - 1, 0)
                    last.update(z=nodes[step], xd=solution.y[:, step], reference=np.asarray(
                        self.getReference(solution.t[step], references), dtype=float))
                    z[k] = solveAlgebraic(time_s[inside[k]], xs[k], reference[k])
                last.update(end)
                inputs = [*xs.T, *reference.T]
                y = np.column_stack([np.broadcast_to(value, inside.size) for value in rms["Y"](*z.T, *inputs)[:outputs]])
                linear = y @ rms["N"].T
                x = rms["X"](*linear.T[branches:], *z.T[implicit:], *inputs)[d.size:]
                samples = np.empty((inside.size, x0.size))
                samples[:, :branches] = linear[:, :branches]
                samples[:, d] = xs
                for column, value in zip(fastDevices, x):
                    samples[:, column] = value
                F = rms["FList"](*samples.T, *reference.T)
                residualNorm[inside] = np.max([np.broadcast_to(np.abs(F[row]), inside.size) for row in a], axis=0) if a.size else 0.0
                samples[:, theta] = (samples[:, theta] + np.pi) % (2 * np.pi) - np.pi
                state[inside] = samples
            if inside.size:
                nextOutput = max(nextOutput, int(inside[-1]) + 1)
            if streaming:
                # The next interval solves its first sample (time_s == stop) again and
                # overwrites it: hold that sample back so every streamed sample is final.
                while nextOutput - 1 - chunkStart >= chunkSize:
                    emitChunk(chunkStart, chunkStart + chunkSize)
                    chunkStart += chunkSize
        if streaming and chunkStart < time_s.size:
            emitChunk(chunkStart, time_s.size)
        # Reuse the network signals of the streamed chunks (contiguous from the first sample)
        # when they cover every sample kept.
        if chunkNetworkSignals and sum(len(chunk["referenceTrace"]) for chunk in chunkNetworkSignals) == time_s.size:
            networkSignals = {
                key: np.concatenate([chunk[key] for chunk in chunkNetworkSignals])
                if isinstance(value, np.ndarray) else value
                for key, value in chunkNetworkSignals[0].items()
            }
        else:
            networkSignals = self.calculateNetworkSignals(time_s, state, references)
        signals = self.calculateSignals(time_s, state, networkSignals)
        return {
            "model": "RMS", "time_s": time_s, "state": state, "stateNames": self.stateNames,
            "signals": signals, "referenceNames": self.referenceNames,
            "referenceTrace": networkSignals["referenceTrace"],
            "initialization": initialization, "parameters": self.parameters,
            "differentialStateNames": [self.stateNames[i] for i in d],
            "algebraicStateNames": [self.stateNames[i] for i in a],
            "algebraicResidual": residualNorm,
            "simulationTime_s": perf_counter() - started,
        }

    def correctRMS(
        self, rmsResult: Mapping[str, Any], *, cutoff_Hz: float = 1000.0,
        eigenvalueSamples: int = 200, progress: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """First-order (LTV) correction of an RMS trajectory, in the DQ frame.

        With the RMS states ``x_RMS(t)`` and ``Delta x = x_EMT - x_RMS``, the
        algebraic (electrical) states obey the EMT equations ``dx_a/dtau =
        F_a``. Linearized along the RMS trajectory, where ``F_a = 0``::

            dDelta_a/dtau = A_aa(t) Delta_a - dx_a,RMS/dtau,
            dx_a,RMS/dtau = -A_aa^-1 (A_ad dx_d/dtau + B_a du/dtau),

        with ``Delta_d = 0``: the slow states are those of the RMS model.
        ``A_aa`` holds the dynamic network/filter operators and the limiter,
        FRT and frame-rotation Jacobians.

        Integration is modal and exact for each output interval: ``A_aa`` is
        frozen at the interval midpoint and diagonalized, the forcing is linear
        in time (``u`` piecewise linear; include breakpoints in the grid).
        Modes with ``|lambda| <= 2 pi cutoff_Hz`` are integrated with the
        exponential integrator. Faster modes (line-charging LC resonances,
        ideal-source dynamics) keep their quasi-static forced response
        ``z = -g / lambda``: they are first-order singular perturbations of the
        correction itself, and a weakly unstable high-frequency mode cannot
        grow without the EMT nonlinearities that bound it. ``cutoff_Hz=inf``
        integrates every mode (plain LTV model).

        ``progress`` receives a status line about every 2 s. Raises ``InterruptedError``
        when ``stopRequest`` is set.
        """
        started = perf_counter()
        time_s = np.asarray(rmsResult["time_s"], dtype=float)
        stateRMS = np.asarray(rmsResult["state"], dtype=float)
        references = np.asarray(rmsResult["referenceTrace"], dtype=float)
        self.rlGrid.refreshParameters()
        rms = self.rlGrid.rms
        d, a = rms["differentialIndices"], rms["algebraicIndices"]
        wBase = 2 * np.pi * self.base["frequency_Hz"]
        tau = wBase * time_s
        na, count = a.size, time_s.size
        Aaa = np.empty((count, na, na))
        Ead = np.empty((count, na, d.size))  # A_aa^-1 A_ad
        Eau = np.empty((count, na, references.shape[1]))  # A_aa^-1 B_a
        xdRate = np.empty((count, d.size))
        reported = perf_counter()
        for k in range(count):
            if self.stopRequest.is_set():
                raise InterruptedError
            if progress and perf_counter() - reported > 2:
                reported = perf_counter()
                progress(f"linearizing along the trajectory: sample {k} of {count}")
            A = rms["A"](stateRMS[k], references[k])
            B = rms["B"](stateRMS[k], references[k]).reshape(len(self.stateNames), -1)
            Aaa[k] = A[np.ix_(a, a)]
            Ead[k] = np.linalg.solve(Aaa[k], A[np.ix_(a, d)])
            Eau[k] = np.linalg.solve(Aaa[k], B[a])
            xdRate[k] = rms["F"](stateRMS[k], references[k])[d]

        def forcing(k, referenceRate):
            return Ead[k] @ xdRate[k] + Eau[k] @ referenceRate  # = -dx_a,RMS/dtau

        def phi(x, order):
            """phi_1(x) = (e^x - 1)/x, phi_2(x) = (e^x - 1 - x)/x^2 (series near 0)."""
            small = np.abs(x) < 1e-6
            safe = np.where(small, 1.0, x)
            if order == 1:
                return np.where(small, 1 + x / 2, np.expm1(safe) / safe)
            return np.where(small, 0.5 + x / 6, (np.expm1(safe) - safe) / safe**2)

        cutoff = 2 * np.pi * cutoff_Hz / wBase  # pu (per tau)
        delta = np.zeros((count, na))
        current = np.zeros(na, dtype=complex)
        quasiStaticCount = np.zeros(count, dtype=int)
        for k in range(count - 1):
            if self.stopRequest.is_set():
                raise InterruptedError
            if progress and perf_counter() - reported > 2:
                reported = perf_counter()
                progress(f"integrating the fast modes: sample {k} of {count}")
            h = tau[k + 1] - tau[k]
            referenceRate = (references[k + 1] - references[k]) / h
            r0, r1 = forcing(k, referenceRate), forcing(k + 1, referenceRate)
            poles, vectors = np.linalg.eig(0.5 * (Aaa[k] + Aaa[k + 1]))
            z0 = np.linalg.solve(vectors, current)
            g0, g1 = np.linalg.solve(vectors, r0), np.linalg.solve(vectors, r1)
            x = poles * h
            dynamic = np.abs(poles) <= cutoff
            z1 = np.where(
                dynamic,
                np.exp(x) * z0 + h * phi(x, 1) * g0 + h * phi(x, 2) * (g1 - g0),
                -g1 / poles,
            )
            current = vectors @ z1
            quasiStaticCount[k + 1] = int(np.count_nonzero(~dynamic))
            delta[k + 1] = current.real
        state = stateRMS.copy()
        state[:, a] += delta
        networkSignals = self.calculateNetworkSignals(time_s, state, self.getReference())
        networkSignals["referenceTrace"] = references
        signals = self.calculateSignals(time_s, state, networkSignals)
        sampleIndices = np.unique(np.linspace(0, count - 1, min(eigenvalueSamples, count)).astype(int))
        return {
            "model": "RMS+Delta", "time_s": time_s, "state": state, "stateNames": self.stateNames,
            "signals": signals, "referenceNames": self.referenceNames, "referenceTrace": references,
            "parameters": self.parameters, "delta": delta, "cutoff_Hz": cutoff_Hz,
            "quasiStaticModeCount": quasiStaticCount,
            "algebraicStateNames": [self.stateNames[i] for i in a],
            "eigenvalueTime_s": time_s[sampleIndices],
            "fastEigenvalues_per_s": np.asarray([wBase * np.linalg.eigvals(Aaa[k]) for k in sampleIndices]),
            "simulationTime_s": perf_counter() - started,
        }

    def rmsSmallSignal(self, operatingPoint: Mapping[str, Any]) -> dict[str, Any]:
        """Linearized RMS model: ``A_red = A_dd - A_da A_aa^-1 A_ad`` and the fast ``A_aa`` (pu, per tau)."""
        self.rlGrid.refreshParameters()
        rms = self.rlGrid.rms
        d, a = rms["differentialIndices"], rms["algebraicIndices"]
        A = rms["A"](operatingPoint["state"], operatingPoint["reference"])
        Aaa = A[np.ix_(a, a)]
        reduced = A[np.ix_(d, d)] - A[np.ix_(d, a)] @ np.linalg.solve(Aaa, A[np.ix_(a, d)])
        return {
            "A": A, "reducedA": reduced, "fastA": Aaa,
            "reducedPoles": np.linalg.eigvals(reduced), "fastPoles": np.linalg.eigvals(Aaa),
            "differentialStateNames": [self.stateNames[i] for i in d],
            "algebraicStateNames": [self.stateNames[i] for i in a],
        }

    def eventHandler(self, time_s: float, state: np.ndarray) -> float:
        """Return a nonzero value for systems without state-triggered events."""
        return 1.0

    def calculateNetworkSignals(self, time_s: Any, state: Any, references: Any) -> dict[str, Any]:
        state, time_s = np.asarray(state, dtype=float), np.asarray(time_s)
        sampleCount, grid = state.shape[0], self.rlGrid
        referenceTrace = np.array(
            [self.getReference(time, references) for time in time_s], dtype=float,
        ).reshape(sampleCount, len(references))
        # g = [ib, vn, deviceCurrent, v_floating, i_floating], as complex pairs.
        width = 2 * (grid.b + 2 * grid.n + len(grid.floatingNodes) + len(grid.floatingColumns))
        try:  # every sample in one call of the compiled outputs
            value = grid.g_core(state, referenceTrace)
            if value.shape != (sampleCount, width):
                raise ValueError("unexpected output shape")
        except (ValueError, TypeError):  # outputs that do not broadcast: one sample at a time
            value = np.array([grid.g_core(state[i], referenceTrace[i]) for i in range(sampleCount)],
                             dtype=float).reshape(sampleCount, width)
        value = value[:, 0::2] + 1j * value[:, 1::2]
        stops = np.cumsum([grid.b, grid.n, grid.n, len(grid.floatingNodes)])
        branch, voltage, current, floatingVoltage, floatingBranch = np.split(value, stops, axis=1)
        injection = branch @ grid.A.T
        voltageDeviceCurrent = injection - current
        return {
            "busNames": self.busNames, "busVoltage": voltage,
            "branchCurrent": branch, "busCurrent": injection,
            "currentDeviceCurrent": current, "voltageDeviceCurrent": voltageDeviceCurrent,
            "busPower": voltage * np.conj(injection),
            "currentDevicePower": voltage * np.conj(current),
            "voltageDevicePower": voltage * np.conj(voltageDeviceCurrent),
            "floatingVoltage": floatingVoltage, "floatingBranchCurrent": floatingBranch,
            "referenceTrace": referenceTrace,
        }

    def busSignals(self, networkSignals: dict[str, Any], indices: Any, referenceIndex: int):
        indices = np.asarray(indices, dtype=int).reshape(-1)
        voltage = networkSignals["busVoltage"][:, indices]
        power = networkSignals["busPower"][:, indices]
        relativeVoltage = voltage / networkSignals["busVoltage"][:, [referenceIndex]]
        angleDegrees = np.rad2deg(np.angle(relativeVoltage))  # wrapped to (-180, 180]
        names = [self.busNames[i] for i in indices]
        return {
            "busNames": names, "busVoltageMagnitude": np.abs(voltage),
            "busVoltageAngleDeg": angleDegrees, "activePower": power.real,
            "reactivePower": power.imag,
            "lineCurrentMagnitude": np.abs(networkSignals["branchCurrent"]),
            "finalValues": [
                {"Bus": name, "Voltage_pu": abs(voltage[-1, i]), "Angle_deg": angleDegrees[-1, i],
                 "P_injection_pu": power[-1, i].real, "Q_injection_pu": power[-1, i].imag}
                for i, name in enumerate(names)
            ],
        }

    def calculateSignals(self, time_s: Any, state: Any, networkSignals: dict[str, Any]):
        """Output signals of every system.

        * :meth:`busSignals` of every retained bus (|V|, angle, P, Q, line currents),
          angles relative to ``referenceBusIndex`` (default: the first infinite bus);
        * ``devices``: ``{"Class-index": Device.calculateSignals(...)}`` for the devices
          that compute signals of their own (device base);
        * ``probes``: ``{name: f(time_s, state, networkSignals)}`` of ``self.probes``.
        """
        state, grid = np.asarray(state), self.rlGrid
        reference = self.referenceBusIndex
        if reference is None:
            reference = next((i for i, device in enumerate(grid.Vdev) if type(device).__name__ == "Infbus"), 0)
        signals = self.busSignals(networkSignals, np.arange(grid.n), reference)
        # Branch (column of network["A"]) of each lineCurrentMagnitude column, then the same
        # outputs for the buses and branches reduced by RLGrid.localDAEreduction.
        signals["lineColumns"] = list(grid.networkColumns)
        if grid.floatingNodes:
            floatingVoltage = networkSignals["floatingVoltage"]
            floatingBranch = networkSignals["floatingBranchCurrent"]
            incidence = grid.pfA[grid.n:, grid.b:]
            power = floatingVoltage * np.conj(floatingBranch @ incidence.T)
            signals["reduced"] = {
                "busNames": [str(self.network["busNames"][node]) for node in grid.floatingNodes],
                "busVoltageMagnitude": np.abs(floatingVoltage),
                "busVoltageAngleDeg": np.rad2deg(np.angle(
                    floatingVoltage / networkSignals["busVoltage"][:, [reference]])),
                "activePower": power.real, "reactivePower": power.imag,
                "lineCurrentMagnitude": np.abs(floatingBranch),
                "lineColumns": list(grid.floatingColumns),
            }
        # Port inputs per power-flow node: bus voltages (retained, then reduced buses)
        # for current-port devices, voltage-device currents for voltage-port devices.
        voltage = np.hstack((networkSignals["busVoltage"], networkSignals["floatingVoltage"]))
        ordered = [item for i, (Vdev, Idev) in enumerate(zip(grid.Vdev, grid.Idev)) for item in ((Vdev, i), (Idev, i))]
        for device, node in ordered + list(grid.attached):
            if type(device).calculateSignals is Device.calculateSignals:
                continue
            port = networkSignals["voltageDeviceCurrent"][:, node] if device.type == "Voltage" else voltage[:, node]
            columns = [self.referenceNames.index(str(symbol)) for symbol in device.uref]
            extra = device.calculateSignals(
                time_s, state[:, [self.stateNames.index(str(symbol)) for symbol in device.x]],
                device.Inputscale * np.column_stack((port.real, port.imag)),
                networkSignals["referenceTrace"][:, columns])
            if extra:
                signals.setdefault("devices", {})[f"{type(device).__name__}-{str(device.index).lstrip('_')}"] = extra
        if self.probes:
            signals["probes"] = {name: probe(time_s, state, networkSignals) for name, probe in self.probes.items()}
        return signals
