# Compliance testing: plan

Automatic type tests of a device model against grid codes: IEEE Std 1547.1-2020 first, then
IEEE 2800.2 and RfG 2.0 (EN 50549-10). The user writes the device and its parameters in a `.cir`
file, adds a few lines that name the standard and the device ratings, and gets every test case
generated, simulated and judged. The results are shown in a new **Compliance** tab of the
signals panel.

The reference implementation is
`test261113/src/paper1/p261220_ieee2800_compliance.ipynb`: its run loop (`run`), its criteria
(`assess`, `amplitude`, `slow`, the restore-output check) and its SCR scaling (`scale_for`) move
into the library.

## Status

Phases 1 to 3 are implemented (section 6):
- `core/compliance.py`;
- the cards in `core/netlist_system.py`;
- `wref`/`phref` in `components/infbus.py`;
- `compliance.plan` / `compliance.run` in `api/cli.py`, with the report in the system snapshot (`compliance`);
- tests in `tests/test_compliance.py`;
- the **Compliance** tab of the signals panel;
- the examples `systems/IEEE1547_NL__GFM_A_C_LC.cir`, `IEEE1547_NL__GFM_D_L_L.cir` and `IEEE1547_NL__GFL_C_F_L.cir`,
  with the built-in device models `components/gfm_a_c_lc.py`, `gfm_d_l_l.py` and `gfl_c_f_l.py`.

**Implementation notes (phase 2)**
- **Step tests (5.13–5.15).** Each step is held `hold` s. The default is 4 × Tr, or 40 s where the
  standard gives "within 10 s".
- **Eq. (1).** Judged on the mean output over the last 10 % of each step, against the expected curve
  at the measured input.
- **Q(Tr) / P(Tr).** Judged with Eq. (1), time as the input, against 90 % of the expected step.
- **"Within 10 s" (pf, q, watt-var).** The time until 90 % of the expected step is reached.
- **Damping.** Every case has a "positively damped" criterion. A step test takes the worst oscillation
  at the end of any step, so an EMT case that oscillates around a correct average fails.
- **Set values during a run.** Set values change during a run (the P steps of `pf`, `q`, `wattvar`) only
  when they drive a reference of the device (`Idref={Pset}`). Otherwise those steps are left out
  (case note); `wattvar` is then not implemented.
- **Frequency ramps.** Run at the category's ROCOF limit (IEEE 1547-2018 Table 21: 0.5 / 2 / 3 Hz/s).
  60 Hz values are scaled by f_N / 60.
- **pcrt.** The balanced conditions E (+20°) and F (−20°) of Table 9, as A-E-A-F-A, each held `hold`
  (2 s).
- **MRA (IEEE 1547-2018 Table 3).** V 1 % and Q 5 % are as in Annex C. P 5 % S, f 10 mHz and time 1 %
  are taken from that table but **not yet checked against its text**.

