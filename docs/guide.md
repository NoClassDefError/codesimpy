---
title: Model-building guide
---

How a device model (`Device`) and a study (a SPICE netlist, `.cir`) are written, step by step, using the existing grid-forming converter `GFM_A_C_L` on an infinite bus.

<video src="figures/tutorial-concepts.mp4" poster="figures/tutorial-concepts-poster.png" controls playsinline width="100%"></video>

Video: overview and basic concepts (2 min 43 s). English narration with Chinese and English subtitles.

## Pages of this guide

- [Write a component](./guide-component.md): the equations of a device as a Python class.
- [Write a system as a netlist](./guide-netlist.md): a study in a `.cir` file; the usual way.
- [Netlist reference](./guide-netlist-reference.md): every card, expression and extension.
- [Write a system as a Python class](./guide-python.md): for systems generated or extended by code.
- [Run and troubleshoot](./guide-run.md): in VS Code or from Python, and common errors.
- [Compliance tests](./guide-compliance.md): test a device against IEEE 1547.1, IEEE 2800.2 or RfG.

(guide-overview)=
## Overview

CodeSim models a power network as **devices** (converters, machines, sources, capacitors) connected by an **RL network**. You write two things:

:::{list-table}
:header-rows: 1

* - What
  - Written as
  - Contains
  - Registration
* - Component
  - a Python class derived from `Device`
  - the equations of one device
  - none for built-in components; `@device` for your own
* - System
  - a SPICE netlist (`.cir`), or a Python class derived from `System`
  - one study: devices on buses, network, references, parameters, events, output signals
  - none for a `.cir` file in the workspace; `@system` for a Python class
:::

Initialization, EMT and RMS simulation, small-signal and interaction analysis and the VS Code integration then work without further code.

(guide-concepts)=
## Concepts

- **Per unit and time.** Each device writes its equations in per unit of its own base $(V_b, S_b)$. Derivatives are with respect to $\tau=\omega_b t$, $\omega_b=2\pi f$, so inductances and capacitances are per-unit reactances and susceptances. Times you pass in (simulation time, breakpoints, references) are in seconds.
- **Frames.** Device ports and the network use the stationary $\alpha\beta$ frame. Inside a device you work in its own rotating $dq$ frame, whose angle $\theta$ is a state ([component step 4](#guide-c-theta)). With $\bm R(\theta)=\begin{bmatrix}\cos\theta&-\sin\theta\\\sin\theta&\cos\theta\end{bmatrix}$ and $\bm J=\begin{bmatrix}0&-1\\1&0\end{bmatrix}$, a port vector is rotated in as $\bm x_{dq}=\bm R(\theta)^{\top}\bm x_{\alpha\beta}$ and out as $\bm x_{\alpha\beta}=\bm R(\theta)\,\bm x_{dq}$; $\omega L\bm J\bm i$ is the speed voltage of an inductor in $dq$.
- **Buses and ports.** Bus $i$ has one **voltage port** `Vdev[i]`, which sets the bus voltage, and one **current port** `Idev[i]`, which injects a current. An unused current port is filled with `ZeroCurrent`; a bus without a voltage port is removed from the model exactly ({ref}`guide-reduction`).

:::{list-table}
:header-rows: 1

* - Port type
  - Receives $\bm u$ ($\alpha\beta$)
  - Returns $\bm g$ ($\alpha\beta$)
  - Examples
* - `"Voltage"`
  - current it delivers
  - bus voltage
  - `Infbus`, `Capacitor`, `GFM_A_C_LC`
* - `"Current"`
  - bus voltage
  - current it injects
  - `GFM_A_C_L`, `GFM_D_L_L`, `GFL_C_F_L`, `SG`, `ZeroCurrent`
:::

The output $\bm g$ must be algebraic in the states, so a device whose terminal is an inductor is a current port. Every symbol gets the device index as suffix: state `delta` of the device `"vsg"` is `delta_vsg`.

For the equations of the existing devices and systems, see the [component reference](./components.md) and the [system reference](./systems.md).
