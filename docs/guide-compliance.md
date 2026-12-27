---
title: Compliance tests
label: guide-compliance
---

CodeSim can run the type tests of a grid code on a device model. Two kinds of cards in the netlist name the standard, the device and the tests; CodeSim then generates the test cases, simulates them and judges each one as passed or failed.

<video src="figures/tutorial-compliance.mp4" poster="figures/tutorial-compliance-poster.png" controls playsinline width="100%"></video>

Video: test the converter, find why it fails, and test it again (1 min 8 s). English narration with Chinese and English subtitles.

:::{list-table}
:header-rows: 1

* - Standard
  - Name on the card
  - Device
  - `category=`
* - IEEE Std 1547.1-2020
  - `ieee1547.1` or `ieee1547.1-2020`
  - distributed energy resource (DER)
  - `I`, `II`, `III` (required)
* - IEEE Std 2800.2-2026
  - `ieee2800.2` or `ieee2800.2-2026`
  - inverter-based resource (IBR) unit
  - `NOAUX` (default), or `AUX` if auxiliary equipment limits ride-through
* - Regulation (EU) 2016/631 (RfG), with the Swedish parameters of EIFS 2018:2
  - `rfg` or `rfg2016`
  - synchronous power-generating module
  - `SPGM-B`, `SPGM-C`, `SPGM-D` (required)
:::