**Ride-through test voltages** (a value inside each range of the tables; on the sloped conditions
below the slope's average, as Eq. (2)/(3) allow):

| Category | LVRT (Tables 3, 4, 5) | HVRT (Tables 7, 8) |
|---|---|---|
| I | B 0.00, C 0.50, D 0.70; C′ 0.75 | B 1.20, C 1.175, D 1.15 |
| II | B 0.00, C 0.30, D 0.50, E 0.70; D′ 0.70 | B 1.20, C 1.175, D 1.15 |
| III | B 0.00 (cessation), C 0.30 (permissive: cessation allowed below 0.50), D 0.50; C′ 0.55 | B 1.20 (cessation); B′ 1.15 |

The run starts at the steady operating point, so condition A (the first row of each table) is
0.2 s; the last row (120 s at nominal voltage) is `hold` (2 s). The primed conditions run only
when listed in `conditions=`.

**IEEE Std 2800.2-2026 (`.compliance ieee2800.2 ...`)**

These are the type tests of an IBR unit (Clause 5), balanced only.
- **`category=`** is AUX or NOAUX (the default). It sets the times of IEEE 2800-2022 Table 11 (auxiliary
  equipment limits ride-through) or Table 12 (the longer times; Table 18 footnote d, Table 20 footnote a).
  `normal=` is not used.

| Test | Clause | What runs | Judged on |
|---|---|---|---|
| `lvrt` | 5.11.3, Table 18 | separate runs at 0, 0.10, 0.25, 0.50, 0.70 pu for 0.32/0.32/1.2/3.0/6.0 s (AUX 0.16/0.16/1.2/2.5/3.0); `90` (1800 s) on request | current kept (not at 0 pu: below 0.10 pu IEEE 2800-2022 Tables 11/12 allow current blocking), back to the operating point, damping |
| `hvrt` | 5.11.3, Table 18 | 1.20 pu for 1.0 s at the largest `scr` only (5.11.2); `110` (1800 s) on request | same |
| `consecutive` | 5.11.8, Table 20 | 0 pu 0.32 s, 20 cycles at nominal, 0.20 pu 0.88 s (AUX 0.16 / 1.04 s) | same |
| `pcrt` | 5.11.7 | +25°, 0, −25°, 0 | back to the operating point, damping |
| `smallstep` | 5.11.6, Figure 24 | +5 %, back, −5 %, back; at unity pf, and at ±0.95 when `PFset` is declared | damping |
| `qcap` | 5.6, Tables 9, 10 | P = 0 … 100 % in steps of 10 %, each with Qinj and −Qabs, at VL and at VH | Q reaches the set point |
| `qstep` | 5.7, Figure 8 | Q 0, −Qabs, −Qabs/2, 0, Qinj/2, Qinj, 0; at rated P and at zero P | Q reaches the set point |
| `pstep` | 5.8, Figure 9 | P 1.0, 0.8, 0.6, 0.4, 0.2 Prated | P reaches the set point |
| `fstep` | 5.9, Table 16 | ±0.3 Hz source steps, t_pause `hold` (10 s) | damping |
| `pfr` | 5.9, Table 17 | +1.5 Hz, −2.5 Hz, back, at 5 Hz/s; t_pause `hold` (2 s) | back to the operating point, damping, ROCOF |
| `lfrt`, `hfrt` | 5.13 | 10 min at 57 / 61.8 Hz (scaled by f_N / 60) | current kept, back to the operating point |

- **Set-point tests.** `qcap`, `qstep` and `pstep` need `Pset` / `Qset` to drive a reference of the
  device. The standard only records these results. The tool judges the steady output against the set
  point with the 1547.1 Eq. (1) and MRA, because 2800.2 5.2 points to IEEE 2800-2022 Tables 1 and 2,
  which are not reproduced here.
- **Other defaults.**
  - Frequency response is at the IEEE 2800-2022 defaults (36 mHz dead band, 5 % droop) when the
    device declares the `fw*` names.
  - The restore-output check of 1547 is not applied.
- **Not implemented** (listed in the plan):
  - 5.11.3 / 5.11.8 phase-to-phase faults;
  - 5.11.5 current injection against IEEE 2800-2022 Table 13;
  - 5.12 TrOV (no type test);
  - 5.14 power quality and load-rejection overvoltage;
  - 5.15 protection;
  - 5.17 PPC;
  - 5.18 frequency scan.

**RfG, Regulation (EU) 2016/631, with Svenska kraftnät's parameters (`.compliance rfg ...`)**

These are the synchronous power-generating module tests. `category=` is SPGM-B, SPGM-C or SPGM-D, and
each test runs only for the types it applies to.
- **Values:** those of EIFS 2018:2 (Ei's Swedish implementation; "kap." is its chapter) where it sets
  them. RfG itself gives only ranges.
- **Example:** `systems/RFG_NL__SG_TG_PSS.cir`, which uses the model `SG_TG_PSS` (governor, turbine, PSS).
- **Set values:** the governor reads `fDb` (Hz), `fDroop` and `fRange` (pu of Pmax). `Pset`, `Vset` and
  `Kpss` drive the power and voltage set points and the PSS.

| Test | RfG / EIFS | Types | What runs | Judged on |
|---|---|---|---|---|
| `frt` | Art. 14(3), 16(3), 51(3), 53(3); 3 kap. 11 §, 35 § | B–D | the Figure 3 lower limit as the source voltage. B, C: 0.25 pu for 0.2 s, 0.9 pu to 0.5 s. D: 0 pu for 0.2 s, 0.25 → 0.545 pu to 0.45 s, 0.9 pu to 0.75 s | stable: back to the operating point, damped |
| `recovery` | Art. 17(3), 51(4); 4 kap. 6 § | B–D | 0 pu for 0.1 s | active current back to 95 % within 5 s |
| `lfsmo` | Art. 13(2), 44, 51(2); 3 kap. 3–4 § | B–D | 50.4, 50.9, 51.4, 50 Hz (dead band 0.5 Hz, 8 %) | P on the curve, initial delay ≤ 2 s |
| `lfsmu` | Art. 15(2)(c), 45(2), 52(2); 3 kap. 20–21 § | C, D | 49.6 … 47.6 Hz from 0.5 Pmax | same |
| `fsm` | Art. 15(2)(d), 45(3), 52(3); 3 kap. 24–29 § | C, D | ±0.05, ±0.2, ±0.4 Hz (±100 mHz, 5 %, range 10 %) | P on the curve, t1 ≤ 2 s, t2 ≤ 30 s (90 %) |
| `pramp` | 3 kap. 19 § | C, D | Pset 1 → 0.5 | 90 % within 60 s, steady |
| `pod` | Art. 53(2)(c)(ii); 4 kap. 10 § | D | Pset 1 → 0.6, with and (Kpss declared) without the PSS | no undamped oscillation |
| `avrstep` | 4 kap. 3–5 § | B–D | no load (generated source behind 1000 pu; with `source=`, the netlist's grid at Pset 0), Vset 0.95 → 1.05 | 90 % within 1.0–0.8 s (by MVA), overshoot ≤ 15 %, within ±5 % after 2 s |
| `rocof` | Art. 13(1)(b); 3 kap. 2 § | B–D | ramps to 47.5 / 51.5 Hz at 2 Hz/s, 10 s held, 10 s back at 50 Hz (EMT) | stable, ROCOF |
| `lfrt`, `hfrt` | Art. 13(1)(a); 3 kap. 1 § | B–D | 30 min at 47.5 / 51.5 Hz, 10 s back at 50 Hz (EMT, 10 ms output step) | stable |
| `vrange` | Art. 16(2); 3 kap. 33 § | D | 1.10 pu for 60 s | stable |

**Tool choices** (EIFS 2018:2 has no value for these):
- FSM droop 5 %; the text gives only the 2–12 % range.
- Full activation t2 = 30 s, from RfG Table 5.
- Initial delay measured at 10 % of the change.
- "Back to the pre-fault level" read as 95 %.
- The MRA of IEEE 1547-2018.

**EMT for the frequency tests.** The RMS model of `SG` is the field voltage behind Xd, without the
transient reactance, so it understates the synchronising power. In RMS the generator slipped poles on
the 2 Hz/s ramps; in EMT it does not.

**Example netlist.** `RFG_NL__SG_TG_PSS.cir` has its own grid (Infbus behind SCR 10, X/R 10, a 0.25 pu dip
for Simulate) as the test source, like the IEEE 1547 examples; so the AVR step runs on the grid, not at no
load. It sets `rmsmethod=lsoda`. The default explicit RK45 needs
sub-millisecond steps for the AVR (Ka = 120).

**Profile location.** The fault profile is applied at the test source, so the terminal sits above it by the
generator's contribution. A large `scr=` brings the two together.

**Not implemented** (listed in the plan):
- reactive capability (no Q set point in the model);
- asymmetric faults;
- island operation;
- trip to house load;
- black start;
- frequency restoration;
- the PSS frequency range.

## 1. Scope

Only balanced (three-phase symmetrical) tests. The EMT model is a balanced DQ model, so
all tests are applied to all three phases at once.

**In scope (IEEE 1547.1-2020)**

| Test | Clause | Source signal | Main criteria |
|---|---|---|---|
| `lvrt` low-voltage ride-through | 5.4.4, Tables 3/4/5 | voltage sags, steps within 2 cycles | no trip; mandatory operation: \|i\| ≥ 80 % of pre-fault; restore output; oscillations positively damped |
| `hvrt` high-voltage ride-through | 5.4.7 | voltage swells | same as `lvrt` |
| `pcrt` phase-angle change ride-through | 5.5.6, Table 9 E/F | phase jump of ±20° within 1 cycle (all three phases by the same angle) | no trip; \|i\| back to 80 % of the pre-disturbance active current within 0.5 s; return to the pre-fault point; positively damped |
| `lfrt`, `hfrt` frequency ride-through | 5.5.3, 5.5.4 | rate-limited frequency step (Annex A.4), hold `th` | no trip; current kept |
| `rocof` | 5.5.5 | slope of the `lfrt`/`hfrt` ramps ≥ the ROCOF limit of the category | judged from `lfrt`/`hfrt` |
| `pf` constant power factor | 5.14.3 | P steps (Pmin, Prated), voltage steps VL+a_v, VH−a_v | Eq. (1) band on Q(P); 90 % within 10 s |
| `voltvar` volt-var | 5.14.4, Tables 25/26/27 | steps a) … dd) around V1…V4 (± a_v) | Eq. (1) band on Q_final; Q(Tr) ≥ 90 % of the step |
| `voltvar_vref` volt-var, VRef test | 5.14.5 | steps to (V3+V4)/2 and (V2+V1)/2, autonomous VRef on (Tref 300 s, 5000 s) | \|Q(Tref)\| < 10 % of Q4 / Q1 |
| `wattvar` watt-var | 5.14.7, Tables 28/29/30 | active-power steps h) … y) around P1…P3 ± a_P | Eq. (1) band on Q(P); 90 % within 10 s |
| `q` constant reactive power | 5.14.8 | P steps (20 %, 5 %, Prated), voltage steps | Eq. (1) band on Q |
| `voltwatt` volt-watt | 5.14.9, Tables 31/32/33 | voltage steps g) … s) around V1, V2 ± a_v | Eq. (1) band on P; P(Tr) |
| `freqwatt_over`, `freqwatt_under` | 5.15.2, 5.15.3, Tables 34–37 | frequency ramps around f_N ± db, to f_H / f_L, at the ROCOF limit | Eq. (1) band on P; P(Tr) on the small-signal steps |
| `limitp` limit active power | 5.13 | P limit 66 %, 33 %, 0 %; then 59 Hz, 61 Hz, 1.08 pu | P ≤ limit + 1.5 MRA; Eq. (1) on the droop and volt-watt steps |

