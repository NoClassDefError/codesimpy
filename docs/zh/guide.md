---
title: 建模指南
---

本页以接在无穷大母线上的现有构网型换流器 `GFM_A_C_L` 为例，逐步说明如何编写设备模型（`Device`）和算例（SPICE 网表 `.cir`）。

<video src="../figures/tutorial-concepts.mp4" poster="../figures/tutorial-concepts-poster.png" controls playsinline width="100%"></video>

视频：概览与基本概念（2 分 43 秒）。英文讲解，中英双语字幕。

## 本指南的页面

- [编写元件](./guide-component.md)：用 Python 类写出设备方程。
- [用网表编写系统](./guide-netlist.md)：用 `.cir` 文件描述算例，这是常用方式。
- [网表参考](./guide-netlist-reference.md)：全部卡、表达式和扩展语法。
- [用 Python 类编写系统](./guide-python.md)：适合由代码生成或扩展的系统。
- [运行与故障排查](./guide-run.md)：在 VS Code 或 Python 中运行，以及常见错误。
- [合规性测试](./guide-compliance.md)：按 IEEE 1547.1、IEEE 2800.2 或 RfG 测试设备。

(guide-overview)=
## 概述

CodeSim 将电力网络建模为由 **RL 网络** 连接的 **设备**（换流器、电机、电源、电容）。你需要编写两部分内容：

:::{list-table}
:header-rows: 1

* - 内容
  - 形式
  - 包含
  - 注册
* - 元件
  - 继承自 `Device` 的 Python 类
  - 单个设备的方程
  - 内置元件无需注册；自己的元件用 `@device`
* - 系统
  - SPICE 网表（`.cir`），或继承自 `System` 的 Python 类
  - 一个算例：母线上的设备、网络、参考值、参数、事件、输出信号
  - 工作区中的 `.cir` 文件无需注册；Python 类用 `@system`
:::

之后无需编写其他代码，即可使用初始化、EMT 与 RMS 仿真、小信号分析、交互作用分析以及 VS Code 集成。

(guide-concepts)=
## 基本概念

- **标幺值与时间**：每个设备以自身基值 $(V_b, S_b)$ 下的标幺值书写方程。导数是对 $\tau=\omega_b t$ 求的，其中 $\omega_b=2\pi f$ ，因此电感和电容分别为标幺电抗和标幺电纳。传入的时间（仿真时间、断点、参考值）以秒为单位。
- **坐标系**：设备端口和网络使用静止 $\alpha\beta$ 坐标系。设备内部使用自身的旋转 $dq$ 坐标系，其角度 $\theta$ 是一个状态（[元件步骤 4](#guide-c-theta)）。记 $\bm R(\theta)=\begin{bmatrix}\cos\theta&-\sin\theta\\\sin\theta&\cos\theta\end{bmatrix}$ ， $\bm J=\begin{bmatrix}0&-1\\1&0\end{bmatrix}$ ，则端口向量旋入为 $\bm x_{dq}=\bm R(\theta)^{\top}\bm x_{\alpha\beta}$ ，旋出为 $\bm x_{\alpha\beta}=\bm R(\theta)\,\bm x_{dq}$ ； $\omega L\bm J\bm i$ 是电感在 $dq$ 坐标系中的速度电压。
- **母线与端口**：母线 $i$ 有一个 **电压端口** `Vdev[i]`，用于确定母线电压；还有一个 **电流端口** `Idev[i]`，用于注入电流。未使用的电流端口用 `ZeroCurrent` 填补；没有电压端口的母线会从模型中精确消去（{ref}`guide-reduction`）。

:::{list-table}
:header-rows: 1

* - 端口类型
  - 接收 $\bm u$ （ $\alpha\beta$ ）
  - 返回 $\bm g$ （ $\alpha\beta$ ）
  - 示例
* - `"Voltage"`
  - 它送出的电流
  - 母线电压
  - `Infbus`, `Capacitor`, `GFM_A_C_LC`
* - `"Current"`
  - 母线电压
  - 它注入的电流
  - `GFM_A_C_L`, `GFM_D_L_L`, `GFL_C_F_L`, `SG`, `ZeroCurrent`
:::

输出 $\bm g$ 必须是状态的代数函数，因此端口为电感的设备是电流端口。每个符号都以设备索引为后缀：设备 `"vsg"` 的状态 `delta` 为 `delta_vsg`。

现有设备和系统的方程见[元件参考](./components.md)和[系统参考](./systems.md)。
