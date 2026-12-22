# CodeSim - Building power system symbolically!

<p align="center">
  <img src="Icon.png" alt="CodeSim icon" width="160">
</p>

CodeSim is a Python-first toolkit for modelling and analysing converter-dominated power systems. 
It allows you to build device models and power systems completely based on symbolic equations.
This toolkit enables numerical simulation, small-signal and interaction analysis. The UI is based on VS Code extension, which facilitates developing your own device and system models.

<video src="docs/figures/codesim-intro.mp4" poster="docs/figures/codesim-intro-poster.png" controls muted playsinline width="100%"></video>

<p align="center"><a href="docs/figures/codesim-intro.mp4">▶ Watch the 2-minute intro with sound (MP4, 21 MB)</a></p>

![CodeSim interface](image.png)

## Features

Tired of dragging messy control blocks and circuit elements in Simulink / PSCAD?  Here are the reasons for choosing CodeSim!

- Symbolic EMT level device and network equations with inspectable state-space ODEs.
- Construct device models and systems based on short python objects with templates, which is transparent and AI-friendly.
- EMT level time-domain simulations with event handling.
- Auto steady-state initialization and power-flow analysis.
- Auto convert EMT model into RMS model for time-domain simulations.
- Symbolic small-signal analysis, eigenvalues, dominant states, and participation factors.
- Converter-interaction analysis for identifying the critical feedback loop.
- Well-designed UI for tuning parameters, developing new models, thanks to VS Code platform.
- Open source, light-weight and fast startup.

## Requirements

- Python 3.10 or newer.
- Python packages: `numpy`, `scipy`, and `sympy` (installed automatically by pip).
- Visual Studio Code with the Microsoft Python extension for the graphical interface.
- Node.js and npm only when developing or rebuilding the extension.

## Quick start

### 1. Install the Python backend

Install Python 3.10 or newer, then clone this repository and install it with pip:

```powershell
python -m pip install git+https://github.com/NoClassDefError/codesimpy.git 
```

The package can then be used from Python (`import codesimpy`).

### 2. Install the VS Code extension

