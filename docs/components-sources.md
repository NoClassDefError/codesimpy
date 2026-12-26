---
title: Sources and passive devices
label: cmp-sources
---

Notation, units and port conventions are on the [component library page](#cmp-conventions).

(cmp-Infbus)=
## Infbus

*Voltage port* · `components/infbus.py`

Ideal voltage source rotating at $\omega_0\,\omega_{ref}$ whose amplitude follows $A_{ref}$ with a first-order lag and whose phase is offset by $\varphi_{ref}$. It is the slack bus of the power flow; a fault is applied by changing $A_{ref}(t)$, a frequency ramp by $\omega_{ref}(t)$ and a phase jump by $\varphi_{ref}(t)$ (the compliance tests drive all three). `wref` and `phref` may be left out of the netlist (1 and 0).

### States, references, parameters

:::{list-table}
:header-rows: 1

* - Symbol
  - Code
  - Default
  - Meaning
* - $\theta$
  - `theta`
  - –
  - source angle (frame angle)
* - $A$
  - `A`
  - –
  - voltage amplitude
* - $A_{ref}$
  - `Aref`
  - reference
  - amplitude reference
* - $\omega_{ref}$
  - `wref`
  - reference, 1
  - frequency reference (pu)
* - $\varphi_{ref}$
  - `phref`
  - reference, 0
  - phase offset (rad)
* - $\omega_0$
  - `w0`
  - 1.0
  - source frequency
* - $k_A$
  - `kA`
  - 100
  - amplitude tracking gain
* - $\theta_0$
  - `angle`
  - 0
  - voltage angle of the power flow (rad)
:::

### Equations

$$
\dot\theta=\omega_0\,\omega_{ref},\qquad \dot A = k_A\,(A_{ref}-A),\qquad \bm v_{\alpha\beta}=A\,\bm e(\theta+\varphi_{ref}).
$$

### Power flow and initialization

$$
V-A_{ref}=0,\qquad \theta=\theta_0+\varphi_{ref} \quad\text{(slack)};\qquad x_0=[\theta,\;V].
$$

Only the amplitude equation is an initialization residual. `convertToAnotherBase` does nothing: the source is always on the system base.

(cmp-ZeroCurrent)=
## ZeroCurrent

*Current port* · `components/zero_current.py`

Closes a bus that has only a voltage device. No states.

$$
\bm i_{\alpha\beta}=\bm 0,\qquad P=0,\quad Q=0.
$$

(cmp-Capacitor)=
## Capacitor

*Voltage port* · `components/capacitor.py`

Shunt capacitor with parallel conductance, written in its own frame rotating at $\omega$. Used as the line-charging capacitance of a bus, or as the terminal capacitor of a GFL.

### States and parameters

:::{list-table}
:header-rows: 1

* - Symbol
  - Code
  - Default
  - Meaning
* - $\bm v_C$
  - `vCd, vCq`
  - –
  - capacitor voltage (dq)
* - $\theta_C$
  - `thetaC`
  - –
  - frame angle
* - $C$
  - `C`
  - 0.068
  - capacitance (susceptance at nominal frequency)
* - $G_d$
  - `Gd`
  - 0
  - parallel conductance
* - $\omega$
  - `w`
  - 1.0
  - frame speed
:::

### Equations

$\bm i=\bm R(\theta_C)^{\top}\bm i_{\alpha\beta}$ is the current the capacitor delivers into the network:

$$
\dot{\bm v}_C=\frac{1}{C}\left(-\bm i-G_d\,\bm v_C\right)-\omega\bm J\bm v_C,\qquad
          \dot\theta_C=\omega,\qquad \bm v_{\alpha\beta}=\bm R(\theta_C)\,\bm v_C .
$$

### Power flow and initialization

$$
P+G_dV^2=0,\qquad Q-\omega C V^2=0;\qquad \bm v_C=[V,0]^\top,\;\theta_C=\theta.
$$

Base conversion scales $C$ by $1/k_Z$ and $G_d$ by $k_Z$, with $k_Z=(V_{b,new}^2/S_{b,new})/(V_b^2/S_b)$.
