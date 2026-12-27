---
title: Write a component
label: guide-component
---

The example is `GFM_A_C_L` (`codesimpy/components/gfm_a_c_l.py`): a virtual-admittance grid-forming converter with a current PI loop, a circular current limit and a filter inductor, with the grid branch $R_g+jL_g$ embedded. The whole file is at the end of the section.

<video src="figures/tutorial-component.mp4" poster="figures/tutorial-component-poster.png" controls playsinline width="100%"></video>

Video: design the converter, write its class and initialize it (3 min 55 s). English narration with Chinese subtitles.

(guide-c-plan)=
## Step 1 — Plan the model

Without a terminal capacitor the converter's terminal is an inductor, so it is a **current port**. Its states, references and parameters:

:::{list-table}
:header-rows: 1

* - Math
  - Code
  - Kind
  - Meaning
* - $\bm i_u$
  - `irefd, irefq`
  - state 0–1
  - virtual-admittance current: the unlimited reference (the limited one is $\bm i_{ref}$, 3c)
* - $\bm i_L$
  - `iLd, iLq`
  - state 2–3
  - filter current = grid current
* - $\bm x_{cc}$
  - `xccd, xccq`
  - state 4–5
  - current-PI integrator
* - $\delta$
  - `delta`
  - state 6
  - internal-voltage angle inside the frame
* - $\theta$
  - `theta`
  - state 7
  - frame angle
* - $P_{ref}, V_{ref}, \omega$
  - `Pref, Vref, wref`
  - references
  - power set point, internal-voltage magnitude, frequency
* - $L_f, R_v, L_v$
  - `Lf, Rv, Lv`
  - parameters
  - filter inductor, virtual impedance
* - $I_{max}, K_p, K_{pc}, K_{ic}, K$
  - `Imax, Kp, Kp_cc, Ki_cc, K`
  - parameters
  - current limit, droop gain, current-PI gains, voltage feedforward gain
:::

The control structure (all vectors in the device $dq$ frame):

:::{figure} figures/gfm-a-c-l-control.png
:alt: Circuit and control diagram of GFM_A_C_L

Top: the bridge voltage $\bm v^{*}$ drives the filter $L_f$; the terminal voltage $\bm v_t$ (the port voltage) connects through the grid branch $R_g+jL_g$, a branch of the network, to the grid voltage $\bm v_g$. Without a terminal capacitor $\bm i_g=\bm i_L$. Bottom: the droop (APC) sets the angle $\delta$ of the internal voltage $\bm v_s$ of magnitude $V_{ref}$ ($V$ in the figure); the voltage difference $\bm e=\bm v_s-\bm v_t$ drives the virtual admittance $\bm Z_v^{-1}(s)$ to give $\bm i_u$, the circular limiter gives $\bm i_{ref}$, and the current loop gives $\bm v^{*}$.
:::

(guide-c-constructor)=
## Step 2 — Class and constructor

Subclass `Device` and pass the port type, the parameters with their defaults (per unit of the device base), the state names and the reference names. The state order chosen here is the order of `f`, of the initial state and of the indices in step 4.

```{code} python
:caption: class and constructor
class GFM_A_C_L(Device):
    """GFM · A: virtual admittance + current PI · C: circular limit on the current reference · L: no terminal capacitor (current port; the port voltage is the PCC voltage)."""

    def __init__(self, Vb: float, Sb: float, index: str) -> None:
        super().__init__(
            Vb, Sb, "Current", index,
            {
                "Lf": 0.07, "Rv": 0.1, "Lv": 0.01,
                "Imax": 1.5, "Kp": 0.05,
                "Kp_cc": 20.0, "Ki_cc": 5.0, "K": 0.5,
            },
            ("irefd", "irefq", "iLd", "iLq", "xccd", "xccq",
             "delta", "theta"),
            ("Pref", "Vref", "wref"),
        )
```