1. Open the VS Code **Extensions** view.
2. Open the `...` menu and choose **Install from VSIX...**.
3. Select the `codesim-frontend-*.vsix` file from the [frontend repository](https://github.com/NoClassDefError/codesim_frontend).
4. Reload the VS Code window.

### 3. Configure CodeSim

Then you should see the codesim dialog in the VS Code sidebar. If not, right click the left toolbar and select codesim.

![alt text](image-1.png)

Open the Command Palette (The textarea on the top of VSCode) and run:

- **Python: Select Interpreter** to choose the Python environment CodeSim will use.
- **CodeSim: Select Backend** to choose which `codesimpy` the backend runs:
  - **Installed package (pip)**: the `codesimpy` installed in step 1. The list shows where it is installed in the selected interpreter; if it is missing there, you are offered to select another interpreter.
  - **Source checkout…**: a cloned `codesimpy` folder (keep the folder name `codesimpy`) or a folder that contains it.
  - **Automatic**: a `codesimpy` checkout in the open workspace if there is one, otherwise the installed package.
- **CodeSim: Select User Workspace Folder** to choose the folder scanned for your own `@system` classes (default: the first folder open in VS Code).

Both are also in the CodeSim sidebar, next to the 'Start python backend' button: click the backend path to change the backend, and the folder icon (followed by the user workspace path) to change the user workspace.

CodeSim does not keep a separate Python executable setting. Each time the backend starts, it uses the active interpreter from the Microsoft Python extension for the current workspace. To switch environments, stop the CodeSim backend, run **Python: Select Interpreter**, choose the new environment, and start the backend again.

The commands above write these settings, which can also be edited directly:

| Setting | Default | Purpose |
| --- | --- | --- |
| `codesim-frontend.backendPath` | empty | Source checkout containing `codesimpy`. Empty checks the open workspace folders, then the installed package. |
| `codesim-frontend.useInstalledBackend` | `false` | Always use the pip-installed `codesimpy`, ignoring `backendPath` and workspace checkouts. |
| `codesim-frontend.userWorkspace` | empty | Folder scanned for user `@system` classes. Empty uses the first workspace folder. |

Click 'Start python backend' icon, if successful, the button will turn green. Then you should see the example systems in the dropdown list.

### 4. Load and analyse a system

1. Select a system from the dropdown. Selecting it loads the model automatically.
2. Edit parameters or inspect components in the topology view.
3. Open **Signals** using the waveform icon.
4. Run **Simulate**, **Small signal**, or **Interaction** from the Signals toolbar.

The topology toolbar also provides refresh, automatic layout, and layout-save actions. The Signals view allows plots to be added or closed and signals to be assigned from the list on the right.

## Included systems

Systems are named like a serial number, `Network__Unit__Unit`. A unit is a converter with its filter, named
`Role_Control_Limiter_Filter`:

| Segment | Codes |
| --- | --- |
| Role | `GFM` grid-forming, `GFL` grid-following |
| Control | `A` virtual admittance + current PI; `C` GFL with current references |
| Limiter | `C` circular limit on the current reference; `F` GFL FRT/LVRT current priority |
| Filter | `LC` with filter (terminal) capacitor; `L` without |
| Network | `SMIB` one unit + infinite bus; `CIGRE4` four-node CIGRE reduction (buses 7, 8, 9); `CIGRE14` full CIGRE MV feeder; `IEEE1547` compliance-test bench. `_NL` marks a netlist (`.cir`) system |

| System | Description |
| --- | --- |
| `SMIB_NL__SG` | Synchronous generator with a terminal capacitor on an infinite bus |
| `CIGRE4_NL__GFM_A_C_LC__GFL_C_F_L` | Four-node CIGRE reduction with the virtual-admittance GFM and the current-reference GFL |
| `CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L` | Full CIGRE MV 14-bus feeder with GFM and GFL, fault cleared on the GFM angle |
| `IEEE1547_NL__GFM_A_C_LC`, `IEEE1547_NL__GFM_D_L_L`, `IEEE1547_NL__GFL_C_F_L` | One converter behind a grid branch to the test source; examples of the IEEE Std 1547.1 compliance tests |

Every built-in system is a SPICE netlist in `systems/` (one `NetlistSystem` class per `.cir` file, named after the file); its title and comments describe it.

The backend service builds the frontend list from these classes and the user's workspace; it is not hard-coded in the extension.

## Project structure

The repository root is the `codesimpy` package. The VS Code extension lives in a separate [frontend repository](https://github.com/NoClassDefError/codesim_frontend).

```text
codesimpy/
├─ api/
│  ├─ cli.py                  Resident stdio service and analysis endpoints
│  └─ output_mat_factory.py  Stdout and snapshot serialization
├─ components/                Converter, machine, source, and load models
├─ core/
│  ├─ device.py               Device base class
│  ├─ system.py               Initialization, integration, and signals
│  ├─ rl_grid.py              Symbolic/numerical RL network model
│  └─ small_signal_analyzer.py
├─ systems/                   Runnable system definitions
├─ tests/                     Python unit and service tests (not installed)
├─ docs/                      Jupyter Book sources: model-building guide, component and system references
├─ registry.py                @system registry and workspace discovery
├─ pyproject.toml             Package metadata
├─ README.md
└─ LICENSE
```

Run the tests from the directory that contains the checkout:

```powershell
python -m unittest discover -s codesimpy/tests -t .
```

## Extending CodeSim

See the [model-building guide](docs/guide.md). It walks through writing a component (`Device`) and a system, a SPICE netlist (`.cir`; see [Write a system](docs/guide.md#guide-netlist)), step by step, and how to run it.

## Current limitations and Roadmap

- Three-phase unbalanced systems have not yet been validated.
- Detailed switching models and switching events are not supported.
- The project is a research-oriented model library rather than a replacement for switching-level EMT tools.
- The network has RL branches only: no transformers (tap or phase shift), switches, or mutual coupling yet.

Planned work, roughly in this order:

1. **Network building blocks**: a network builder, transformers, switches and switching schedules, impedance loads and grid equivalents. These unlock the balanced CIGRE TB 575 benchmarks.
2. **Impedance scanner**: an analytical subsystem impedance at any cut (built on the small-signal analyzer), and a numerical EMT frequency sweep to validate it.
3. **Static voltage stability**: PV curves by continuation power flow, QV curves, device limits and modal analysis.
4. **GPU EMT engine**: batch (ensemble) simulation on CUDA GPUs, generated from the existing symbolic model.
5. **More benchmarks**: a standard-parameter synchronous generator, then the TB 575 HV transmission, resource-side and MV islanding benchmarks.
6. **Unbalanced systems**: a three-phase (αβ0) network, then an arbitrary conductor count per node with unbalanced power flow, then the NA MV and LV benchmarks.
7. **Intra-model GPU parallelism** for large networks.

## License and policies

CodeSim is licensed under the [Apache License, Version 2.0](LICENSE).

- Contributions: [CONTRIBUTING.md](CONTRIBUTING.md)
- Security reports: [SECURITY.md](SECURITY.md)
- Third-party notices: [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES)
- Project name and logo: [TRADEMARKS.md](TRADEMARKS.md)
