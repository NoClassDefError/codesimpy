"""Synchronous generator ``SG`` with a governor and turbine, and a power system stabiliser.

The machine, its AVR and the per-unit conventions are those of ``SG`` (eighth order, Kundur Example 4.1
by default). The instantaneous governor of ``SG`` (``Kg``) is replaced by:

* governor: droop ``R`` (pu speed / pu power) on the speed deviation outside the dead band ``db`` (pu
  speed), the response limited to ``+-dPmax`` (the frequency response range of RfG Table 4), the
  set point plus the response limited to ``[Pmin, Pmax]``:
  ``Pc = sat(Pref + sat(dead(wref - w) / R, -dPmax, dPmax), Pmin, Pmax)``, ``dead(x) = x - sat(x, -db, db)``;
* valve and turbine: first-order lags ``Tg`` (valve position ``Pv``) and ``Tt`` (mechanical power ``Pm``);
* swing: ``M dw/dtau = Pm - P + D (wref - w)``.

The exciter output ``Efd = Vf0 + vr`` is limited to ``[Efdmin, Efdmax]`` (1 pu gives 1 pu open-circuit
voltage); without the limits a large swing can settle at the mirrored equilibrium with negative field
current.

The PSS acts on the speed deviation ``w - w0``: a washout ``Tw`` and one lead-lag ``T1/T2``, gain
``Kpss``, output limited to ``+-Vsmax``, added to the AVR error (``Kpss = 0``: the AVR alone).

``Tg``, ``Tt``, ``Tw``, ``T1``, ``T2`` are in seconds; ``fn`` (Hz) turns them into the solver's per-unit
time ``tau = 2 pi fn t``. States: the eight of ``SG``, then ``Pv``, ``Pm``, ``xw`` (washout), ``xl``
(lead-lag).
"""

import numpy as np
import sympy as sp

from ..core import Device
from ..core.symbolic import realAbs, saturate
from .sg import KUNDUR_EXAMPLE_4_1, KUNDUR_FREQUENCY_HZ, SG


