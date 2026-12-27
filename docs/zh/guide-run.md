---
title: 运行与故障排查
label: guide-run
---

CodeSim 的安装方法（使用或不使用 VS Code 扩展）见[快速开始](../../README.zh-CN.md)。

## 在 VS Code 中运行

![GridScope 界面](../figures/image.png)
1. 选择包含 `.cir` 文件（以及 `@device` 元件文件，如有）的工作区文件夹，然后重启 Python 后端（拓扑工具栏中的电源按钮）。
2. 按标题选择系统，修改 `.param` 值，运行 {kbd}`EMT`、{kbd}`RMS`、{kbd}`Small signal` 或 {kbd}`Interaction`；{kbd}`Stop` 会终止正在运行的仿真，并保留已计算的采样点。网表错误会给出文件名和行号。
3. 在 Small signal → *Symbolic model* 中逐个设备检查方程。

<video src="../figures/tutorial-run.mp4" poster="../figures/tutorial-run-poster.png" controls playsinline width="100%"></video>

视频：运行算例并查看结果（1 分 24 秒）。英文讲解，中英双语字幕。

(guide-run-python)=
## 在 Python 中运行

```{code} python
:caption: session.py
import numpy as np

from codesimpy import NetlistSystem

# 由网表文件得到系统类；内置网表在 codesimpy.systems 中
# （例如 codesimpy.systems.IEEE1547_NL__GFM_A_C_LC）。
MySMIB = type("my_smib", (NetlistSystem,), {}, netlistFile="my_smib.cir")
p = MySMIB.defaultParameters({"SCR": 2})   # 覆盖 .param 的值
system = MySMIB(p)
print(system.stateNames)

# 工作点：潮流 -> initFromPowerFlow -> 除 theta 外的所有状态满足 f = 0。
op = system.initialize(ResidualTolerance=p["residualTolerance"])
print("residual", op["initialization"]["residualInfNorm"])

# EMT 仿真（时间单位为秒）。
t = np.arange(0.0, p["validationTime_s"], p["outputStep_s"])
emt = system.simulate(t, InitialState=op["state"], Breakpoints_s=p["breakpoints_s"], saveSnapshot=False)

# 小信号分析与 RMS 仿真。
print("unstable poles:", system.smallSignal.analyze(op)["unstablePoleCount"])
rms = system.simulateRMS(t, InitialState=op["state"], Breakpoints_s=p["breakpoints_s"])
print(rms["differentialStateNames"])   # thetas + rmsDynamicIndices
```

## 阶段

一个系统依次经过四个阶段，每个阶段会从前面的阶段构建所需内容：

| 阶段 | 内容 | VS Code |
|---|---|---|
| 加载 | 仅拓扑和接线图。编辑 `.cir` 文件时由扩展直接绘制，不需要 Python | 选择系统，编辑 `.cir` |
| 编译 | `system.compile()`：母线化简、EMT 方程及其雅可比矩阵、潮流方程及其雅可比矩阵，以及 RMS 模型。`progress=print` 报告每一步；`stages=("emt",)` 只构建其中一部分 | 立方体按钮 |
| 潮流 | 牛顿类方法求解，使用网络的解析雅可比矩阵和设备的符号雅可比矩阵；保留求解结果，作为工作点计算的初值 | 闪电按钮 |
| 分析 | 工作点计算使用符号雅可比矩阵；EMT 和 RMS 仿真在采用 `Radau`、`BDF` 和 `LSODA` 时也使用它（显式方法不使用） | Signals 面板 |

`system.initialize()`、`simulate()` 等方法会自动编译缺少的部分。修改参数值时，只需将新值代入已编译的函数。结构改变（母线、支路、设备、`L` 在零与非零之间变化，或设备的 `Sb`/`Vb`）时会重新编译。如果 `getPowerFlowEquations` 无法以符号形式处理某个参数（`int(p)`、`np.cos(p)`；后者应改用 `sp.cos`），则只重建该设备的潮流方程。不要在其中直接比较参数（`p == 1`）而不加 `int(...)`：与符号比较的结果总是假，且不会报错。

(guide-troubleshooting)=
## 故障排查

:::{list-table}
:header-rows: 1

* - 现象
  - 可能的原因与解决方法
* - `RuntimeError: initialization failed`
  - 当前设定值下潮流无解，或 `initFromPowerFlow` 的初值落在错误的解分支上，或某个不在 `thetaIndices` 中的状态无法达到 $f=0$ 。可打印 `op["initialization"]["powerFlow"]`，并将 `initialState` 与解进行比较。
* - 潮流求解失败
  - 某个设备返回的方程数不是两个，或没有确定参考角度的设备，或把参考值当作数值而非符号使用。
* - 结果错误但没有报错
  - 两个设备使用了相同的索引，或状态顺序在 `f`、`initFromPowerFlow` 和索引属性之间不一致。
* - 构建时出现 `KeyError`
  - 设备的某个参考值在参考值映射中没有对应条目。
* - `Jacobian contains unresolved symbolic derivatives`
  - 使用了不可微函数（`Piecewise`、`Min`、`Max`、`sign`）。
* - VS Code 中找不到系统
  - `.cir` 文件不在所选工作区文件夹内，或文件有错误（错误列表中会显示所在行），或两个文件同名，或后端没有重启。
* - `cannot be reduced to an ODE`
  - 没有电压端口的母线上接有对端电压呈非线性的设备（例如 `GFL_C_F_L`）：在该母线上加一个 `C`。
:::
