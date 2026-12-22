"""GFM_D_L_L: direct GFM with linear adaptive virtual impedance, a voltage-based angle hold and no terminal capacitor."""

import numpy as np
import sympy as sp

from ..core import Device


class GFM_D_L_L(Device):
    """GFM · D: internal voltage V∠delta directly behind Rf + jLf, no inner loops, angle control held while the
    converter voltage is outside Vth..Vhi · L: linear adaptive virtual impedance, Z_VI = kVI max(0, |i_M| - Ith)
    e^(j thetaVI) · L: no terminal capacitor (current port; the grid branch Rg/Lg is in the device, so filter and
    line carry the same current i_M).

    In the GFM dq frame (angle ``theta``, ``dtheta/dtau = w``) with the port voltage ``v_t``::

        (Lf + Lg) di_M/dtau = V∠delta - v_t - (Rf + Rg) i_M - w (Lf + Lg) J i_M - Z_VI(|i_M|) i_M
        v_M = v_t + (Rg + w Lg J) i_M + Lg di_M/dtau
        ddelta/dtau = Kp (Pref - v_M . i_M) (1 - Freeze (s(Vth - |v_M|) + s(|v_M| - Vhi))),   s: smooth step 0 -> 1

    ``v_M`` is the converter terminal voltage, behind the embedded line. Freeze = 1 holds the angle while the
    voltage is outside Vth..Vhi, so the hold ends when the voltage recovers (0: no hold).
    Defaults: Table II of H. Ge, "Revisiting the post-fault EMT voltage oscillations of interconnected GFM and GFL converters" (D-GFM; thetaVI = 65 deg in rad).
    """
    thetaIndices = (3,)  # frame angle (no steady-state row)
    rmsDynamicIndices = (2,)  # delta: differential in the RMS model

    def __init__(self, Vb: float, Sb: float, index: str) -> None:
        super().__init__(
            Vb, Sb, "Current", index,
            {
                "Rf": 0.02, "Lf": 0.07, "Rg": 0.0, "Lg": 0.0,
                "Ith": 1.2, "kVI": 1.5, "thetaVI": 1.1344640137963142,
                "Kp": 0.02, "Imax": 1.5, "Freeze": 1.0,
                "Vth": 0.9, "Vhi": 1.1,
            },
            ("iMd", "iMq", "delta", "theta"),
            ("Pref", "Vref", "wref"),
        )

    def virtualImpedanceGain(self, magnitude, symbolic=True):
        """``kVI max(0, |i| - Ith)``."""
        if symbolic:
            p = lambda name: self.p[name]["sym"]
            raw = magnitude - p("Ith")
            return p("kVI") * (raw + sp.Abs(raw)) / 2
        p = lambda name: self.p[name]["num"]
        return p("kVI") * np.maximum(0.0, np.asarray(magnitude, float) - p("Ith"))

    def getStateAndOutputEquationsSym(self):
        i = sp.Matrix(self.x[0:2])
        delta, theta = self.x[2:4]
        Pref, Vref, w = self.uref
        p = lambda name: self.p[name]["sym"]
        J = sp.Matrix([[0, -1], [1, 0]])
        rotation = sp.Matrix([[sp.cos(theta), -sp.sin(theta)], [sp.sin(theta), sp.cos(theta)]])
        vt = rotation.T * sp.Matrix(self.u)

        Lt, Rt = p("Lf") + p("Lg"), p("Rf") + p("Rg")
        internal = Vref * sp.Matrix([sp.cos(delta), sp.sin(delta)])
        gain = self.virtualImpedanceGain(sp.sqrt(i.dot(i)))
        virtualImpedance = gain * (sp.cos(p("thetaVI")) * sp.eye(2) + sp.sin(p("thetaVI")) * J)
        di = (internal - vt - Rt * i - w * Lt * J * i - virtualImpedance * i) / Lt
        vM = vt + p("Rg") * i + w * p("Lg") * J * i + p("Lg") * di
        v = sp.sqrt(vM.dot(vM))
        hold = p("Freeze") * ((1 + sp.tanh(50 * (p("Vth") - v))) / 2 + (1 + sp.tanh(50 * (v - p("Vhi")))) / 2)
        ddelta = p("Kp") * (Pref - vM.dot(i)) * (1 - hold)
        return list(di) + [ddelta, w], list(rotation * i)

    def _steadyState(self, V, P, Q, w, module):
        """Current, terminal voltage and internal EMF in the bus-voltage frame."""
        J = module.Matrix([[0, -1], [1, 0]]) if module is sp else np.array([[0.0, -1.0], [1.0, 0.0]])
        num = lambda name: self.p[name]["num"]
        if module is sp:
            i = sp.Matrix([P / V, -Q / V])
            raw = sp.sqrt(i.dot(i)) - num("Ith")
            gain = num("kVI") * (raw + sp.Abs(raw)) / 2
            vt = sp.Matrix([V, 0])
            mul = lambda M, x: M * x
            eye = sp.eye(2)
        else:
            i = np.array([P / V, -Q / V])
            gain = float(self.virtualImpedanceGain(np.linalg.norm(i), symbolic=False))
            vt = np.array([V, 0.0])
            mul = lambda M, x: M @ x
            eye = np.eye(2)
        vM = vt + num("Rg") * i + w * num("Lg") * mul(J, i)
        direction = np.cos(num("thetaVI")) * eye + np.sin(num("thetaVI")) * J
        internal = vM + num("Rf") * i + w * num("Lf") * mul(J, i) + gain * mul(direction, i)
        return i, vM, internal

    def getPowerFlowEquations(self, V, theta, P, Q):
        del theta
        i, vM, internal = self._steadyState(V, P, Q, self.uref[2], sp)
        return [self.uref[0] - vM.dot(i), internal.dot(internal) - self.uref[1] ** 2]

    def initFromPowerFlow(self, V, theta, P, Q):
        i, _, internal = self._steadyState(V, P, Q, 1.0, np)
        return np.r_[i, np.arctan2(internal[1], internal[0]), theta]
