---
title: Netlist reference
label: guide-n-reference
---

## Standard SPICE

`*` comment lines, `;` and ` $ ` inline comments, `+` continuation; cards, names, nodes and parameters are case-insensitive; ground is `0` (`gnd`); suffixes `f p n u m k meg g t` with trailing unit letters ignored. A trailing `F` alone is *femto*, as in every SPICE: write `0.13u` or `0.13uF`, never `1.3e-7F`. Expressions go in `{...}` or `'...'`.

:::{list-table}
:header-rows: 1

* - Card
  - Meaning
* - `Rname n1 n2 value`, `Lname n1 n2 value`
  - Series branch (Ω, H, or pu with `units=pu`). One R and one L on the same node pair form one RL branch. `L = 0` is allowed, except on a branch between two buses with voltage devices.
* - `Lname n1 n2 value R=r`, `Rname n1 n2 value L=l`
  - One series RL branch per card (HSPICE style); several such cards between the same buses are parallel branches.
* - `Cname n 0 value`
  - Shunt capacitor (F); becomes the bus's `Capacitor` voltage port.
* - `Xname n+ 0 Model par=val ...`
  - A device between bus `n+` and ground. `Model` is a class of `codesimpy.components`, a `@device` class, or a dotted `module.Class`. Parameters: `Sb`, `Vb` (default: system base), any entry of the device's `p`, and every reference (`uref` name without the index suffix; required). References can be `PWL(t1 v1 t2 v2 ...)`.
* - `.param name=value ...`
  - Parameters; editable in the frontend.
* - `.include file`, `.end`, `.title`
  - Insert netlist text; end of netlist; title.
* - `.tran tstep tstop [tstart [tmax]]`
  - Output step, end time and maximum solver step (`tstart` must be 0).
* - `.options reltol= abstol= method=`
  - Solver tolerances and method (`dop853`, `rk45`, `radau`, `bdf`/`gear`, ...).
* - `.meas tran name WHEN expr=value RISE=1|FALL=1|CROSS=1 [FROM=t]`
  - The state-triggered event, detected at the first crossing after `FROM`.
* - `.probe tran name=par('expr') ...`
  - Extra output signals, shown in the frontend.
* - `.compliance standard eut=Xname terminal=node [key=value ...]`
  - Compliance tests of a device: the standard (`ieee1547.1`, `ieee2800.2`, `rfg`), the device under test, its terminal and ratings and the test source. See [Compliance tests](./guide-compliance.md).
