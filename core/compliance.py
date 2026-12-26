"""Compliance (type) tests of a netlist device against a grid code.

The settings are the ``.compliance`` and ``.ctest`` cards of the netlist (``COMPLIANCE_PLAN.md``):
``.compliance`` names the standard, the device under test (``eut``), its terminal, ratings and the
test-source strengths; each ``.ctest`` card selects one test. Per test case only two things change:
the test source (voltage magnitude, frequency, phase) and the values of a fixed list of ``.param``
names (``Pset``, ``vvOn`` ...), which the netlist wires to the device's own parameters. A name the
netlist does not declare is never set, so a function the device does not have is reported as not
implemented. A set value that drives a reference of the device (``Idref={Pset}``) can also change
during a run (the power steps of 5.14).

Implemented: IEEE Std 1547.1-2020, balanced tests: voltage, frequency and phase-angle ride-through
(5.4.4, 5.4.7, 5.5.3-5.5.6), limit active power (5.13), the voltage-regulation modes (5.14.3-5.14.9)
and frequency droop (5.15.2, 5.15.3).
IEEE Std 2800.2-2026, type tests of an IBR unit, balanced: voltage ride-through (5.11.3, Table 18),
consecutive ride-through (5.11.8, Table 20), phase-angle change (5.11.7), small voltage steps
(5.11.6), reactive power capability (5.6) and steps (5.7), active power steps (5.8), frequency response
(5.9, Tables 16 and 17) and frequency ride-through (5.13).
"""

from __future__ import annotations

import csv
import re
import warnings
from pathlib import Path
from typing import Any, Callable

import numpy as np
import orjson

from .netlist_system import _FUNCTIONS, NetlistSystem, _toPython
from .system import System