class SG_TG_PSS(SG):
    thetaIndices = (6,)
    rmsDynamicIndices = (5, 7, 8, 9, 10, 11)  # vr, w, Pv, Pm, xw, xl

    def __init__(self, Vb, Sb, index, standard=None, frequency_Hz=KUNDUR_FREQUENCY_HZ):
        """As ``SG``; ``frequency_Hz`` is the rated frequency of the machine's standard parameters."""
        fundamental = self.standardToFundamental(**{**KUNDUR_EXAMPLE_4_1, **(standard or {})},
                                                 frequency_Hz=frequency_Hz)
        parameters = {
            **fundamental, "Rsnub": 1e4, "Csnub": 1e-4, "w0": 1.0,
            "Kq": 0.1, "Ka": 120.0, "Ta": 0.15, "Vf0": 0.0, "D": 1.0, "M": 2.0, "Efdmin": 0.0, "Efdmax": 6.0,
            # Governor and turbine: 5 % droop, no dead band, full range, steam-like lags (s).
            "R": 0.05, "db": 0.0, "dPmax": 1.0, "Pmin": 0.0, "Pmax": 1.0, "Tg": 0.2, "Tt": 0.5,
            # PSS (s): off by default.
            "Kpss": 0.0, "Tw": 3.0, "T1": 0.2, "T2": 0.05, "Vsmax": 0.1,
            "fn": 50.0,
        }
        parameters.update({f"Gd{row}{column}": 0.0 for row in range(1, 4) for column in range(1, 4)})
        parameters.update({f"Gq{row}{column}": 0.0 for row in range(1, 3) for column in range(1, 3)})
        Device.__init__(self, Vb, Sb, "Current", index, parameters,
                        ("psi_d", "psi_kd", "psi_fd", "psi_q", "psi_kq1", "vr", "theta", "w",
                         "Pv", "Pm", "xw", "xl"),
                        ("Pref", "Vdref", "Vqref", "wref"))
        self._refreshInverseInductances()

    def getStateAndOutputEquationsSym(self):
        psi_d, psi_kd, psi_fd, psi_q, psi_kq1, vr, theta, w, Pv, Pm, xw, xl = self.x
        Pref, Vdref, Vqref, wref = self.uref
        p = lambda name: self.p[name]["sym"]
        valpha, vbeta = self.u
        vd = valpha * sp.cos(theta) + vbeta * sp.sin(theta)
        vq = -valpha * sp.sin(theta) + vbeta * sp.cos(theta)
        Gd = sp.Matrix([[p(f"Gd{r}{c}") for c in range(1, 4)] for r in range(1, 4)])
        Gq = sp.Matrix([[p(f"Gq{r}{c}") for c in range(1, 3)] for r in range(1, 3)])
        idVector = Gd * sp.Matrix([psi_d, psi_kd, psi_fd])
        iqVector = Gq * sp.Matrix([psi_q, psi_kq1])
        id, iq = -idVector[0], -iqVector[0]
        P = vd * id + vq * iq
        Q = vq * id - vd * iq
        wb = 2 * sp.pi * p("fn")  # seconds -> per-unit time

        # PSS: washout and lead-lag on the speed deviation.
        washout = (w - p("w0")) - xw
        leadLag = xl + p("T1") / p("T2") * (washout - xl)
        vpss = saturate(p("Kpss") * leadLag, -p("Vsmax"), p("Vsmax"))

        e = Vdref - sp.sqrt(vd**2 + vq**2) - p("Kq") * Q + vpss
        vf = p("Rfd") / p("Xad") * saturate(p("Vf0") + vr, p("Efdmin"), p("Efdmax"))
        speed = wref - w
        response = saturate((speed - saturate(speed, -p("db"), p("db"))) / p("R"), -p("dPmax"), p("dPmax"))
        command = saturate(Pref + response, p("Pmin"), p("Pmax"))
        return [
            vd + p("Rs") * id + w * psi_q,
            -p("R1d") * idVector[1],
            vf - p("Rfd") * idVector[2],
            vq + p("Rs") * iq - w * psi_d,
            -p("R1q") * iqVector[1],
            (-vr + p("Ka") * e) / p("Ta"),
            w,
            (Pm - P + p("D") * speed) / p("M"),
            (command - Pv) / (p("Tg") * wb),
            (Pv - Pm) / (p("Tt") * wb),
            (w - p("w0") - xw) / (p("Tw") * wb),
            (washout - xl) / (p("T2") * wb),
        ], [
            id * sp.cos(theta) - iq * sp.sin(theta),
            id * sp.sin(theta) + iq * sp.cos(theta),
        ]

    def getPowerFlowEquations(self, V, theta, P, Q):
        # At w = w0 the governor gives Pm = Pc and the swing P = Pm + D (wref - w0). The AVR row is that
        # of SG (the PSS is at rest): Xad * ifd = Vf0 + Ka * (Vdref - |v| - Kq * Q).
        Pref, Vdref, _, wref = self.uref
        p = {name: entry["num"] for name, entry in self.p.items()}
        speed = wref - p["w0"]
        response = saturate((speed - saturate(speed, -p["db"], p["db"])) / p["R"], -p["dPmax"], p["dPmax"])
        w, Rs = p["w0"], p["Rs"]
        Xd, Xq = p["Xl"] + p["Xad"], p["Xl"] + p["Xaq"]
        activeCurrent, reactiveCurrent = P / V, Q / V
        delta = sp.atan2(-(V + Rs * activeCurrent + w * Xq * reactiveCurrent),
                         Rs * reactiveCurrent - w * Xq * activeCurrent)
        id = activeCurrent * sp.cos(delta) + reactiveCurrent * sp.sin(delta)
        iq = activeCurrent * sp.sin(delta) - reactiveCurrent * sp.cos(delta)
        fieldCurrent = realAbs(((V * sp.sin(delta) + Rs * iq) / w + Xd * id) / p["Xad"])
        return [
            P - saturate(Pref + response, p["Pmin"], p["Pmax"]) - p["D"] * speed,
            p["Xad"] * fieldCurrent - p["Vf0"] - p["Ka"] * (Vdref - V - p["Kq"] * Q),
        ]

    def initFromPowerFlow(self, V, theta, P, Q):
        # SG's states (w = w0: the PSS is at rest), then the valve and the turbine at the power drawn.
        return [*super().initFromPowerFlow(V, theta, P, Q), P, P, 0.0, 0.0]
