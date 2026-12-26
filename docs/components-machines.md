---
title: Rotating machines
label: cmp-machines
---

Notation, units and port conventions are on the [component library page](#cmp-conventions).

(cmp-SG)=
## SG — synchronous generator

*Current port* · `components/sg.py`

Eighth-order machine: stator and rotor flux linkages in the rotor $dq$ frame (one d-axis damper, one field winding, one q-axis damper), a first-order AVR with reactive droop, and a speed governor lumped with the damping.

:::{figure} ./figures/sg-circuit.svg
:label: fig-sg-circuit
:alt: d- and q-axis circuits of the synchronous generator with coupled windings
:width: 85%

Circuits of the SG in the rotor frame: (a) $d$ axis, (b) $q$ axis. The windings are magnetically coupled: the label next to a winding is its self-reactance, the label on an arrow the mutual reactance (the entries of $\bm X_d$ and $\bm X_q$). Dots mark the winding polarity. Per unit, normalized time.
:::

:::{figure} ./figures/sg-control.svg
:label: fig-sg-control
:alt: Block diagram of the SG controls
:width: 85%

Swing equation, governor droop and voltage regulator of the SG.
:::

### States and references

:::{list-table}
:header-rows: 1

* - Symbol
  - Code
  - Meaning
* - $\psi_d,\psi_{kd},\psi_{fd}$
  - `psi_d, psi_kd, psi_fd`
  - d-axis stator, damper and field flux
* - $\psi_q,\psi_{kq}$
  - `psi_q, psi_kq1`
  - q-axis stator and damper flux
* - $v_r$
  - `vr`
  - AVR output
* - $\theta$
  - `theta`
  - rotor (frame) angle
* - $\omega$
  - `w`
  - rotor speed
* - $P_{ref}, V_{d,ref}, V_{q,ref}, \omega_{ref}$
  - `Pref, Vdref, Vqref, wref`
  - mechanical power, AVR voltage set point, (power flow only), speed reference
:::

### Parameters

:::{list-table}
:header-rows: 1

* - Code
  - Default
  - Meaning
  - Code
  - Default
  - Meaning
* - `Rs`
  - 0.003
  - stator resistance
  - `Xl`
  - 0.15
  - stator leakage
* - `Rfd`
  - 0.000605
  - field resistance
  - `Xad`, `Xaq`
  - 1.66, 1.61
  - d/q magnetizing reactance
* - `R1d`
  - 0.0284
  - d damper resistance
  - `Xfd`
  - 0.1649
  - field leakage
* - `R1q`
  - 0.0650
  - q damper resistance
  - `Xf1d`
  - 0
  - field–damper mutual leakage
* - `Ka`, `Ta`
  - 120, 0.15
  - AVR gain and time constant
  - `X1d`, `X1q`
  - 0.1714, 0.1066
  - damper leakages
* - `Kq`
  - 0.1
  - reactive droop of the AVR
  - `Vf0`
  - 0
  - exciter output offset (in $E_{fd}$ units)
* - `M`
  - 2
  - inertia
  - `D`, `Kg`
  - 1, 100
  - damping and governor gain
* - `w0`
  - 1
  - initial speed
  - `Rsnub`, `Csnub`
  - 1e4, 1e-4
  - declared, not used in the equations
:::

The electrical defaults are Kundur's Example 4.1 machine (555 MVA, 60 Hz; *Power System Stability and Control*, Sec. 4.2), given as standard parameters in `KUNDUR_EXAMPLE_4_1` and converted with the classical definitions. The q axis uses the salient-pole form (one damper: $X_q, X''_q, T''_{q0}$). The solver integrates in per-unit time $\tau=\omega_b t$, so converting time constants in seconds to resistances needs the rated frequency: `SG(Vb, Sb, index, standard=None, frequency_Hz=60)`.

- `SG.standardToFundamental(Xd, Xq, Xl, Xdp, Xdpp, Xqpp, Td0p, Td0pp, Tq0pp, Ra, frequency_Hz)` returns the fundamental parameters (time constants in seconds).
- `sg.standardParameters(frequency_Hz)` returns the standard parameters implied by the current fundamental ones (Kundur Eqs. 4.41–4.42).
- `sg.setStandardParameters(frequency_Hz, H=None, **standard)` replaces some or all of them in place and, if `H` is given, sets $M = 2H\omega_b$.

### Flux–current relation

$$
\begin{aligned}
\bm X_d &= \begin{bmatrix}X_l+X_{ad} & X_{ad} & X_{ad}\\ X_{ad} & X_{1d}+X_{ad} & X_{ad}+X_{f1d}\\ X_{ad} & X_{ad}+X_{f1d} & X_{fd}+X_{ad}\end{bmatrix}\\
\bm X_q &= \begin{bmatrix}X_l+X_{aq} & X_{aq}\\ X_{aq} & X_{aq}+X_{1q}\end{bmatrix}
\end{aligned}
$$

$$
\begin{aligned}
\begin{bmatrix}i'_d\\ i_{kd}\\ i_{fd}\end{bmatrix} &= \bm X_d^{-1}\begin{bmatrix}\psi_d\\ \psi_{kd}\\ \psi_{fd}\end{bmatrix}\\
\begin{bmatrix}i'_q\\ i_{kq}\end{bmatrix} &= \bm X_q^{-1}\begin{bmatrix}\psi_q\\ \psi_{kq}\end{bmatrix}\\
i_d &= -i'_d,\qquad i_q=-i'_q
\end{aligned}
$$

The inverses are stored as parameters `Gd11…Gd33` and `Gq11…Gq22` and are recomputed on a base change. $i_d, i_q$ are the stator currents injected into the bus.

### Equations

With $\bm v=\bm R(\theta)^{\top}\bm v_{\alpha\beta}$, $P=\bm v\cdot\bm i$, $Q=v_q i_d-v_d i_q$:

$$
\begin{aligned}
            \dot\psi_d &= v_d+R_s i_d+\omega\psi_q\\
            \dot\psi_q &= v_q+R_s i_q-\omega\psi_d\\
            \dot\psi_{kd} &= -R_{1d}\,i_{kd}\\
            \dot\psi_{kq} &= -R_{1q}\,i_{kq}\\
            \dot\psi_{fd} &= \tfrac{R_{fd}}{X_{ad}}(V_{f0}+v_r)-R_{fd}\,i_{fd}\\
            \dot v_r &= \frac{-v_r+K_a\left(V_{d,ref}-|\bm v|-K_qQ\right)}{T_a}\\
            \dot\theta &= \omega\\
            \dot\omega &= \frac{P_{ref}-P-(D+K_g)(\omega-\omega_{ref})}{M}
          \end{aligned}
$$

$$
\bm i_{\alpha\beta}=\bm R(\theta)\,[i_d,\;i_q]^\top .
$$

### Power flow and initialization

The power flow is the equilibrium of the dynamic model at synchronous speed $\omega=\omega_0$. The governor ($\dot\omega=0$) fixes the active power. The AVR is proportional, so $\dot v_r=0$ and $\dot\psi_{fd}=0$ give $X_{ad}i_{fd}=V_{f0}+K_a e$ with a non-zero steady-state error $e$: the terminal voltage does not settle at $V_{d,ref}$.

$$
P-P_{ref}-(D+K_g)(\omega_{ref}-\omega_0)=0,\qquad
          X_{ad}\,i_{fd}(V,P,Q)-V_{f0}-K_a\left(V_{d,ref}-V-K_qQ\right)=0 .
$$

$i_{fd}(V,P,Q)$ is the steady-state field current from the classical phasor diagram with $X_q=X_l+X_{aq}$ at $\omega_0$. The two candidate load angles $\delta$ and $\delta+\pi$ differ only in the sign of every $dq$ quantity; the one with positive field current is taken. Initialization builds the fluxes from that solution and sets $v_r=X_{ad}i_{fd}-V_{f0}$, $\theta=\theta_{bus}-\delta$, $\omega=\omega_0$. Every equation except $\dot\theta$ is an initialization residual. $V_{q,ref}$ does not enter the model.

### RMS model

$v_r$ and $\omega$ stay differential; every flux is algebraic. The damper currents then vanish and $X_{ad}i_{fd}=E_{fd}$, so the machine is the AVR-driven voltage $E_{fd}$ behind $X_d/X_q$, with the swing equation in $\omega$.

(cmp-SG_TG_PSS)=
## SG\_TG\_PSS — synchronous generator with governor, turbine and PSS

`components/sg_tg_pss.py`. The machine, the AVR, the per-unit conventions and the power flow are those of [SG](#cmp-SG). The instantaneous governor `Kg` of SG is replaced by a governor, a valve and a turbine, and a PSS is added to the AVR. It is the example device of the RfG compliance tests (`systems/RFG_NL__SG_TG_PSS.cir`).

:::{figure} ./figures/sg-tg-pss-control.svg
:label: fig-sg-tg-pss-control
:alt: Block diagram of governor, turbine, PSS and AVR
:width: 100%

Governor, turbine, PSS and AVR of SG\_TG\_PSS. The machine is that of the SG.
:::

| Parameter | Default | Meaning |
|---|---|---|
| `R` | 0.05 | droop (pu speed / pu power) |
| `db` | 0 | governor dead band (pu speed) |
| `dPmax` | 1 | governor response range, ±pu of rating (RfG Table 4 ΔP1) |
| `Pmin`, `Pmax` | 0, 1 | limits of the power command |
| `Tg`, `Tt` | 0.2, 0.5 s | valve and turbine lags |
| `Efdmin`, `Efdmax` | 0, 6 | exciter output limits on $E_{fd}=V_{f0}+v_r$ (1 pu: 1 pu open-circuit voltage) |
| `Kpss` | 0 | PSS gain (0: AVR alone) |
| `Tw`, `T1`, `T2` | 3, 0.2, 0.05 s | PSS washout and lead-lag |
| `Vsmax` | 0.1 | PSS output limit |
| `fn` | 50 Hz | turns the time constants in seconds into the solver's time $\tau=2\pi f_n t$ |

States: the eight of SG, then the valve position $P_v$, the mechanical power $P_m$, the washout state $x_w$ and the lead-lag state $x_l$. With $\Delta\omega=\omega_{ref}-\omega$, $\operatorname{dead}(x)=x-\operatorname{sat}(x,-db,db)$, $w_b=2\pi f_n$:

$$
\begin{aligned}
P_c &= \operatorname{sat}\!\left(P_{ref}+\operatorname{sat}\!\left(\operatorname{dead}(\Delta\omega)/R,\,-dP_{max},\,dP_{max}\right),\,P_{min},\,P_{max}\right),\\
\dot P_v &= (P_c-P_v)/(T_g w_b), \qquad \dot P_m = (P_v-P_m)/(T_t w_b),\\
M\dot\omega &= P_m-P+D\,\Delta\omega,\\
y_w &= (\omega-\omega_0)-x_w, \quad \dot x_w = y_w/(T_w w_b), \quad \dot x_l = (y_w-x_l)/(T_2 w_b),\\
v_{pss} &= \operatorname{sat}\!\left(K_{pss}\left(x_l+\tfrac{T_1}{T_2}(y_w-x_l)\right),\,-V_{smax},\,V_{smax}\right),
\end{aligned}
$$

and $v_{pss}$ is added to the AVR error of SG; the field sees $\operatorname{sat}(V_{f0}+v_r,E_{fd,min},E_{fd,max})$, so a large swing cannot settle at the mirrored equilibrium with negative field current. In the power flow, $P = P_c + D\,(\omega_{ref}-\omega_0)$ replaces the governor row of SG; the initial $P_v=P_m=P$, $x_w=x_l=0$. RMS model: $v_r$, $\omega$, $P_v$, $P_m$, $x_w$, $x_l$ stay differential.