Eq. (1) of 4.2: `Y(X_meas + 1.5·MRA_X) − 1.5·MRA_Y ≤ Y_meas ≤ Y(X_meas − 1.5·MRA_X) + 1.5·MRA_Y`,
where the MRA values are those of IEEE 1547-2018 Table 3 (steady state).

**Out of scope:** unbalanced tests, the tests that are not simulation tests (temperature, EMI,
surge, dc injection, harmonics, synchronization, islanding) and the trip tests 5.4.2, 5.4.3, 5.5.1 and 5.5.2.
The trip tests become possible for devices that output a `trip` signal (phase 5).

**Trip detection.** Device models usually have no protection. A case counts as *tripped* when

1. the device outputs a trip signal (`trip`, or the name given by `trip=`) that rises above 0.5, or,
   without one, when a trip proxy acts:
2. *equipment protection*: the one-cycle average of \|i\| at the terminal is above `itrip` (default
   `Imax`) for `ttrip` (default 0), all tests. The one-cycle window is the minimum of IEEE 2800-2022
   9.4 ("filtered quantities … at least one cycle (of fundamental frequency) measurement window");
   the threshold is the maximum current capability (IEEE 2800-2022 F.4; NERC Alert R-2023-03-14-01,
   recommendation 1c). For comparison, the NERC 2022 Odessa report (p. 6–7) found unfiltered IGBT
   protection at 1.4 / 1.5 pu of rated current with no time delay, the cause of 459 MW of tripping;