`Device.__init__` creates the symbols, suffixed with the device index: `self.x` (states), `self.u` (port input, here the terminal voltage $\bm v_{\alpha\beta}$), `self.uref` (references) and `self.p[name]["sym"]` (parameters; the value is in `self.p[name]["num"]`). It then calls `getStateAndOutputEquationsSym` (step 3) once and stores `f` and `g`.

(guide-c-equations)=
## Step 3 — State and output equations

`getStateAndOutputEquationsSym` returns `f` ($d\bm x/d\tau$, one row per state, in state order) and `g` (the port output in $\alpha\beta$). Write parameters as symbols so they can be changed without rebuilding, and use only differentiable functions (`sp.Abs`, `sp.sqrt`, `sp.tanh`; no `Piecewise`, `Min`/`Max` or `if`). The method is built in six parts.

### 3a. Symbols and rotation

Unpack states and references and build $\bm J$ and $\bm R(\theta)$.

```{code} python
:caption: getStateAndOutputEquationsSym — symbols
def getStateAndOutputEquationsSym(self):
    iref = sp.Matrix(self.x[0:2])
    current = sp.Matrix(self.x[2:4])
    xcc = sp.Matrix(self.x[4:6])
    delta, theta = self.x[6:8]
    Pref, Vref, w = self.uref
    pccVoltageStationary = sp.Matrix(self.u)

    p = lambda name: self.p[name]["sym"]
    J = sp.Matrix([[0, -1], [1, 0]])
    rotation = sp.Matrix([
        [sp.cos(theta), -sp.sin(theta)],
        [sp.sin(theta), sp.cos(theta)],
    ])
```

### 3b. Port voltage

The port voltage is the terminal (PCC) voltage, rotated into the frame: $\bm v_t=\bm R(\theta)^{\top}\bm v_{\alpha\beta}$. The device contains no grid impedance. When the PCC has no capacitor, the grid branch $R_g+jL_g$ is a branch of the network and RLGrid removes the PCC exactly with its KCL ({ref}`guide-reduction`).

```{code} python
:caption: getStateAndOutputEquationsSym — port voltage
# The port voltage is the PCC voltage. A grid branch behind a PCC without a
# capacitor is handled by the network (RLGrid.localDAEreduction).
pccVoltage = rotation.T * pccVoltageStationary
```

### 3c. Circular current limit

The unlimited current $\bm i_u$ from the virtual admittance (3e) is scaled onto the circle $I_{max}$ when it is outside. The code writes the $\min$ with an absolute value so that it can be differentiated.

$$
\bm i_{ref}=\bm i_u\,\min\!\left(1,\;\frac{I_{max}}{|\bm i_u|}\right)
$$

```{code} python
:caption: getStateAndOutputEquationsSym — current limit
squaredMagnitude = iref.dot(iref)
denominator = sp.sqrt((
    squaredMagnitude + p("Imax")**2
    + sp.Abs(squaredMagnitude - p("Imax")**2)
) / 2)
limitedReference = p("Imax") * iref / denominator
```

### 3d. Current loop and filter

The bridge voltage command feeds forward a part $K$ of the terminal voltage, decouples the filter's speed voltage and adds a PI on the current error:

$$
\begin{aligned}
\bm v^{*} &= K\,\bm v_t+\omega L_f\bm J\,\bm i_L+\left(K_{pc}+\frac{K_{ic}}{s}\right)\left(\bm i_{ref}-\bm i_L\right)\\
K &= 0.5\quad\text{(default)}
\end{aligned}
$$

The integral part is the state $\bm x_{cc}$ (`xccd, xccq`). With $\bm v^{*}$ in the filter inductor, $L_f\,d\bm i_L/d\tau = \bm v^{*}-\bm v_t-\omega L_f\bm J\,\bm i_L$, so the speed voltages cancel:

$$
L_f\,\frac{d\bm i_L}{d\tau}=\left(K_{pc}+\frac{K_{ic}}{s}\right)\left(\bm i_{ref}-\bm i_L\right)-(1-K)\,\bm v_t
$$

