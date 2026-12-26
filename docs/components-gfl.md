---
title: Grid-following converter
label: cmp-gfl
---

Notation, units and port conventions are on the [component library page](#cmp-conventions).

(cmp-GFL_C_F_L)=
## GFL\_C\_F\_L — grid-following converter

*Current port* · `components/gfl_c_f_l.py`

The only grid-following converter in the library. It is fed directly with current references (no outer power or voltage loop) and has a PLL, an inner current PI, FRT/LVRT reactive-current priority and a filter inductor. A terminal capacitor, if needed, is a separate [Capacitor](#cmp-Capacitor) at the same bus. An optional grid impedance $R_g+jL_g$ can be embedded so the device can sit directly on an infinite bus. Everything is written in the PLL frame: $\theta$ is the PLL angle.

:::{figure} ./figures/gfl-c-f-l.svg
:label: fig-gfl-c-f-l
:alt: Circuit and block diagram of GFL_C_F_L
:width: 100%

Circuit and control of GFL\_C\_F\_L.
:::

### States, references, parameters

:::{list-table}
:header-rows: 1

* - Symbol
  - Code
  - Default
  - Meaning
* - $\bm i=[i_d,i_q]$
  - `id, iq`
  - state
  - filter current (PLL frame)
* - $\bm x_{cc}$
  - `xPIccd, xPIccq`
  - state
  - current-PI integrators
* - $\theta$
  - `theta`
  - state
  - PLL angle
* - $x_{PLL}$
  - `xPLL`
  - state
  - PLL integrator
* - $I_{d,ref}, I_{q,ref}$
  - `Idref, Iqref`
  - reference
  - current references
* - $L$
  - `L`
  - 0.07
  - filter inductor
* - $K_{p,cc}, K_{i,cc}$
  - `Kpcc, Kicc`
  - 0.3, 1
  - current PI
* - $R_g, L_g$
  - `Rg, Lg`
  - 0, 0
  - embedded grid impedance (0 = none)
* - $K_{p,PLL}, K_{i,PLL}$
  - `KpPll, KiPll`
  - 0.2, 0.02
  - PLL PI
* - $\omega_{min},\omega_{max}$
  - `wPllMin, wPllMax`
  - 0.8, 1.2
  - PLL frequency limits
* - $K_{aw}$
  - `KawPll`
  - 5
  - PLL anti-windup gain
* - $\omega_0$
  - `w0`
  - 1.0
  - nominal frequency
* - $I_{max}$
  - `Imax`
  - 1.5
  - current limit (circle radius)
* - $V_{th}$
  - `Vth`
  - 0.9
  - FRT voltage threshold
* - $K_1$
  - `K1`
  - 1.5
  - FRT reactive-current gain
* - $K$
  - `K`
  - 0.5
  - voltage feedforward gain of the current loop
:::

### Equations

**Measured voltage.** The port voltage is rotated into the PLL frame. If a grid impedance is embedded, the converter-terminal voltage is reconstructed from it as a quasi-steady drop at $\omega_0$:

$$
\bm v=\bm R(\theta)^{\top}\bm v_{\alpha\beta}+R_g\,\bm i+\omega_0L_g\bm J\,\bm i .
$$

**PLL** with frequency limit and anti-windup:

$$
\omega_{raw}=\omega_0+K_{p,PLL}\,v_q+K_{i,PLL}\,x_{PLL},\qquad
          \omega=\operatorname{clip}(\omega_{raw},\omega_{min},\omega_{max}),\qquad
          \dot x_{PLL}=v_q+K_{aw}\left(\omega-\omega_{raw}\right),\qquad\dot\theta=\omega .
$$

**FRT.** Below $V_{th}$ the FRT mode injects a reactive current proportional to the voltage dip, with reactive-current priority, and keeps $I_{d,ref}$ as far as the capacity allows (Eq. (3) of the paper in the [overview](#cmp-overview)). The mode switch is smoothed in $|\bm v|-V_{th}$ by a steep logistic $m$:

$$
\begin{aligned}
            m &= \tfrac12\left(1+\tanh\!\left(50\,(V_{th}-|\bm v|)\right)\right)\\
            i_q^{\star} &= (1-m)\,I_{q,ref}-m\,\min\!\left(I_{max},\,K_1(V_{th}-|\bm v|)\right)\\
            i_d^{\star} &= \min\!\left(I_{d,ref},\,\sqrt{\operatorname{pos}\!\left(I_{max}^2-(i_q^{\star})^2\right)}\right)
          \end{aligned}
$$

A negative $i_q$ injects reactive power ($Q=-v_d i_q$ when $v_q=0$).

**Current loop and filter.** The bridge voltage is $\bm v_{conv}=K\bm v+\omega L\bm J\bm i+K_{p,cc}\bm\varepsilon+K_{i,cc}\bm x_{cc}$ with $\bm\varepsilon=\bm i^{\star}-\bm i$ and the voltage feedforward gain $K$. The decoupling term cancels the rotation of the PLL frame, so the filter equation reduces to:

$$
\begin{aligned}
L\,\dot{\bm i} &= \bm v_{conv}-\bm v-\omega L\bm J\,\bm i=(K-1)\,\bm v+K_{p,cc}\,\bm\varepsilon+K_{i,cc}\,\bm x_{cc}\\
\dot{\bm x}_{cc} &= \bm\varepsilon\\
\bm i_{\alpha\beta} &= \bm R(\theta)\,\bm i
\end{aligned}
$$

### Power flow and initialization

$$
P-V\,I_{d,ref}=0,\qquad Q+V\,I_{q,ref}=0 .
$$

Initial state: $\bm i=[P,\,-Q]^\top/V$, $\bm x_{cc}=(1-K)\,\bm v/K_{i,cc}$, $\theta=\theta_{bus}$, $x_{PLL}=0$.

### RMS model

$x_{PLL}$ stays differential; the currents and current-PI integrators are algebraic.
