---
title: Write a system as a netlist
label: guide-netlist
---

A system is one study: devices on buses, the network between them, references, simulation settings and output signals. Write it as a SPICE netlist (`.cir`): every `.cir` file in your workspace is a system, with no Python code and no registration. `NetlistSystem` builds the network, devices, references, the event and the output signals from it.

The example is a SMIB study, `my_smib.cir`: `GFM_A_C_L` on an infinite bus through the grid branch $R_g+jL_g$, with a voltage dip at the infinite bus. The PCC has no capacitor; RLGrid removes it exactly ({ref}`guide-reduction`).

:::{figure} figures/smib-gfm-a-c-l-circuit.svg
:alt: Circuit of the SMIB study

The converter injects its current at the PCC, which is joined to the infinite bus by the grid branch $R_g+jL_g$.
:::

<video src="figures/tutorial-netlist.mp4" poster="figures/tutorial-netlist-poster.png" controls playsinline width="100%"></video>

Video: write the netlist, steps 1 to 4 (1 min 26 s). English narration with Chinese and English subtitles.

(guide-n-file)=
## Step 1 — File and title

Create `my_smib.cir` in your workspace. In VS Code, the {kbd}`New netlist` button in the topology toolbar (or *GridScope: New Netlist System* in the explorer context menu) creates a template. The first line is always the title, shown in the system dropdown; the file name is the system id. Lines starting with `*` are comments.

```{code} spice
:caption: my_smib.cir — title
SMIB · GFM_A_C_L (netlist)
* GFM_A_C_L on an infinite bus through the grid branch Rg + jLg.
```

(guide-n-params)=
## Step 2 — System base and parameters

`.options` sets the system base: power `sbase` (VA), line-line voltage `vbase` (V), frequency `freq` (Hz), and with `units=pu` all R, L and C values are per unit on that base (L and C as reactance and susceptance). `.param` defines named values; they appear in the VS Code parameter editor, and every expression in `{...}` that uses them is re-evaluated when you edit them. A `+` line continues the previous card.

```{code} spice
:caption: my_smib.cir — base and parameters
.options sbase=8100 freq=50 units=pu
.param SCR=2 rho=0.1 faultVoltage=0.5
+ faultStart_s=0.2 faultComplete_s=0.201 recoveryStart_s=1 recoveryComplete_s=1.001
```

(guide-n-devices)=
## Step 3 — Devices

`Xname n+ 0 Model par=value ...` places a device between bus `n+` and ground. `Model` is a class of `codesimpy.components` (`GFM_A_C_L`, `GFL_C_F_L`, `GFM_A_C_LC`, `SG`, `Infbus`, ...) or a `@device` class of your own ({ref}`guide-n-reference`). After it come:

- device parameters: any entry of the device's `p` (here `Lf`, `Rv`, ...); omitted ones keep the device default;
- references: every entry of the device's `uref`, without the index suffix (`Pref`, not `Pref_xvsg`). They are required.

The device index is its lower-case name, so the converter's states are `delta_xvsg`, `theta_xvsg`, ...

```{code} spice
:caption: my_smib.cir — converter
* Converter at the PCC (no capacitor: the PCC is reduced exactly).
Xvsg pcc 0 GFM_A_C_L Lf=0.07 Rv=0.05 Lv=0.01 Imax=1.5 Kp=0.05 Kp_cc=20 Ki_cc=5
+ Pref=1 Vref=1.1 wref=1
```

A bus takes at most one voltage-port device (`Infbus`, `GFM_A_C_LC`, or a `C` card, which becomes a `Capacitor`) and any number of current-port devices ({ref}`guide-concepts`).

(guide-n-network)=
## Step 4 — Network

Branches are series R, L cards between two buses. `Lname n1 n2 L R=r` is one series RL branch; a plain `R` and a plain `L` card on the same node pair are merged into one branch as well. Expressions make the branch follow the parameters: with $\rho=R/X$,

$$
L_g=\frac{1}{\mathrm{SCR}\,\sqrt{1+\rho^2}},\qquad R_g=\rho\,L_g\qquad\text{(pu)}
$$

```{code} spice
:caption: my_smib.cir — grid branch
* Grid branch: one card for the series R and L.
Lgrid pcc inf {1/(SCR*sqrt(1+rho^2))} R={rho/(SCR*sqrt(1+rho^2))}
```

`L = 0` (a purely resistive branch) is allowed, except between two buses that both have a voltage device. A bus with no voltage device, such as `pcc` here, is removed from the model exactly ({ref}`guide-reduction`); `V(pcc)`, `P(pcc)` and the branch currents remain available as signals.

(guide-n-references)=
## Step 5 — References that change in time

<video src="figures/tutorial-events.mp4" poster="figures/tutorial-events-poster.png" controls playsinline width="100%"></video>

Video: events and simulation settings, steps 5 to 7 (50 s). English narration with Chinese and English subtitles.