```{code} python
:caption: getStateAndOutputEquationsSym — current loop
currentError = limitedReference - current
controllerVoltage = (
    p("Kp_cc") * currentError + p("Ki_cc") * xcc
)
# Converter voltage = controller output + K times the PCC voltage (feedforward).
dcurrent = (controllerVoltage - (1 - p("K")) * pccVoltage) / p("Lf")
```

These equations are linear in the port voltage $\bm v_t$. That is what lets RLGrid remove a PCC without capacitor exactly: with the grid branch, $\bm v_t=\bm v_g+R_g\bm i+L_g\,d\bm i/d\tau$ and $d\bm i/d\tau$ depends linearly on $\bm v_t$, which gives the effective inductance $L_f+(1-K)L_g$.

### 3e. Droop and virtual admittance

The droop (APC) moves the angle $\delta$ of the internal voltage $\bm v_s$ with the power error. The voltage difference $\bm e$ drives the virtual admittance (AVC), whose current $\bm i_u$ is the unlimited reference:

$$
\begin{aligned}
\dot\delta &= K_p\left(P_{ref}-\bm v_t\cdot\bm i_L\right)\\
\bm v_s &= V_{ref}\begin{bmatrix}\cos\delta\\\sin\delta\end{bmatrix}\\
\bm e &= \bm v_s-\bm v_t\\
\bm i_u &= \bm Z_v^{-1}(s)\,\bm e,\qquad \bm Z_v(s)=R_v\bm I+L_v\left(s\bm I+\omega\bm J\right)
\end{aligned}
$$

The code writes $\bm Z_v^{-1}(s)$ as the state equation of $\bm i_u$ (`diref`).

```{code} python
:caption: getStateAndOutputEquationsSym — droop and virtual admittance
ddelta = p("Kp") * (
    Pref - pccVoltage.dot(current)
)
internalVoltage = Vref * sp.Matrix([
    sp.cos(delta), sp.sin(delta),
])
diref = (
    internalVoltage - pccVoltage - p("Rv") * iref
    - w * p("Lv") * J * iref
) / p("Lv")
```

### 3f. Return f and g

The rows of `f` follow the state order of step 2; the last row is the frame angle. The output is the current rotated back to $\alpha\beta$.

$$
\begin{aligned}
\bm f &= \left[\frac{d\bm i_u}{d\tau},\;\frac{d\bm i_L}{d\tau},\;\frac{d\bm x_{cc}}{d\tau},\;\dot\delta,\;\dot\theta\right],\qquad
\frac{d\bm x_{cc}}{d\tau}=\bm i_{ref}-\bm i_L,\quad \dot\theta=\omega\\
\bm g &= \bm i_{\alpha\beta}=\bm R(\theta)\,\bm i_L
\end{aligned}
$$

```{code} python
:caption: getStateAndOutputEquationsSym — return
return (
    list(diref) + list(dcurrent) + list(currentError)
    + [ddelta, w],                    # f
    list(rotation * current),         # g
)
```

(guide-c-theta)=
## Step 4 — The frame angle θ and the RMS states

Two class attributes, given as positions in the state list:

```{code} python
:caption: class attributes
thetaIndices = (7,)
rmsDynamicIndices = (6,)  # delta
```

**What $\theta$ is.** $\theta$ is the angle of the device's own $dq$ frame measured in the stationary $\alpha\beta$ frame. Every vector inside the device ($\bm i_L$, $\bm i_u$, $\bm x_{cc}$, $\bm v_s$) is written in this frame, and $\bm R(\theta)$ connects it to the port. In `GFM_A_C_L` the frame turns at the frequency reference, $\dot\theta=\omega$, and the internal voltage sits at $\delta$ *inside* it, so its absolute angle is $\theta+\delta$ and its frequency $\omega+\dot\delta$. $\theta$ is the clock of the frame; $\delta$ is the load angle that the droop moves.