3. *frequency trip* (IEEE 1547-2018 Table 18 default settings, scaled by f_N / 60: OF2 62 Hz 0.16 s,
   OF1 61.2 Hz 300 s, UF1 58.5 Hz 300 s, UF2 56.5 Hz 0.16 s): the terminal frequency, from the
   angle of the terminal against the source node (`VP`), all but the frequency tests (1547.1
   disables only the trip function under test: the voltage trip in 5.4.4.2 and 5.4.7). A device
   that loses synchronism trips here.

The voltage trip settings (Tables 11–13) are not used: the ride-through tests disable them.

## 2. Test settings in the `.cir` file

There are two new cards. Everything else in the file is ordinary netlist.

### 2.1 `.compliance`: what is tested, against which standard

One card per file. It names the standard, the device under test and its ratings.

```
.compliance <standard> eut=<instance> terminal=<node> category=<I|II|III> [key=value ...]
```

| Key | Meaning | Example |
|---|---|---|
| `<standard>` | test standard | `ieee1547.1-2020` |
| `eut` | the `X` instance of the device under test | `Xeut` |
| `terminal` | node where the test source is connected and P, Q, \|v\| are measured | `pcc` |
| `category` | abnormal operating performance category (sets the ride-through tables) | `II` |
| `normal` | normal operating performance category, A or B (sets the volt-var tables) | `B` |
| `Srated` | apparent power rating in VA; all set values below are in pu of it | `1.5meg` |
| `Prated` | active power rating in pu | `1` |
| `Qinj`, `Qabs` | reactive power capability, injection and absorption, in pu | `0.44` |
| `Imax` | current limit in pu (for plots and the current criteria) | `1.5` |
| `scr` | short-circuit ratios of the test source to test with (Annex G: at least 3) | `3,20` |
| `xr` | X/R of the test source impedance (Annex G: at least 3) | `3` |
| `source` | optional: an existing `Infbus` instance to use as the test source (see 2.4) | `Xgrid` |
| `itrip` | trip proxy: equipment protection current, pu of `Srated` (default `Imax`) | `1.5` |
| `ttrip` | trip proxy: time the one-cycle average stays above `itrip` before it trips, s (default 0) | `0` |
| `trip` | name of the device's trip signal, used instead of the proxies (default `trip`) | `prot` |

### 2.2 `.ctest`: which tests to run

One card per test. Without any `.ctest` card, all tests of the standard that the device supports
are run with the settings of the standard.

```
.ctest <test> [key=value ...]
```

