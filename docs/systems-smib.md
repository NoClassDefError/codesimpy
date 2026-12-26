---
title: Single-unit systems
---

(sys-smib)=
## Topology and grid branch

:::{figure} ./figures/smib.svg
:label: fig-smib
:alt: Single-line circuits of the single-unit systems
:width: 70%

Single-unit systems: (a) `SMIB_NL__SG` and `RFG_NL__SG_TG_PSS`; (b) the `IEEE1547_NL__*` systems. For GFM\_A\_C\_LC the capacitor $C_f$ is part of the device.
:::

Each system has one unit at the PCC behind a grid impedance to an infinite bus. The impedance follows from the short-circuit ratio and the R/X ratio $\rho$, per unit on the unit base:

$$
\begin{aligned}
L_g &= \frac{1}{\mathrm{SCR}\sqrt{1+\rho^2}},\qquad R_g=\rho\,L_g\\
|R_g+jL_g| &= \frac{1}{\mathrm{SCR}}
\end{aligned}
$$

:::{list-table}
:header-rows: 1

* - System
  - Base
  - SCR
  - $\rho$
  - PCC capacitance (pu)
* - `SMIB_NL__SG`
  - 8100 VA
  - 2
  - 0.25
  - 0.068
* - `RFG_NL__SG_TG_PSS`
  - 555 MVA
  - 10
  - 0.1
  - 0.068
* - `IEEE1547_NL__GFM_A_C_LC`
  - 5 MVA
  - 5
  - 0.25
  - in the device
* - `IEEE1547_NL__GFM_D_L_L`
  - 5 MVA
  - 5
  - 0.25
  - 0.1
* - `IEEE1547_NL__GFL_C_F_L`
  - 1.5 MVA
  - 5
  - 0.25
  - 0.1
:::

(sys-smib-sg)=
## SMIB\_NL\_\_SG

`systems/SMIB_NL__SG.cir`

[Synchronous generator](#cmp-SG) with a terminal capacitor (default $C=0.068$) on an infinite bus.

**Source.** Machine data: P. Kundur, *Power System Stability and Control*, McGraw-Hill, 1994, Example 4.1 (555 MVA, 60 Hz), used here in per unit. The model has one $q$-axis damper instead of the two of the example; it is set from $L_q''=0.25$ pu and $T_{q0}''=0.07$ s. The AVR, the capacitor, the grid branch and the dip are choices of this project.

:::{list-table}
:header-rows: 1

* - Name
  - Default
  - Meaning
* - `SCR`, `rho`
  - 2, 0.25
  - grid impedance
* - `Ka`, `Vf0`
  - 0.5, 1.0
  - AVR gain, field offset (override the device)
* - `Vdref`
  - 1.2812
  - AVR set point; $P_{ref}=0$, $V_{q,ref}=0$, $\omega_{ref}=1$
* - `faultStart_s` … `recoveryComplete_s`, `faultVoltage`
  - 0.10, 0.101, 0.20, 0.201; 0.2
  - time profile
:::

Run: 0.4 s, output step 2 ms, `residualtol=1e-7`. The SG model is rated at 60 Hz by default; the `Xsg` card sets its rotor resistances `Rfd`, `R1d`, `R1q` to the values for the same open-circuit time constants at 50 Hz.

**Initialization.** The standard power flow and initialization ([network model](#sys-pf)), using the SG power-flow equations from the [component reference](#cmp-SG). The generator starts at synchronous speed.

(sys-smib-rfg)=
## RFG\_NL\_\_SG\_TG\_PSS

`systems/RFG_NL__SG_TG_PSS.cir`

[Synchronous generator with governor, turbine and PSS](#cmp-SG_TG_PSS), 555 MVA, 50 Hz, $H=3.5$ s; example of the RfG [compliance tests](./guide-compliance.md) (type D). The infinite bus `Xgrid` is the test source (`source=Xgrid`). *Simulate* runs the plain system with a dip to 0.25 pu for 0.15 s.

**Source.** Machine data: P. Kundur, *Power System Stability and Control*, McGraw-Hill, 1994, Example 4.1, with the rotor resistances for the same open-circuit time constants at 50 Hz. Test requirements: Commission Regulation (EU) 2016/631 (RfG) with the Swedish parameters of EIFS 2018:2.

(sys-smib-ieee1547)=
## IEEE1547\_NL\_\_\*

`systems/IEEE1547_NL__GFM_A_C_LC.cir`, `IEEE1547_NL__GFM_D_L_L.cir`, `IEEE1547_NL__GFL_C_F_L.cir`

Examples of the IEEE Std 1547.1 [compliance tests](./guide-compliance.md) (`.compliance` and `.ctest` cards). One converter, [GFM\_A\_C\_LC](#cmp-GFM_A_C_LC), [GFM\_D\_L\_L](#cmp-GFM_D_L_L) or [GFL\_C\_F\_L](#cmp-GFL_C_F_L), is connected to the test source `Xgrid`; `Pset` (and `Qset` for the GFL) drive its references. *Simulate* runs the plain system with a voltage dip.

**Source.** Test procedures: IEEE Std 1547.1-2020. Converters: the default device parameters, Table II of the recurrent-limiting paper cited in the [component overview](#cmp-overview). The grid branch is a choice of this project.
