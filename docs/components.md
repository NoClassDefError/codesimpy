---
title: Component library
---

The equations of every device in `codesimpy/components`, transcribed from the code: states, references, parameters with their defaults, the state and port equations, the power-flow equations and how the initial state is built.

- [Sources and passive devices](./components-sources.md): `Infbus`, `ZeroCurrent`, `Capacitor`
- [Rotating machines](./components-machines.md): `SG`, `SG_TG_PSS`
- [Grid-forming converters](./components-gfm.md): `GFM_A_C_LC`, `GFM_A_C_L`, `GFM_D_L_L`
- [Grid-following converter](./components-gfl.md): `GFL_C_F_L`

This page holds the conventions they share and an overview.

(cmp-conventions)=
## Conventions

All components share the notation below. Every equation on this page is a direct transcription of `getStateAndOutputEquationsSym`, `getPowerFlowEquations` and `initFromPowerFlow` of the class; where the code simplifies algebraically, both forms are shown.

(cmp-units)=
## Units and time

- Each device is written in per unit of its own base $(V_b, S_b)$ with current base $I_b = S_b / (\sqrt{3/2}\,V_b)$. `RLGrid` rescales the port input and output when the device base differs from the system base.
- Time is normalized: $\tau = \omega_b t$ with $\omega_b = 2\pi f$. Throughout, $\dot x \equiv \mathrm{d}x/\mathrm{d}\tau$. Inductances $L$ and capacitances $C$ are therefore per-unit reactances and susceptances at nominal frequency, and a frequency $\omega = 1$ is nominal.
- Each symbol carries the device index as a suffix in the code (`vCd_vsg`); the index is omitted here.

(cmp-frames)=
## Frames and operators

Port quantities are in the stationary $\alpha\beta$ frame. A device with a frame angle $\theta$ works internally in its own rotating $dq$ frame. With

$$
\bm R(\theta)=\begin{bmatrix}\cos\theta & -\sin\theta\\ \sin\theta & \cos\theta\end{bmatrix},\qquad
          \bm J=\begin{bmatrix}0 & -1\\ 1 & 0\end{bmatrix},\qquad
          \bm e(\phi)=\begin{bmatrix}\cos\phi\\ \sin\phi\end{bmatrix},
$$

a port vector is rotated in and out as $\bm x_{dq}=\bm R(\theta)^{\top}\bm x_{\alpha\beta}$ and $\bm x_{\alpha\beta}=\bm R(\theta)\,\bm x_{dq}$. $\bm J$ is multiplication by $j$: a term $\omega L\bm J\bm i$ is the rotational (speed) voltage of an inductor in the $dq$ frame, and $-\omega\bm J\bm x$ in a state equation is the frame-rotation term. Bold symbols are 2-vectors $[x_d, x_q]^\top$, $\bm a\cdot\bm b=a_d b_d + a_q b_q$, and $|\bm a| = \sqrt{\bm a\cdot\bm a}$.

**Frame angle and load angle.** In the GFMs the frame angle obeys $\dot\theta=\omega$ (the frequency reference), and the internal EMF sits at the angle $\delta$ *within* that frame. The absolute EMF angle is $\theta+\delta$ and its frequency is $\omega+\dot\delta$. Frame angles have no initialization residual; they are set by the power flow.

(cmp-ports)=
## Ports and power

:::{list-table}
:header-rows: 1

* - Port type
  - Input $\bm u$ ($\alpha\beta$)
  - Output $\bm y$ ($\alpha\beta$)
* - `"Voltage"`
  - current $\bm i$ the device delivers into the network
  - bus voltage $\bm v$
* - `"Current"`
  - bus voltage $\bm v$
  - current $\bm i$ injected into the bus
:::

Both port types use the **generator convention**: the power the device delivers to the bus is

$$
P = \bm v\cdot\bm i = v_d i_d + v_q i_q,\qquad Q = v_q i_d - v_d i_q .
$$

A load therefore has negative $P$. In the power flow, $P$, $Q$, $V$ and $\theta$ are the device's injection and its bus voltage magnitude and angle.

(cmp-limiters)=
## Limiter functions

The limiters are written with absolute values so that SymPy can differentiate them:

$$
\begin{aligned}
            \operatorname{pos}(x) &= \max(0,x) = \tfrac12\left(x+|x|\right),\\
            \operatorname{clip}(x,a,b) &= a+\operatorname{pos}(x-a)-\operatorname{pos}(x-b),\\
            \max(r,I) &= \sqrt{\tfrac12\left(r^2+I^2+|r^2-I^2|\right)}\quad(r,I\ge 0),\\
            \operatorname{sat}_{I}(\bm i) &= \frac{I\,\bm i}{\max(|\bm i|, I)}\\
            &\qquad\text{(circular limit: unchanged inside the circle, scaled onto it outside)}
          \end{aligned}
$$

(cmp-init)=
## Power flow and initialization

Each device contributes two power-flow equations $F(P,Q,V,\theta)=0$ at its bus (with its references substituted). After the power flow, `initFromPowerFlow` gives an initial guess of the device state in the frame of its bus voltage ($\bm v_{dq}=[V,0]^\top$, so $\theta$ equals the bus angle), and the system solves $\bm f_{\text{init}}(\bm x)=\bm 0$ by least squares, where $\bm f_{\text{init}}$ is every state equation except the frame angles listed in `thetaIndices` (`getFInit`). In the steady state $\bm i_{dq}$ at the terminal is $[P,-Q]^\top/V$.

**RMS model.** `getRMSEquationsSym` sets the fast rows of the EMT model to zero ($\dot{\bm x}_f=0$) and solves them for a known port voltage. It returns `(f_rms, x_rms, g_rms, y_rms)`: $\dot{\bm x}_s=\bm f_{\text{rms}}$ for the slow states (`thetaIndices` and `rmsDynamicIndices`) and $\bm 0=\bm g_{\text{rms}}$ for the rows without an explicit solution (usually none); `x_rms` holds the formulas of the other fast states and `y_rms` the port current (the voltage of an ideal source). The network is linear, so Newton only solves the bus voltages of nonlinear devices and the few states of `g_rms`. The equations are written in a global frame rotating at 1 pu, so each frame-angle row becomes $\dot\theta=\omega-1$.

(cmp-overview)=
## Overview

:::{list-table}
:header-rows: 1

* - Class
  - Port
  - States
  - References
  - Description
* - [`Infbus`](#cmp-Infbus)
  - V
  - 2
  - $A_{ref}$, $\omega_{ref}$, $\varphi_{ref}$
  - Infinite bus, slack
* - [`ZeroCurrent`](#cmp-ZeroCurrent)
  - I
  - 0
  - –
  - Empty current port
* - [`Capacitor`](#cmp-Capacitor)
  - V
  - 3
  - –
  - Shunt capacitor with conductance
* - [`SG`](#cmp-SG)
  - I
  - 8
  - $P_{ref},V_{d,ref},V_{q,ref},\omega_{ref}$
  - Synchronous generator with AVR and governor
* - [`GFM_A_C_LC`](#cmp-GFM_A_C_LC)
  - V
  - 10
  - $P_{ref},V_{ref},\omega_{ref}$
  - Virtual admittance + current PI, angle hold outside $V_{th}..V_{hi}$, circular limit, LC
* - [`GFM_A_C_L`](#cmp-GFM_A_C_L)
  - I
  - 8
  - $P_{ref},V_{ref},\omega_{ref}$
  - Virtual admittance + current PI, circular limit, no capacitor
* - [`GFM_D_L_L`](#cmp-GFM_D_L_L)
  - I
  - 4
  - $P_{ref},V_{ref},\omega_{ref}$
  - Direct EMF behind the filter, angle hold outside $V_{th}..V_{hi}$, adaptive virtual impedance, no capacitor
* - [`GFL_C_F_L`](#cmp-GFL_C_F_L)
  - I
  - 6
  - $I_{d,ref},I_{q,ref}$
  - Current references + current PI, PLL, FRT priority
:::

Converter names follow `Role_Control_Limiter_Filter`: role `GFM`/`GFL`; control `A` virtual admittance, `D` direct (EMF behind the filter, no inner loops), `C` current references; limiter `C` circular, `F` FRT current priority, `L` linear adaptive virtual impedance; filter `LC` (terminal capacitor in the device) or `L` (no capacitor). The default parameters of `GFM_A_C_LC`, `GFM_D_L_L` and `GFL_C_F_L` are those of Table II of H. Ge, *Revisiting the post-fault EMT voltage oscillations of interconnected GFM and GFL converters*; with them each passes the IEEE Std 1547.1 voltage ride-through tests (`systems/IEEE1547_NL__*`).