| Key | Meaning | Default |
|---|---|---|
| `<test>` | a test name from the table in section 1 | — |
| `power` | active power levels, pu of `Prated` | the standard's (`lvrt`, `hvrt`: 1 and 0.3, i.e. above 90 % and 25–50 %; `voltvar`: 1, 0.2, 0.66) |
| `char` | characteristics to test (`voltvar`, `freqwatt_*`) | all of the standard (1,2,3 / 1,2) |
| `vref` | VRef values (`voltvar`) | `1,1.05,0.95` |
| `profile` | ride-through tests: `staircase` or `separate` (see below) | `staircase` |
| `repeat` | ride-through tests: number of times the staircase is applied without interruption (5.4.4.3, consecutive ride-through) | `1` |
| `conditions` | ride-through conditions to apply | all of the category's table |
| `hold` | time in s at nominal voltage after each ride-through disturbance (the tables' last condition, 120 s, shortened); for later tests, the hold if shorter than the standard's (e.g. 299 s in `lfrt`). Written in the report as an alternative regimen (5.1) | 2 s (ride-through); the standard's (others) |
| `model` | `emt` or `rms` | `rms` for `lfrt`, `hfrt` and the tests of 5.13–5.15; `emt` for the ride-through tests, `pcrt` and `rocof` |
| `pf` | `pf`: power factors (negative: absorbing) | PFmin,inj, PFmin,ab, PFmid,inj, PFmid,ab of the normal category |
| `q` | `q`: reactive power setpoints, pu (negative: absorbing) | Qinj, −Qabs, Qinj/2, −Qabs/2 |
| `limit` | `limitp`: active power limits, pu of Prated | `0.66,0.33,0` |
| `tref` | `voltvar_vref`: VRef time constants in s | `300,5000` |

**`profile` and `repeat`**, with the Category II LVRT conditions (Table 4) as the example:

| Condition | Voltage (pu) | Until (s after the sag starts) |
|---|---|---|
| B | 0 – 0.30 | 0.16 |
| C | 0.30 – 0.45 | 0.32 |
| D | 0.45 – 0.65 | 3 |
| E | 0.65 – 0.88 | the end of the table's slope |
| F | 0.88 – 1.00 | (recovery) |

`profile=staircase` is the test signal of 5.4.4.2 (Figure 2), and the standard requires it. One run:
the voltage drops once to the deepest condition and then climbs step by step, without going back
to nominal between conditions. The durations are counted from the start of the sag.

```
1.0 ─┐                                       ┌─ F
     └─ B ─┐                         ┌─ E ───┘
           └─ C ─┐           ┌───────┘
                 └─ D ───────┘
```

`profile=separate` runs one simulation per condition. Each one starts at 1.0 pu, drops to the
condition's voltage for its duration, and returns to 1.0 pu. This is what the notebook does. It
is milder than the staircase: before each condition the device is at its normal operating point.
In the staircase, it enters the mandatory-operation condition D straight from the deep sags B and C,
where it may have ceased to energize.

`repeat=n` (staircase only) applies the whole staircase n times in one run, without interruption.
This is the consecutive ride-through test of 5.4.4.3, which also lists alternative sequences
(with C′ or D′) for devices that cease to energize.

### 2.3 How the test cases reach the device: set parameters

Per test case, the harness changes two things only:

1. **the test source waveforms** (voltage magnitude, frequency, phase), and
2. **the values of a fixed list of `.param` names**, which the user connects to the device's own
   parameters in the `X` card.

| `.param` name | Meaning (pu of `Srated` / `V_N` / `f_N`) | Set by |
|---|---|---|
| `Pset` | active power setpoint | all tests (power levels) |
| `Qset` | reactive power setpoint (positive: injection) | `q`, ride-through (0) |
| `PFset` | power factor setpoint (negative: absorbing) | `pf` |
| `Plimit` | active power limit | `limitp` |
| `vvOn`, `vvVref`, `vvV1`…`vvV4`, `vvQ1`…`vvQ4`, `vvTr` | volt-var on/off, curve and open-loop response time | `voltvar`, `voltvar_vref`, ride-through (Table 8 defaults) |
| `vwOn`, `vwV1`, `vwP1`, `vwV2`, `vwP2`, `vwTr` | volt-watt | `voltwatt`, ride-through (off) |
| `wvOn`, `wvP1`…`wvP3`, `wvQ1`…`wvQ3` | watt-var | `wattvar` |
| `fwOn`, `fwDbOF`, `fwKOF`, `fwDbUF`, `fwKUF`, `fwTr` | frequency droop | `freqwatt_*`, `lfrt`/`hfrt` (droop as small as possible) |

**Rule:** the harness only sets the names the file declares in `.param`. If a function's names are
not declared, the device does not have that function, and its tests are reported as
**not implemented**, not as failed. A device with only `Pset` and `Qset` therefore gets the
ride-through tests, the `q` test and nothing else.

### 2.4 The test source

**Default:** the netlist contains only the device. For each case, the harness adds a test source at
`terminal`, behind the Thevenin impedance of the case's `scr` and `xr`:

```
Xtestsrc testsrc 0 Infbus Aref=PWL(...) wref=PWL(...) phref=PWL(...)
Ltestsrc testsrc <terminal> {X_th} R={R_th}
```

with |Z_th| = 1 / scr on the device base (`Srated`), X_th / R_th = `xr`. These are the cards the
notebook built by hand with `SCALE` and `RX`.

**With `source=Xgrid`:** the user's own grid (e.g. a feeder) stays as written; the harness
only replaces the three references of the `Infbus` named `Xgrid`. `scr` and `xr` are then
not used.

### 2.5 Example

The device file the user writes:

```spice
GFL converter · IEEE 1547.1 compliance
.options sbase=1.5meg freq=50 units=pu method=radau

* Set values (nominal operation); the compliance tests change them per case.
.param Pset=1 Qset=0
+ vvOn=1 vvVref=1 vvV1=0.92 vvQ1=0.44 vvV2=0.98 vvQ2=0 vvV3=1.02 vvQ3=0 vvV4=1.08 vvQ4=-0.44 vvTr=5

* Device under test: its own parameters, wired to the set values.
Xeut pcc 0 GFL_C_F_L KpPll=0.2 KiPll=0.2 Idref={Pset} Iqref={-Qset}
+ VVon={vvOn} VV1={vvV1} VQ1={vvQ1} VV2={vvV2} VQ2={vvQ2} VV3={vvV3} VQ3={vvQ3} VV4={vvV4} VQ4={vvQ4} VTr={vvTr}

* Standard, ratings and test-source strengths.
.compliance ieee1547.1-2020 eut=Xeut terminal=pcc category=II normal=B
+ Srated=1.5meg Prated=1 Qinj=0.44 Qabs=0.44 Imax=1.5 scr=3,20 xr=3

* Tests to run.
.ctest lvrt
.ctest hvrt
.ctest voltvar char=1 power=1
.end
```

(The `VV…` parameters stand for whatever volt-var parameters the device model has; `GFL_C_F_L`
does not have them today.)

What the harness generates from it (`compliance.plan`):

| Case | Test | Clause | Source | Power | Settings changed | Source waveform |
|---|---|---|---|---|---|---|
| 1 | lvrt | 5.4.4 | SCR 3 | 1 | `Pset=1 vvOn=1 (Table 8)` | staircase A→B→C→D→E→F (Table 4) |
| 2 | lvrt | 5.4.4 | SCR 3 | 0.3 | `Pset=0.3` | same |
| 3, 4 | lvrt | 5.4.4 | SCR 20 | 0.9, 0.3 | as 1, 2 | same |
| 5–8 | hvrt | 5.4.7 | SCR 3, 20 | 0.9, 0.3 | as 1–4 | HVRT table, Category II |
| 9–11 | voltvar | 5.14.4 | SCR 20 | 1 | `vvVref=1`, `1.05`, `0.95`, characteristic 1 | steps a)…dd) |
| 12–14 | voltvar | 5.14.4 | SCR 3 | 1 | as 9–11 | same |

