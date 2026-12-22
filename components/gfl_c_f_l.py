"""GFL_C_F_L: grid-following converter without outer loop."""

import numpy as np
import sympy as sp

from ..core import Device
from ..core.symbolic import pos, realMin, saturate


class GFL_C_F_L(Device):
    """GFL · C: current references (no outer loop) + current PI, PLL · F: FRT/LVRT reactive-current priority ·
    L: filter inductor only (a terminal capacitor, if any, is a separate Capacitor).

    FRT (Eq. (3) of the paper below), with the mode switch m smoothed in ``|v| - Vth``::

        iq_ref = Iqref                          if Vth - |v| <= 0,
                 -min(Imax, K1 (Vth - |v|))     otherwise,
        id_ref = min(Idref, sqrt(Imax^2 - iq_ref^2)).

    Current loop with partial voltage feedforward K: ``v_conv = K v + w L J i + Kpcc e + Kicc xcc``.
    ``v`` is the terminal (PCC) voltage, reconstructed behind the internal grid impedance Rg + j w0 Lg.
    Defaults: Table II of H. Ge, "Revisiting the post-fault EMT voltage oscillations of interconnected GFM and GFL converters" (GFL).
    """
    thetaIndices = (4,)
    rmsDynamicIndices = (5,)  # xPLL

    def __init__(self, Vb, Sb, index):
        super().__init__(Vb, Sb, "Current", index, {
            "L": 0.07, "Kicc": 1.0, "Kpcc": 0.3,
            "Rg": 0.0, "Lg": 0.0,
            "KpPll": 0.2, "KiPll": 0.02,
            "wPllMin": 0.8, "wPllMax": 1.2,
            "KawPll": 5.0, "w0": 1.0,
            "K1": 1.5, "Imax": 1.5, "Vth": 0.9,
            "K": 0.5,
        }, (
            "id", "iq", "xPIccd", "xPIccq",
            "theta", "xPLL",
        ), ("Idref", "Iqref"))

    def getStateAndOutputEquationsSym(self):
        p = lambda name: self.p[name]["sym"]
        i, xcc = sp.Matrix(self.x[0:2]), sp.Matrix(self.x[2:4])
        theta, xPLL = self.x[4:6]
        J = sp.Matrix([[0, -1], [1, 0]])
        R = sp.Matrix([[sp.cos(theta), -sp.sin(theta)], [sp.sin(theta), sp.cos(theta)]])

        # Terminal voltage: the port voltage plus the quasi-steady drop on the internal grid impedance.
        v = R.T * sp.Matrix(self.u) + p("Rg") * i + p("w0") * p("Lg") * J * i
        vmag = sp.sqrt(v.dot(v))

        # PLL
        wRaw = p("w0") + p("KpPll") * v[1] + p("KiPll") * xPLL
        w = saturate(wRaw, p("wPllMin"), p("wPllMax"))
        dxPLL = v[1] + p("KawPll") * (w - wRaw)

        # FRT current references. sqrt(max(x, 0)) has an infinite derivative at x = 0 (current at Imax), which
        # makes the Jacobian NaN; sqrt(max(x, 0) + eps^2) - eps differs by < eps and has a finite one.
        Imax, eps = p("Imax"), sp.Rational(1, 1000)
        Idref, Iqref = self.uref
        mode = (1 + sp.tanh(50 * (p("Vth") - vmag))) / 2
        iq = (1 - mode) * Iqref - mode * realMin(Imax, p("K1") * (p("Vth") - vmag))
        idr = realMin(Idref, sp.sqrt(pos(Imax**2 - iq**2) + eps**2) - eps)
        iref = sp.Matrix([idr, iq])

        # Current PI with partial voltage feedforward
        L = p("L")
        vconv = p("K") * v + w * L * J * i + p("Kpcc") * (iref - i) + p("Kicc") * xcc
        di = (vconv - v) / L - w * J * i
        return (
            list(di) + list(iref - i) + [w, dxPLL],
            list(R * i),
        )

    def getPowerFlowEquations(self, V, theta, P, Q):
        return [P - V * self.uref[0], Q + V * self.uref[1]]

    def initFromPowerFlow(self, V, theta, P, Q):
        p = lambda name: self.p[name]["num"]
        i = np.array([P / V, -Q / V], dtype=float)
        v = np.array([float(V), 0.0]) +p("Rg") * i + p("w0") * p("Lg") * np.array([-i[1], i[0]])
        xcc = (1 - p("K")) * v / p("Kicc")  # the PI supplies the voltage the feedforward leaves out
        return [*i, *xcc, theta, 0.0]

    def calculateSignals(self, time_s, x, u, uref):
        """Terminal (PCC) voltage behind the internal Rg/Lg, its power, FRT mode and PLL frequency."""
        p = lambda name: self.p[name]["num"]
        x, u = np.asarray(x), np.asarray(u)
        current, theta, xPLL = x[:, 0:2], x[:, 4], x[:, 5]
        cos, sin = np.cos(theta), np.sin(theta)
        vd = cos * u[:, 0] + sin * u[:, 1] + p("Rg") * current[:, 0] - p("w0") * p("Lg") * current[:, 1]
        vq = -sin * u[:, 0] + cos * u[:, 1] + p("Rg") * current[:, 1] + p("w0") * p("Lg") * current[:, 0]
        magnitude = np.hypot(vd, vq)
        return {
            "pccVoltage": magnitude,
            "activePower": vd * current[:, 0] + vq * current[:, 1],
            "reactivePower": vq * current[:, 0] - vd * current[:, 1],
            "lvrtMode": 0.5 * (1 + np.tanh(50 * (p("Vth") - magnitude))),
            "pllFrequency": np.clip(p("w0") + p("KpPll") * vq + p("KiPll") * xPLL, p("wPllMin"), p("wPllMax")),
        }