**Why it is special.** In steady state every other state is constant, but $\theta$ keeps growing ($\dot\theta=\omega\ne0$). So:

- **Initialization.** The states in `thetaIndices` have no steady-state equation. All other rows must satisfy $f=0$ and are solved; $\theta$ is held at the value from `initFromPowerFlow` (step 6), normally the bus angle so the frame is aligned with the bus voltage.
- **RMS model.** The RMS model is written in a common $DQ$ frame turning at 1 pu, and each $\theta$ is measured relative to it: its row becomes $\dot\theta=\omega-1$, which is zero in steady state at nominal frequency. $\theta$ always stays differential.
- **Absolute angle.** Only angle differences matter physically. One device, the infinite bus, fixes the reference angle in the power flow.

$\theta$ in each existing device:

:::{list-table}
:header-rows: 1

* - Device
  - $\theta$ state
  - $\dot\theta$
  - Meaning
  - Initial value
* - `Infbus`
  - `theta` (0)
  - $\omega_0=1$
  - angle of the grid voltage $A\,[\cos\theta,\sin\theta]$
  - bus angle (0: the slack fixes it)
* - `Capacitor`
  - `thetaC` (2)
  - $\omega=1$
  - a frame at nominal speed in which the capacitor voltage is written
  - bus angle, so $\bm v_C=[V,0]$
* - `GFM_A_C_L`, `GFM_A_C_LC`
  - `theta`
  - $\omega_{ref}$
  - control frame at the frequency reference; the internal voltage is at $\delta$ inside it
  - bus angle
* - `GFL_C_F_L`
  - `theta` (4)
  - $\omega_{PLL}$
  - PLL angle: the PLL turns the frame until $v_q=0$
  - bus angle
* - `SG`
  - `theta` (6)
  - $\omega$ (rotor speed, a state)
  - rotor angle: the frame is fixed to the rotor's $d$ axis
  - bus angle − load angle
* - `ZeroCurrent`
  - –
  - –
  - no states
  - –
:::

**RMS states.** `rmsDynamicIndices` lists the slow states that stay differential in the RMS model besides $\theta$: here $\delta$. The fast states (currents, integrators of the current loop) become algebraic, $0=f$, and are solved from formulas derived automatically.

(guide-c-powerflow)=
## Step 5 — Power-flow equations

Initialization first solves a power flow in the bus voltage $V$, the bus angle and the injected power $P, Q$. The device returns exactly two equations $=0$. In steady state $\bm i_L=[P,-Q]/V$ in a frame aligned with the bus voltage, so:

$$
\begin{aligned}
\bm v_t &= \begin{bmatrix}V\\0\end{bmatrix}\\
\bm v_s &= \bm v_t+(R_v\bm I+\omega L_v\bm J)\,\bm i_L\\
0 &= P_{ref}-\bm v_t\cdot\bm i_L\\
0 &= |\bm v_s|^2-V_{ref}^2
\end{aligned}
$$

```{code} python
:caption: getPowerFlowEquations
def getPowerFlowEquations(self, V, theta, P, Q):
    del theta
    w = self.uref[2]
    current = sp.Matrix([P / V, -Q / V])
    J = sp.Matrix([[0, -1], [1, 0]])
    pccVoltage = sp.Matrix([V, 0])
    internalVoltage = (
        pccVoltage + self.p["Rv"]["num"] * current
        + w * self.p["Lv"]["num"] * J * current
    )
    return [
        self.uref[0] - pccVoltage.dot(current),
        internalVoltage.dot(internalVoltage) - self.uref[1] ** 2,
    ]
```

References appear as symbols (`self.uref`; their values are substituted at the initialization time) and parameters as numbers (`self.p[name]["num"]`).

(guide-c-init)=
## Step 6 — Initial state

From the power-flow result, return a value for every state, in state order. The guess needs to be on the right branch; the exact steady state is then solved from $f=0$.