:::{note}
The results are simulations of a balanced model. They help to develop a device and find problems early; they are not a certification. [Limits](#guide-ct-limits) lists what is not covered.
:::

(guide-ct-netlist)=
## Set up the netlist

This is the test setup of the built-in example [IEEE1547_NL__GFM_A_C_LC.cir](../systems/IEEE1547_NL__GFM_A_C_LC.cir):

```spice
.param SCR=5 rho=0.25 Pset=1 Vref=1.1

* Device under test
Xeut pcc 0 GFM_A_C_LC Pref={Pset} Vref={Vref} wref=1 Imax=1.4

* Grid, used as the test source
Lgrid pcc grid {1/(SCR*sqrt(1+rho^2))} R={rho/(SCR*sqrt(1+rho^2))}
Xgrid grid 0 Infbus Aref=1

.compliance ieee1547.1-2020 eut=Xeut terminal=pcc category=II normal=B source=Xgrid
+ Srated=5meg Prated=1 Pmin=0.2 Imax=1.5
.ctest lvrt power=1,0.3
.ctest hvrt profile=separate power=1
.ctest pcrt
```

- `.compliance` appears once. It gives the standard, the device under test and its ratings.
- Each `.ctest` selects one test. Without any `.ctest` card, all tests of the standard for that category are run.
- Ordinary simulations ignore both cards.

The test source sets voltage, frequency and phase angle. Choose one of two:

- **Generated source.** Leave out `source=`. CodeSim connects an ideal source to `terminal` through an impedance given by `scr` and `xr`, and runs every case once per value of `scr`. The netlist should then contain no grid of its own.
- **Your own grid.** `source=Xgrid` names an `Infbus` of the netlist. CodeSim replaces its voltage, frequency and phase references; the rest of the network stays as written, and `scr` and `xr` are not used.

(guide-ct-params)=
### Connect the set values

The tests also change set values of the device, such as its active power. They do this through `.param` names with a fixed meaning, which you connect to the parameters or references of the device (`Pref={Pset}` above). CodeSim sets only names that the netlist declares. If a test needs a name that is missing, the test is listed as **not implemented**, not as failed.

:::{list-table}
:header-rows: 1

* - `.param` name
  - Meaning
  - Needed by
* - `Pset`
  - active power, pu
  - `wattvar`, `qcap`, `pstep`, `lfsmo`, `lfsmu`, `fsm`, `pramp`, `pod`; the power levels of all other tests
* - `Qset`
  - reactive power, pu, positive for injection
  - `q`, `qcap`, `qstep`
* - `PFset`
  - power factor, negative for absorption
  - `pf`; optional for `smallstep`
* - `Plimit`
  - active power limit, pu
  - `limitp`
* - `vvOn`, `vvVref`, `vvV1`…`vvV4`, `vvQ1`…`vvQ4`; `vvTr`
  - volt-var: on/off, curve; response time
  - `voltvar`, `voltvar_vref` (also `vvVrefOn`, `vvTref`)
* - `vwOn`, `vwV1`, `vwP1`, `vwV2`, `vwP2`; `vwTr`
  - volt-watt: on/off, curve; response time
  - `voltwatt`
* - `wvOn`, `wvP1`…`wvP3`, `wvQ1`…`wvQ3`
  - watt-var: on/off, curve
  - `wattvar`
* - `fwOn`, `fwDbOF`, `fwKOF`, `fwDbUF`, `fwKUF`; `fwTr`
  - frequency droop: on/off, dead band (Hz) and droop (pu) above and below nominal; response time
  - `freqwatt_over`, `freqwatt_under`
* - `fDb`, `fDroop`, `fRange`
  - governor: dead band (Hz), droop (pu), range (pu)
  - `lfsmo`, `lfsmu`, `fsm`
* - `Vset`, `Kpss`
  - voltage set point; gain of the power system stabilizer (PSS)
  - `avrstep`; `pod` without the PSS (optional)
:::

`wattvar`, `qcap`, `qstep`, `pstep`, `pramp`, `pod` and `avrstep` change a set value during the run. This only works if the name drives a **reference** of the device, not a parameter.

(guide-ct-run)=
## Run the tests

**In VS Code**, load the system, open **Signals** and select the **Compliance** tab. It lists the generated cases and the tests that are not implemented.

- **Run all** or **Run selected** starts the cases; **Stop** ends the run and keeps the finished ones.
- Select a case to see its test signal, the criteria with measured value and limit, and the waveforms of $|v|$, $P$, $Q$ and $|i|$.
- The cases are updated when you save the netlist with changed cards, or with **Refresh**.

**From Python:**

```python
from codesimpy.core import Compliance
from codesimpy.systems import IEEE1547_NL__GFM_A_C_LC

compliance = Compliance(IEEE1547_NL__GFM_A_C_LC)
plan = compliance.plan()
print([case["id"] for case in plan["cases"]])
print(plan["notImplemented"])

cases = [case for case in plan["cases"] if case["test"] in ("lvrt", "pcrt")]
results = compliance.run(cases)          # without an argument: every case
for result in results:
    print(result["case"], "passed" if result["passed"] else "failed")

compliance.report(results, "reports")    # writes a .json and a .csv file
```

`Compliance(system, {"SCR": 3})` runs the tests with other `.param` values. For your own `.cir` file, load the class as in [Run it from Python](#guide-run-python).

Built-in examples: `IEEE1547_NL__GFM_A_C_LC`, `IEEE1547_NL__GFM_D_L_L` and `IEEE1547_NL__GFL_C_F_L` for IEEE 1547.1, and `RFG_NL__SG_TG_PSS` for RfG. The RfG tests `lfrt` and `hfrt` simulate 30 minutes each, so select individual cases there first.

(guide-ct-tests)=
## Tests

### IEEE Std 1547.1-2020

:::{list-table}
:header-rows: 1

* - Test
  - Clause
  - Content
* - `lvrt`, `hvrt`
  - 5.4.4, 5.4.7
  - low- and high-voltage ride-through, with the table of the category
* - `pcrt`
  - 5.5.6
  - phase-angle change of +20° and −20°
* - `lfrt`, `hfrt`
  - 5.5.3, 5.5.4
  - low- and high-frequency ride-through
* - `rocof`
  - 5.5.5
  - frequency ramps at 0.5, 2 or 3 Hz/s (category I, II, III)
* - `limitp`
  - 5.13
  - active power limit of 66 %, 33 % and 0 %
* - `pf`, `q`
  - 5.14.3, 5.14.8
  - constant power factor, constant reactive power
* - `voltvar`, `voltvar_vref`
  - 5.14.4, 5.14.5
  - volt-var; volt-var with autonomous reference voltage
* - `wattvar`, `voltwatt`
  - 5.14.7, 5.14.9
  - watt-var, volt-watt
* - `freqwatt_over`, `freqwatt_under`
  - 5.15.2, 5.15.3
  - frequency droop above and below nominal
:::

Frequencies of the standard are for 60 Hz and are scaled to the frequency of the netlist.

### IEEE Std 2800.2-2026

:::{list-table}
:header-rows: 1

* - Test
  - Clause
  - Content
* - `lvrt`, `hvrt`
  - 5.11.3
  - one run per voltage level of Table 18; `hvrt` only at the largest `scr`
* - `consecutive`
  - 5.11.8
  - two voltage dips, 20 cycles apart
* - `pcrt`
  - 5.11.7
  - phase-angle change of +25° and −25°
* - `smallstep`
  - 5.11.6
  - voltage steps of ±5 %
* - `qcap`, `qstep`
  - 5.6, 5.7
  - reactive power capability; reactive power steps
* - `pstep`
  - 5.8
  - active power steps from 100 % to 20 %
* - `fstep`, `pfr`
  - 5.9
  - frequency response: steps of ±0.3 Hz; ramps of 5 Hz/s
* - `lfrt`, `hfrt`
  - 5.13
  - low- and high-frequency ride-through, 10 minutes
:::

### RfG

:::{list-table}
:header-rows: 1

* - Test
  - Article
  - Types
  - Content
* - `frt`
  - 14(3), 16(3)
  - B, C, D
  - fault ride-through along the lower voltage limit
* - `recovery`
  - 17(3)
  - B, C, D
  - active power recovery after a 0.1 s fault
* - `lfsmo`, `lfsmu`
  - 13(2), 15(2)(c)
  - `lfsmo`: B, C, D; `lfsmu`: C, D
  - limited frequency sensitive mode, over- and underfrequency
* - `fsm`
  - 15(2)(d)
  - C, D
  - frequency sensitive mode
* - `pramp`
  - 15(2)(a)
  - C, D
  - active power set point from 100 % to 50 %
* - `pod`
  - 19(2)(b)(v)
  - D
  - power oscillation damping, with and without the PSS
* - `avrstep`
  - 17(2)(b)
  - B, C, D
  - step of the voltage set point; at no load only with the generated source
* - `rocof`
  - 13(1)(b)
  - B, C, D
  - frequency ramps at 2 Hz/s
* - `lfrt`, `hfrt`
  - 13(1)(a)
  - B, C, D
  - 30 minutes at 47.5 Hz and at 51.5 Hz
* - `vrange`
  - 16(2)(a)
  - D
  - 1.10 pu for 60 s
:::

(guide-ct-criteria)=
## How a case is judged

The criteria use one-cycle averages of $|v|$, $P$, $Q$ and $|i|$ at the terminal, in per unit of `Srated`. A case passes if all its criteria pass. If the solver fails or stops early, the case fails.

:::{list-table}
:header-rows: 1

* - Criterion
  - Passed if
* - no trip
  - the device's trip signal stays at or below 0.5. Without such a signal, $|i|$ must not stay above `itrip` for `ttrip`; for IEEE 1547.1, the terminal frequency must also not reach the default trip settings of IEEE 1547-2018 Table 18 (not applied in the frequency tests)
* - current kept
  - $|i|$ stays at or above 80 % of its value before the disturbance, where the standard requires mandatory operation
* - momentary cessation
  - $|i|$ is at most 0.1 pu, where the standard requires cessation
* - restore output
  - active current is back to 80 % within 0.4 s (IEEE 1547.1), or to 95 % within 5 s (RfG `recovery`)
* - current restored
  - $|i|$ is back to 80 % of the active current within 0.5 s after a phase change (IEEE 1547.1)
* - steady state, limit
  - the output at the end of a step is on the expected curve, or below the limit, within 1.5 times the measurement accuracy
* - response time, initial delay
  - the output has made 90 % (response) or 10 % (delay) of its change in the time allowed
* - returns to operating point
  - at the end, $P$ is within 0.05 pu and $|v|$ within 0.02 pu of the start (IEEE 2800.2, RfG)
* - positively damped
  - oscillations are below 0.02 pu in $|i|$ and 0.05 pu in $P$, or decaying during a voltage dip (IEEE 2800.2, RfG)
:::

The two last criteria and their thresholds are choices of CodeSim, not of the standards. `voltvar_vref` and `avrstep` have further criteria of their own, shown with the results.

(guide-ct-reference)=
## Settings

### `.compliance`

:::{list-table}
:header-rows: 1

* - Key
  - Meaning
  - Default
* - `eut`
  - the `X` card of the device under test
  - required
* - `terminal`
  - node at which the device is tested and measured
  - required
* - `category`
  - see the first table
  - see the first table
* - `normal`
  - normal performance category `A` or `B` (IEEE 1547.1)
  - `B`
* - `Srated`
  - rated apparent power, VA; base of the per-unit values below
  - `sbase`
* - `Prated`, `Pmin`
  - rated and minimum active power, pu
  - 1, 0.2
* - `Qinj`, `Qabs`
  - reactive power capability, injection and absorption, pu
  - 0.44, 0.44
* - `Imax`
  - maximum current, pu
  - 1.5
* - `source`
  - an `Infbus` of the netlist used as the test source
  - generated source
* - `scr`, `xr`
  - short-circuit ratios (a list, `3,20`) and X/R of the generated source
  - 3, 3
* - `itrip`, `ttrip`
  - current (pu) and time (s) above which the device counts as tripped
  - `Imax`, 0
* - `trip`
  - output signal of the device used as its trip signal
  - `trip`
:::

### `.ctest`

:::{list-table}
:header-rows: 1

* - Key
  - Meaning
  - Default
* - `power`
  - active power levels, pu of `Prated`
  - those of the test
* - `conditions`
  - rows of the ride-through table, e.g. `B,C,D` (IEEE 1547.1) or `0,25,50` (IEEE 2800.2)
  - those of the category
* - `profile`
  - `staircase`: all conditions in one run; `separate`: one run per condition
  - `staircase` for IEEE 1547.1, `separate` for the others
* - `repeat`
  - repetitions of the staircase or of the frequency ramps in one run
  - 1
* - `hold`
  - duration in s of each step, or of the time after a voltage disturbance; shortens long tests
  - depends on the test
* - `model`
  - `emt` or `rms`
  - `rms` for most slow tests, otherwise `emt`
* - `char`
  - characteristics of `voltvar`, `voltwatt`, `wattvar`, `freqwatt_*`
  - all
* - `vref`, `tref`
  - reference voltages of `voltvar`, pu; time constants of `voltvar_vref`, s
  - 1, 1.05, 0.95; 300, 5000
* - `pf`, `q`, `limit`
  - set values of `pf` and `smallstep`, of `q`, and of `limitp`
  - those of the standard
:::

(guide-ct-limits)=
## Limits

- Only balanced tests are run, because the network model is balanced. Phase-to-phase and other asymmetric faults are left out.
- By default, some waiting times are shorter than in the standard: after a voltage disturbance, the voltage is held at nominal for 2 s instead of 120 s (IEEE 1547.1). Use `hold` to change this.
- IEEE 1547.1: the trip tests and tests that need hardware, such as harmonics or islanding, are not included.
- IEEE 2800.2: current injection during faults (5.11.5), power quality (5.14), protection (5.15), plant controller (5.17) and frequency scan (5.18) are not included.
- RfG: only synchronous modules. Reactive power capability, island operation, house load, black start, frequency restoration and the frequency range of the PSS are not included.
- The accuracies used for the tolerance bands are 1 % for voltage, 10 mHz for frequency, 5 % for $P$ and $Q$ and 1 % for time, for all three standards.
