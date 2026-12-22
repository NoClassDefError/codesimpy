"""Infinite-bus voltage source."""

import sympy as sp

from ..core import Device


class Infbus(Device):
    """Voltage source ``A∠(θ + phref)`` with ``θ' = w0·wref`` and ``A' = kA (Aref − A)``.

    ``Aref`` is the magnitude (pu), ``wref`` the frequency (pu, default 1) and ``phref`` a phase
    offset (rad, default 0), e.g. for frequency ramps and phase jumps of a test source. The parameter
    ``angle`` (rad, default 0) is the voltage angle of the power flow: the bus angle is ``angle + phref``.
    """
    thetaIndices = (0,)
    # References a netlist may leave out.
    referenceDefaults = {"wref": 1.0, "phref": 0.0}

    def __init__(self, Vb: float, Sb: float, index: str) -> None:
        super().__init__(
            Vb, Sb, "Voltage", index,
            {"w0": 1.0, "kA": 100.0, "angle": 0.0},
            ("theta", "A"), ("Aref", "wref", "phref"),
        )

    def getStateAndOutputEquationsSym(self):
        w0 = self.p["w0"]["sym"]
        kA = self.p["kA"]["sym"]
        theta, A = self.x
        Aref, wref, phref = self.uref
        return [w0 * wref, kA * (Aref - A)], [A * sp.cos(theta + phref), A * sp.sin(theta + phref)]

    def getPowerFlowEquations(self, V, theta, P, Q):
        return [V - self.uref[0], theta - self.p["angle"]["num"] - self.uref[2]]

    def initFromPowerFlow(self, V, theta, P, Q):
        # Numeric guess: exact for phref = 0 at the initialization time (phase jumps start later).
        return [theta, V]

    def convertToAnotherBase(self, Vbnew: float, Sbnew: float) -> None:
        return None