$$
\begin{aligned}
\bm i_u &= \bm i_L=\frac{[P,-Q]^\top}{V}, & \bm x_{cc} &= \frac{(1-K)\,\bm v_t}{K_{ic}}\\
\delta &= \angle\bm v_s, & \theta &= \theta_{bus}
\end{aligned}
$$

($\bm x_{cc}$ supplies the part $(1-K)\,\bm v_t$ that the bridge does not feed forward.)

```{code} python
:caption: initFromPowerFlow
def initFromPowerFlow(self, V, theta, P, Q):
    w = 1.0
    current = np.array([P / V, -Q / V])
    J = np.array([[0.0, -1.0], [1.0, 0.0]])
    pccVoltage = np.array([V, 0.0])
    internalVoltage = (
        pccVoltage + self.p["Rv"]["num"] * current
        + w * self.p["Lv"]["num"] * J @ current
    )
    xcc = (1 - self.p["K"]["num"]) * pccVoltage / self.p["Ki_cc"]["num"]  # the PI supplies what the feedforward leaves out
    delta = np.arctan2(internalVoltage[1], internalVoltage[0])
    return np.r_[current, current, xcc, delta, theta]
```

(guide-c-signals)=
## Step 7 — Output signals (optional)

Every system already returns the bus signals (|V|, angle, P, Q, line currents) and all states. Return from `calculateSignals` only what is neither: here the terminal voltage and its power, because the PCC may be a bus without a voltage device. `x` has one row per time sample and the device's states as columns, `u` is the port input in $\alpha\beta$ on the device base (the terminal voltage of a current-port device), `uref` the references. The values are on the device base; the frontend shows them under the component.

```{code} python
:caption: calculateSignals
def calculateSignals(self, time_s, x, u, uref):
    """Terminal (PCC) voltage and its power: the PCC may be a bus without a voltage device."""
    x, u = np.asarray(x), np.asarray(u)
    current, theta = x[:, 2:4], x[:, 7]
    cos, sin = np.cos(theta), np.sin(theta)
    vd = cos * u[:, 0] + sin * u[:, 1]
    vq = -sin * u[:, 0] + cos * u[:, 1]
    return {
        "pccVoltage": np.hypot(vd, vq),
        "activePower": vd * current[:, 0] + vq * current[:, 1],
        "reactivePower": vq * current[:, 0] - vd * current[:, 1],
    }
```

:::{note}
**No registration.** A component is a plain `Device` subclass that a system imports and creates. Put your own in your workspace next to the system that uses it (the workspace folder is on the import path), or in `codesimpy/components/`.
:::

