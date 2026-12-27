"""Common symbolic interface for voltage and current devices."""

from __future__ import annotations

from abc import ABC, abstractmethod
from itertools import combinations
from typing import Any, Iterable, Mapping

import numpy as np
import sympy as sp


class Device(ABC):
    """Base class for all converter, source, load, and passive devices.

    Concrete device classes only need to define their symbolic equations and
    initialization/power-flow relations. Symbolic expressions remain in memory;
    MATLAB's generated ``.m``/``.mat`` cache has deliberately not been ported.
    """

    def __init__(
        self,
        Vb: float,
        Sb: float,
        type: str,
        index: str | int,
        paramConfig: Mapping[str, Any] | Iterable[tuple[str, Any]],
        stateNames: Iterable[str],
        referenceNames: Iterable[str],
    ) -> None:
        if type not in {"Voltage", "Current"}:
            raise ValueError("type must be 'Voltage' or 'Current'")

        self.Vb = float(Vb)
        self.Sb = float(Sb)
        self.Ib = self.Sb / (np.sqrt(3 / 2) * self.Vb)
        self.type = type
        self.index = f"_{index}"
        self.Inputscale = 1.0
        self.Outputscale = 1.0

        if type == "Voltage":
            self.y = self._symbols(("va", "vb"))
            self.u = self._symbols(("ia", "ib"))
        else:
            self.y = self._symbols(("ia", "ib"))
            self.u = self._symbols(("va", "vb"))

        items = paramConfig.items() if isinstance(paramConfig, Mapping) else paramConfig
        self.p: dict[str, dict[str, Any]] = {}
        for name, value in items:
            array = np.asarray(value)
            if array.ndim == 0:
                symbol: Any = sp.Symbol(f"{name}{self.index}", real=True)
            else:
                symbol = np.asarray(
                    sp.symbols(f"{name}{self.index}_0:{array.size}", real=True),
                    dtype=object,
                ).reshape(array.shape, order="F")
            self.p[str(name)] = {"num": value, "sym": symbol}

        self.x = self._symbols(stateNames)
        self.uref = self._symbols(referenceNames)
        self.n = len(self.x)
        self.f, self.g = self.getStateAndOutputEquationsSym()
        self.f = sp.Matrix(self.f) if len(self.f) else sp.zeros(0, 1)
        self.g = sp.Matrix(self.g) if len(self.g) else sp.zeros(0, 1)
        self.f_core = None
        self.g_core = None
        self.parameterMap = self._parameter_map()

    def _symbols(self, names: Iterable[str]) -> tuple[sp.Symbol, ...]:
        return tuple(sp.Symbol(f"{name}{self.index}", real=True) for name in names)

    def _parameter_map(self) -> dict[str, Any]:
        symbols: list[sp.Expr] = []
        values: list[float] = []
        for parameter in self.p.values():
            symbols.extend(np.asarray(parameter["sym"], dtype=object).reshape(-1, order="F"))
            values.extend(np.asarray(parameter["num"], dtype=float).reshape(-1, order="F"))
        return {
            "parameterSymbols": tuple(symbols),
            "parameterValues": np.asarray(values, dtype=float),
        }

    def getStateMatrix(self) -> sp.Matrix:
        return self.f.jacobian(self.x)

    def convertToAnotherBase(self, Vbnew: float, Sbnew: float) -> None:
        voltageOutputScale = self.Vb / Vbnew
        newCurrentBase = Sbnew / (np.sqrt(3 / 2) * Vbnew)
        currentOutputScale = self.Ib / newCurrentBase
        if self.type == "Voltage":
            self.Inputscale = 1 / currentOutputScale
            self.Outputscale = voltageOutputScale
        else:
            self.Inputscale = 1 / voltageOutputScale
            self.Outputscale = currentOutputScale

    # A device has four model layers:
    #   EMT         getStateAndOutputEquationsSym  dx/dtau = f(x, u), output g(x, u)
    #   power flow  getPowerFlowEquations          static algebraic model
    #   init        getFInit                       the f rows of every state except theta
    #   RMS         getRMSEquationsSym             f with dx_f = 0: dx_s = f_rms, x_f = x_rms(x_s, v)

    @abstractmethod
    def getStateAndOutputEquationsSym(self) -> tuple[Any, Any]:
        """EMT model: state derivative ``f`` (per-unit time) and port output ``g``.
        States are in the device's own dq frame, whose angle ``theta`` is a state;
        the port quantities ``u`` and ``g`` are in the stationary frame."""

    @abstractmethod
    def getPowerFlowEquations(self, V: Any, theta: Any, P: Any, Q: Any) -> Any:
        """Static algebraic model used by the power flow: two expressions that are zero in
        steady state. ``V``, ``theta`` are the bus voltage and angle, ``P``, ``Q`` the power
        injected into the bus; all four are symbols, on the device base."""

    @abstractmethod
    def initFromPowerFlow(self, V: float, theta: float, P: float, Q: float) -> Any:
        """Return an initial state estimate, in state order, for a power-flow solution."""

    #: Local indices of the frame-angle states ``theta`` (no steady-state row).
    thetaIndices: tuple[int, ...] = ()
    #: Local indices of the other angle states (the model is 2*pi-periodic in them,
    #: e.g. a GFM ``delta``). They and ``thetaIndices`` are wrapped to [-pi, pi).
    angleIndices: tuple[int, ...] = ()
    #: Local indices of the slow states that stay dynamic in the RMS model
    #: besides ``theta``.
    rmsDynamicIndices: tuple[int, ...] = ()

    def calculateSignals(self, time_s: Any, x: Any, u: Any, uref: Any) -> dict[str, Any]:
        """Output signals of this device that are neither states nor network signals.

        Per sample: ``x`` (samples x states), ``u`` (samples x 2, the port input in
        alpha-beta on the device base: the terminal voltage of a current-port device,
        the current of a voltage-port device), ``uref`` (samples x references).
        Returns ``{name: array (samples,)}`` on the device base. Default: none.
        """
        return {}

    def getFInit(self) -> sp.Matrix:
        """The EMT rows ``f_i`` of every state except ``theta`` (steady state: ``0 = f_i``)."""
        return sp.Matrix([self.f[i] for i in range(self.n) if i not in self.thetaIndices])

    # ------------------------------------------------------------------ RMS
    def getRMSEquationsSym(self) -> tuple[list[sp.Expr], dict[sp.Symbol, sp.Expr], list[sp.Expr], list[sp.Expr]]:
        """RMS model: the EMT model with ``dx_f = 0``, in the DQ frame, for a known port voltage.

        slow states:      dx_s/dτ = f_rms(x_s, x_f, v, u_ref)        integrated
        fast, explicit:   x_e     = x_rms(x_s, x_i, v, u_ref)        direct formula
        fast, implicit:   0       = g_rms(x_s, x_i, v, u_ref)        Newton (usually empty)
        port output:      i       = y_rms(x_s, x_f, v, u_ref)        direct formula

        - x_f = (x_e, x_i) are the fast states, explicit and implicit.
        - v is the bus voltage.
        - τ = ωbase·t.
        Returns ``(f_rms, x_rms, g_rms, y_rms)``:

        * ``f_rms``: ``dx_s/dtau`` of the slow states (``thetaIndices`` and
          ``rmsDynamicIndices``) in state order; ``f_theta - 1`` for ``theta``.
        * ``x_rms``: formulas of the fast states, in order (each may use the ones before it).
          A voltage port also has its current ``u`` here, as a function of its voltage ``y``.
        * ``g_rms``: rows ``0 = g_rms`` that cannot be solved explicitly, one per fast state
          missing from ``x_rms``; empty if the device is fully explicit.
        * ``y_rms``: the current of the port, or its voltage if that does not depend on the
          current (ideal source).
        """
        slow = sorted(set(self.thetaIndices) | set(self.rmsDynamicIndices))
        fast = [i for i in range(self.n) if i not in slow]
        output = sp.Matrix(self.g)
        current, voltage = set(self.u), self.type == "Voltage"

        # Unknowns and rows. An ideal source fixes its voltage without using its current;
        # any other voltage port adds its current u as an unknown and 0 = g - v as rows.
        rows = [self.f[i] for i in fast]
        unknowns = [self.x[i] for i in fast]
        source = voltage and not any(row.free_symbols & current for row in [*rows, *output])
        if voltage and not source:
            rows += [output[k] - self.y[k] for k in range(2)]
            unknowns += list(self.u)

        x_rms: dict[sp.Symbol, sp.Expr] = {}
        g_rms: list[sp.Expr] = []
        size = 1
        while size <= len(unknowns):
            solved = nonlinear = None
            for block in combinations(range(len(rows)), size):
                equations = sp.Matrix([rows[k] for k in block])
                involved = [symbol for symbol in unknowns if symbol in equations.free_symbols]
                if len(involved) != size:
                    continue
                matrix = equations.jacobian(involved)
                if matrix.free_symbols & set(involved) or matrix.has(sp.Derivative):
                    nonlinear = nonlinear or (block, involved)
                    continue
                # Cramer's rule with placeholder entries: no division by a pivot that may be 0.
                entries = sp.Matrix(size, size, lambda r, c: sp.Dummy() if matrix[r, c] != 0 else 0)
                values = {entries[r, c]: matrix[r, c] for r in range(size) for c in range(size)
                          if matrix[r, c] != 0}
                determinant = entries.det(method="berkowitz").xreplace(values)
                if size <= 2:
                    determinant = sp.trigsimp(sp.expand(determinant))
                if determinant == 0:
                    continue
                constant = equations.xreplace({symbol: sp.S.Zero for symbol in involved})
                result = -entries.adjugate(method="berkowitz").xreplace(values) * constant / determinant
                solved = block, list(zip(involved, result))
                break
            if solved is not None:
                x_rms.update(solved[1])
                block, found = solved[0], {symbol for symbol, _ in solved[1]}
            elif nonlinear is not None:
                # The smallest nonlinear block stays implicit; the other rows go on from it.
                block, found = nonlinear[0], set(nonlinear[1])
                g_rms += [rows[k] for k in block]
            else:
                size += 1
                continue
            rows = [row for k, row in enumerate(rows) if k not in block]
            unknowns = [symbol for symbol in unknowns if symbol not in found]
            size = 1

        f_rms = [self.f[i] - (1 if i in self.thetaIndices else 0) for i in slow]
        y_rms = list(self.u) if voltage and not source else list(output)
        return f_rms, x_rms, g_rms + rows, y_rms
