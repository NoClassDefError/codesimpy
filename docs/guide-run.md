---
title: Run and troubleshoot
label: guide-run
---

To install CodeSim, with or without the VS Code extension, see [Getting started](../README.md#getting-started).

## In VS Code

![alt text](figures/image.png)
1. Select your workspace folder that contains the `.cir` file (and any `@device` component files), then restart the Python backend (power button in the topology toolbar).
2. Select the system by its title, edit the `.param` values, and run {kbd}`EMT`, {kbd}`RMS`, {kbd}`Small signal` or {kbd}`Interaction`; {kbd}`Stop` ends a running simulation and keeps the samples computed so far. Netlist errors are reported with their file and line.
3. Check the equations in Small signal → *Symbolic model*, one device at a time.

<video src="figures/tutorial-run.mp4" poster="figures/tutorial-run-poster.png" controls playsinline width="100%"></video>

Video: run the study and read the result (1 min 24 s). English narration with Chinese and English subtitles.

(guide-run-python)=
## From Python

```{code} python
:caption: session.py
import numpy as np

from codesimpy import NetlistSystem

# A system class from a netlist file; built-in netlists are in codesimpy.systems
# (e.g. codesimpy.systems.IEEE1547_NL__GFM_A_C_LC).
MySMIB = type("my_smib", (NetlistSystem,), {}, netlistFile="my_smib.cir")
p = MySMIB.defaultParameters({"SCR": 2})   # .param overrides
system = MySMIB(p)
print(system.stateNames)

# Operating point: power flow -> initFromPowerFlow -> f = 0 for every non-theta state.
op = system.initialize(ResidualTolerance=p["residualTolerance"])
print("residual", op["initialization"]["residualInfNorm"])

# EMT simulation (time in seconds).
t = np.arange(0.0, p["validationTime_s"], p["outputStep_s"])
emt = system.simulate(t, InitialState=op["state"], Breakpoints_s=p["breakpoints_s"], saveSnapshot=False)

# Small-signal analysis and RMS simulation.
print("unstable poles:", system.smallSignal.analyze(op)["unstablePoleCount"])
rms = system.simulateRMS(t, InitialState=op["state"], Breakpoints_s=p["breakpoints_s"])
print(rms["differentialStateNames"])   # thetas + rmsDynamicIndices
```

## Stages

A system goes through four stages; each one builds what it needs from the previous ones:

| Stage | What happens | VS Code |
|---|---|---|
| Load | Topology and diagram only. A `.cir` file is drawn by the extension while it is edited, without Python | select a system, edit a `.cir` |
| Compile | `system.compile()`: bus reduction, EMT equations, their Jacobian, the power-flow equations with their Jacobians, and the RMS model. `progress=print` reports every step; `stages=("emt",)` builds only a part | cube button |
| Power flow | Newton-type solve with the analytic network Jacobian and the symbolic device Jacobians; the solution is kept and starts the operating point | lightning button |
| Analyses | The operating point uses the symbolic Jacobian; EMT and RMS runs use it with `Radau`, `BDF` and `LSODA` (explicit methods use none) | Signals panel |

`system.initialize()`, `simulate()` and the other methods compile what is missing. A new parameter value is only substituted into the compiled functions. A new structure (buses, branches, devices, `L` becoming zero or nonzero, or the `Sb`/`Vb` of a device) is compiled again. A parameter that `getPowerFlowEquations` cannot take as a symbol (`int(p)`, `np.cos(p)`: use `sp.cos`) rebuilds only the power-flow equations of that device. Do not compare a parameter there (`p == 1`) without `int(...)`: a comparison with a symbol is silently false.

(guide-troubleshooting)=
## Troubleshooting

:::{list-table}
:header-rows: 1

* - Symptom
  - Likely cause and fix
* - `RuntimeError: initialization failed`
  - No power-flow solution for these set-points, or `initFromPowerFlow` starts on the wrong branch, or a state that is not in `thetaIndices` cannot reach $f=0$. Print `op["initialization"]["powerFlow"]` and compare `initialState` with the solution.
* - Power flow fails
  - A device returns other than two equations, there is no angle-fixing device, or a reference was used as a number instead of its symbol.
* - Wrong results, no error
  - Two devices share an index, or the state order differs between `f`, `initFromPowerFlow` and the index attributes.
* - `KeyError` while building
  - A device reference has no entry in the reference map.
* - `Jacobian contains unresolved symbolic derivatives`
  - A non-differentiable function (`Piecewise`, `Min`, `Max`, `sign`).
* - System missing in VS Code
  - The `.cir` file is outside the selected workspace folder, it has an error (shown in the error list with its line), two files share a name, or the backend was not restarted.
* - `cannot be reduced to an ODE`
  - A bus without a voltage port holds a device that is nonlinear in its terminal voltage (e.g. `GFL_C_F_L`): add a `C` at that bus.
:::