::::{dropdown} Full file: codesimpy/components/gfm_a_c_l.py
```{code} python
:caption: codesimpy/components/gfm_a_c_l.py
"""GFM_A_C_L: Virtual-admittance GFM without a PCC capacitor."""

import numpy as np
import sympy as sp

from ..core import Device

class GFM_A_C_L(Device):
    """GFM · A: virtual admittance + current PI · C: circular limit on the current reference · L: no terminal capacitor (current port; the port voltage is the PCC voltage)."""
    thetaIndices = (7,)
    rmsDynamicIndices = (6,)  # delta

    def __init__(self, Vb: float, Sb: float, index: str) -> None:
        super().__init__(
            Vb, Sb, "Current", index,
            {
                "Lf": 0.07, "Rv": 0.1, "Lv": 0.01,
                "Imax": 1.5, "Kp": 0.05,
                "Kp_cc": 20.0, "Ki_cc": 5.0, "K": 0.5,
            },
            ("irefd", "irefq", "iLd", "iLq", "xccd", "xccq",
             "delta", "theta"),
            ("Pref", "Vref", "wref"),
        )

    def getStateAndOutputEquationsSym(self):
        iref = sp.Matrix(self.x[0:2])
        current = sp.Matrix(self.x[2:4])
        xcc = sp.Matrix(self.x[4:6])
        delta, theta = self.x[6:8]
        Pref, Vref, w = self.uref
        pccVoltageStationary = sp.Matrix(self.u)

        p = lambda name: self.p[name]["sym"]
        J = sp.Matrix([[0, -1], [1, 0]])
        rotation = sp.Matrix([
            [sp.cos(theta), -sp.sin(theta)],
            [sp.sin(theta), sp.cos(theta)],
        ])

        # The port voltage is the PCC voltage. A grid branch behind a PCC without a
        # capacitor is handled by the network (RLGrid.localDAEreduction).
        pccVoltage = rotation.T * pccVoltageStationary

        squaredMagnitude = iref.dot(iref)
        denominator = sp.sqrt((
            squaredMagnitude + p("Imax")**2
            + sp.Abs(squaredMagnitude - p("Imax")**2)
        ) / 2)
        limitedReference = p("Imax") * iref / denominator
        currentError = limitedReference - current
        controllerVoltage = (
            p("Kp_cc") * currentError + p("Ki_cc") * xcc
        )
        # Converter voltage = controller output + K times the PCC voltage (feedforward).
        dcurrent = (controllerVoltage - (1 - p("K")) * pccVoltage) / p("Lf")

        internalVoltage = Vref * sp.Matrix([
            sp.cos(delta), sp.sin(delta),
        ])
        diref = (
            internalVoltage - pccVoltage - p("Rv") * iref
            - w * p("Lv") * J * iref
        ) / p("Lv")
        ddelta = p("Kp") * (
            Pref - pccVoltage.dot(current)
        )

        outputCurrent = rotation * current
        return (
            list(diref) + list(dcurrent) + list(currentError)
            + [ddelta, w],
            list(outputCurrent),
        )

    def getPowerFlowEquations(self, V, theta, P, Q):
        del theta
        w = self.uref[2]
        current = sp.Matrix([P / V, -Q / V])
        J = sp.Matrix([[0, -1], [1, 0]])
        pccVoltage = sp.Matrix([V, 0])
        internalVoltage = (
            pccVoltage + self.p["Rv"]["num"] * current
            + w * self.p["Lv"]["num"] * J * current
        )
        return [
            self.uref[0] - pccVoltage.dot(current),
            internalVoltage.dot(internalVoltage) - self.uref[1] ** 2,
        ]

    def initFromPowerFlow(self, V, theta, P, Q):
        w = 1.0
        current = np.array([P / V, -Q / V])
        J = np.array([[0.0, -1.0], [1.0, 0.0]])
        pccVoltage = np.array([V, 0.0])
        internalVoltage = (
            pccVoltage + self.p["Rv"]["num"] * current
            + w * self.p["Lv"]["num"] * J @ current
        )
        delta = np.arctan2(internalVoltage[1], internalVoltage[0])
        xcc = (1 - self.p["K"]["num"]) * pccVoltage / self.p["Ki_cc"]["num"]  # the PI supplies what the feedforward leaves out
        return np.r_[current, current, xcc, delta, theta]

    def calculateSignals(self, time_s, x, u, uref):
        """Terminal (PCC) voltage and its power: the PCC may be a bus without a voltage device."""
        x, u = np.asarray(x), np.asarray(u)
        current, theta = x[:, 2:4], x[:, 7]
        cos, sin = np.cos(theta), np.sin(theta)
        vd = cos * u[:, 0] + sin * u[:, 1]
        vq = -sin * u[:, 0] + cos * u[:, 1]
        return {
            "pccVoltage": np.hypot(vd, vq),
            "activePower": vd * current[:, 0] + vq * current[:, 1],
            "reactivePower": vq * current[:, 0] - vd * current[:, 1],
        }
```
::::

## Use it in a netlist

Mark a component with `@device` so a netlist can use it by name (load its file with `.hdl` if it is not in the workspace):

```python
from codesimpy import Device, device

@device                    # or @device(name="MyGFM")
class MyGFM(Device):
    ...
```
