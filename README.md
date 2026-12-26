# CodeSim - Building power system symbolically!

English | [简体中文](README.zh-CN.md)

<p align="center">
  <img src="Icon.png" alt="CodeSim icon" width="160">
</p>

CodeSim is a Python-first toolkit for modelling and analysing converter-dominated power systems. 
It allows you to build device models and power systems completely based on symbolic equations.
This toolkit enables numerical simulation, small-signal and interaction analysis. The UI is based on VS Code extension, which facilitates developing your own device and system models.

<video src="docs/figures/codesim-intro.mp4" poster="docs/figures/codesim-intro-poster.png" controls muted playsinline width="100%"></video>

<p align="center"><a href="https://noclassdeferror.github.io/codesimpy/">▶ Watch the 2-minute intro on the website</a></p>

![Left: topology overview of a 9,219-bus network. Right: one-line diagram around one bus, with the component inspector](docs/figures/screenshot-network.png)

![Signals view with EMT results of a CIGRE network: voltage, power and angle](docs/figures/screenshot-signals.png)

## Features

Tired of dragging messy control blocks and circuit elements in Simulink / PSCAD?  Here are the reasons for choosing CodeSim!

- Symbolic EMT level device and network equations with inspectable state-space ODEs.
- Device models are short Python classes and systems are SPICE netlists (`.cir`), which is transparent and AI-friendly.
- EMT level time-domain simulations with event handling; the model and the stiff `radau` solver are compiled to machine code with Numba.
- Auto steady-state initialization and power-flow analysis.
- Auto convert EMT model into RMS model for time-domain simulations.
- Symbolic small-signal analysis, eigenvalues, dominant states, and participation factors.
- Converter-interaction analysis for identifying the critical feedback loop.
- Compliance tests of a device against IEEE 1547.1, IEEE 2800.2 and the EU grid code RfG, set up in the netlist.
- EMT results [checked against Simscape Electrical](docs/validation.md).
- Well-designed UI for tuning parameters, developing new models, thanks to VS Code platform.
- Open source, light-weight and fast startup.

## Getting started

There are two ways to use CodeSim:

- **[With the VS Code extension](#option-a-with-the-vs-code-extension)** (recommended): graphical interface; the extension installs the Python backend for you.
- **[Without the VS Code extension](#option-b-without-the-vs-code-extension)**: install the package with pip and use it from Python scripts or notebooks.

Both need:

- [Python](https://www.python.org/downloads/) 3.10 or newer. The Python packages CodeSim depends on are installed automatically.
- [Git](https://git-scm.com/downloads) on the `PATH`: `codesimpy` is installed from this repository, not from PyPI.

### Option A: with the VS Code extension

The graphical interface is the **GridScope** extension ([frontend repository](https://github.com/NoClassDefError/codesim_frontend)). It needs VS Code 1.140 or newer.

1. **Install the extension.** Download `gridscope-<version>.vsix` from the [latest release](https://github.com/NoClassDefError/codesim_frontend/releases/latest). In VS Code, open the Command Palette (`Ctrl+Shift+P`), run **Extensions: Install from VSIX...** and select the file. The Microsoft Python extension is installed with it.
2. **Open a folder** (**File → Open Folder...**) for your own systems and the results. It can be empty.
3. **Choose the Python environment.** Run **Python: Select Interpreter** from the Command Palette. The backend is installed into, and runs in, this environment.
4. **Select the backend.** Run **GridScope: Select Backend** and choose **codesim**. If it is not installed in that environment, confirm with **Install** and wait for the installation to finish. You do not need to run pip yourself.
5. **Start the backend.** Open **GridScope** in the activity bar and press the power button. It turns green when the backend is running.
6. **Load a system.** Pick one from the drop-down, for example `IEEE1547_NL__GFM_A_C_LC`. Edit its parameters or inspect its components in the topology view.
7. **Run an analysis.** Open **Signals** (waveform icon) and run **EMT**, **RMS**, **Small signal** or **Interaction**.

Good to know:

- **Updates:** choosing **codesim** again in **GridScope: Select Backend** offers an update when this repository has a newer commit.
- **Your own source checkout:** choose **Select on your own…** in **GridScope: Select Backend** and pick a cloned `codesimpy` folder (keep that folder name).
- **Changing the environment:** after **Python: Select Interpreter**, select the backend again, so that it is installed there if missing, and restart it.
- **Your own systems:** `.cir` netlists and `@system` classes are read from the open folder; **GridScope: Select User Workspace Folder** chooses another one.
- **Installation fails:** the pip output is in the **GridScope** channel of the Output panel.

Settings and all commands are described in the [extension README](https://github.com/NoClassDefError/codesim_frontend#readme).

### Option B: without the VS Code extension

1. **Install the package**, preferably in a virtual environment:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1        # Linux/macOS: source .venv/bin/activate
   python -m pip install git+https://github.com/NoClassDefError/codesimpy.git
   python -m pip install matplotlib   # only for the figure below
   ```

2. **Run a built-in system.** Save this as `first_run.py`:

   ```python
   import matplotlib.pyplot as plt
   from codesimpy.systems import IEEE1547_NL__GFM_A_C_LC

   system = IEEE1547_NL__GFM_A_C_LC()

   # Steady-state operating point, from the power flow.
   op = system.initialize()

   # EMT simulation from there; the end time and step come from the .tran card of the netlist.
   emt = system.simulate(InitialState=op["state"], saveSnapshot=False)

   # Small-signal analysis at the operating point.
   print("unstable poles:", system.smallSignal.analyze(op)["unstablePoleCount"])

   # Bus voltages during the voltage dip.
   plt.plot(emt["time_s"], emt["signals"]["busVoltageMagnitude"], label=system.busNames)
   plt.xlabel("Time (s)")
   plt.ylabel("Bus voltage (pu)")
   plt.legend()
   plt.show()
   ```

   ```powershell
   python first_run.py
   ```

3. **Run your own netlist.** See [Run it from Python](docs/guide.md#guide-run-python) for loading a `.cir` file and for the RMS simulation.

To update, uninstall the package and install it again:

```powershell
python -m pip uninstall codesimpy
python -m pip install git+https://github.com/NoClassDefError/codesimpy.git
```

## Included systems

Systems are named like a serial number, `Network__Unit__Unit`. A unit is a converter with its filter, named
`Role_Control_Limiter_Filter`:

| Segment | Codes |
| --- | --- |
| Role | `GFM` grid-forming, `GFL` grid-following |
| Control | `A` virtual admittance + current PI; `D` direct (EMF behind the filter, no inner loops); `C` GFL with current references |
| Limiter | `C` circular limit on the current reference; `L` linear adaptive virtual impedance; `F` GFL FRT/LVRT current priority |
| Filter | `LC` with filter (terminal) capacitor; `L` without |
| Network | `SMIB` one unit + infinite bus; `CIGRE4` four-node CIGRE reduction (buses 7, 8, 9); `CIGRE14` full CIGRE MV feeder; `CIGRE14DER` CIGRE MV network with DER units; `IEEE1547`, `RFG` compliance-test benches. `_NL` marks a netlist (`.cir`) system |

| System | Description |
| --- | --- |
| `SMIB_NL__SG` | Synchronous generator with a terminal capacitor on an infinite bus |
| `CIGRE4_NL__GFM_A_C_LC__GFL_C_F_L` | Four-node CIGRE reduction with the virtual-admittance GFM and the current-reference GFL |
| `CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L` | Full CIGRE MV 14-bus feeder with GFM and GFL, fault cleared on the GFM angle |
| `CIGRE14DER_NL__GFM_D_L_LC` | CIGRE TB 575 MV network (feeders 1 and 2) with the battery, photovoltaic, fuel-cell and other DER units of its application example |
| `IEEE1547_NL__GFM_A_C_LC`, `IEEE1547_NL__GFM_D_L_L`, `IEEE1547_NL__GFL_C_F_L` | One converter behind a grid branch to the test source; examples of the IEEE Std 1547.1 compliance tests |
| `RFG_NL__SG_TG_PSS` | Synchronous generator with governor, turbine and PSS; example of the RfG compliance tests |
| `CASE9241PEGASE_NL` | 9,241-bus European transmission network (MATPOWER data); for viewing large networks, simulation not tested |
| `case_ACTIVSg25k` | 277-bus 69 kV subsystem of the synthetic 25,000-bus grid (MATPOWER data); not simulated yet |

Every built-in system is a SPICE netlist in `systems/` (one `NetlistSystem` class per `.cir` file, named after the file); its title and comments describe it.

The backend service builds the frontend list from these classes and the user's workspace; it is not hard-coded in the extension.

## Project structure

The repository root is the `codesimpy` package. The VS Code extension lives in a separate [frontend repository](https://github.com/NoClassDefError/codesim_frontend).

```text
codesimpy/
├─ api/
│  ├─ cli.py                  Resident stdio service and analysis endpoints
│  ├─ output_json_factory.py  Messages and streamed results for the extension
│  └─ output_mat_factory.py   Result files (.mat)
├─ components/                Converter, machine, source, and capacitor models
├─ core/
│  ├─ device.py               Device base class
│  ├─ system.py               Initialization, integration, and signals
│  ├─ netlist_system.py       SPICE netlist (.cir) reader
│  ├─ rl_grid.py              Symbolic/numerical RL network model
│  ├─ symbolic.py             Symbolic Jacobians and compilation with Numba
│  ├─ solver.py               Compiled Radau solver
│  ├─ small_signal_analyzer.py  Small-signal and interaction analysis
│  ├─ transient_voltage_analyzer.py
│  └─ compliance.py           Compliance tests
├─ systems/                   Built-in systems (.cir netlists)
├─ docs/                      Jupyter Book sources: model-building guide, component and system references, validation (Chinese in docs/zh/)
├─ registry.py                @system registry and workspace discovery
├─ pyproject.toml             Package metadata
├─ README.md
└─ LICENSE
```

## Extending CodeSim

See the [model-building guide](docs/guide.md). It walks through writing a component (`Device`) and a system, a SPICE netlist (`.cir`; see [Write a system](docs/guide.md#guide-netlist)), step by step, and how to run it.

## Current limitations and Roadmap

- Three-phase unbalanced systems have not yet been validated.
- Detailed switching models and switching events are not supported.
- The project is a research-oriented model library rather than a replacement for switching-level EMT tools.
- The network has series RL branches and shunt capacitors only: no transformers (tap or phase shift), switches, or mutual coupling yet.

Planned work, roughly in this order:

1. **Automatic compliance tests**: complete the type tests that run from the netlist (`.compliance` and `.ctest` cards) with automatic pass/fail results, for IEEE 1547.1, IEEE 2800.2 and the EU grid code RfG.
2. **Parallel simulation of large systems**: an algorithm that splits a large network into parts and simulates them in parallel.
3. **More device models**, using the Simscape Electrical Specialized Power Systems (SPS) and PSCAD libraries as reference: transformers, induction machines, DFIG and PMSG wind turbines, PV and battery units, MMC-HVDC, STATCOM and SVC, standard exciters, governors and stabilizers, and static and dynamic loads.
4. **Impedance scanner**: an analytical subsystem impedance at any cut (built on the small-signal analyzer), and a numerical EMT frequency sweep to validate it.
5. **Static voltage stability**: PV curves by continuation power flow, QV curves, device limits and modal analysis.
6. **More benchmarks**: a standard-parameter synchronous generator, then the TB 575 HV transmission, resource-side and MV islanding benchmarks.
7. **Unbalanced systems**: a three-phase (αβ0) network, then an arbitrary conductor count per node with unbalanced power flow, then the NA MV and LV benchmarks.

## License and policies

CodeSim is licensed under the [Apache License, Version 2.0](LICENSE).

- Contributions: [CONTRIBUTING.md](CONTRIBUTING.md)
- Security reports: [SECURITY.md](SECURITY.md)
- Third-party notices: [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES)
- Project name and logo: [TRADEMARKS.md](TRADEMARKS.md)