class Compliance:
    """Test cases, runs and pass/fail judgement of the ``.compliance`` / ``.ctest`` cards of a netlist."""

    # Ride-through conditions: name -> (test voltage in pu, end of the condition in s after the
    # disturbance starts (cumulative, as in the tables), mode, voltage range of the table). The
    # test voltage is a value inside the range; on a slope (Eq. 2, 3) it is below the slope's average.
    # Function characteristics: values are numbers or expressions of Prated, Pmin, Qinj, Qabs (pu of
    # Srated; Q positive: injection). Frequencies of the 60 Hz standard are scaled by fN / 60.
    STANDARDS: dict[str, dict[str, Any]] = {
        "ieee1547.1-2020": {
            "title": "IEEE Std 1547.1-2020",
            # family: ridethrough | frequency | phase | steps; model: default simulation model.
            "tests": {
                "lvrt": {"title": "Low-voltage ride-through", "clause": "5.4.4", "criteria": "5.4.4.5",
                         "family": "ridethrough", "model": "emt", "power": (1.0, 0.3), "continuous": "0.88-1.00",
                         "tables": {
                             "I": {"table": "Table 3", "default": ("B", "C", "D"), "conditions": {
                                 "B": (0.00, 0.16, "permissive", "0.00-0.50"),
                                 "C": (0.50, 0.70, "mandatory", "0.50-0.70"),
                                 "C'": (0.75, 2.12, "mandatory", "0.72-0.88"),
                                 "D": (0.70, 1.42, "mandatory", "0.70-0.88")}},
                             "II": {"table": "Table 4", "default": ("B", "C", "D", "E"), "conditions": {
                                 "B": (0.00, 0.16, "permissive", "0.00-0.30"),
                                 "C": (0.30, 0.32, "permissive", "0.00-0.45"),
                                 "D": (0.50, 3.0, "mandatory", "0.45-0.65"),
                                 "D'": (0.70, 8.0, "mandatory", "0.67-0.88"),
                                 "E": (0.70, 5.0, "mandatory", "0.65-0.88")}},
                             # C: mandatory operation, but momentary cessation is allowed below 0.50 pu.
                             "III": {"table": "Table 5", "default": ("B", "C", "D"), "conditions": {
                                 "B": (0.00, 1.0, "cessation", "0.00-0.05"),
                                 "C": (0.30, 10.0, "permissive", "0.00-0.50"),
                                 "C'": (0.55, 10.0, "mandatory", "0.52-0.70"),
                                 "D": (0.50, 20.0, "mandatory", "0.50-0.70")}}}},
                "hvrt": {"title": "High-voltage ride-through", "clause": "5.4.7", "criteria": "5.4.7",
                         "family": "ridethrough", "model": "emt", "power": (1.0, 0.3), "continuous": "1.00-1.10",
                         "tables": {
                             "I": {"table": "Table 7", "default": ("B", "C", "D"), "conditions": {
                                 "B": (1.20, 0.2, "permissive", "1.18-1.20"),
                                 "C": (1.175, 0.5, "permissive", "1.155-1.175"),
                                 "D": (1.15, 1.0, "permissive", "1.13-1.15")}},
                             "II": {"table": "Table 7", "default": ("B", "C", "D"), "conditions": {
                                 "B": (1.20, 0.2, "permissive", "1.18-1.20"),
                                 "C": (1.175, 0.5, "permissive", "1.155-1.175"),
                                 "D": (1.15, 1.0, "permissive", "1.13-1.15")}},
                             "III": {"table": "Table 8", "default": ("B",), "conditions": {
                                 "B": (1.20, 12.0, "cessation", "1.18-1.20"),
                                 "B'": (1.15, 12.0, "cessation", "1.12-1.20")}}}},
                "pcrt": {"title": "Phase-angle change ride-through", "clause": "5.5.6", "criteria": "5.5.6.4",
                         "family": "phase", "model": "emt", "power": (1.0,)},
                "lfrt": {"title": "Low-frequency ride-through", "clause": "5.5.3", "criteria": "5.5.3.6",
                         "family": "frequency", "model": "rms", "power": (1.0,)},
                "hfrt": {"title": "High-frequency ride-through", "clause": "5.5.4", "criteria": "5.5.4.6",
                         "family": "frequency", "model": "rms", "power": (1.0,)},
                "rocof": {"title": "Rate of change of frequency", "clause": "5.5.5", "criteria": "5.5.5",
                          "family": "frequency", "model": "emt", "power": (1.0,)},
                "limitp": {"title": "Limit active power", "clause": "5.13", "criteria": "5.13.4",
                           "family": "steps", "model": "rms", "power": (1.0,), "requires": ("Plimit",)},
                "pf": {"title": "Constant power factor", "clause": "5.14.3", "criteria": "5.14.3.3",
                       "family": "steps", "model": "rms", "power": (1.0,), "requires": ("PFset",)},
                "voltvar": {"title": "Volt-var", "clause": "5.14.4", "criteria": "5.14.4.3",
                            "family": "steps", "model": "rms", "power": (1.0, 0.2, 0.66),
                            "requires": ("vvOn", "vvVref", "vvV1", "vvQ1", "vvV2", "vvQ2", "vvV3", "vvQ3", "vvV4", "vvQ4")},
                "voltvar_vref": {"title": "Volt-var, autonomous VRef", "clause": "5.14.5", "criteria": "5.14.5.3",
                                 "family": "steps", "model": "rms", "power": (1.0,),
                                 "requires": ("vvOn", "vvVref", "vvV1", "vvQ1", "vvV2", "vvQ2", "vvV3", "vvQ3",
                                              "vvV4", "vvQ4", "vvVrefOn", "vvTref")},
                "wattvar": {"title": "Watt-var", "clause": "5.14.7", "criteria": "5.14.7.3",
                            "family": "steps", "model": "rms", "power": (None,),
                            "requires": ("wvOn", "wvP1", "wvQ1", "wvP2", "wvQ2", "wvP3", "wvQ3", "Pset"), "drives": ("Pset",)},
                "q": {"title": "Constant reactive power", "clause": "5.14.8", "criteria": "5.14.8.3",
                      "family": "steps", "model": "rms", "power": (1.0,), "requires": ("Qset",)},
                "voltwatt": {"title": "Volt-watt", "clause": "5.14.9", "criteria": "5.14.9.3",
                             "family": "steps", "model": "rms", "power": (1.0, 0.2, 0.66),
                             "requires": ("vwOn", "vwV1", "vwP1", "vwV2", "vwP2")},
                "freqwatt_over": {"title": "Frequency droop, above nominal", "clause": "5.15.2", "criteria": "5.15.2.3",
                                  "family": "steps", "model": "rms", "power": (1.0, 0.2, 0.66),
                                  "requires": ("fwOn", "fwDbOF", "fwKOF")},
                "freqwatt_under": {"title": "Frequency droop, below nominal", "clause": "5.15.3", "criteria": "5.15.3.3",
                                   "family": "steps", "model": "rms", "power": (0.5,),
                                   "requires": ("fwOn", "fwDbUF", "fwKUF")},
            },
            # Volt-var (Tables 25, 26, 27; characteristic 1 is the default of IEEE 1547-2018 Table 8).
            "voltvar": {
                "1": {"A": {"vvVref": 1.0, "vvV1": 0.90, "vvQ1": "0.25", "vvV2": 1.00, "vvQ2": 0, "vvV3": 1.00,
                            "vvQ3": 0, "vvV4": 1.10, "vvQ4": "-0.25", "vvTr": 10.0},
                      "B": {"vvVref": 1.0, "vvV1": 0.92, "vvQ1": "0.44", "vvV2": 0.98, "vvQ2": 0, "vvV3": 1.02,
                            "vvQ3": 0, "vvV4": 1.08, "vvQ4": "-0.44", "vvTr": 5.0}},
                "2": {"vvVref": 1.05, "vvV1": 0.88, "vvQ1": "Qinj", "vvV2": 1.04, "vvQ2": "0.5*Qinj", "vvV3": 1.07,
                      "vvQ3": "0.5*Qinj", "vvV4": 1.10, "vvQ4": "-Qabs", "vvTr": 1.0},
                "3": {"vvVref": 0.95, "vvV1": 0.90, "vvQ1": "Qinj", "vvV2": 0.93, "vvQ2": "-0.5*Qabs", "vvV3": 0.96,
                      "vvQ3": "-0.5*Qabs", "vvV4": 1.10, "vvQ4": "-Qabs", "vvTr": 90.0},
            },
            # Volt-watt (Tables 31, 32, 33), DER that only generate.
            "voltwatt": {
                "1": {"vwV1": 1.06, "vwP1": "Prated", "vwV2": 1.10, "vwP2": "min(0.2*Prated, Pmin)", "vwTr": 10.0},
                "2": {"vwV1": 1.05, "vwP1": "Prated", "vwV2": 1.10, "vwP2": "min(0.2*Prated, Pmin)", "vwTr": 90.0},
                "3": {"vwV1": 1.09, "vwP1": "Prated", "vwV2": 1.10, "vwP2": "min(0.2*Prated, Pmin)", "vwTr": 0.5},
            },
            # Watt-var (Tables 28, 29, 30), generating side; Q in pu of Srated.
            "wattvar": {
                "1": {"A": {"wvQ1": 0, "wvQ2": 0, "wvQ3": "-0.25"}, "B": {"wvQ1": 0, "wvQ2": 0, "wvQ3": "-0.44"}},
                "2": {"A": {"wvQ1": "-0.13", "wvQ2": "-0.13", "wvQ3": "-0.25"},
                      "B": {"wvQ1": "-0.22", "wvQ2": "-0.22", "wvQ3": "-0.44"}},
                "3": {"A": {"wvQ1": 0, "wvQ2": "-0.25", "wvQ3": "-0.25"}, "B": {"wvQ1": 0, "wvQ2": "-0.44", "wvQ3": "-0.44"}},
                "points": {"wvP1": "max(0.2*Prated, Pmin)", "wvP2": "0.5*Prated", "wvP3": "Prated"},
            },
            # Frequency droop (Tables 34/36 and 35/37 per abnormal category; dead bands in Hz).
            "freqwatt": {
                "1": {category: {"fwDbOF": 0.036, "fwKOF": 0.05, "fwDbUF": 0.036, "fwKUF": 0.05, "fwTr": 5.0}
                      for category in ("I", "II", "III")},
                "2": {"I": {"fwDbOF": 0.017, "fwKOF": 0.03, "fwDbUF": 0.017, "fwKUF": 0.03, "fwTr": 1.0},
                      "II": {"fwDbOF": 0.017, "fwKOF": 0.03, "fwDbUF": 0.017, "fwKUF": 0.03, "fwTr": 1.0},
                      "III": {"fwDbOF": 0.017, "fwKOF": 0.02, "fwDbUF": 0.017, "fwKUF": 0.02, "fwTr": 0.2}},
            },
            # Constant power factor (5.14.3.2): PFmin,inj, PFmin,ab, PFmid,inj, PFmid,ab (negative: absorbing).
            "pf": {"A": (0.90, -0.97, 0.95, -0.985), "B": (0.90, -0.90, 0.95, -0.95)},
            # IEEE 1547-2018: MRA (Table 3, steady state; P, Q in pu of Srated, time as a fraction of the
            # measured duration), ROCOF ride-through limits in Hz/s (Table 21), continuous operation.
            "mra": {"v": 0.01, "f": 0.01, "P": 0.05, "Q": 0.05, "time": 0.01},
            "rocof": {"I": 0.5, "II": 2.0, "III": 3.0},
            "rocofClause": "5.5.5 (IEEE 1547-2018 Table 21)",
            "continuous": {"VL": 0.88, "VH": 1.10, "fL": 58.8, "fH": 61.2},
            "frequencyRideThrough": {"lfrt": 57.0, "hfrt": 61.8, "hold": 299.0},
            # IEEE 1547-2018 Table 18, default shall-trip settings (Hz, clearing time s): the trip proxy
            # of the voltage and phase tests (1547.1 disables only the voltage trip there, 5.4.4.2, 5.4.7).
            "frequencyTrip": (("OF2", 1, 62.0, 0.16), ("OF1", 1, 61.2, 300.0),
                              ("UF1", -1, 58.5, 300.0), ("UF2", -1, 56.5, 0.16)),
            "frequencyTripClause": "IEEE 1547-2018 Table 18",
            # The tool's "returns to operating point" and "positively damped" are not criteria here:
            # positively damped oscillations are only permitted (1547-2018 6.4.2.3.3, 6.4.2.7.1; 1547.1
            # 5.4.4.5, 5.4.7.6, 5.5.6.4). Loss of synchronism shows as a trip (the frequency trip proxy).
            "toolCriteria": False,
            "phaseJump": 20.0,  # Table 9, conditions E and F
            # Abnormal performance categories (category= is required).
            "categories": ("I", "II", "III"),
        },
        "ieee2800.2-2026": {
            "title": "IEEE Std 2800.2-2026",
            # Type tests of the IBR unit (Clause 5). The ride-through conditions are separate tests (each
            # target from nominal and back, run twice in the standard: repeat on .ctest), balanced only.
            # Category: AUX, the times of IEEE 2800-2022 Table 11 (auxiliary equipment limits
            # ride-through); NOAUX (default), those of Table 12 (Table 18 footnote d, Table 20 footnote a).
            "tests": {
                "lvrt": {"title": "Low-voltage ride-through", "clause": "5.11.3", "criteria": "5.11.3 Table 18",
                         "family": "ridethrough", "model": "emt", "power": (1.0, 0.3), "continuous": "0.90-1.10",
                         "profile": "separate", "restore": False,
                         "tables": {category: {"table": "Table 18", "default": ("0", "10", "25", "50", "70"), "conditions": {
                             # Below 0.10 pu: permissive operation (IEEE 2800-2022 Tables 11, 12): current
                             # blocking is allowed (7.2.2.3.3), so the current is not judged.
                             "0": (0.00, times[0], "permissive", "0.00-0.10"),
                             "10": (0.10, times[0], "mandatory", "0.10-0.25"),
                             "25": (0.25, 1.20, "mandatory", "0.25-0.50"),
                             "50": (0.50, times[1], "mandatory", "0.50-0.70"),
                             "70": (0.70, times[2], "mandatory", "0.70-0.90"),
                             "90": (0.90, 1800.0, "continuous", "0.90-1.05")}}
                             for category, times in (("AUX", (0.16, 2.5, 3.0)), ("NOAUX", (0.32, 3.0, 6.0)))}},
                # 5.11.2: high-voltage ride-through at the high SCR only (the largest scr=).
                "hvrt": {"title": "High-voltage ride-through", "clause": "5.11.3", "criteria": "5.11.3 Table 18",
                         "family": "ridethrough", "model": "emt", "power": (1.0, 0.3), "continuous": "0.90-1.10",
                         "profile": "separate", "restore": False, "scr": "max",
                         "tables": {category: {"table": "Table 18", "default": ("120",), "conditions": {
                             "110": (1.10, 1800.0, "continuous", "1.05-1.10"),
                             "120": (1.20, 1.0, "mandatory", "1.10-1.20")}} for category in ("AUX", "NOAUX")}},
                # 5.11.8, Table 20 / Figure 25: two faults 20 cycles apart, (voltage, duration s).
                "consecutive": {"title": "Consecutive voltage ride-through", "clause": "5.11.8", "criteria": "5.11.8 Table 20",
                                "family": "ridethrough", "model": "emt", "power": (1.0,), "gapCycles": 20,
                                "events": {"AUX": ((0.0, 0.16), (0.20, 1.04)), "NOAUX": ((0.0, 0.32), (0.20, 0.88))}},
                # 5.11.7: as large as the continuous range allows: the 25 deg of IEEE 2800-2022.
                "pcrt": {"title": "Phase-angle change ride-through", "clause": "5.11.7", "criteria": "5.11.7",
                         "family": "phase", "model": "emt", "power": (1.0,), "mode": "continuous"},
                # 5.11.6, Figure 24: +5 %, back, -5 %, back, at unity, 0.95 injecting and 0.95 absorbing pf.
                "smallstep": {"title": "Small voltage step", "clause": "5.11.6", "criteria": "5.11.6",
                              "family": "steps", "model": "emt", "power": (1.0,)},
                # 5.6, Tables 9 and 10: Qinj and -Qabs at P = 0 ... 100 %, at VL and VH.
                "qcap": {"title": "Reactive power capability", "clause": "5.6", "criteria": "5.6.4",
                         "family": "steps", "model": "rms", "power": (None,), "requires": ("Pset", "Qset"),
                         "drives": ("Pset", "Qset")},
                # 5.7, Figure 8 / Table 12: Q steps of 0.5 Qmax, at rated and at zero P.
                "qstep": {"title": "Reactive power steps", "clause": "5.7", "criteria": "5.7.4 Table 12",
                          "family": "steps", "model": "rms", "power": (1.0, 0.0), "requires": ("Qset",), "drives": ("Qset",)},
                # 5.8, Figure 9 / Table 14: P from Pn down by 0.2 Pn to 0.2 Pn.
                "pstep": {"title": "Active power steps", "clause": "5.8", "criteria": "5.8.4 Table 14",
                          "family": "steps", "model": "rms", "power": (None,), "requires": ("Pset",), "drives": ("Pset",)},
                # 5.9, Figure 10 / Table 16: +-0.3 Hz steps (in the standard injected into the controls,
                # here applied by the source, so the frequency measurement is included).
                "fstep": {"title": "Frequency response, steps", "clause": "5.9", "criteria": "5.9.3 Table 16",
                          "family": "steps", "model": "rms", "power": (1.0, 0.5)},
                # 5.9, Figure 12 / Table 17: +1.5 Hz in 0.3 s, -2.5 Hz in 0.8 s, back in 0.5 s (5 Hz/s).
                "pfr": {"title": "Frequency response, 5 Hz/s ramps", "clause": "5.9", "criteria": "5.9.3 Table 17",
                        "family": "frequency", "model": "emt", "power": (1.0, 0.5)},
                # 5.13: 10 min at the minimum and the maximum continuous frequency.
                "lfrt": {"title": "Low-frequency ride-through", "clause": "5.13", "criteria": "5.13",
                         "family": "frequency", "model": "rms", "power": (1.0,)},
                "hfrt": {"title": "High-frequency ride-through", "clause": "5.13", "criteria": "5.13",
                         "family": "frequency", "model": "rms", "power": (1.0,)},
            },
            # Primary frequency response of IEEE 2800-2022 (dead band Hz, droop pu), in the 1547 names.
            "freqwatt": {"1": {category: {"fwDbOF": 0.036, "fwKOF": 0.05, "fwDbUF": 0.036, "fwKUF": 0.05, "fwTr": 5.0}
                               for category in ("AUX", "NOAUX")}},
            # 5.2 refers to the accuracies of IEEE 2800-2022 Tables 1 and 2; the tool keeps those of 1547.
            "mra": {"v": 0.01, "f": 0.01, "P": 0.05, "Q": 0.05, "time": 0.01},
            "rocof": {"AUX": 5.0, "NOAUX": 5.0},
            "rocofClause": "5.9 (5 Hz/s, Figure 12)",
            "continuous": {"VL": 0.90, "VH": 1.10, "fL": 58.8, "fH": 61.2},
            "frequencyRideThrough": {"lfrt": 57.0, "hfrt": 61.8, "hold": 600.0},
            "phaseJump": 25.0,
            "categories": ("AUX", "NOAUX"), "category": "NOAUX",
            # Type tests the bench cannot run: listed in the plan as not implemented.
            "notTestable": {
                "trov": "5.12: no type test (the standard asks for OEM documentation instead)",
                "unbalanced": "5.11.3, 5.11.8: phase-to-phase faults (the test source is balanced)",
                "currentinjection": "5.11.5: reactive current injection against IEEE 2800-2022 Table 13 is not evaluated",
                "powerquality": "5.14: harmonics, and the overvoltage on load rejection of 5.14.4 (needs a breaker)",
                "protection": "5.15: protection levels and trip times (the device's protection is not modelled)",
                "ppc": "5.17: plant controller type tests",
                "frequencyscan": "5.18: frequency scan of the IBR unit",
            },
        },
    }
    STANDARDS["rfg2016"] = {
        "title": "Regulation (EU) 2016/631 (RfG), Svenska kraftnät parameters (EIFS 2018:2)",
        # Synchronous power-generating modules; category= is the type (SPGM-B, SPGM-C, SPGM-D). The
        # values are those of EIFS 2018:2 (kap. = chapter of it) where it sets them, else as noted.
        "tests": {
            # Art. 14(3)(a) / 16(3)(a), simulations Art. 51(3) / 53(3). EIFS 3 kap. 11 § (B, C) and 35 § (D):
            # the lower limit of Figure 3 as the source voltage, (voltage pu, ramp s (0: a step), hold s).
            "frt": {"title": "Fault ride-through", "clause": "Art. 14(3), 16(3)", "criteria": "Art. 51(3), 53(3)",
                    "family": "ridethrough", "model": "emt", "power": (1.0,), "restore": False,
                    "profiles": {"SPGM-B": ((0.25, 0, 0.20), (0.90, 0, 0.30)),
                                 "SPGM-C": ((0.25, 0, 0.20), (0.90, 0, 0.30)),
                                 "SPGM-D": ((0.0, 0, 0.20), (0.25, 0, 0.0), (0.545, 0.25, 0.0), (0.90, 0, 0.30))}},
            # Art. 17(3), simulation Art. 51(4); EIFS 4 kap. 6 §: a fault cleared within 100 ms, P back to its
            # pre-fault level within 5 s.
            "recovery": {"title": "Post-fault active power recovery", "clause": "Art. 17(3)", "criteria": "Art. 51(4)",
                         "family": "ridethrough", "model": "emt", "power": (1.0,)},
            # Art. 13(2), 15(2)(c), 15(2)(d); tests Art. 44, 45(2), 45(3), simulations Art. 51(2), 52(2), 52(3).
            # Frequency steps (offsets from 50 Hz); P against the governor's curve, initial delay t1 and
            # (FSM) full activation t2.
            "lfsmo": {"title": "LFSM-O", "clause": "Art. 13(2)", "criteria": "Art. 44(2), 51(2)",
                      "family": "steps", "model": "rms", "power": (1.0,), "requires": ("Pset", "fDb", "fDroop", "fRange"),
                      "governor": "lfsm", "steps": (0.4, 0.9, 1.4, 0.0)},
            "lfsmu": {"title": "LFSM-U", "clause": "Art. 15(2)(c)", "criteria": "Art. 45(2), 52(2)",
                      "family": "steps", "model": "rms", "power": (0.5,), "requires": ("Pset", "fDb", "fDroop", "fRange"),
                      "governor": "lfsm", "steps": (-0.4, -0.9, -1.9, -2.4, 0.0), "categories": ("SPGM-C", "SPGM-D")},
            "fsm": {"title": "FSM", "clause": "Art. 15(2)(d)", "criteria": "Art. 45(3), 52(3)",
                    "family": "steps", "model": "rms", "power": (0.5,), "requires": ("Pset", "fDb", "fDroop", "fRange"),
                    "governor": "fsm", "steps": (0.05, -0.2, -0.4, 0.0, 0.2, 0.4, 0.0), "categories": ("SPGM-C", "SPGM-D")},
            # EIFS 3 kap. 19 §: from maximum to 50 % within 60 s, the new level within 2 % (here: the MRA).
            "pramp": {"title": "Active power set point", "clause": "Art. 15(2)(a)", "criteria": "EIFS 3 kap. 19 §",
                      "family": "steps", "model": "rms", "power": (None,), "requires": ("Pset",), "drives": ("Pset",),
                      "categories": ("SPGM-C", "SPGM-D")},
            # Art. 53(2)(c)(ii): 1 -> 0.6 Pmax without undamped P or Q oscillations; with and (Kpss declared)
            # without the PSS (the comparison of Art. 53(2)(b)). EIFS 4 kap. 10 §: PSS above 75 MVA.
            "pod": {"title": "Power oscillation damping", "clause": "Art. 19(2)(b)(v)", "criteria": "Art. 53(2)",
                    "family": "steps", "model": "emt", "power": (None,), "requires": ("Pset",), "drives": ("Pset",),
                    "categories": ("SPGM-D",)},
            # EIFS 4 kap. 3-5 §: no-load step of the AVR set point 0.95 -> 1.05: 90 % of the change within
            # 1.0 s (<= 50 MVA) to 0.8 s (>= 100 MVA), overshoot <= 15 %, within +-5 % of the change after 2 s.
            "avrstep": {"title": "AVR step response, no load", "clause": "Art. 17(2)(b)", "criteria": "EIFS 4 kap. 3-5 §",
                        "family": "steps", "model": "rms", "power": (None,), "requires": ("Vset",), "drives": ("Vset",),
                        "scr": "open"},
            # Art. 13(1)(b); EIFS 3 kap. 2 §: 2 Hz/s.
            # EMT: the RMS SG (field voltage behind Xd) understates the synchronising power; 10 s holds for
            # the electromechanical swing to settle.
            "rocof": {"title": "Rate of change of frequency", "clause": "Art. 13(1)(b)", "criteria": "EIFS 3 kap. 2 §",
                      "family": "frequency", "model": "emt", "power": (1.0,), "mode": "continuous", "hold": 10.0},
            # Art. 13(1)(a) Table 2 (Nordic); EIFS 3 kap. 1 §: 30 min at 47.5-48.5 Hz and at 51.0-51.5 Hz.
            # EMT (as rocof) with a 10 ms output step over the 30 min, 10 s at 50 Hz after.
            "lfrt": {"title": "Low-frequency range", "clause": "Art. 13(1)(a)", "criteria": "EIFS 3 kap. 1 §",
                     "family": "frequency", "model": "emt", "power": (1.0,), "mode": "continuous", "step_s": 1e-2, "hold": 10.0},
            "hfrt": {"title": "High-frequency range", "clause": "Art. 13(1)(a)", "criteria": "EIFS 3 kap. 1 §",
                     "family": "frequency", "model": "emt", "power": (1.0,), "mode": "continuous", "step_s": 1e-2, "hold": 10.0},
            # Art. 16(2)(a); EIFS 3 kap. 33 §: 105-110 % for at least 60 s (above 300 kV).
            "vrange": {"title": "Voltage range", "clause": "Art. 16(2)(a)", "criteria": "EIFS 3 kap. 33 §",
                       "family": "ridethrough", "model": "rms", "power": (1.0,), "continuous": "0.90-1.05",
                       "profile": "separate", "restore": False, "categories": ("SPGM-D",),
                       "tables": {"SPGM-D": {"table": "EIFS 3 kap. 33 §", "default": ("110",), "conditions": {
                           "110": (1.10, 60.0, "continuous", "1.05-1.10")}}}},
        },
        # Governor settings (.param names fDb Hz, fDroop pu, fRange pu of Pmax): LFSM, EIFS 3 kap. 3, 4, 20,
        # 21 §: 50.5 / 49.5 Hz, 8 %; FSM, 3 kap. 24, 26, 27 §: +-100 mHz, range 10 % (5-10 %), droop 5 % (the
        # text gives only 2-12 %: a tool choice). Initial delay t1 2 s (3 kap. 29 §, Table 5), full
        # activation t2 30 s (Table 5).
        "governor": {"lfsm": {"fDb": 0.5, "fDroop": 0.08, "fRange": 1.0}, "fsm": {"fDb": 0.1, "fDroop": 0.05, "fRange": 0.1}},
        "activation": {"t1": 2.0, "t2": 30.0},
        "nominal_Hz": 50.0,
        # RfG has no measurement accuracy: those of IEEE 1547-2018 Table 3.
        "mra": {"v": 0.01, "f": 0.01, "P": 0.05, "Q": 0.05, "time": 0.01},
        "rocof": {category: 2.0 for category in ("SPGM-B", "SPGM-C", "SPGM-D")},
        "rocofClause": "Art. 13(1)(b), EIFS 3 kap. 2 § (2 Hz/s)",
        "continuous": {"VL": 0.90, "VH": 1.05, "fL": 49.0, "fH": 51.0},
        "frequencyRideThrough": {"lfrt": 47.5, "hfrt": 51.5, "hold": 1800.0},
        # Restore output: P (active current) back to 95 % of pre-fault within 5 s (EIFS 4 kap. 6 §; "the
        # pre-fault level", within the 5 % of 5 kap. 1 §).
        "restore": (0.95, 5.0, "Art. 17(3), EIFS 4 kap. 6 §"),
        "categories": ("SPGM-B", "SPGM-C", "SPGM-D"),
        "notTestable": {
            "reactivecapability": "Art. 45(7), 52(5), EIFS 4 kap. 8-9 §: needs a reactive power set point (Qset)",
            "asymmetric": "Art. 14(3)(b): asymmetric faults (the test source is balanced)",
            "island": "Art. 15(5)(b), 52(4): island operation (needs an island)",
            "houseload": "Art. 45(6): tripping to house load (needs a breaker)",
            "blackstart": "Art. 45(5): black start",
            "restoration": "Art. 45(4): frequency restoration control (secondary control)",
            "pssrange": "EIFS 4 kap. 10 §: PSS damping over 0.25-1 Hz (needs a frequency scan)",
        },
    }
    ALIASES = {"ieee1547.1": "ieee1547.1-2020", "ieee1547.1-2020": "ieee1547.1-2020",
               "ieee2800.2": "ieee2800.2-2026", "ieee2800.2-2026": "ieee2800.2-2026",
               "rfg": "rfg2016", "rfg2016": "rfg2016", "eu2016/631": "rfg2016"}
    # Set values that switch every function off (5.14, 5.15: "all other functions turned off").
    OFF = {"vvOn": 0, "vwOn": 0, "wvOn": 0, "fwOn": 0, "vvVrefOn": 0, "PFset": 1, "Qset": 0}

    # Tool settings (not from the standard; written in the report).
    PRE_S = 0.2           # run time before the first change; the run starts at the steady operating point
    HOLD_S = 2.0          # time at nominal after each ride-through disturbance (the tables' 120 s), and
                          # per condition of the phase-angle test (the table's 30-65 s)
    RAMP_S = 1e-3         # voltage, phase and set-value transitions (the standard: at most 1 or 2 cycles)
    STEP_S = 1e-4         # output step, EMT
    RMS_STEP_S = 1e-2     # output step, RMS
    CURRENT_KEPT = 0.8    # mandatory operation: |i| >= 80 % of pre-disturbance (5.4.4.5)
    RESTORE_S = 0.4       # restore output: active current >= 80 % within 0.4 s (IEEE 1547-2018 6.4.2.7)
    PHASE_RESTORE_S = 0.5  # phase-angle change: |i| >= 80 % of pre-disturbance active current within 0.5 s
    CESSATION = 0.1       # momentary cessation: |i| at most this (pu of rated current)
    OSCILLATION = 0.02    # positively damped: |i| oscillation below this (pu) at the end of a condition/run
    SLOW = 0.05           # positively damped: slow P oscillation (pole slipping) below this (pu)
    OPERATING_POINT = (0.05, 0.02)  # back at the pre-disturbance point: |dP| (pu) and |dv| (pu)
    RESPONSE_S = 10.0     # constant pf / Q and watt-var: 90 % of the step within 10 s
    PSMALL = 0.05         # small-signal power step of the frequency-droop test, pu of Prated (manufacturer's)
    # Trip proxy, equipment protection: the one-cycle average of |i| above itrip= (default Imax, the
    # declared maximum current capability) for ttrip= (default 0: the averaging window is the delay).
    # IEEE 2800-2022 9.4: instantaneous overcurrent protection uses filtered quantities with at least a
    # one-cycle measurement window; F.4 and NERC Alert R-2023-03-14-01 (1c): set on the maximum
    # current capability. 1547-2018 Table 18 footnote b allows protection of the DER equipment.

    COMPLIANCE_KEYS = {"eut", "terminal", "category", "normal", "srated", "prated", "pmin", "qinj", "qabs",
                       "imax", "scr", "xr", "source", "itrip", "ttrip", "trip"}
    CTEST_KEYS = {"power", "conditions", "profile", "repeat", "hold", "char", "vref", "model", "pf", "q",
                  "limit", "tref"}

    def __init__(self, systemClass: type[NetlistSystem], overrides: dict[str, Any] | None = None) -> None:
        """Read and check the cards of ``systemClass``; ``overrides`` are ``.param`` values (the editor's)."""
        spec = getattr(systemClass, "compliance", None)
        if not spec:
            raise ValueError(f"{systemClass.__name__} has no .compliance card")
        location = (spec["file"], spec["line"], 0, None)
        standard = self.ALIASES.get(spec["standard"])
        if standard is None:
            raise SyntaxError(f"unknown standard {spec['standard']!r}; known: {', '.join(self.STANDARDS)}", location)
        self.systemClass, self.overrides = systemClass, dict(overrides or {})
        self.standardName, self.standard = standard, self.STANDARDS[standard]
        cls = systemClass
        p = cls.defaultParameters(self.overrides)
        env = {**_FUNCTIONS, **{str(name).lower(): value for name, value in p.items()}}
        number = lambda text, where: float(np.real(eval(  # a netlist number or expression (1.5meg, {Sb*2})
            compile(_toPython(text.strip().strip("{}'").lower()), str(where[0]), "eval"), env)))
        self.frequency = p["frequency_Hz"]

        settings = spec["settings"]
        unknown = set(settings) - self.COMPLIANCE_KEYS
        if unknown:
            raise SyntaxError(f".compliance: unknown key(s) {', '.join(sorted(unknown))}; "
                              f"known: {', '.join(sorted(self.COMPLIANCE_KEYS))}", location)
        elements = {element["name"].lower(): element for element in cls._elements}
        categories = self.standard["categories"]
        for key in ("eut", "terminal", *(() if "category" in self.standard else ("category",))):
            if key not in settings:
                raise SyntaxError(f".compliance needs {key}=", location)
        eut, terminal, source = settings["eut"].lower(), settings["terminal"].lower(), settings.get("source", "").lower()
        if elements.get(eut, {}).get("kind") != "x":
            raise SyntaxError(f".compliance: eut={settings['eut']} is not an X device of the netlist", location)
        if terminal not in {node.lower() for element in cls._elements for node in element["nodes"]}:
            raise SyntaxError(f".compliance: terminal={settings['terminal']} is not a node of the netlist", location)
        if source and (elements.get(source, {}).get("kind") != "x" or elements[source]["model"].lower() != "infbus"):
            raise SyntaxError(f".compliance: source={settings['source']} is not an Infbus of the netlist", location)
        category = settings.get("category", self.standard.get("category", "")).upper()
        normal = settings.get("normal", "B").upper()
        if category not in categories or normal not in ("A", "B"):
            raise SyntaxError(f".compliance: category is {', '.join(categories)} and normal is A or B", location)

        # The test bench: the netlist, the measurements at the terminal and, without source=, a
        # test source behind the Thevenin impedance (its R and X are .param values set per case).
        # The angles of the terminal and of the source node give the terminal frequency (trip proxy).
        sourceNode = elements[source]["nodes"][0].lower() if source else "ct_source"
        cards = [f".probe ct_v=VM({terminal}) ct_p=P({terminal}) ct_q=Q({terminal})"
                 f" ct_a=VP({terminal}) ct_as=VP({sourceNode})"]
        if not source:
            cards += [".param ct_r=0.01 ct_x=0.1",
                      "Xct_source ct_source 0 Infbus kA=1000 Aref=1",
                      f"Lct_source ct_source {terminal} {{ct_x}} R={{ct_r}}"]
        lines = cls._netlistText.splitlines()
        end = next((k for k, line in enumerate(lines) if k and line.strip().lower() == ".end"), len(lines))
        text = "\n".join([*lines[:end], "* compliance test bench", *cards, ".end"])
        self.bench = type(f"{cls.__name__}_compliance", (NetlistSystem,), {"__module__": cls.__module__},
                          netlist=text, netlistDirectory=str(cls._directory))
        self.sourceName = source or "xct_source"
        self.eutIndex = re.sub(r"\W", "_", eut).lstrip("_")
        self.declared = {name.lower(): name for name, _ in cls._params}
        # One bench system (topology only) for the bases and the references of the EUT: those whose
        # expression reads a declared set value can follow it during a run.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            probe = self.bench(self.bench.defaultParameters(self.overrides))
        self.sbase, self.units = probe.base["Sbase"], cls._options.get("units", "si")
        self.vbase = probe.base["Vbase"]
        device = probe.devices[eut]
        referenceNames = {str(symbol)[:-len(device.index)].lower(): str(symbol) for symbol in device.uref}
        self.drivers = []  # (reference symbol, compiled expression, set names it reads)
        for key, (_, value) in elements[eut]["params"].items():
            if key in referenceNames and not isinstance(value, list):
                code = cls._codes[value][0]
                names = {name for name in code.co_names if name in self.declared}
                if names:
                    self.drivers.append((referenceNames[key], code, {self.declared[name] for name in names}))

        self.declaration = {
            "standard": self.standard["title"], "eut": settings["eut"], "terminal": settings["terminal"],
            "category": category, "normal": normal, "source": settings.get("source"), "frequency_Hz": self.frequency,
            "Srated": number(settings.get("srated", str(self.sbase)), location),
            **{name: number(settings.get(name.lower(), str(default)), location)
               for name, default in (("Prated", 1.0), ("Pmin", 0.2), ("Qinj", 0.44), ("Qabs", 0.44), ("Imax", 1.5))},
            "scr": None if source else [number(value, location) for value in settings.get("scr", "3").split(",")],
            "xr": None if source else number(settings.get("xr", "3"), location),
            "drivenSetValues": sorted({name for _, _, names in self.drivers for name in names}),
            "tripSignal": settings.get("trip", "trip"),
        }
        self.declaration["Itrip"] = (number(settings["itrip"], location) if "itrip" in settings
                                     else self.declaration["Imax"])
        self.declaration["ttrip_s"] = number(settings["ttrip"], location) if "ttrip" in settings else 0.0
        if not source and min(self.declaration["scr"]) <= 0:
            raise SyntaxError(".compliance: scr must be positive", location)

        # Tests: the .ctest cards, or every test of the standard.
        self.tests = []
        for test in spec["tests"] or [{"test": name, "settings": {}, "file": spec["file"], "line": spec["line"]}
                                      for name, item in self.standard["tests"].items()
                                      if category in item.get("categories", categories)]:
            where = (test["file"], test["line"], 0, None)
            if test["test"] not in self.standard["tests"]:
                raise SyntaxError(f".ctest: unknown test {test['test']!r}; known: "
                                  f"{', '.join(self.standard['tests'])}", where)
            if category not in self.standard["tests"][test["test"]].get("categories", categories):
                raise SyntaxError(f".ctest {test['test']}: not a test of category {category}", where)
            unknown = set(test["settings"]) - self.CTEST_KEYS
            if unknown:
                raise SyntaxError(f".ctest {test['test']}: unknown key(s) {', '.join(sorted(unknown))}; "
                                  f"known: {', '.join(sorted(self.CTEST_KEYS))}", where)
            values = dict(test["settings"])
            for key in ("power", "vref", "pf", "q", "limit", "tref"):
                if key in values:
                    values[key] = [number(value, where) for value in values[key].split(",")]
            for key in ("repeat", "hold"):
                if key in values:
                    values[key] = number(values[key], where)
            for key in ("conditions", "char"):
                if key in values:
                    values[key] = [name.upper() for name in values[key].split(",")]
            if values.get("profile", "staircase").lower() not in ("staircase", "separate"):
                raise SyntaxError(f".ctest {test['test']}: profile is staircase or separate", where)
            if values.get("model", "emt").lower() not in ("emt", "rms"):
                raise SyntaxError(f".ctest {test['test']}: model is emt or rms", where)
            if "tables" in self.standard["tests"][test["test"]]:
                table = self.standard["tests"][test["test"]]["tables"][category]
                missing = [name for name in values.get("conditions", ()) if name not in table["conditions"]]
                if missing:
                    raise SyntaxError(f".ctest {test['test']}: condition(s) {', '.join(missing)} not in "
                                      f"{table['table']}; known: {', '.join(table['conditions'])}", where)
            self.tests.append((test["test"], values, where))
        self.stopped = False
        self._plan: dict[str, Any] | None = None

    def plan(self) -> dict[str, Any]:
        """Expand the cards into test cases: settings, segments (one per source condition or step,
        with its check), source and set-value waveforms, run length, model and criteria. Also lists
        the tests that are not implemented, and why."""
        if self._plan is not None:
            return self._plan
        S, D, declared = self.standard, self.declaration, self.declared
        fN, category, normal = self.frequency, D["category"], D["normal"]
        scale = fN / S.get("nominal_Hz", 60.0)
        mra = S["mra"]
        av, af, ap = 1.5 * mra["v"], 1.5 * mra["f"], 1.5 * mra["P"]
        VL, VH = S["continuous"]["VL"], S["continuous"]["VH"]
        fL, fH = S["continuous"]["fL"] * scale, S["continuous"]["fH"] * scale
        rocof = S["rocof"][category]
        Prated, Pmin = D["Prated"], D["Pmin"]
        scope = {"__builtins__": {}, "min": min, "max": max, "Prated": Prated, "Pmin": Pmin,
                 "Qinj": D["Qinj"], "Qabs": D["Qabs"]}
        value = lambda item: float(eval(item, scope)) if isinstance(item, str) else float(item)
        named = lambda values: {declared[key.lower()]: value(item) for key, item in values.items() if key.lower() in declared}
        driven = set(D["drivenSetValues"])
        grids = [(scr, D["xr"]) for scr in D["scr"]] if D["scr"] else [(None, None)]
        cases, notImplemented = [], []

        def sequence(steps: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], float]:
            """Segments with absolute times: each step changes the source and set values (a RAMP_S
            transition; frequency at the category's ROCOF), then holds ``hold`` s, or until
            ``until`` s after the last ``anchor`` step (the cumulative durations of the ride-through tables)."""
            state = {"voltage": 1.0, "frequency_Hz": fN, "phase_deg": 0.0}
            segments, start, anchor = [], self.PRE_S, self.PRE_S
            for step in steps:
                new = {key: float(step.get(key, state[key])) for key in state}
                transition = step.get("transition_s") or max(
                    self.RAMP_S, abs(new["frequency_Hz"] - state["frequency_Hz"]) / rocof)
                if step.get("anchor"):
                    anchor = start
                stop = anchor + step["until"] if "until" in step else start + transition + step["hold"]
                if stop < start + transition:
                    raise ValueError(f"step {step['condition']} ends at {stop:g} s, before it starts "
                                     "(the ride-through durations are cumulative from the start)")
                segments.append({"condition": step["condition"], "mode": step["mode"], "start_s": start,
                                  "end_s": stop, "transition_s": transition, **new, "set": step.get("set", {}),
                                  "check": step.get("check"), "restore": step.get("restore", False),
                                  "range": step.get("range", "")})
                state, start = new, stop
            return segments, start

        def emit(name: str, tags: list[str], settings: dict[str, Any], steps: list[dict[str, Any]],
                 power: float | None, extra: dict[str, Any], values: dict[str, Any], note: str = "") -> None:
            """One case per test-source strength."""
            spec = S["tests"][name]
            segments, duration = sequence(steps)
            # scr: "max", the strongest source only; "open", no load (the source behind 1000 pu).
            for scr, xr in (sorted(grids)[-1:] if spec.get("scr") == "max" else
                            [(1e-3, grids[0][1])] if spec.get("scr") == "open" and grids[0][0] is not None else grids):
                impedance = {}
                if scr is not None:
                    # |Z| = 1/scr on Srated, X/R = xr, in the netlist's units (pu of sbase, or ohm and H).
                    x = xr / np.hypot(1.0, xr) / scr * (self.sbase if self.units == "pu" else self.vbase**2) / D["Srated"]
                    impedance = {"ct_x": float(x if self.units == "pu" else x / (2 * np.pi * fN)), "ct_r": float(x / xr)}
                case = {
                    "id": "-".join([name, *tags, *([f"scr{scr:g}"] if scr is not None else []),
                                    *([f"p{power:g}"] if power is not None else [])]),
                    "test": name, "title": spec["title"], "clause": spec["clause"], "family": spec["family"],
                    "scr": scr, "xr": xr, "power": power, "segments": segments, "duration_s": duration,
                    "model": values.get("model", spec["model"]).lower(),
                    "settings": {**settings, **impedance}, "note": note, **extra,
                }
                taken = {other["id"] for other in cases}
                if case["id"] in taken:  # the same test on two .ctest cards
                    case["id"] = next(f"{case['id']}-{k}" for k in range(2, len(cases) + 2) if f"{case['id']}-{k}" not in taken)
                case["step_s"] = spec.get("step_s") or (self.RMS_STEP_S if case["model"] == "rms" else self.STEP_S)
                modes = {segment["mode"] for segment in segments}
                case["criteria"] = [
                    "no trip",
                    *((["returns to operating point"] if spec["family"] != "steps" else []) + ["positively damped"]
                      if S.get("toolCriteria", True) else []),
                    *(["current kept"] if "mandatory" in modes else []),
                    *(["momentary cessation"] if "cessation" in modes else []),
                    *(["restore output"] if any(segment["restore"] for segment in segments) else []),
                    *(["current restored"] if "phase" in modes else []),
                    *(["ROCOF"] if spec["family"] == "frequency" else []),
                    *sorted({kind for segment in segments for kind in (segment["check"] or {}).get("kinds", ())}),
                ]
                case["source"] = self._sourceWaveforms(case)
                cases.append(case)

        for name, values, _ in self.tests:
            spec = S["tests"][name]
            missing = [key for key in spec.get("requires", ()) if key.lower() not in declared]
            if missing:
                notImplemented.append({"test": name, "reason": f"{', '.join(missing)} not in .param"})
                continue
            fixed = [key for key in spec.get("drives", ()) if declared[key.lower()] not in driven]
            if fixed:
                notImplemented.append({"test": name, "reason": f"{', '.join(fixed)} does not drive a reference of "
                                                              "the device, so it cannot be stepped during a run"})
                continue
            powers = values.get("power") or list(spec["power"])
            note = ""
            if "pset" not in declared and spec["power"] != (None,):
                powers, note = [None], "Pset is not a .param: run at the device's own setpoint"
            off = named({**self.OFF, **({"Plimit": "Prated"} if "plimit" in declared else {})})
            defaults = named({**({**S["voltvar"]["1"][normal], "vvOn": 1} if "voltvar" in S else {}),
                              **({**S["freqwatt"]["1"][category], "fwOn": 1} if "freqwatt" in S else {}),
                              **S.get("governor", {}).get("lfsm", {})})
            hold = values.get("hold")
            pset = declared.get("pset")
            power = lambda level: {pset: level * Prated} if pset and level is not None else {}

            if spec["family"] == "ridethrough" and "tables" in spec:
                # 5.4.4.2: volt-var and frequency droop at their defaults, volt-watt off.
                table = spec["tables"][category]
                conditions = values.get("conditions") or list(table["default"])
                profile = values.get("profile", spec.get("profile", "staircase")).lower()
                repeat = max(1, int(values.get("repeat", 1))) if profile == "staircase" else 1
                for level in powers:
                    for group in ([conditions] if profile == "staircase" else [[c] for c in conditions]):
                        steps = []
                        for _ in range(repeat):
                            for k, condition in enumerate(group):
                                voltage, until, mode, limits = table["conditions"][condition]
                                steps.append({"condition": condition, "mode": mode, "voltage": voltage,
                                              "until": until, "anchor": k == 0, "range": limits})
                            steps.append({"condition": "return", "mode": "continuous", "voltage": 1.0,
                                          "hold": hold or self.HOLD_S, "restore": spec.get("restore", True),
                                          "range": spec["continuous"]})
                        emit(name, group if profile == "separate" else [], {**off, **defaults, **power(level)},
                             steps, level, {"profile": profile, "repeat": repeat, "conditions": group,
                                            "table": table["table"]}, values, note)

            elif name in ("frt", "recovery"):
                # RfG: frt, the lower limit of Figure 3 (EIFS 3 kap. 11 §, 35 §) from the pre-fault point of
                # 3 kap. 13 § (maximum power, Q = 0 at the connection point: Qset 0); judged on stability.
                # recovery: a fault cleared in 100 ms, P back within 5 s (4 kap. 6 §).
                steps = ([{"condition": f"{voltage:g} pu", "mode": "continuous", "voltage": voltage,
                           "transition_s": ramp, "hold": span} for voltage, ramp, span in spec["profiles"][category]]
                         if name == "frt" else
                         [{"condition": "0 pu", "mode": "continuous", "voltage": 0.0, "hold": 0.1}])
                steps.append({"condition": "return", "mode": "continuous", "voltage": 1.0,
                              "hold": hold or max(self.HOLD_S, 2 * S["restore"][1]), "restore": spec.get("restore", True)})
                for level in powers:
                    emit(name, [], {**off, **defaults, **power(level)}, steps, level, {}, values, note)

            elif spec["family"] == "ridethrough":  # consecutive (2800.2 5.11.8, Table 20)
                # The first fault, 20 cycles at nominal, the second fault, then nominal. Below 0.10 pu:
                # permissive operation (IEEE 2800-2022 Tables 11, 12).
                (v1, t1), (v2, t2) = spec["events"][category]
                steps = [{"condition": f"{v1:g} pu", "mode": "permissive" if v1 < 0.10 else "mandatory", "voltage": v1, "hold": t1},
                         {"condition": "between", "mode": "continuous", "voltage": 1.0, "hold": spec["gapCycles"] / fN},
                         {"condition": f"{v2:g} pu", "mode": "permissive" if v2 < 0.10 else "mandatory", "voltage": v2, "hold": t2},
                         {"condition": "return", "mode": "continuous", "voltage": 1.0, "hold": hold or self.HOLD_S}]
                for level in powers:
                    emit(name, [], {**off, **defaults, **power(level)}, steps, level, {"table": "Table 20"}, values, note)

            elif spec["family"] == "phase":
                # 1547.1 Table 9, balanced conditions E (+20 deg) and F (-20 deg), as A-E-A-F-A, each judged
                # on the current restored; 2800.2 5.11.7 (+-25 deg) on the operating point and damping only.
                angle, mode = S["phaseJump"], spec.get("mode", "phase")
                names = ("E", "A", "F", "A") if mode == "phase" else (f"+{angle:g} deg", "0 deg", f"-{angle:g} deg", "0 deg")
                steps = [{"condition": condition, "mode": mode, "phase_deg": phase, "hold": hold or self.HOLD_S}
                         for condition, phase in zip(names, (angle, 0.0, -angle, 0.0))]
                for level in powers:
                    emit(name, [], {**off, **defaults, **power(level)}, steps, level,
                         {"table": "Table 9"} if mode == "phase" else {}, values, note)

            elif name == "pfr":
                # 2800.2 5.9.3, Table 17 / Figure 12 (option b): +1.5 Hz in 0.3 s, t_pause, -2.5 Hz in 0.8 s,
                # t_pause, back in 0.5 s: the 5 Hz/s ramps. Frequency response at its default.
                tpause = hold or self.HOLD_S
                steps = [{"condition": "+1.5 Hz", "mode": "continuous", "frequency_Hz": fN + 1.5, "hold": tpause},
                         {"condition": "-2.5 Hz", "mode": "continuous", "frequency_Hz": fN - 2.5, "hold": tpause},
                         {"condition": "return", "mode": "return", "frequency_Hz": fN, "hold": self.HOLD_S}]
                for level in powers:
                    emit(name, [], {**off, **defaults, **power(level)}, steps, level, {"rocof_Hz_s": rocof}, values, note)

            elif spec["family"] == "frequency":
                # Rate-limited steps (Annex A.4) at the category's ROCOF to 57 / 61.8 Hz (scaled), held
                # for th = 299 s (rocof: hold, default 2 s); droop as small as possible (off).
                targets = {"lfrt": [("fU", S["frequencyRideThrough"]["lfrt"] * scale)],
                           "hfrt": [("fU", S["frequencyRideThrough"]["hfrt"] * scale)],
                           "rocof": [("down", S["frequencyRideThrough"]["lfrt"] * scale),
                                     ("up", S["frequencyRideThrough"]["hfrt"] * scale)]}[name]
                th = hold or (S["frequencyRideThrough"]["hold"] if name != "rocof" else spec.get("hold", self.HOLD_S))
                repeat = max(1, int(values.get("repeat", 1)))
                for level in powers:
                    for tag, frequency in targets:
                        steps = [step for _ in range(repeat) for step in (
                            {"condition": tag, "mode": spec.get("mode", "mandatory"), "frequency_Hz": frequency, "hold": th,
                             "range": f"{frequency:.4g} Hz"},
                            {"condition": "return", "mode": "return", "frequency_Hz": fN, "hold": spec.get("hold", self.HOLD_S)})]
                        emit(name, [tag] if name == "rocof" else [],
                             {**off, **defaults, **named({"fwOn": 0}), **power(level)}, steps, level,
                             {"rocof_Hz_s": rocof, "repeat": repeat}, values, note)

            elif name == "limitp":
                # 5.13: limit at 66 %, 33 %, 0 %; then 59 Hz, 61 Hz (scaled) and 1.08 pu, each back to nominal.
                fw = S["freqwatt"]["1"][category]
                vw = {key: value(item) for key, item in S["voltwatt"]["1"].items()}
                has = lambda *keys: all(key.lower() in declared for key in keys)
                for limit in values.get("limit") or [0.66, 0.33, 0.0]:
                    level = limit * Prated
                    f1, f2 = fN + fw["fwDbOF"], fN - fw["fwDbUF"]
                    # Expected P: the limit, raised by the droop below nominal (up to Prated), lowered above
                    # nominal (down to Pmin) and by volt-watt (Table 23 of IEEE 1547-2018, 5.13.4).
                    under = [[f2 - (Prated - level) * fN * fw["fwKUF"] / Prated, f2], [Prated, level]]
                    over = [[f1, f1 + max(level - Pmin, 0) * fN * fw["fwKOF"] / Prated], [level, min(level, Pmin)]]
                    knee = vw["vwV1"] + (vw["vwP1"] - level) / (vw["vwP1"] - vw["vwP2"]) * (vw["vwV2"] - vw["vwV1"])
                    voltwatt = [[knee, vw["vwV2"]], [level, vw["vwP2"]]] if level > vw["vwP2"] else [[1.0], [level]]
                    span = 4 * max(fw["fwTr"], vw["vwTr"])
                    limited = {"y": "P", "x": "P", "limit": level, "kinds": ["limit"]}
                    steps = [{"condition": "limit", "mode": "step", "hold": hold or span, "check": limited}]
                    if has("fwOn", "fwDbUF", "fwKUF", "fwDbOF", "fwKOF"):
                        steps += [{"condition": "59 Hz", "mode": "step", "frequency_Hz": 59.0 * scale, "hold": hold or span,
                                   "check": {"y": "P", "x": "f", "table": under, "kinds": ["steady state"]}},
                                  {"condition": "nominal", "mode": "step", "frequency_Hz": fN, "hold": hold or span, "check": limited},
                                  {"condition": "61 Hz", "mode": "step", "frequency_Hz": 61.0 * scale, "hold": hold or span,
                                   "check": {"y": "P", "x": "f", "table": over, "kinds": ["steady state"]}},
                                  {"condition": "nominal", "mode": "step", "frequency_Hz": fN, "hold": hold or span, "check": limited}]
                    if has("vwOn", "vwV1", "vwP1", "vwV2", "vwP2"):
                        steps += [{"condition": "1.08 pu", "mode": "step", "voltage": 1.08, "hold": hold or span,
                                   "check": {"y": "P", "x": "v", "table": voltwatt, "kinds": ["steady state"]}},
                                  {"condition": "nominal", "mode": "step", "voltage": 1.0, "hold": hold or span, "check": limited}]
                    emit(name, [f"limit{limit:g}"], {**off, **named({**S["voltwatt"]["1"], "vwOn": 1, **fw, "fwOn": 1}),
                                                     declared["plimit"]: level, **power(1.0)},
                         steps, 1.0, {"limit": level}, values,
                         note or ("" if len(steps) == 7 else "frequency droop or volt-watt not declared: those steps are left out"))

            elif name in ("pf", "q"):
                # 5.14.3 / 5.14.8: power steps (when Pset drives a reference), then VL+av, VH-av, VL+av, VN.
                settingsList = ([("pf", pf) for pf in values.get("pf") or S["pf"][normal]] if name == "pf" else
                                [("q", q) for q in values.get("q") or [D["Qinj"], -D["Qabs"], 0.5 * D["Qinj"], -0.5 * D["Qabs"]]])
                levels = [Pmin, Prated] if name == "pf" else [min(0.2 * Prated, Pmin), min(0.05 * Prated, Pmin), Prated]
                for kind, setting in settingsList:
                    if kind == "pf":
                        slope = np.sign(setting) * np.sqrt(1 / setting**2 - 1)
                        table, x, extra = [[-2.0, 2.0], [-2.0 * slope, 2.0 * slope]], "P", {declared["pfset"]: setting}
                    else:
                        table, x, extra = [[0.0], [setting]], "v", {declared["qset"]: setting}
                    check = {"y": "Q", "x": x, "table": table, "within": self.RESPONSE_S,
                             "kinds": ["steady state", "response time"]}
                    span = hold or 4 * self.RESPONSE_S
                    for level in powers:
                        steps = [{"condition": "initial", "mode": "step", "hold": span, "check": check}]
                        stepsNote = note
                        if pset and pset in driven:
                            steps += [{"condition": f"P {p:g}", "mode": "step", "set": {pset: p}, "hold": span, "check": check}
                                      for p in levels]
                            steps[-1]["set"] = {pset: (level if level is not None else 1.0) * Prated}
                        else:
                            stepsNote = note or "Pset does not drive a reference: the power steps are left out"
                        steps += [{"condition": label, "mode": "step", "voltage": voltage, "hold": span, "check": check}
                                  for label, voltage in (("VL+av", VL + av), ("VH-av", VH - av), ("VL+av", VL + av), ("VN", 1.0))]
                        emit(name, [f"{kind}{setting:g}"], {**off, **extra, **power(level)}, steps, level,
                             {kind: setting}, values, stepsNote)

            elif name in ("voltvar", "voltvar_vref"):
                for char in values.get("char") or (["1", "2", "3"] if name == "voltvar" else ["1"]):
                    curve = S["voltvar"][char].get(normal, S["voltvar"][char])
                    vrefs = values.get("vref") or ([1.0, 1.05, 0.95] if char == "1" else [curve["vvVref"]])
                    for vref in (vrefs if name == "voltvar" else [curve["vvVref"]]):
                        shift = vref - curve["vvVref"]
                        c = {key: value(item) + (shift if key in ("vvV1", "vvV2", "vvV3", "vvV4", "vvVref") else 0.0)
                             for key, item in curve.items()}
                        V1, V2, V3, V4 = c["vvV1"], c["vvV2"], c["vvV3"], c["vvV4"]
                        table = [[V1, V2, V3, V4], [c["vvQ1"], c["vvQ2"], c["vvQ3"], c["vvQ4"]]]
                        if name == "voltvar":
                            span = hold or 4 * c["vvTr"]
                            check = {"y": "Q", "x": "v", "table": table, "tr": c["vvTr"],
                                     "kinds": ["steady state", "response time"]}
                            # 5.14.4.2 g) to dd).
                            points = [("g", V3 - av), ("h", V3 + av), ("i", (V3 + V4) / 2),
                                      *([("j", V4 - av), ("k", V4 + av)] if V4 < VH else []), ("l", VH - av),
                                      *([("m", V4 + av), ("n", V4 - av)] if V4 < VH else []), ("o", (V3 + V4) / 2),
                                      ("p", V3 + av), ("q", V3 - av), ("r", vref), ("s", V2 + av), ("t", V2 - av),
                                      ("u", (V2 + V1) / 2), *([("v", V1 + av), ("w", V1 - av)] if V1 > VL else []),
                                      ("x", VL + av), *([("y", V1 - av), ("z", V1 + av)] if V1 > VL else []),
                                      ("aa", (V2 + V1) / 2), ("bb", V2 - av), ("cc", V2 + av), ("dd", vref)]
                            steps = [{"condition": label, "mode": "step", "voltage": voltage, "hold": span, "check": check}
                                     for label, voltage in points]
                            for level in powers:
                                emit(name, [f"char{char}", f"vref{vref:g}"], {**off, **named({**c, "vvOn": 1}), **power(level)},
                                     steps, level, {"char": char, "vref": vref}, values, note)
                        else:
                            # 5.14.5: autonomous VRef; Q(Tref) below 10 % of Q4 (rising) or Q1 (falling).
                            for tref in values.get("tref") or [300.0, 5000.0]:
                                steps = [{"condition": label, "mode": "step", "voltage": voltage, "hold": hold or 4 * tref,
                                          "check": {"y": "Q", "x": "v", "at": tref, "maxabs": 0.1 * abs(q), "kinds": ["VRef response"]}}
                                         for label, voltage, q in (("h", (V3 + V4) / 2, c["vvQ4"]), ("i", (V2 + V1) / 2, c["vvQ1"]))]
                                for level in powers:
                                    emit(name, [f"tref{tref:g}"], {**off, **named({**c, "vvOn": 1, "vvVrefOn": 1, "vvTref": tref}),
                                                                   **power(level)}, steps, level, {"tref": tref}, values, note)

            elif name == "voltwatt":
                for char in values.get("char") or ["1", "2", "3"]:
                    c = {key: value(item) for key, item in S["voltwatt"][char].items()}
                    V1, V2, P1, P2 = c["vwV1"], c["vwV2"], c["vwP1"], c["vwP2"]
                    points = [("g", VL + av), ("h", V1 - av), ("i", V1 + av), ("j", (V1 + V2) / 2), ("k", V2 - av),
                              ("l", V2 + av), ("m", VH - av), ("n", V2 + av), ("o", V2 - av), ("p", (V1 + V2) / 2),
                              ("q", V1 + av), ("r", V1 - av), ("s", VL + av)]
                    for level in powers:
                        p0 = (level if level is not None else 1.0) * Prated
                        # P(V) = min(available, curve): the curve from (V1, P1) to (V2, P2), cut at p0.
                        knee = V1 + (P1 - p0) / (P1 - P2) * (V2 - V1)
                        table = [[knee, V2], [p0, P2]] if p0 > P2 else [[1.0], [p0]]
                        check = {"y": "P", "x": "v", "table": table, "tr": c["vwTr"], "kinds": ["steady state", "response time"]}
                        steps = [{"condition": label, "mode": "step", "voltage": voltage, "hold": hold or 4 * c["vwTr"],
                                  "check": check} for label, voltage in points]
                        emit(name, [f"char{char}"], {**off, **named({**c, "vwOn": 1}), **power(level)}, steps, level,
                             {"char": char}, values, note)

            elif name == "wattvar":
                points = {key: value(item) for key, item in S["wattvar"]["points"].items()}
                P1, P2, P3 = points["wvP1"], points["wvP2"], points["wvP3"]
                for char in values.get("char") or ["1", "2", "3"]:
                    q = {key: value(item) for key, item in S["wattvar"][char][normal].items()}
                    table = [[P1, P2, P3], [q["wvQ1"], q["wvQ2"], q["wvQ3"]]]
                    check = {"y": "Q", "x": "P", "table": table, "within": self.RESPONSE_S,
                             "kinds": ["steady state", "response time"]}
                    # 5.14.7.2 h) to y); the available power stays at or below Prated.
                    levels = [("h", P1 - ap), ("i", P1 + ap), ("j", (P1 + P2) / 2), ("k", P2 - ap), ("l", P2 + ap),
                              ("m", (P2 + P3) / 2), ("n", P3 - ap), ("o", P3 + ap), ("p", Prated), ("q", P3 + ap),
                              ("r", P3 - ap), ("s", (P2 + P3) / 2), ("t", P2 + ap), ("u", P2 - ap), ("v", (P1 + P2) / 2),
                              ("w", P1 + ap), ("x", P1 - ap), ("y", Pmin)]
                    steps = [{"condition": "g", "mode": "step", "hold": hold or 4 * self.RESPONSE_S, "check": check}]
                    steps += [{"condition": label, "mode": "step", "set": {pset: min(p, Prated)},
                               "hold": hold or 4 * self.RESPONSE_S, "check": check} for label, p in levels]
                    emit(name, [f"char{char}"], {**off, **named({**q, **points, "wvOn": 1}), pset: Pmin}, steps, None,
                         {"char": char}, values, note)

            elif name == "smallstep":
                # 2800.2 5.11.6, Figure 24: +5 %, back, -5 %, back, each to quasi-steady state; at unity pf
                # and (with PFset) 0.95 injecting and 0.95 absorbing. Recorded for model validation: judged
                # on damping only.
                steps = [{"condition": label, "mode": "step", "voltage": voltage, "hold": hold or self.HOLD_S,
                          "check": {"y": "Q", "x": "v", "kinds": []}}
                         for label, voltage in (("+5 %", 1.05), ("back", 1.0), ("-5 %", 0.95), ("back", 1.0))]
                for setting in values.get("pf") or ([1.0, 0.95, -0.95] if "pfset" in declared else [None]):
                    for level in powers:
                        emit(name, [f"pf{setting:g}"] if setting is not None else [],
                             {**off, **({declared["pfset"]: setting} if setting is not None else {}), **power(level)},
                             steps, level, {"pf": setting}, values,
                             note or ("" if setting is not None else "PFset is not a .param: the device's own power factor only"))

            elif name in ("qcap", "qstep", "pstep"):
                # Set-point steps, each held to quasi-steady state and judged on the steady output
                # (Eq. (1) of 1547.1 4.2 with the MRA). qcap (5.6.3, Tables 9, 10): active power priority,
                # P = 0 ... 100 % of Prated, each with Qinj and -Qabs, at VL and at VH; qstep (5.7.3,
                # Figure 8): 0, -Qabs, -Qabs/2, 0, Qinj/2, Qinj, 0; pstep (5.8.3, Figure 9): 1.0 ... 0.2 Prated.
                qset = declared.get("qset")
                # (tags, set values at the start, source voltage, [(condition, set values, y, expected)]).
                runs = ([([label], {**off, pset: 0.0}, voltage, None,
                          [(f"P {k / 10:g} Q {q:g}", {pset: k / 10 * Prated, qset: q}, "Q", q)
                           for k in range(11) for q in (D["Qinj"], -D["Qabs"])]) for label, voltage in (("VL", VL), ("VH", VH))]
                        if name == "qcap" else
                        [([], {**off, **power(level)}, None, level,
                          [(f"Q {label}", {qset: q}, "Q", q) for label, q in (
                              ("0", 0.0), ("-Qabs", -D["Qabs"]), ("-Qabs/2", -0.5 * D["Qabs"]), ("0", 0.0),
                              ("Qinj/2", 0.5 * D["Qinj"]), ("Qinj", D["Qinj"]), ("0", 0.0))]) for level in powers]
                        if name == "qstep" else
                        [([], {**off, pset: Prated}, None, None,
                          [(f"P {p:g}", {pset: p * Prated}, "P", p * Prated) for p in (1.0, 0.8, 0.6, 0.4, 0.2)])])
                for tags, settings, voltage, level, targets in runs:
                    steps = [{"condition": condition, "mode": "step", "set": setting, "hold": hold or self.RESPONSE_S,
                              **({"voltage": voltage} if voltage is not None else {}),
                              "check": {"y": y, "x": "v", "table": [[0.0], [expected]], "kinds": ["steady state"]}}
                             for condition, setting, y, expected in targets]
                    emit(name, tags, settings, steps, level, {"voltage": voltage} if voltage is not None else {}, values, note)

            elif name == "fstep":
                # 2800.2 5.9.3, Table 16 / Figure 10: +0.3 Hz, back, -0.3 Hz, back in 0.01 s, each held
                # t_pause (default 10 s, the table's example). The standard injects the steps into the
                # controls (option a); here the source frequency steps, so the measurement is included.
                steps = [{"condition": label, "mode": "step", "frequency_Hz": fN + df, "transition_s": 0.01,
                          "hold": hold or 10.0, "check": {"y": "P", "x": "f", "kinds": []}}
                         for label, df in (("+0.3 Hz", 0.3), ("back", 0.0), ("-0.3 Hz", -0.3), ("back", 0.0))]
                for level in powers:
                    emit(name, [], {**off, **defaults, **power(level)}, steps, level, {}, values, note)

            elif spec.get("governor"):
                # RfG LFSM-O, LFSM-U, FSM: governor dead band fDb (Hz), droop fDroop, range fRange (pu of
                # Pmax); frequency steps in 0.01 s, each held to steady state. Expected P: the set point
                # minus the droop response outside the dead band, limited to +-fRange and to [Pmin, Prated].
                g, t = S["governor"][spec["governor"]], S["activation"]
                db, droop, span = g["fDb"] * scale, g["fDroop"], g["fRange"]
                for level in powers:
                    p0 = level * Prated
                    knots = np.array(sorted({fN + sign * (db + offset) for sign in (-1.0, 1.0) for offset in (
                        0.0, span * droop * fN, (Prated - p0) / Prated * droop * fN, (p0 - Pmin) / Prated * droop * fN)
                        if offset >= 0}))
                    curve = np.clip(p0 - np.sign(knots - fN) * Prated * np.clip(
                        (np.abs(knots - fN) - db) / fN / droop, 0.0, span), Pmin, Prated)
                    check = {"y": "P", "x": "f", "table": [knots.tolist(), curve.tolist()], "delay": t["t1"],
                             **({"within": t["t2"]} if name == "fsm" else {}),
                             "kinds": ["steady state", "initial delay", *(["response time"] if name == "fsm" else [])]}
                    steps = [{"condition": f"{fN + offset * scale:.4g} Hz", "mode": "step",
                              "frequency_Hz": fN + offset * scale, "transition_s": 0.01, "hold": hold or 40.0,
                              "check": check} for offset in spec["steps"]]
                    emit(name, [], {**off, **named(g), **power(level)}, steps, level,
                         {"deadband_Hz": db, "droop": droop, "range": span}, values, note)

            elif name in ("pramp", "pod"):
                # pramp (EIFS 3 kap. 19 §): Pset from Prated to 0.5 Prated, 90 % within 60 s, then steady.
                # pod (Art. 53(2)(c)(ii)): 1 -> 0.6 Prated, judged on damping; with the PSS and, when Kpss is
                # declared, without it (the comparison of Art. 53(2)(b) is left to the reader).
                low = 0.5 if name == "pramp" else 0.6
                check = ({"y": "P", "x": "v", "table": [[0.0], [low * Prated]], "within": 60.0,
                          "kinds": ["steady state", "response time"]} if name == "pramp" else {"y": "P", "x": "v", "kinds": []})
                steps = [{"condition": "1.0", "mode": "step", "hold": hold or 10.0,
                          "check": {**check, "table": [[0.0], [Prated]]} if name == "pramp" else check},
                         {"condition": f"{low:g}", "mode": "step", "set": {pset: low * Prated},
                          "hold": hold or (90.0 if name == "pramp" else 10.0), "check": check}]
                variants = ([("pss", {}), ("nopss", {declared["kpss"]: 0.0})]
                            if name == "pod" and "kpss" in declared else [(None, {})])
                for tag, extra in variants:
                    emit(name, [tag] if tag else [], {**off, **defaults, pset: Prated, **extra}, steps, None, {}, values, note)

            elif name == "avrstep":
                # EIFS 4 kap. 3-5 §, no load (Pset 0, the test source behind 1000 pu): Vset 0.95 -> 1.05.
                mva = D["Srated"] / 1e6
                t90 = float(np.interp(mva, [50.0, 100.0], [1.0, 0.8]))
                vset = declared["vset"]
                steps = [{"condition": "0.95", "mode": "step", "hold": hold or 5.0, "check": {"y": "v", "x": "v", "kinds": []}},
                         {"condition": "1.05", "mode": "step", "set": {vset: 1.05}, "hold": hold or 5.0,
                          "check": {"y": "v", "x": "v", "within": t90, "overshoot": 0.15, "settle": (2.0, 0.05),
                                    "kinds": ["response time", "overshoot", "oscillation"]}}]
                emit(name, [], {**off, **defaults, vset: 0.95, **({pset: 0.0} if pset else {})}, steps, None,
                     {"t90_s": t90}, values,
                     note or ("the netlist's own source: not at no load" if D["source"] else ""))

            else:  # freqwatt_over, freqwatt_under (5.15.2, 5.15.3): ramps at the category's ROCOF
                over = name == "freqwatt_over"
                for char in values.get("char") or ["1", "2"]:
                    c = S["freqwatt"][char][category]
                    db, k, tr = (c["fwDbOF"], c["fwKOF"], c["fwTr"]) if over else (c["fwDbUF"], c["fwKUF"], c["fwTr"])
                    fsmall = self.PSMALL * fN * k
                    for level in powers:
                        p0 = (level if level is not None else 1.0) * Prated
                        if over:
                            f1 = fN + db
                            table = [[f1, f1 + max(p0 - Pmin, 0) * fN * k / Prated], [p0, min(p0, Pmin)]]
                            points = [("h", f1 - af, None), ("i", f1 + af, None), ("j", f1 + fsmall, tr), ("k", fH, None),
                                      ("l", fH - fsmall, tr), ("m", f1 + af, None), ("n", f1 - af, None), ("o", fN, None)]
                        else:
                            f2 = fN - db
                            table = [[f2 - (Prated - p0) * fN * k / Prated, f2], [Prated, p0]]
                            points = [("g", f2 + af, None), ("h", f2 - af, None), ("i", f2 - fsmall, tr), ("j", fL, None),
                                      ("k", fL + fsmall, tr), ("l", f2 - af, None), ("m", f2 + af, None), ("n", fN, None)]
                        steps = [{"condition": label, "mode": "step", "frequency_Hz": frequency, "hold": hold or 4 * tr,
                                  "check": {"y": "P", "x": "f", "table": table, "tr": small,
                                            "kinds": ["steady state", *(["response time"] if small else [])]}}
                                 for label, frequency, small in points]
                        emit(name, [f"char{char}"], {**off, **named({**c, "fwOn": 1}), **power(level)}, steps, level,
                             {"char": char}, values, note)

        notImplemented += [{"test": key, "reason": reason} for key, reason in S.get("notTestable", {}).items()]
        self._plan = {
            "standard": self.standardName, "declaration": D, "cases": cases, "notImplemented": notImplemented,
            "toolSettings": {key: getattr(self, key) for key in (
                "PRE_S", "HOLD_S", "RAMP_S", "STEP_S", "RMS_STEP_S", "CURRENT_KEPT", "RESTORE_S", "PHASE_RESTORE_S",
                "CESSATION", "OSCILLATION", "SLOW", "OPERATING_POINT", "RESPONSE_S", "PSMALL")},
        }
        return self._plan

    def run(self, cases: list[dict[str, Any]] | None = None,
            progress: Callable[[dict[str, Any], dict[str, Any]], None] | None = None) -> list[dict[str, Any]]:
        """Simulate the cases (default: all of the plan) one by one and judge each one.

        All cases share the bench netlist; only numbers differ (parameter values, the source and
        set-value tables), so the model is compiled once and reused. Stops at ``System.stopRequest``
        (``self.stopped``); ``progress(case, result)`` is called after each case.
        """
        cases = self.plan()["cases"] if cases is None else cases
        results, self.stopped = [], False
        table = lambda xs, ys: setattr(reference := (lambda t: float(np.interp(t, xs, ys))), "knots",
                                       lambda: (xs, ys)) or reference  # the integrator reads the table
        with warnings.catch_warnings():  # build warnings of the netlist were shown when it was loaded
            warnings.simplefilter("ignore")
            for case in cases:
                if System.stopRequest.is_set():
                    break
                duration, step = case["duration_s"], case["step_s"]
                source = {key: np.asarray(item, dtype=float) for key, item in case["source"].items()}
                time_s = source["time_s"]
                p = self.bench.defaultParameters({**self.overrides, **case["settings"],
                                                  "validationTime_s": duration, "outputStep_s": step})
                simulation, error = None, None
                try:
                    system = self.bench(p)
                    for symbol, column in zip(system.devices[self.sourceName].uref, ("A", "w", "ph")):
                        system.setReference(str(symbol), table(time_s, source[column]))
                    # References of the EUT that read a set value changing during the run.
                    varying = [name for name in source if name not in ("time_s", "A", "w", "ph")]
                    env = {**_FUNCTIONS, **{str(name).lower(): item for name, item in p.items()}}
                    for symbol, code, names in self.drivers:
                        if names & set(varying):
                            system.setReference(symbol, table(time_s, np.array([float(np.real(eval(code, {
                                **env, **{name.lower(): source[name][k] for name in varying}}))) for k in range(time_s.size)])))
                    point = system.initialize(0.0, ResidualTolerance=p["residualTolerance"])
                    breakpoints = time_s[(time_s > 0) & (time_s < duration)]
                    grid = np.unique(np.r_[np.arange(0.0, duration, step), duration, breakpoints])
                    if case["model"] == "rms":
                        simulation = system.simulateRMS(grid, InitialState=point["state"], Breakpoints_s=breakpoints)
                    else:
                        simulation = system.simulate(grid, InitialState=point["state"], Breakpoints_s=breakpoints,
                                                     saveSnapshot=False)
                    if simulation["time_s"][-1] < duration - step and not System.stopRequest.is_set():
                        error = f"the solver stopped at t = {simulation['time_s'][-1]:g} s"
                except Exception as exception:  # a solver failure counts as loss of stability
                    error = f"{type(exception).__name__}: {exception}"
                if System.stopRequest.is_set():
                    break
                result = self.evaluate(case, simulation, error)
                results.append(result)
                if progress is not None:
                    progress(case, result)
        self.stopped = System.stopRequest.is_set()
        return results

    def evaluate(self, case: dict[str, Any], simulation: dict[str, Any] | None, error: str | None = None) -> dict[str, Any]:
        """Judge one case on one-cycle averages of |v|, P, Q, |i| at the terminal (EUT base).

        Returns ``{case, passed, criteria: [{name, clause, passed, measured, limit, unit, window,
        note}], pre, signals}``; ``signals`` are decimated one-cycle averages for the plots.
        """
        spec = self.standard["tests"][case["test"]]
        clause, family, mra = spec["criteria"], spec["family"], self.standard["mra"]
        toolCriteria = self.standard.get("toolCriteria", True)  # returns to operating point, positively damped
        criteria: list[dict[str, Any]] = []
        if simulation is None or error:
            criteria.append({"name": "simulation", "clause": clause, "passed": False, "measured": None,
                             "limit": None, "unit": "", "window": None, "note": error or "no result"})
            return {"case": case["id"], "passed": False, "criteria": criteria, "pre": {}, "signals": {}, "error": error}
        t = np.asarray(simulation["time_s"], dtype=float)
        probes, scale = simulation["signals"]["probes"], self.sbase / self.declaration["Srated"]
        dt = case.get("step_s", self.STEP_S)
        tu = np.arange(0.0, t[-1], dt)
        v, P, Q = (np.interp(tu, t, np.asarray(probes[key], dtype=float)) * factor
                   for key, factor in (("ct_v", 1.0), ("ct_p", scale), ("ct_q", scale)))
        i, ip = np.hypot(P, Q) / np.maximum(v, 1e-3), P / np.maximum(v, 1e-3)
        cycle = 1.0 / self.frequency
        n = max(1, int(round(cycle / dt)))
        avg = lambda x: np.convolve(x, np.ones(n) / n)[:len(x)]  # one-cycle moving average
        va, Pa, Qa, ia, ipa = avg(v), avg(P), avg(Q), avg(i), avg(ip)
        t1 = case["segments"][0]["start_s"]
        pre = (tu >= t1 - 0.1) & (tu < t1)
        v0, P0, Q0, i0, ip0 = (float(x[pre].mean()) for x in (v, P, Q, i, ip))

        def oscillation(x: np.ndarray, start: float, stop: float, slow: bool) -> float | None:
            """sqrt(2) * std in [start, stop) after removing the one-cycle mean (slow: a straight line)."""
            m = (tu >= start) & (tu < stop)
            if m.sum() < max(2 * n, 3):
                return None
            y = x[m] - (np.polyval(np.polyfit(tu[m], x[m], 1), tu[m]) if slow else avg(x)[m])
            return float(np.sqrt(2) * np.std(y))

        low = min(segment["voltage"] for segment in case["segments"]) < 1.0  # an undervoltage test
        fraction, limit_s, restoreClause = self.standard.get(
            "restore", (self.CURRENT_KEPT, self.RESTORE_S, "IEEE 1547-2018 6.4.2.7"))
        VL, VH = self.standard["continuous"]["VL"], self.standard["continuous"]["VH"]
        previous = None  # steady output of the previous step
        worst = (0.0, 0.0, None)  # steps: largest |i| and slow P oscillation at the end of a step, and the step
        for segment in case["segments"]:
            start, stop, mode, label = segment["start_s"], segment["end_s"], segment["mode"], segment["condition"]
            begin = start + segment["transition_s"]  # the stimulus is complete (frequency ramps)
            inside = (tu >= begin + 2 * cycle) & (tu < stop)  # after the first two cycles
            if mode == "mandatory" and inside.any():
                ratio = float(ia[inside].min() / i0) if i0 > 1e-6 else np.nan
                criteria.append({"name": "current kept", "clause": clause, "passed": bool(ratio >= self.CURRENT_KEPT),
                                 "measured": ratio, "limit": self.CURRENT_KEPT, "unit": "of pre-disturbance |i|",
                                 "window": [begin, stop], "note": f"condition {label}, mandatory operation"})
                # Positively damped during mandatory operation: small at the end of the condition, or
                # at most half of the amplitude early in the condition.
                for title, x, span, slow, floor in ((("|i|", i, 0.1, False, self.OSCILLATION),
                                                     ("slow P", Pa, 0.5, True, self.SLOW)) if toolCriteria else ()):
                    early = oscillation(x, begin + 0.05, min(begin + 0.05 + span, stop), slow)
                    late = oscillation(x, max(stop - span, begin + 0.05), stop, slow)
                    if late is not None:
                        criteria.append({
                            "name": "positively damped", "clause": clause,
                            "passed": bool(late < floor or (early is not None and late < 0.5 * early)),
                            "measured": late, "limit": floor, "unit": "pu",
                            "window": [max(stop - span, begin + 0.05), stop],
                            "note": f"condition {label}: oscillation of {title} at its end"
                                    + (f" (early: {early:.3g} pu)" if early is not None else "")})
            elif mode == "cessation" and inside.any():
                peak = float(ia[inside].max())
                criteria.append({"name": "momentary cessation", "clause": clause, "passed": bool(peak <= self.CESSATION),
                                 "measured": peak, "limit": self.CESSATION, "unit": "pu current",
                                 "window": [start, stop], "note": f"condition {label}: the EUT ceases to energize"})
            elif segment["restore"] and ip0 >= 0.05:
                # Restore output: from the voltage back in the continuous region for good (widened to the
                # pre-disturbance terminal voltage, which is behind the source impedance), active current
                # >= 80 % of its pre-disturbance value for good, within 0.4 s.
                window = np.flatnonzero((tu >= start) & (tu < stop))
                if not window.size:
                    continue
                outside = (va < min(VL, v0 - 0.02)) if low else (va > max(VH, v0 + 0.02))
                out = window[outside[window]]
                tv = tu[out[-1]] + dt if out.size else start
                bad = window[(tu[window] >= tv) & (ipa[window] < fraction * ip0)]
                restore = (np.inf if out.size and out[-1] == window[-1] else
                           np.inf if bad.size and bad[-1] == window[-1] else
                           float(tu[bad[-1]] + dt - tv) if bad.size else 0.0)
                criteria.append({"name": "restore output", "clause": restoreClause,
                                 "passed": bool(restore <= limit_s), "measured": restore,
                                 "limit": limit_s, "unit": "s", "window": [float(tv), stop],
                                 "note": f"active current back to {100 * fraction:g} % of pre-disturbance"})
            elif mode == "phase" and ip0 >= 0.05:
                # 5.5.6.4: apparent current back above 80 % of the pre-disturbance active current within 0.5 s.
                window = np.flatnonzero((tu >= start) & (tu < stop))
                if not window.size:
                    continue
                bad = window[ia[window] < self.CURRENT_KEPT * ip0]
                restore = (np.inf if bad.size and bad[-1] == window[-1] else
                           float(tu[bad[-1]] + dt - start) if bad.size else 0.0)
                criteria.append({"name": "current restored", "clause": clause,
                                 "passed": bool(restore <= self.PHASE_RESTORE_S), "measured": restore,
                                 "limit": self.PHASE_RESTORE_S, "unit": "s", "window": [start, stop],
                                 "note": f"condition {label} ({segment['phase_deg']:g} deg): |i| back to 80 % of "
                                         "the pre-disturbance active current"})
            elif mode == "step" and segment["check"]:
                check = segment["check"]
                y = {"P": Pa, "Q": Qa, "v": va}[check["y"]]
                ending = (tu >= stop - max(0.1 * (stop - begin), 2 * cycle)) & (tu < stop)
                if not ending.any():
                    continue
                final = float(y[ending].mean())
                fast = oscillation(i, stop - 0.1, stop, False) if case["model"] == "emt" else 0.0
                slow = oscillation(Pa, max(stop - 0.5, begin), stop, True)
                if (fast or 0.0) / self.OSCILLATION + (slow or 0.0) / self.SLOW > worst[0] / self.OSCILLATION + worst[1] / self.SLOW:
                    worst = (fast or 0.0, slow or 0.0, label)
                X = {"v": float(va[ending].mean()), "P": float(Pa[ending].mean()), "f": segment["frequency_Hz"]}[check["x"]]
                aY, aX = 1.5 * mra[check["y"]], 1.5 * mra[check["x"] if check["x"] != "P" else "P"]
                xs, ys = (np.asarray(item, dtype=float) for item in check.get("table", ([0.0], [0.0])))
                # The step response is judged against the expected curve at the measured input (its
                # steady values before and after the step), else against the measured steady output.
                expected = float(np.interp(X, xs, ys)) if "table" in check else final
                if "table" in check:
                    # Eq. (1) of 4.2: the measured output against the curve shifted by the input and output accuracy.
                    lo = min(np.interp(X - aX, xs, ys), np.interp(X + aX, xs, ys)) - aY
                    hi = max(np.interp(X - aX, xs, ys), np.interp(X + aX, xs, ys)) + aY
                    criteria.append({"name": "steady state", "clause": f"{clause}, 4.2 Eq. (1)",
                                     "passed": bool(lo <= final <= hi), "measured": final, "limit": [float(lo), float(hi)],
                                     "unit": f"pu {check['y']}", "window": [float(tu[ending][0]), stop],
                                     "note": f"step {label}: {check['x']} = {X:.4g}"})
                if "limit" in check:
                    criteria.append({"name": "limit", "clause": clause, "passed": bool(final <= check["limit"] + aY),
                                     "measured": final, "limit": check["limit"] + aY, "unit": "pu P",
                                     "window": [float(tu[ending][0]), stop],
                                     "note": f"step {label}: P at most the limit {check['limit']:.3g} + 1.5 MRA"})
                if "maxabs" in check:
                    at = begin + check["at"]
                    if at < stop:
                        reading = float(np.interp(at, tu, y))
                        criteria.append({"name": "VRef response", "clause": clause,
                                         "passed": bool(abs(reading) < check["maxabs"]), "measured": reading,
                                         "limit": check["maxabs"], "unit": "pu |Q|", "window": [at, at],
                                         "note": f"step {label}: Q at Tref = {check['at']:g} s below 10 % of Q4 / Q1"})
                if previous is not None and (check.get("tr") or {"within", "delay", "overshoot", "settle"} & check.keys()) \
                        and abs(expected - previous) > 1e-3:  # every step that changes the output
                    target = previous + 0.9 * (expected - previous)
                    after = (tu >= begin) & (tu < stop)
                    if check.get("tr"):
                        # Q(Tr) / P(Tr) against 90 % of the step (Eq. (1) with Tr as the input).
                        tr = check["tr"]
                        window = (tu >= begin + tr * (1 - 1.5 * mra["time"]) - dt) & (tu <= begin + tr * (1 + 1.5 * mra["time"]) + dt)
                        if window.any() and begin + tr < stop:
                            low_, high_ = float(y[window].min()), float(y[window].max())
                            passed = high_ >= target - aY and low_ <= target + aY
                            criteria.append({"name": "response time", "clause": f"{clause}, 4.2 Eq. (1)",
                                             "passed": bool(passed), "measured": float(np.interp(begin + tr, tu, y)),
                                             "limit": [target - aY, target + aY], "unit": f"pu {check['y']} at Tr",
                                             "window": [begin, begin + tr],
                                             "note": f"step {label}: 90 % of the step at Tr = {tr:g} s"})
                    elif "within" in check:
                        reached = np.flatnonzero(after & (np.sign(expected - previous) * (y - target) >= 0))
                        took = float(tu[reached[0]] - begin) if reached.size else np.inf
                        criteria.append({"name": "response time", "clause": clause,
                                         "passed": bool(took <= check["within"]), "measured": took,
                                         "limit": check["within"], "unit": "s", "window": [begin, begin + min(took, stop - begin)],
                                         "note": f"step {label}: 90 % of the step reached"})
                    sign, change = np.sign(expected - previous), abs(final - previous)
                    if "delay" in check:
                        # Initial delay: until 10 % of the expected change (RfG Figure 6, t1).
                        reached = np.flatnonzero(after & (sign * (y - previous - 0.1 * (expected - previous)) >= 0))
                        took = float(tu[reached[0]] - begin) if reached.size else np.inf
                        criteria.append({"name": "initial delay", "clause": clause, "passed": bool(took <= check["delay"]),
                                         "measured": took, "limit": check["delay"], "unit": "s",
                                         "window": [begin, begin + min(took, stop - begin)],
                                         "note": f"step {label}: 10 % of the expected change reached"})
                    if "overshoot" in check and change > 1e-6 and after.any():
                        peak = float(np.max(sign * (y[after] - final))) / change
                        criteria.append({"name": "overshoot", "clause": clause, "passed": bool(peak <= check["overshoot"]),
                                         "measured": peak, "limit": check["overshoot"], "unit": "of the change",
                                         "window": [begin, stop], "note": f"step {label}: beyond the final value"})
                    if "settle" in check and change > 1e-6:
                        delay, band = check["settle"]
                        late = (tu >= begin + delay) & (tu < stop)
                        if late.any():
                            spread = float(np.max(np.abs(y[late] - final))) / change
                            criteria.append({"name": "oscillation", "clause": clause, "passed": bool(spread <= band),
                                             "measured": spread, "limit": band, "unit": "of the change",
                                             "window": [begin + delay, stop],
                                             "note": f"step {label}: within +-{100 * band:g} % of the change after {delay:g} s"})
                previous = expected

        end = tu[-1]
        if toolCriteria and family == "steps":
            criteria.append({"name": "positively damped", "clause": clause,
                             "passed": bool(worst[0] < self.OSCILLATION and worst[1] < self.SLOW),
                             "measured": worst[0], "limit": self.OSCILLATION, "unit": "pu", "window": None,
                             "note": f"largest oscillation at the end of a step (step {worst[2]}): |i|; "
                                     f"slow P {worst[1]:.3g} pu (limit {self.SLOW:g})"})
        elif toolCriteria:
            dP, dv = abs(float(Pa[-1]) - P0), abs(float(va[-1]) - v0)
            criteria.append({"name": "returns to operating point", "clause": clause,
                             "passed": bool(dP <= self.OPERATING_POINT[0] and dv <= self.OPERATING_POINT[1]),
                             "measured": dP, "limit": self.OPERATING_POINT[0], "unit": "pu |dP|", "window": [end, end],
                             "note": f"synchronism kept; |dv| = {dv:.3g} pu (limit {self.OPERATING_POINT[1]:g})"})
            fast = oscillation(i, end - 0.1, end + dt, False) if case["model"] == "emt" else 0.0
            slow = oscillation(Pa, end - 0.5, end + dt, True)
            criteria.append({"name": "positively damped", "clause": clause,
                             "passed": bool((fast or 0.0) < self.OSCILLATION and (slow or 0.0) < self.SLOW),
                             "measured": fast, "limit": self.OSCILLATION, "unit": "pu", "window": [end - 0.5, end],
                             "note": f"end of the run: |i| oscillation; slow P oscillation {slow or 0.0:.3g} pu "
                                     f"(limit {self.SLOW:g})"})
        if family == "frequency":
            limit = self.standard["rocof"][self.declaration["category"]]
            criteria.append({"name": "ROCOF", "clause": self.standard["rocofClause"],
                             "passed": bool(case["rocof_Hz_s"] >= limit), "measured": case["rocof_Hz_s"],
                             "limit": limit, "unit": "Hz/s", "window": None,
                             "note": "ROCOF of the applied frequency ramps"})
        device = next((signals for key, signals in simulation["signals"].get("devices", {}).items()
                       if key.lower().endswith(f"-{self.eutIndex}")), {})
        tripName = next((key for key in device if key.lower() == self.declaration["tripSignal"].lower()), None)
        if tripName is not None:
            trip = np.asarray(device[tripName], dtype=float)
            tripped = np.flatnonzero(trip > 0.5)
            criteria.append({"name": "no trip", "clause": clause, "passed": not tripped.size,
                             "measured": float(t[tripped[0]]) if tripped.size else None, "limit": None, "unit": "s",
                             "window": None, "note": f"trip signal {tripName} of the device"})
        else:
            # Trip proxy (the device has no protection model). A condition counts once it has held for
            # its clearing time (m samples: a window sum of the cumulative count, O(n)); measured: the
            # time of the trip.
            # Equipment protection (see ITRIP): the one-cycle average of |i| above Itrip for ttrip.
            itrip, ttrip = self.declaration["Itrip"], self.declaration["ttrip_s"]
            m = max(1, int(np.ceil(ttrip / dt)))
            count = np.r_[0, np.cumsum(ia > itrip)]
            held = np.flatnonzero(count[m:] - count[:-m] == m) + m - 1
            at = float(tu[held[0]]) if held.size else None
            criteria.append({"name": "no trip", "clause": "IEEE 2800-2022 9.4, F.4", "passed": at is None,
                             "measured": at, "limit": None, "unit": "s",
                             "window": [at - ttrip - cycle, at] if at is not None else None,
                             "note": f"trip proxy, equipment protection: one-cycle average of |i| above {itrip:.3g} pu"
                                     + (f" for {ttrip:.3g} s" if ttrip else "")
                                     + f" (largest {float(ia.max()):.3g} pu)"})
            # Frequency trip (default settings), except in the frequency tests, which disable it: the
            # terminal frequency from the angle of the terminal against the source node, and the source's
            # own frequency and phase.
            settings = self.standard.get("frequencyTrip")
            if settings and family != "frequency" and "ct_a" in probes and "ct_as" in probes:
                # VP is relative to the reference bus, the test source: undefined (NaN) or noise while the
                # source or the terminal is near 0 V. The angle only advances between samples where both
                # are above 30 % voltage (the measurement is blocked otherwise and picks up again without
                # a jump, as a relay that resynchronizes); each increment is wrapped to (-pi, pi].
                source = case["source"]
                raw = np.asarray(probes["ct_a"], dtype=float) - np.asarray(probes["ct_as"], dtype=float)
                measured = (np.isfinite(raw) & (np.asarray(probes["ct_v"], dtype=float) > 0.3)
                            & (np.interp(t, source["time_s"], source["A"]) > 0.3))
                step = np.diff(np.where(measured, raw, 0.0))
                step = np.where(measured[1:] & measured[:-1], (step + np.pi) % (2 * np.pi) - np.pi, 0.0)
                angle = np.r_[0.0, np.cumsum(step)]
                theta = np.interp(tu, t, angle) + np.interp(tu, source["time_s"], source["ph"])
                f = avg(self.frequency * np.interp(tu, source["time_s"], source["w"])
                        + np.gradient(theta, tu) / (2 * np.pi))
                f[:n] = self.frequency  # the one-cycle average is not filled yet
                fscale = self.frequency / self.standard.get("nominal_Hz", 60.0)
                first = None
                # 1547-2018 6.5.1: the frequency trip acts only while the voltage is above 30 % of nominal.
                energized = va > 0.3
                for name, sign, level, clearing in settings:
                    m = max(1, int(np.ceil(clearing / dt)))
                    count = np.r_[0, np.cumsum((sign * (f - level * fscale) > 0) & energized)]
                    held = np.flatnonzero(count[m:] - count[:-m] == m) + m - 1  # empty when m > the run
                    if held.size and (first is None or tu[held[0]] < first[0]):
                        first = (float(tu[held[0]]), name, level * fscale, clearing)
                criteria.append({
                    "name": "no trip", "clause": self.standard["frequencyTripClause"], "passed": first is None,
                    "measured": first[0] if first else None, "limit": None, "unit": "s",
                    "window": [first[0] - first[3], first[0]] if first else None,
                    "note": (f"trip proxy, frequency trip {first[1]} ({first[2]:.4g} Hz, {first[3]:g} s)" if first else
                             "trip proxy, frequency trip at the default settings")
                            + (f": terminal frequency {float(f[energized].min()):.4g} to {float(f[energized].max()):.4g} Hz"
                               " while above 30 % voltage" if energized.any() else ": the voltage is never above 30 %")})
        k = max(1, tu.size // 2000)
        return {
            "case": case["id"], "passed": all(item["passed"] for item in criteria), "criteria": criteria,
            "pre": {"v": v0, "P": P0, "Q": Q0, "i": i0},
            "signals": {key: np.ascontiguousarray(x[::k]) for key, x in
                        (("time_s", tu), ("v", va), ("P", Pa), ("Q", Qa), ("i", ia))},
            "error": None,
        }

    def report(self, results: list[dict[str, Any]], directory: Path | str) -> dict[str, Any]:
        """Write ``<system>-compliance.json`` and ``.csv`` to ``directory``; return the result descriptor."""
        plan = self.plan()
        cases = {case["id"]: case for case in plan["cases"]}
        descriptor = {
            **plan,
            "summary": {"passed": sum(result["passed"] for result in results),
                        "failed": sum(not result["passed"] for result in results),
                        "notRun": len(plan["cases"]) - len(results),
                        "notImplemented": len(plan["notImplemented"]), "stopped": self.stopped},
            "results": results,
        }
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        stem = directory / f"{self.systemClass.__name__}-compliance"
        files = [stem.with_suffix(".json"), stem.with_suffix(".csv")]
        descriptor["files"] = [str(file) for file in files]
        files[0].write_bytes(orjson.dumps(descriptor, option=orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_INDENT_2))
        with files[1].open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["case", "test", "scr", "power", "model", "criterion", "clause",
                             "passed", "measured", "limit", "unit", "window", "note"])
            for result in results:
                case = cases.get(result["case"], {})
                for item in result["criteria"]:
                    writer.writerow([result["case"], case.get("test"), case.get("scr"), case.get("power"),
                                     case.get("model"), item["name"], item["clause"], item["passed"],
                                     item["measured"], item["limit"], item["unit"], item["window"], item["note"]])
        return descriptor

    def _sourceWaveforms(self, case: dict[str, Any]) -> dict[str, np.ndarray]:
        """PWL knots of the test source (``A`` pu, ``w`` pu, ``ph`` rad) and of the set values that
        change during the run, on one time grid: each segment starts with its transition."""
        names = sorted({name for segment in case["segments"] for name in segment["set"]})
        columns = {"A": [1.0], "w": [1.0], "ph": [0.0], **{name: [case["settings"][name]] for name in names}}
        times = [0.0]
        for segment in case["segments"]:
            new = {"A": segment["voltage"], "w": segment["frequency_Hz"] / self.frequency,
                   "ph": np.radians(segment["phase_deg"]),
                   **{name: segment["set"].get(name, columns[name][-1]) for name in names}}
            times += [segment["start_s"], segment["start_s"] + segment["transition_s"]]
            for key, column in columns.items():
                column += [column[-1], new[key]]
        times.append(case["duration_s"])
        for column in columns.values():
            column.append(column[-1])
        return {"time_s": np.asarray(times), **{key: np.asarray(column, dtype=float) for key, column in columns.items()}}