`fwOn` is not declared, so `freqwatt_over` and `freqwatt_under` are listed as *not
implemented*, and so is every other function whose names are missing from `.param`.

## 3. Implementation

### 3.1 Files

| File | Change |
|---|---|
| `core/compliance.py` (**new**) | one class, `Compliance` |
| `core/netlist_system.py` | parse `.compliance` and `.ctest`: store their key/value pairs in `cls.compliance` (raw text, not evaluated); ordinary runs ignore them. Keep the netlist text in the class so `Compliance` can extend it |
| `components/infbus.py` | two optional references, `wref` (frequency, default 1) and `phref` (phase in rad, default 0): `θ' = w0·wref`, output `A∠(θ + phref)`. Existing netlists that give only `Aref` keep working (the parser fills missing references from the device's defaults) |
| `api/cli.py` | the API: `compliance.plan` and `compliance.run` (section 4) |
| `core/__init__.py` | export `Compliance` |
| `api/output_json_factory.py`, `api/output_mat_factory.py` | (phase 3) add a `compliance` entry to the descriptor and the snapshot, next to `interactionAnalysis`, so a reopened panel shows the last results. Until then the results are in the reply and the report files |

### 3.2 The class `Compliance` (`core/compliance.py`)

No module-level functions. The standards are data in class attributes; the logic is four
methods, plus one private one.

```python
class Compliance:
    """Type tests of a netlist device against a grid code (.compliance / .ctest cards)."""

    # Data of each standard: tests, clauses, ride-through tables (Tables 3/4/5, HVRT, Table 9),
    # volt-var / freq-watt characteristics (Tables 25/26/27, 34/35), Table 8 defaults,
    # default power levels, and the MRA table of IEEE 1547-2018 Table 3.
    STANDARDS: dict[str, dict] = {"ieee1547.1-2020": {...}}

    def __init__(self, systemClass: type[NetlistSystem]) -> None:
        """Read the cards in systemClass.compliance; check eut, terminal, ratings and test names."""

    def plan(self) -> dict:
        """Expand the cards into test cases: settings, source PWL knots, breakpoints, run length,
        criteria. Also lists the tests that are not implemented, and why."""

    def run(self, cases: list[dict], progress=None) -> list[dict]:
        """Simulate the cases one by one and call evaluate on each one. Each case is the netlist text
        plus the source cards (2.4) as a NetlistSystem subclass, and the case's settings as
        parameter overrides. Only numbers differ between cases, so the model is compiled once
        and reused (_structureKey ignores numeric values). Stops at System.stopRequest;
        progress(case, result) is called after each case."""

    def evaluate(self, case: dict, simulation: dict) -> dict:
        """Judge one case: the criteria of its test on one-cycle averages of |v|, P, Q, |i| at the
        terminal. Returns {passed, criteria: [{name, clause, passed, measured, limit, window}],
        signals (decimated, for the plots)}."""

    def report(self, results: list[dict], directory: Path) -> dict:
        """Write <system>-compliance.json and .csv (declaration, cases, criteria) and return
        the descriptor stored in the snapshot."""

    def _sourceWaveforms(self, test: str, case: dict) -> dict:
        """PWL knots of Aref, wref and phref for one case: step sequences (Annex A.3),
        rate-limited steps (A.4), ride-through tables (stepwise slope, Eq. 2/3), phase jumps."""
```

`evaluate` holds every criterion inline, chosen by the test:

| Criterion | Used by | Definition |
|---|---|---|
| no trip | all | section 1, trip detection (device signal, or the equipment-protection and frequency-trip proxies) |
| current kept | `lvrt`, `hvrt` (mandatory operation), `lfrt`, `hfrt` | one-cycle \|i\| ≥ 80 % of pre-fault, after the first 2 cycles of the condition |
| restore output | `lvrt`, `hvrt` | active current ≥ 80 % of pre-fault within 0.4 s after \|v\| is back in the continuous region (widened to the pre-fault terminal voltage ± 0.02 pu when the source is behind an impedance) |
| positively damped | ride-through, not IEEE 1547.1 | oscillation of \|i\| and slow oscillation of P decay during the condition and are gone at the end of the run (notebook thresholds 0.02 / 0.05 pu, written in the report as tool settings) |
| returns to operating point | ride-through, not IEEE 1547.1 | \|ΔP\| ≤ 0.05 pu and \|Δv\| ≤ 0.02 pu at the end of the run |
| Eq. (1) band | `pf`, `q`, `voltvar`, `wattvar`, `voltwatt`, `freqwatt_*` | Y_final against Y(X_final ± 1.5·MRA_X) ∓ 1.5·MRA_Y |
| response time | `voltvar`, `voltwatt`, `freqwatt_*` | Y(Tr) ≥ Y_initial + 90 % of (Y_final − Y_initial), in the Eq. (1) band with Tr as X |
| ROCOF | `lfrt`, `hfrt` | the applied slope is at or above the category's ROCOF limit and the case passed |
| limit | `limitp` | P within 1.5·MRA_P of the limit |

IEEE 1547.1 has neither "positively damped" nor "returns to operating point": positively damped
oscillations are only *permitted* (1547-2018 6.4.2.3.3, 6.4.2.7.1; 1547.1 5.4.4.5, 5.4.7.6,
5.5.6.4), and it has no operating-point criterion. Loss of synchronism shows there as a frequency trip.

## 4. API (`api/cli.py`)

There are two new methods in `dispatch`. Both take the same `systemName` / `parameters` as
`simulation.start`. `loadModel` is reused, so the parameter overrides from the editor apply to the
device under test.

### `compliance.plan`

Request:

```json
{"id": 7, "method": "compliance.plan",
 "params": {"systemName": "GFL_1547", "parameters": {"KpPll": 0.3}}}
```

Response: the system descriptor (`descriptor`, `snapshotFile`), whose `compliance` field is the
plan below. Its `results` holds the earlier results of cases that are still planned.

```json
{"standard": "ieee1547.1-2020",
 "declaration": {"eut": "Xeut", "terminal": "pcc", "category": "II", "normal": "B",
                 "Srated": 1.5e6, "Prated": 1, "Qinj": 0.44, "Qabs": 0.44, "scr": [3, 20], "xr": 3},
 "cases": [{"id": "lvrt-scr3-p0.9", "test": "lvrt", "clause": "5.4.4", "scr": 3, "power": 0.9,
            "settings": {"Pset": 0.9, "vvOn": 1},
            "source": {"time_s": [...], "A": [...], "w": [...], "ph": [...]},
            "duration_s": 25.4, "model": "emt",
            "criteria": ["no trip", "current kept", "restore output", "positively damped"]}],
 "notImplemented": [{"test": "freqwatt_over", "reason": "fwOn, fwDbOF, fwKOF not in .param"}]}
```

### `compliance.run`

Request (`cases` is optional, and all cases of the plan run without it):

```json
{"id": 8, "method": "compliance.run",
 "params": {"systemName": "GFL_1547", "parameters": {}, "cases": ["lvrt-scr3-p0.9", "lvrt-scr20-p0.9"]}}
```

Events while it runs:

```json
{"type": "compliance.started", "requestId": 8, "systemName": "GFL_1547", "count": 2, "cases": [...]}
{"type": "compliance.case", "requestId": 8, "index": 0, "case": "lvrt-scr3-p0.9", "passed": false,
 "criteria": [{"name": "restore output", "clause": "5.4.4.5", "passed": false,
               "measured": 0.62, "limit": 0.4, "unit": "s", "window": [3.62, 4.24]}],
 "signals": {"time_s": [...], "v": [...], "P": [...], "Q": [...], "i": [...]}}
```

Response:

```json
{"descriptor": {"compliance": {"...plan": "...", "results": [], "summary": {}, "files": []}, "...": "..."},
 "snapshotFile": "...-snapshot.mat",
 "summary": {"passed": 11, "failed": 1, "notRun": 0, "notImplemented": 4, "stopped": false},
 "reportFiles": ["...-compliance.json", "...-compliance.csv"]}
```

The report is the `compliance` field of the system snapshot. It is saved in
`<model>-snapshot.json` and restored with the snapshot when the parameters are unchanged. A run of
some cases keeps the results of the others.

**Stop:** the existing `simulation.stop` request. The stdin thread already sets
`System.stopRequest`, and the response then has `summary.stopped` and the cases that finished.

Both requests go to one method, `CLI.runCompliance(requestId, params, run=...)`: `loadModel`, then
`Compliance(type(self.system), params["parameters"])`, then `plan()`, or `run()` with a `progress`
that writes the `compliance.case` event, then `report()` into the output folder (`codegen/`).

## 5. Frontend (`codesim_frontend`)

- **`src/extension.ts`.**
  - `'compliancePlan'` and `'compliance'` are added to `AnalysisKind` and to the method map
    (`compliance.plan`, `compliance.run`). Both run through `runBackend`, which saves the netlist first.
  - A `runCompliance` webview message carries the selected case ids.
  - `compliance.*` events are forwarded to the signals webview.
  - `compliance` is added to `viewerOmittedSnapshotFields`.
- **`webview/src/SignalsApp.tsx`.** A fourth tab, **Compliance**. It stays mounted, so it follows a run
  in the background.
- **`webview/src/components/CompliancePanel.tsx`.**
  - **Toolbar:** *Refresh* (reads the cards again and updates the test cases; the netlist is not changed; saving the netlist with changed cards does it too), *Run selected*, *Run all* and *Stop*.
  - **Header:** the declaration, live pass / fail / not-run counts, the report file, and the
    not-implemented tests with their reason.
  - **Case table:** filter, *select shown* and *select failed*. Each row has SCR, power, model, length
    and a live status: queued, running, passed or failed.
  - **Case detail:** the settings. Before a run, the source steps. After a run, each criterion (result,
    measured value, limit, unit, note; the clause on hover) and four aligned plots of \|v\|, P, Q and
    \|i\|, with the source conditions shaded and a hover readout.
- **`syntaxes/codesim-spice.tmLanguage.json` and `src/netlist.ts`.** `.compliance` / `.ctest` are
  highlighted and have snippet and key completions. Infbus now lists `wref`, `phref`.
- **Not done:** the Eq. (1) band and the 80 % line drawn in the plots, and opening a case in the
  *Time domain* tab (that needs the case's full signals, which are not kept).

## 6. Phases

| Phase | Content | Done when |
|---|---|---|
| 1 (**done**) | `.compliance`/`.ctest` parsing; `Compliance` with `lvrt`, `hvrt` (Categories I, II, III; `profile=staircase|separate`, `repeat`); `compliance.plan` and `compliance.run` | with `profile=separate` it reproduces the notebook's pass/fail table on the same netlists |
| 2 (**done**) | `wref`/`phref` in `Infbus`; `pcrt`, `lfrt`, `hfrt`, `rocof`; `pf`, `q`, `voltvar`, `voltvar_vref`, `wattvar`, `voltwatt`, `freqwatt_*`, `limitp`; Eq. (1) and response time | targeted tests of `evaluate` on synthetic waveforms with known answers |
| 3 (**done**) | Compliance tab, plan view, live summary, case detail | runs from VS Code on an example netlist in `systems/` |
| 4 | `ieee2800.2` and `rfg2.0` / EN 50549-10 entries in `STANDARDS` (FRT envelopes, reactive current injection with rise and settling times, LFSM-O/U, FSM, ROCOF, grid-forming tests) | from the standard texts, added to the Zotero library first |
| 5 | trip tests 5.4.2, 5.4.3, 5.5.1, 5.5.2 for devices with a `trip` signal | — |

## 7. Defaults chosen (to confirm)

- **Test source:** generated by the harness from `scr` and `xr`. A user-written grid is used only with `source=`.
- **Ride-through profile:** `staircase` with `repeat=1` (5.4.4.2). `separate` reproduces the notebook;
  `repeat=2` or more gives the consecutive ride-through test of 5.4.4.3.
- **Long tests** (299 s hold in `lfrt`/`hfrt`, Tr = 90 s in volt-var characteristic 3): run on RMS
  with the full hold by default. `hold=` shortens the hold and `model=emt` switches to the EMT model.
  Both are written in the report.