Any reference can be a piecewise-linear waveform `PWL(t1 v1 t2 v2 ...)`, times in seconds. The infinite-bus magnitude `Aref` ramps down to `faultVoltage` between `faultStart_s` and `faultComplete_s` and back up between `recoveryStart_s` and `recoveryComplete_s`. The PWL times become solver breakpoints automatically.

```{code} spice
:caption: my_smib.cir — infinite bus
* Infinite bus with a voltage dip from faultStart_s to recoveryStart_s.
Xgrid inf 0 Infbus
+ Aref=PWL(0 1 {faultStart_s} 1 {faultComplete_s} {faultVoltage} {recoveryStart_s} {faultVoltage} {recoveryComplete_s} 1)
```

(guide-n-tran)=
## Step 6 — Simulation settings

`.tran tstep tstop [0 [tmax]]` sets the output step, the end time and optionally the maximum solver step. `.options reltol= abstol= method=` set the solver. Converter models are stiff (fast current loops, small filter capacitors), so `radau` with its symbolic Jacobian is the usual choice; with it the maximum step can be large (10 ms), as the tolerances, not the step limit, keep it accurate. The model and its Jacobian are compiled to machine code with Numba before the first run of a model in a session (a few seconds). With `radau` and PWL or constant references, the whole integration also runs compiled, several times faster than with the other methods, which go through SciPy's `solve_ivp`.

```{code} spice
:caption: my_smib.cir — simulation
.tran 0.1m 2 0 10m
.options method=radau reltol=1e-4 abstol=1e-6
```

(guide-n-signals)=
## Step 7 — Output signals

Bus voltages, angles and powers of every bus with a voltage device, and the signals each device defines ([component step 7](#guide-c-signals)), are always output. `.probe` adds your own, as `name=par('expr')` or a plain function such as `vm(pcc)`. Expressions can use `V(n)`, `VM(n)`, `VP(n)`, `P(n)`, `Q(n)`, `I(branch)`, `IM(branch)`, device states `@xname[state]` and `time`.

```{code} spice
:caption: my_smib.cir — probes
.probe tran delta=par('@xvsg[delta]') Ppcc=par('P(pcc)') Vpcc=vm(pcc)
.end
```

(guide-n-event)=
## Step 8 — Fault clearing on an event (optional)

Instead of a fixed recovery time, clear the fault when the converter angle $\delta$ reaches $\delta_{clear}$. `.meas tran name WHEN expr=value CROSS=1 FROM=t` defines the event: the first crossing after `FROM`. Its name in braces is the detected time (`inf` until it fires) and can be used as a PWL time; knots not reached yet are ignored, so the waveform holds until the event.

$$
h(\bm x)=\sin\frac{\delta-\delta_{clear}}{2}=0
$$

```{code} spice
:caption: my_smib.cir — angle-based clearing (replaces recoveryStart_s)
.param clearAngle={-pi/3} minimumFault=0.5
Xgrid inf 0 Infbus
+ Aref=PWL(0 1 {faultStart_s} 1 {faultComplete_s} {faultVoltage} {clear} {faultVoltage} {clear+1m} 1)
.meas tran clear WHEN sin((@xvsg[delta]-clearAngle)/2)=0 CROSS=1 FROM={faultStart_s+minimumFault}
```

::::{dropdown} Full file: my_smib.cir
```{code} spice
:caption: my_smib.cir
SMIB · GFM_A_C_L (netlist)
* GFM_A_C_L on an infinite bus through the grid branch Rg + jLg, with time-based
* clearing; the example of docs/guide-netlist.md.
.options sbase=8100 freq=50 units=pu method=radau reltol=1e-4 abstol=1e-6 residualtol=1e-4
.param SCR=2 rho=0.1 faultVoltage=0.5
+ faultStart_s=0.2 faultComplete_s=0.201 recoveryStart_s=1 recoveryComplete_s=1.001

* Converter at the PCC (no capacitor: the PCC is reduced exactly).
Xvsg pcc 0 GFM_A_C_L Lf=0.07 Rv=0.05 Lv=0.01 Imax=1.5 Kp=0.05 Kp_cc=20 Ki_cc=5
+ Pref=1 Vref=1.1 wref=1

* Grid branch: one card for the series R and L.
Lgrid pcc inf {1/(SCR*sqrt(1+rho^2))} R={rho/(SCR*sqrt(1+rho^2))}

* Infinite bus with a voltage dip from faultStart_s to recoveryStart_s.
Xgrid inf 0 Infbus
+ Aref=PWL(0 1 {faultStart_s} 1 {faultComplete_s} {faultVoltage} {recoveryStart_s} {faultVoltage} {recoveryComplete_s} 1)

.tran 0.1m 2 0 10m
.probe tran delta=par('@xvsg[delta]') Ppcc=par('P(pcc)') Vpcc=vm(pcc)
.end
```
::::

Save it in your workspace to run it. Built-in netlists live in `codesimpy/systems/` and become systems named after the file; [CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L.cir](../systems/CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L.cir) is a larger example, and [IEEE1547_NL__GFM_A_C_LC.cir](../systems/IEEE1547_NL__GFM_A_C_LC.cir) adds the compliance-test cards.
