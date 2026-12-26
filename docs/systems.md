---
title: System reference
---

Every built-in system is a netlist (`.cir`) in `codesimpy/systems`. This page lists them and describes how CodeSim assembles devices into a network; three pages describe the systems with topology, data, disturbances and source:

- [Single-unit systems](./systems-smib.md): one generator or converter on an infinite bus, including the compliance examples.
- [CIGRE networks](./systems-cigre.md): the CIGRE European medium-voltage benchmark, with its DER units, and a four-node reduction.
- [Large networks](./systems-large.md): two networks converted from MATPOWER.

Device equations are on the [component reference](./components.md).

(sys-list)=
## System list

:::{list-table}
:header-rows: 1

* - System
  - Buses
  - States
  - Units
  - Source
* - [`SMIB_NL__SG`](#sys-smib-sg)
  - 2
  - 15
  - SG
  - Machine: Kundur, Example 4.1
* - [`RFG_NL__SG_TG_PSS`](#sys-smib-rfg)
  - 2
  - 19
  - SG\_TG\_PSS
  - Machine: Kundur, Example 4.1; tests: Regulation (EU) 2016/631 and EIFS 2018:2
* - [`IEEE1547_NL__GFM_A_C_LC`](#sys-smib-ieee1547)
  - 2
  - 14
  - GFM\_A\_C\_LC
  - Tests: IEEE Std 1547.1-2020
* - [`IEEE1547_NL__GFM_D_L_L`](#sys-smib-ieee1547)
  - 2
  - 11
  - GFM\_D\_L\_L
  - Tests: IEEE Std 1547.1-2020
* - [`IEEE1547_NL__GFL_C_F_L`](#sys-smib-ieee1547)
  - 2
  - 13
  - GFL\_C\_F\_L
  - Tests: IEEE Std 1547.1-2020
* - [`CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L`](#sys-cigre14)
  - 13
  - 92
  - GFM at 9, GFL at 7
  - Network: CIGRE TB 575, Sec. 6.2
* - [`CIGRE14DER_NL__GFM_D_L_LC`](#sys-cigre14der)
  - 16
  - 191
  - 2 GFM, 12 GFL, 1 SG
  - Network and units: CIGRE TB 575, Secs. 6.2 and 6.4.1
* - [`CIGRE4_NL__GFM_A_C_LC__GFL_C_F_L`](#sys-cigre4)
  - 4
  - 30
  - GFM at 9, GFL at 7
  - Reduction of CIGRE14
* - [`case_ACTIVSg25k`](#sys-activsg25k)
  - 284
  - not run
  - 4 GFM, 31 GFL, 11 SG
  - Network: MATPOWER `case_ACTIVSg25k`
* - [`CASE9241PEGASE_NL`](#sys-pegase)
  - 9219
  - not run
  - 1153 SG, 434 GFL
  - Network: MATPOWER `case9241pegase`
:::

Buses are those of the model after the passive buses are removed, including the source and `ground` nodes; for the two large networks they are the buses of the netlist (without the internal nodes of the 49 boundary sources of `case_ACTIVSg25k`). "Source" gives the origin of the network or machine data. The disturbances, and unless a source is named the converter settings, are choices of this project, not part of the cited documents.

The systems other than the two large networks use the solver `radau` (symbolic Jacobian) with `reltol=1e-4 abstol=1e-6`. The converter models are stiff, so the tolerances, not the step limit, set the accuracy.

(sys-network)=
## Network model

Every built-in system is a netlist that `NetlistSystem` turns into a list of devices and an RL network for `RLGrid` (see the [netlist reference](./guide-netlist-reference.md) for the syntax). Units, frames and port conventions are those of the [component reference](#cmp-conventions): per unit of the system base, normalized time $\tau=\omega_b t$, stationary $\alpha\beta$ frame, generator convention.

(sys-rlgrid)=
### Branch and bus equations

The network has $n$ buses and $b$ series RL branches. The incidence matrix $\bm A\in\mathbb R^{n\times b}$ has $A_{mk}=+1$ at the bus where branch $k$ leaves and $-1$ where it enters. Each bus $m$ holds exactly one voltage port $V_m$ and one current port $I_m$. The branch currents are the first $2b$ states (`iga1, igb1, …`), followed bus by bus by the states of $V_m$ and $I_m$.

$$
\begin{aligned}
            \bm v_m &= \bm g_{V_m}\!\left(\bm x_{V_m}\right) &&\text{bus voltage from the voltage port}\\
            \bm i^{I}_m &= \bm g_{I_m}\!\left(\bm x_{I_m},\bm v_m\right) &&\text{current-port injection}\\
            L_k\,\dot{\bm i}_k &= \sum_m A_{mk}\,\bm v_m-R_k\,\bm i_k &&\text{branch }k\;(\alpha\beta)\\
            \bm i^{V}_m &= \sum_k A_{mk}\,\bm i_k-\bm i^{I}_m &&\text{current delivered by the voltage port}
          \end{aligned}
$$

so each voltage port supplies whatever its bus sends into the branches minus what the current port injects (KCL), and its state equations receive $\bm i^{V}_m$. In compact form, with $\bar{\bm A}=\bm A\otimes\bm I_2$, $\dot{\bm i}_b=\bm L^{-1}(\bar{\bm A}^{\top}\bm v-\bm R\,\bm i_b)$. Since the frame is stationary, the branches carry no $\omega L\bm J$ terms. When a device base $(V_b,S_b)$ differs from the system base, its port input and output are scaled by $V_b/V_{b,sys}$ and $I_b/I_{b,sys}$ (`Inputscale`, `Outputscale`).

The output vector of the grid is $[\bm i_b;\bm v;\bm i^{I}]$, from which `calculateNetworkSignals` derives the bus injections $\bar{\bm A}\bm i_b$, the bus powers $\underline v_m(\sum_k A_{mk}\underline i_k)^{*}$ and the device powers.

(sys-kron)=
### Passive buses

A bus with `None` as both its voltage and current device is removed by Kron reduction before the model is built: a degree-2 bus merges its two branches in series ($R=R_1+R_2$, $L=L_1+L_2$); a bus of degree $d\gt 2$ is replaced by a mesh between its neighbours (star–mesh), $Z_{ij}=Z_iZ_j\sum_k Z_k^{-1}$, split into $R=\operatorname{Re}Z_{ij}$, $L=\operatorname{Im}Z_{ij}$.

(sys-pf)=
### Power flow and initialization

The unknowns are every bus voltage $V_m\angle\theta_m$ and the $P_d, Q_d$ of every device. The equations are the bus balances and two device equations each ([component reference](#cmp-init)):

$$
\bm Y=\bm A\,\operatorname{diag}\!\left(\frac{1}{R_k+jL_k}\right)\bm A^{\top},\qquad
          \underline V_m\left(\bm Y\underline{\bm V}\right)_m^{*}=\sum_{d\in m}\left(P_d+jQ_d\right),\qquad
          F_d(P_d,Q_d,V_m,\theta_m)=0 .
$$

They are solved from a flat start with `scipy.optimize.root` (hybrid method). Branch currents are then $(\underline V_{from}-\underline V_{to})/(R_k+jL_k)$, each device builds its initial guess, and the steady state is refined by least squares on $\bm f_{\text{init}}(\bm x)=\bm 0$ (every state equation except the frame angles). The system raises an error if either residual exceeds `residualTolerance`.

(sys-faults)=
### Disturbances and clearing

All systems are disturbed through the amplitude reference $A_{ref}(t)$ of the infinite bus. Two schemes are used.

#### Time-based profile

Piecewise-linear through the breakpoints (the `Aref=PWL(...)` of the infinite bus):

$$
A_{ref}(t)=\operatorname{interp}\Big(t;\;
          \big(0,1\big),\big(t_{fs},1\big),\big(t_{fc},V_f\big),\big(t_{rs},V_f\big),\big(t_{rc},1\big)\Big),
$$

with $t_{fs}$=`faultStart_s`, $t_{fc}$=`faultComplete_s`, $t_{rs}$=`recoveryStart_s`, $t_{rc}$=`recoveryComplete_s`, $V_f$=`faultVoltage`. The breakpoints are passed to the integrator so it restarts at each kink.

#### Angle-based clearing

A `.meas tran ... WHEN` card clears the fault when the GFM load angle reaches a target, found by the integrator's event detection after an eligibility time (`FROM=`); the detected time $t_{clr}$ is the `.meas` name used as a PWL time, stored as `eventTime_s` and returned as `clearingTime_s`.

:::{list-table}
:header-rows: 1

* - Family
  - Event function $h(\bm x)$
  - Direction
  - Eligible from
  - Voltage after detection
* - SMIB GFM ([guide, step 8](#guide-n-event))
  - $\sin\!\big((\delta-\theta_{clr})/2\big)$, $\theta_{clr}$ = `clearAngle`
  - `CROSS=1`
  - $t_{fs}$ + `minimumFault`
  - ramps back to 1
* - CIGRE14 (its default)
  - $0$ if $\delta_w\in(\theta_{lo},\theta_{up})$, else $\min(\delta_w-\theta_{lo},\theta_{up}-\delta_w)$; $\delta_w$ = $\delta$ wrapped to $(-\pi,\pi]$
  - rising
  - `RISE=1`, from `angleClearEligible_s`
  - steps back to 1
:::

With the event, the knots after $t_{fs}$ use $t_{clr}$ in place of $t_{rs}$; knots not reached yet are ignored, so the fault holds until the event. For CIGRE14, $A_{ref}=V_f$ for $t_{fs}\le t\lt t_{clr}$ and 1 otherwise, with defaults $t_{fs}=0.2$ s, $V_f=0$, window $(-\pi/3,0)$, eligible from 0.25 s.
