---
title: Grid-forming converters
label: cmp-gfm
---

Notation, units and port conventions are on the [component library page](#cmp-conventions).

All GFMs share the synchronization law: a frame rotating at the frequency reference ($\dot\theta=\omega$, $\omega\equiv\omega_{ref}$) and an internal EMF $\bm E=V_{ref}\,\bm e(\delta)$ whose angle integrates the active-power error,

$$
\dot\delta = K_p\left(P_{ref}-P_{meas}\right),
$$

so $K_p$ is a P–f droop gain (frequency deviation $\dot\delta$ per unit power error). What differs is where $P_{meas}$ is measured, how the EMF is turned into a current, and how the current is limited. In the RMS model $\delta$ stays differential.

(cmp-GFM_A_C_LC)=
## GFM\_A\_C\_LC

*Voltage port* · `components/gfm_a_c_lc.py`

Virtual-admittance GFM: the EMF drives a virtual $R_v+jL_v$ branch whose current is the reference of an inner PI current loop on the filter inductor $L_f$; the reference is limited to a circle of radius $I_{max}$. The terminal capacitor $C$ is part of the device, so the output is its voltage. The angle control is held while the capacitor voltage is outside $V_{th}..V_{hi}$ (ride-through): during a dip the limiter keeps the current at $I_{max}$ and $P_{ref}$ cannot be delivered, and with the angle held $\delta$ does not run away. $V_{th}=0$ with a large $V_{hi}$ switches the hold off (the CIGRE fault-clearing systems do so).

:::{figure} ./figures/gfm-a-c-lc.svg
:label: fig-gfm-a-c-lc
:alt: Circuit and block diagram of GFM_A_C_LC
:width: 100%

Circuit and control of GFM\_A\_C\_LC.
:::

### States, references, parameters

:::{list-table}
:header-rows: 1

* - Symbol
  - Code
  - Default
  - Meaning
* - $\bm v_C$
  - `vCd, vCq`
  - –
  - capacitor (terminal) voltage
* - $\bm i_{ref}$
  - `irefd, irefq`
  - –
  - virtual-admittance current (unlimited reference)
* - $\bm i_L$
  - `iLd, iLq`
  - –
  - filter-inductor current
* - $\bm x_{cc}$
  - `xccd, xccq`
  - –
  - current-PI integrator
* - $\delta,\theta$
  - `delta, theta`
  - –
  - EMF angle in the frame; frame angle
* - $P_{ref},V_{ref},\omega$
  - `Pref, Vref, wref`
  - references
  - power set point, EMF magnitude, frequency
* - $C$
  - `C`
  - 0.1
  - terminal capacitor
* - $L_f$
  - `Lf`
  - 0.07
  - filter inductor
* - $R_v, L_v$
  - `Rv, Lv`
  - 0.1, 0.3
  - virtual impedance
* - $I_{max}$
  - `Imax`
  - 1.5
  - current-reference limit
* - $K_p$
  - `Kp`
  - 0.05
  - P–f droop gain
* - $K_{p,cc}, K_{i,cc}$
  - `Kp_cc, Ki_cc`
  - 20, 5
  - current PI gains
* - $K$
  - `K`
  - 0.5
  - voltage feedforward gain of the current loop
* - $V_{th}, V_{hi}$
  - `Vth, Vhi`
  - 0.9, 1.1
  - angle control held below $V_{th}$ and above $V_{hi}$
:::

### Equations

$\bm i_g=\bm R(\theta)^{\top}\bm i_{\alpha\beta}$ is the current delivered to the network.

$$
\begin{aligned}
            L_v\,\dot{\bm i}_{ref} &= \bm E-\bm v_C-R_v\,\bm i_{ref}-\omega L_v\bm J\,\bm i_{ref} &&\text{virtual admittance}\\
            \bm\varepsilon &= \operatorname{sat}_{I_{max}}(\bm i_{ref})-\bm i_L &&\text{limited current error}\\
            \dot{\bm x}_{cc} &= \bm\varepsilon\\
            \bm v_{br} &= K\bm v_C+\omega L_f\bm J\,\bm i_L+K_{p,cc}\bm\varepsilon+K_{i,cc}\bm x_{cc} &&\text{bridge voltage}\\
            L_f\,\dot{\bm i}_L &= \bm v_{br}-\bm v_C-\omega L_f\bm J\,\bm i_L\\
            &= (K-1)\,\bm v_C+K_{p,cc}\bm\varepsilon+K_{i,cc}\bm x_{cc}\\
            C\,\dot{\bm v}_C &= \bm i_L-\bm i_g-\omega C\bm J\,\bm v_C\\
            \dot\delta &= K_p\left(P_{ref}-\bm v_C\cdot\bm i_L\right)\left(1-s(V_{th}-|\bm v_C|)-s(|\bm v_C|-V_{hi})\right) &&s(x)=\tfrac12\left(1+\tanh 50x\right)\\
            \dot\theta &= \omega\\
            \bm v_{\alpha\beta} &= \bm R(\theta)\,\bm v_C
          \end{aligned}
$$

The bridge feeds forward $K$ times the capacitor voltage and decouples the inductor's speed voltage; the current integrator supplies the rest in the steady state ($\bm x_{cc}=(1-K)\,\bm v_C/K_{i,cc}$). The power is measured at the capacitor with the filter current.

### Power flow and initialization

$$
\bm i_L=\frac{[P,-Q]^\top}{V}+\omega C\bm J\,[V,0]^\top,\quad
          \bm E_{ss}=[V,0]^\top+\left(R_v\bm I+\omega L_v\bm J\right)\bm i_L;\qquad
          P_{ref}-P=0,\quad |\bm E_{ss}|^2-V_{ref}^2=0 .
$$

Initial state: $\bm v_C=[V,0]^\top$, $\bm i_{ref}=\bm i_L$, $\bm x_{cc}=(1-K)\,\bm v_C/K_{i,cc}$, $\delta=\angle\bm E_{ss}$, $\theta$ = bus angle.

(cmp-GFM_A_C_L)=
## GFM\_A\_C\_L

*Current port* · `components/gfm_a_c_l.py`

GFM\_A\_C\_LC without the terminal capacitor. Without a capacitor the converter cannot be a voltage port, so the grid branch $R_g+jL_g$ between the converter and the port bus is embedded in the device: the filter and grid currents are the same current $\bm i$, the grid inductor is eliminated exactly, and the converter-side PCC voltage is reconstructed.

:::{figure} ./figures/gfm-a-c-l.svg
:label: fig-gfm-a-c-l
:alt: Circuit and block diagram of GFM_A_C_L
:width: 100%

Circuit and control of GFM\_A\_C\_L.
:::

:::{list-table}
:header-rows: 1

* - Symbol
  - Code
  - Default
  - Meaning
* - $\bm i_{ref}$
  - `irefd, irefq`
  - –
  - virtual-admittance current
* - $\bm i$
  - `iLd, iLq`
  - –
  - filter = grid current
* - $\bm x_{cc}$
  - `xccd, xccq`
  - –
  - current-PI integrator
* - $\delta,\theta$
  - `delta, theta`
  - –
  - EMF angle; frame angle
* - $L_f$
  - `Lf`
  - 0.07
  - filter inductor
* - $R_v, L_v$
  - `Rv, Lv`
  - 0.1, 0.01
  - virtual impedance
* - $R_g, L_g$
  - `Rg, Lg`
  - 0, 0
  - embedded grid branch
* - $I_{max}, K_p, K_{p,cc}, K_{i,cc}$
  - `Imax, Kp, Kp_cc, Ki_cc`
  - 1.5, 0.05, 20, 5
  - as GFM\_A\_C\_LC
* - $K$
  - `K`
  - 0.5
  - voltage feedforward gain of the current loop
:::

### Equations

With the port voltage $\bm v_g=\bm R(\theta)^{\top}\bm v_{\alpha\beta}$, the bridge law of GFM\_A\_C\_LC (feedforward of $K$ times the PCC voltage) and $\bm v_{pcc}=\bm d+L_g\dot{\bm i}$:

$$
\begin{aligned}
            \bm d &= \bm v_g+R_g\,\bm i+\omega L_g\bm J\,\bm i\\
            \bm\varepsilon &= \operatorname{sat}_{I_{max}}(\bm i_{ref})-\bm i\\
            \bm u_{cc} &= K_{p,cc}\bm\varepsilon+K_{i,cc}\bm x_{cc}\\
            \left(L_f+(1-K)L_g\right)\dot{\bm i} &= \bm u_{cc}-(1-K)\,\bm d\\
            \bm v_{pcc} &= \bm d+L_g\,\dot{\bm i}\\
            \dot{\bm x}_{cc} &= \bm\varepsilon\\
            L_v\,\dot{\bm i}_{ref} &= \bm E-\bm v_{pcc}-R_v\,\bm i_{ref}-\omega L_v\bm J\,\bm i_{ref}\\
            \dot\delta &= K_p\left(P_{ref}-\bm v_{pcc}\cdot\bm i\right)\\
            \dot\theta &= \omega\\
            \bm i_{\alpha\beta} &= \bm R(\theta)\,\bm i
          \end{aligned}
$$

(From $L_f\dot{\bm i}=-(1-K)\,\bm v_{pcc}+\bm u_{cc}$ and $\bm v_{pcc}=\bm d+L_g\dot{\bm i}$.)

### Power flow and initialization

$$
\bm i=\frac{[P,-Q]^\top}{V},\;
          \bm v_{pcc}=[V,0]^\top+(R_g\bm I+\omega L_g\bm J)\,\bm i,\;
          \bm E_{ss}=\bm v_{pcc}+(R_v\bm I+\omega L_v\bm J)\,\bm i;\quad
          P_{ref}-\bm v_{pcc}\cdot\bm i=0,\;|\bm E_{ss}|^2-V_{ref}^2=0 .
$$

Note that $P_{ref}$ is the power at the converter side of the embedded branch, not at the port bus. Initial state: $\bm i_{ref}=\bm i$, $\bm x_{cc}=\bm v_{pcc}/(2K_{i,cc})$, $\delta=\angle\bm E_{ss}$.

(cmp-GFM_D_L_L)=
## GFM\_D\_L\_L

*Current port* · `components/gfm_d_l_l.py`

Direct GFM: the EMF $\bm E=V_{ref}\,\bm e(\delta)$ sits directly behind $R_f+jL_f$, with no inner loops. Above $I_{th}$ a linear adaptive virtual impedance $Z_{VI}=k_{VI}\max(0,|\bm i_M|-I_{th})\,e^{j\theta_{VI}}$ limits the current. There is no terminal capacitor (current port); an optional grid branch $R_g+jL_g$ is embedded, so filter and line carry the same current $\bm i_M$. With `Freeze` = 1 the angle control is held while the converter voltage $|\bm v_M|$ is outside $V_{th}..V_{hi}$, so the hold ends when the voltage recovers.

:::{figure} ./figures/gfm-d-l-l.svg
:label: fig-gfm-d-l-l
:alt: Circuit and block diagram of GFM_D_L_L
:width: 100%

Circuit and control of GFM\_D\_L\_L.
:::

### States, references, parameters

:::{list-table}
:header-rows: 1

* - Symbol
  - Code
  - Default
  - Meaning
* - $\bm i_M$
  - `iMd, iMq`
  - –
  - converter current
* - $\delta,\theta$
  - `delta, theta`
  - –
  - EMF angle in the frame; frame angle
* - $P_{ref},V_{ref},\omega$
  - `Pref, Vref, wref`
  - references
  - power set point, EMF magnitude, frequency
* - $R_f, L_f$
  - `Rf, Lf`
  - 0.02, 0.07
  - filter
* - $R_g, L_g$
  - `Rg, Lg`
  - 0, 0
  - embedded grid branch
* - $I_{th}, k_{VI}, \theta_{VI}$
  - `Ith, kVI, thetaVI`
  - 1.2, 1.5, 65° (1.1345 rad)
  - adaptive virtual impedance
* - $K_p$
  - `Kp`
  - 0.02
  - P–f droop gain
* - $I_{max}$
  - `Imax`
  - 1.5
  - rated current limit (not used in the equations)
* - `Freeze`
  - `Freeze`
  - 1
  - 1: hold the angle control outside $V_{th}..V_{hi}$; 0: no hold
* - $V_{th}, V_{hi}$
  - `Vth, Vhi`
  - 0.9, 1.1
  - voltage band of the angle control
:::

### Equations

$$
\begin{aligned}
(L_f+L_g)\,\dot{\bm i}_M &= \bm E-\bm v_t-(R_f+R_g)\,\bm i_M-\omega(L_f+L_g)\bm J\,\bm i_M-Z_{VI}(|\bm i_M|)\,\bm i_M\\
\bm v_M &= \bm v_t+(R_g+\omega L_g\bm J)\,\bm i_M+L_g\,\dot{\bm i}_M\\
\dot\delta &= K_p\left(P_{ref}-\bm v_M\cdot\bm i_M\right)\left(1-\mathrm{Freeze}\left(s(V_{th}-|\bm v_M|)+s(|\bm v_M|-V_{hi})\right)\right)\\
\dot\theta &= \omega,\qquad \bm i_{\alpha\beta}=\bm R(\theta)\,\bm i_M
\end{aligned}
$$

### Power flow and initialization

With $\bm i=[P,-Q]^\top/V$, $\bm v_M=[V,0]^\top+(R_g\bm I+\omega L_g\bm J)\bm i$ and $\bm E_{ss}=\bm v_M+(R_f\bm I+\omega L_f\bm J)\bm i+Z_{VI}\bm i$: $P_{ref}-\bm v_M\cdot\bm i=0$, $|\bm E_{ss}|^2-V_{ref}^2=0$. Initial state: $\bm i_M=\bm i$, $\delta=\angle\bm E_{ss}$.