* - `.ctest test [key=value ...]`
  - One compliance test; without `.ctest` cards every test of the standard runs. See the [list of tests](#guide-ct-tests).
:::

In `.meas` and `.probe` expressions: `V(n)` (α-axis instantaneous), `V(n1,n2)`, `VM(n)`, `VM(n1,n2)`, `VP(n)` (rad, relative to the reference bus), `I(Rname|Lname)`, `IM(...)`, device states `@xname[state]` and `time`.

## LTspice compatibility

Netlists written for LTspice (and HSPICE/ngspice) load as long as their circuit is made of R, L, C and X cards:

:::{list-table}
:header-rows: 1

* - Card or syntax
  - Meaning
* - `+ - * / %`, `**` and `^`, `== != < > <= >=`, `& | !` (`&& ||`), `c ? a : b`
  - Expression operators, lowest precedence first: `?:`, logic, comparisons, `+ -`, `* / %`, unary, power. `^` is **power** (HSPICE/ngspice; LTspice reads it as XOR — write `xor(a, b)`). True is a value above 0.5; comparisons and logic give 1 or 0.
* - `if limit table u uramp sgn floor ceil int round mod pwr pwrs cbrt ln asin acos sinh cosh tanh buf inv xor`
  - LTspice functions, next to `sqrt exp log log10 sin cos tan atan atan2 abs min max pow hypot wrap`; constants `pi boltz echarge planck kelvin gmin`. Numbers may use a suffix as decimal point (`6k34` = 6340).
* - `.param` in any order
  - A value may use a parameter defined further down.
* - `.func name(a, b) {expr}`
  - A function of its arguments, `.param` values and other functions. It cannot read signals; pass them as arguments: `par('pw(V(a), I(R1))')`.
* - `.model name Model(par=val ...)`, `.model name ako:other (par=val ...)`
  - A device model with default parameters (and references); `X` cards name it like a device class and override any value.
* - `.subckt name pin ... [params: a=1 ...]` ... `.ends`
  - A subcircuit of R, L, C, X, `.param` (local defaults) and `.model` cards. `Xname node ... name a=2` instantiates it; its elements and inner nodes are named `xname:inner` (`V(x1:mid)`, `@x1:xgfm[delta]`), `0` and `.global` nodes are shared. Subcircuits may nest.
* - `.lib file section`, `.lib file`, `.lib section` ... `.endl`
  - Read the `.model`, `.subckt`, `.param` and `.func` cards of a library (one section, or the whole file).
* - `.meas [tran] name FIND\|DERIV expr AT=t`, `... WHEN expr=value [TD=t] [RISE\|FALL\|CROSS=n\|LAST]`
  - Post-run: value (or derivative) at a time or a crossing.
* - `.meas name AVG\|MAX\|MIN\|PP\|RMS\|INTEG expr [FROM=t] [TO=t]`
  - Post-run: statistics over a window (whole run by default).
* - `.meas name TRIG expr=value ... TARG expr=value ...`, `.meas name PARAM expr`
  - Post-run: time between two crossings; an expression of earlier measurements and parameters.
:::

Post-run measurements are in `result["measurements"]` after `simulate` and in the VS Code output channel (`[meas] name = value`); a measurement that cannot be computed is `nan` (`FAILED`) with a warning. A `.meas ... WHEN` *without* `FIND` stays the state-triggered event of [step 8](#guide-n-event); its time is reported as a measurement too.

Cards CodeSim does not run are **skipped with a warning** shown in VS Code: `.ac .dc .noise .tf .four .op .step .temp .wave .backanno .net .fra .ic .nodeset .savestate .loadstate .savebias .text .machine`, `.meas ac|dc|noise`, `.tran` modifiers (`startup`, `steady`, ...) and unknown `.options`. Elements other than R, L, C and X (D, Q, M, J, K, E, F, G, H, B, S, W, T, O, U, A, Z, V, I) are an error at their line, as are R/L/C instance parameters such as `Rser=`, `Rpar=` or `Cpar=`.

## CodeSim extensions

:::{list-table}
:header-rows: 1

* - Extension
  - Meaning
* - `.options sbase= vbase= freq= residualtol= units=si|pu`
  - System base (VA, line-line V, Hz), initialization tolerance, and the unit of R/L/C values. `units=pu`: values are per unit on the system base (L and C as reactance and susceptance), so per-unit tables paste as they are.
* - `.options rmsmethod= rmsreltol= rmsabstol= rmsmaxstep=`
  - Solver of the RMS simulation (`rmsmethod`: same names as `method`; `rmsmaxstep` in s; defaults `rk45`, 1e-7, 1e-9, 10 ms). EMT settings do not apply to it. Use `lsoda` if the slow states are stiff (e.g. a fast exciter).
* - `.hdl file.py`
  - Imports a Python file so that its `@device` classes can be used as `X` models.
* - `{name}` of the `.meas` card
  - The detected event time (`inf` until it fires), usable as a PWL time: knots not reached yet are ignored, so the waveform holds until the event.
* - `P(n)`, `Q(n)`, `wrap(x)`
  - Bus active/reactive power injection; angle wrapped to (-π, π].
:::

A bus takes at most one voltage-port device (a `C` counts as one) and any number of current-port devices. A bus without a voltage port is removed exactly ({ref}`guide-reduction`); `V(n)`, `P(n)` and `I(...)` still work on it. Errors name the file and line.

(guide-reduction)=
## Buses without a voltage port

<video src="figures/tutorial-reduction.mp4" poster="figures/tutorial-reduction-poster.png" controls playsinline width="100%"></video>

Video: how the bus is removed, and when it is possible (58 s). English narration with Chinese and English subtitles.

Connected buses without a voltage device (with or without current devices) form a cluster. `RLGrid.localDAEreduction` writes the cluster as the DAE $\bm E\,\dot{\bm x}=\bm f(\bm x,\bm y)$, $\bm 0=\bm g(\bm x,\bm y)$: states $\bm x$ are the device states and the branch currents, $\bm y$ the bus voltages, $\bm g$ the KCL of the cluster buses. It differentiates the KCL combinations free of $\bm y$, solves the result for $\bm y$ and removes one branch current per such combination. The reduction is exact; it raises an error when the equations are not linear in $\bm y$ (for example `GFL_C_F_L`, whose PLL and LVRT depend nonlinearly on the terminal voltage: give its bus a `C`) or when a current device has no branch to a voltage source. Every reduced bus is reported with a warning (shown in VS Code when the system is compiled) listing the removed states.
