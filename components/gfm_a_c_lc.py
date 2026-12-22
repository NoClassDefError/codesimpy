"""GFM_A_C_LC: virtual-admittance GFM with PI current control, an LC filter and a voltage-based angle hold."""

import numpy as np
import sympy as sp

from ..core import Device
from ..core.symbolic import realMax


class GFM_A_C_LC(Device):
    """GFM · A: virtual admittance + current PI with voltage feedforward K, angle control held while the capacitor voltage is outside Vth..Vhi ·
    C: circular limit on the current reference · LC: terminal capacitor in the device (voltage port).

    ``ddelta/dtau = Kp (Pref - P) (1 - s(Vth - |v_C|) - s(|v_C| - Vhi))``, s: smooth step 0 -> 1 (``(1 + tanh(50 x)) / 2``,
    as the GFL FRT mode). During a voltage dip the circular limiter keeps the current at Imax and Pref cannot be
    delivered; with the angle held, delta does not run away (no pole slipping). ``Vth = 0``, ``Vhi`` large: no hold.
    Defaults: Table II of H. Ge, "Revisiting the post-fault EMT voltage oscillations of interconnected GFM and GFL converters" (A-GFM).
    """
    thetaIndices = (9,)
    angleIndices = (8,)  # delta
    rmsDynamicIndices = (8,)  # delta

    def __init__(self, Vb: float, Sb: float, index: str) -> None:
        super().__init__(
            Vb, Sb, "Voltage", index,
            {
                "C": 0.1, "Lf": 0.07, "Rv": 0.1, "Lv": 0.3,
                "Imax": 1.5, "Kp": 0.05, "Kp_cc": 20.0, "Ki_cc": 5.0, "K": 0.5,
                "Vth": 0.9, "Vhi": 1.1,
            },
            ("vCd", "vCq", "irefd", "irefq", "iLd", "iLq",
             "xccd", "xccq", "delta", "theta"),
            ("Pref", "Vref", "wref"),
        )

    def getStateAndOutputEquationsSym(self):
        p = lambda name: self.p[name]["sym"]
        C, Lf, Rv, Lv, Imax = p("C"), p("Lf"), p("Rv"), p("Lv"), p("Imax")
        vc = sp.Matrix(self.x[0:2])
        iref = sp.Matrix(self.x[2:4])
        il = sp.Matrix(self.x[4:6])
        xcc = sp.Matrix(self.x[6:8])
        delta, theta = self.x[8:10]
        Pref, Vref, w = self.uref
        rotation = sp.Matrix([
            [sp.cos(theta), -sp.sin(theta)],
            [sp.sin(theta), sp.cos(theta)],
        ])
        ig = rotation.T * sp.Matrix(self.u)
        J = sp.Matrix([[0, -1], [1, 0]])
        vs = Vref * sp.Matrix([sp.cos(delta), sp.sin(delta)])
        diref = (vs - vc - Rv * iref - w * Lv * J * iref) / Lv
        r2 = (iref.T * iref)[0]
        ireflim = Imax * iref / sp.sqrt(realMax(r2, Imax**2))
        ei = ireflim - il
        vbridge = p("K") * vc + w * Lf * J * il + p("Kp_cc") * ei + p("Ki_cc") * xcc
        dil = (vbridge - vc) / Lf - w * J * il
        dvc = (il - ig) / C - w * J * vc
        # Angle control, held outside Vth..Vhi (ride-through)
        v = sp.sqrt(vc.dot(vc))
        hold = (1 + sp.tanh(50 * (p("Vth") - v))) / 2 + (1 + sp.tanh(50 * (v - p("Vhi")))) / 2
        ddelta = p("Kp") * (Pref - (vc.T * il)[0]) * (1 - hold)
        f = sp.Matrix.vstack(dvc, diref, dil, ei, sp.Matrix([ddelta, w]))
        return f, rotation * vc

    def getPowerFlowEquations(self, V, theta, P, Q):
        w = self.uref[2]
        C = self.p["C"]["num"]
        Rv = self.p["Rv"]["num"]
        Lv = self.p["Lv"]["num"]
        J = sp.Matrix([[0, -1], [1, 0]])
        vc = sp.Matrix([V, 0])
        il = sp.Matrix([P, -Q]) / V + C * w * J * vc
        vs = vc + (Rv * sp.eye(2) + w * Lv * J) * il
        return [self.uref[0] - P, (vs.T * vs)[0] - self.uref[1] ** 2]

    def initFromPowerFlow(self, V, theta, P, Q):
        C = self.p["C"]["num"]
        Rv = self.p["Rv"]["num"]
        Lv = self.p["Lv"]["num"]
        Ki_cc = self.p["Ki_cc"]["num"]
        vc = np.array([V, 0.0])
        J = np.array([[0.0, -1.0], [1.0, 0.0]])
        il = np.array([P, -Q]) / V + C * J @ vc
        vs = vc + (Rv * np.eye(2) + Lv * J) @ il
        delta = np.arctan2(vs[1], vs[0])
        xcc = (1 - self.p["K"]["num"]) * vc / Ki_cc  # the PI supplies what the feedforward leaves out
        return np.r_[vc, il, il, xcc, delta, theta]
