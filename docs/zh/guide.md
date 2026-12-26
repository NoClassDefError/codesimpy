---
title: 编写元件与系统
---

本页以接在无穷大母线上的现有构网型换流器 `GFM_A_C_L` 为例，逐步说明如何编写设备模型（`Device`）和算例（SPICE 网表 `.cir`）。

(zh-guide-overview)=
## 1. 概述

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
  - SPICE 网表（`.cir`）
  - 一个算例：母线上的设备、网络、参考值、参数、事件、输出信号
  - 无需注册：工作区中的每个 `.cir` 文件都是一个系统
:::

之后无需编写其他代码，即可使用初始化、EMT 与 RMS 仿真、小信号分析、交互作用分析以及 VS Code 集成。

(zh-guide-concepts)=
## 2. 基本概念

- **标幺值与时间**：每个设备以自身基值 $(V_b, S_b)$ 下的标幺值书写方程。导数是对 $\tau=\omega_b t$ 求的，其中 $\omega_b=2\pi f$ ，因此电感和电容分别为标幺电抗和标幺电纳。传入的时间（仿真时间、断点、参考值）以秒为单位。
- **坐标系**：设备端口和网络使用静止 $\alpha\beta$ 坐标系。设备内部使用自身的旋转 $dq$ 坐标系，其角度 $\theta$ 是一个状态（[元件步骤 4](#zh-guide-c-theta)）。记 $\bm R(\theta)=\begin{bmatrix}\cos\theta&-\sin\theta\\\sin\theta&\cos\theta\end{bmatrix}$ ， $\bm J=\begin{bmatrix}0&-1\\1&0\end{bmatrix}$ ，则端口向量旋入为 $\bm x_{dq}=\bm R(\theta)^{\top}\bm x_{\alpha\beta}$ ，旋出为 $\bm x_{\alpha\beta}=\bm R(\theta)\,\bm x_{dq}$ ； $\omega L\bm J\bm i$ 是电感在 $dq$ 坐标系中的速度电压。
- **母线与端口**：母线 $i$ 有一个 **电压端口** `Vdev[i]`，用于确定母线电压；还有一个 **电流端口** `Idev[i]`，用于注入电流。未使用的电流端口用 `ZeroCurrent` 填补；没有电压端口的母线会从模型中精确消去（{ref}`zh-guide-reduction`）。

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

(zh-guide-component)=
## 3. 编写元件

示例为 `GFM_A_C_L`（`codesimpy/components/gfm_a_c_l.py`）：虚拟导纳型构网换流器，带电流 PI 环、圆形限流和滤波电感，接在电网支路 $R_g+jL_g$ 之后。完整文件见本节末尾。

(zh-guide-c-plan)=
### 步骤 1：规划模型

没有端口电容时，换流器的端口是电感，因此它是 **电流端口**。其状态、参考值和参数如下：

:::{list-table}
:header-rows: 1

* - 数学符号
  - 代码
  - 类别
  - 含义
* - $\bm i_u$
  - `irefd, irefq`
  - 状态 0–1
  - 虚拟导纳电流，即未限幅的参考值（限幅后为 $\bm i_{ref}$ ，见 3c）
* - $\bm i_L$
  - `iLd, iLq`
  - 状态 2–3
  - 滤波电流，即电网电流
* - $\bm x_{cc}$
  - `xccd, xccq`
  - 状态 4–5
  - 电流 PI 积分器
* - $\delta$
  - `delta`
  - 状态 6
  - 坐标系内的内电压角度
* - $\theta$
  - `theta`
  - 状态 7
  - 坐标系角度
* - $P_{ref}, V_{ref}, \omega$
  - `Pref, Vref, wref`
  - 参考值
  - 功率设定值、内电压幅值、频率
* - $L_f, R_v, L_v$
  - `Lf, Rv, Lv`
  - 参数
  - 滤波电感、虚拟阻抗
* - $I_{max}, K_p, K_{pc}, K_{ic}$
  - `Imax, Kp, Kp_cc, Ki_cc`
  - 参数
  - 电流限值、下垂增益、电流 PI 增益
:::

控制结构（所有向量均在设备的 $dq$ 坐标系中）：

:::{figure} ../figures/gfm-a-c-l-control.png
:alt: GFM_A_C_L 的电路与控制框图

上图：桥臂电压 $\bm v^{*}$ 驱动滤波器 $L_f$ ；端电压 $\bm v_t$ （端口电压）经电网支路 $R_g+jL_g$ （网络中的一条支路）与电网电压 $\bm v_g$ 相连。没有端口电容时 $\bm i_g=\bm i_L$ 。下图：下垂控制（APC）确定幅值为 $V_{ref}$ （图中为 $V$ ）的内电压 $\bm v_s$ 的角度 $\delta$ ；电压差 $\bm e=\bm v_s-\bm v_t$ 驱动虚拟导纳 $\bm Z_v^{-1}(s)$ 得到 $\bm i_u$ ，圆形限幅器给出 $\bm i_{ref}$ ，电流环给出 $\bm v^{*}$ 。
:::

(zh-guide-c-constructor)=
### 步骤 2：类与构造函数

继承 `Device`，传入端口类型、参数及其默认值（设备基值下的标幺值）、状态名和参考值名。这里选定的状态顺序也是 `f`、初始状态以及步骤 4 中各索引的顺序。

```{code} python
:caption: 类与构造函数
class GFM_A_C_L(Device):
    """GFM · A: virtual admittance + current PI · C: circular limit on the current reference · L: no terminal capacitor (current port; the port voltage is the PCC voltage)."""

    def __init__(self, Vb: float, Sb: float, index: str) -> None:
        super().__init__(
            Vb, Sb, "Current", index,
            {
                "Lf": 0.07, "Rv": 0.1, "Lv": 0.01,
                "Imax": 1.5, "Kp": 0.05,
                "Kp_cc": 20.0, "Ki_cc": 5.0,
            },
            ("irefd", "irefq", "iLd", "iLq", "xccd", "xccq",
             "delta", "theta"),
            ("Pref", "Vref", "wref"),
        )
```

`Device.__init__` 创建带设备索引后缀的符号：`self.x`（状态）、`self.u`（端口输入，此处为端电压 $\bm v_{\alpha\beta}$ ）、`self.uref`（参考值）和 `self.p[name]["sym"]`（参数；数值在 `self.p[name]["num"]` 中）。随后它调用一次 `getStateAndOutputEquationsSym`（步骤 3），并保存 `f` 和 `g`。

(zh-guide-c-equations)=
### 步骤 3：状态方程与输出方程

`getStateAndOutputEquationsSym` 返回 `f`（ $d\bm x/d\tau$ ，每个状态一行，按状态顺序）和 `g`（ $\alpha\beta$ 坐标系中的端口输出）。参数应写成符号，以便修改时无需重建模型；只使用可微函数（`sp.Abs`、`sp.sqrt`、`sp.tanh`；不要使用 `Piecewise`、`Min`/`Max` 或 `if`）。该方法分六部分构建。

#### 3a. 符号与旋转

取出状态和参考值，构造 $\bm J$ 和 $\bm R(\theta)$ 。

```{code} python
:caption: getStateAndOutputEquationsSym：符号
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

#### 3b. 端口电压

端口电压是旋转到设备坐标系中的端电压（PCC 电压）： $\bm v_t=\bm R(\theta)^{\top}\bm v_{\alpha\beta}$ 。设备不包含电网阻抗。当 PCC 没有电容时，电网支路 $R_g+jL_g$ 是网络中的一条支路，RLGrid 利用 PCC 的 KCL 将其精确消去（{ref}`zh-guide-reduction`）。

```{code} python
:caption: getStateAndOutputEquationsSym：端口电压
# The port voltage is the PCC voltage. A grid branch behind a PCC without a
# capacitor is handled by the network (RLGrid.localDAEreduction).
pccVoltage = rotation.T * pccVoltageStationary
```

#### 3c. 圆形限流

虚拟导纳给出的未限幅电流 $\bm i_u$ （3e）超出圆 $I_{max}$ 时，按比例缩放到圆上。代码用绝对值表示 $\min$ ，使其可以求导。

$$
\bm i_{ref}=\bm i_u\,\min\!\left(1,\;\frac{I_{max}}{|\bm i_u|}\right)
$$

```{code} python
:caption: getStateAndOutputEquationsSym：限流
squaredMagnitude = iref.dot(iref)
denominator = sp.sqrt((
    squaredMagnitude + p("Imax")**2
    + sp.Abs(squaredMagnitude - p("Imax")**2)
) / 2)
limitedReference = p("Imax") * iref / denominator
```

#### 3d. 电流环与滤波器

桥臂电压指令前馈端电压的 $K$ 倍，对滤波器的速度电压解耦，并加上电流误差的 PI 输出：

$$
\begin{aligned}
\bm v^{*} &= K\,\bm v_t+\omega L_f\bm J\,\bm i_L+\left(K_{pc}+\frac{K_{ic}}{s}\right)\left(\bm i_{ref}-\bm i_L\right)\\
K &= 0.5
\end{aligned}
$$

积分部分是状态 $\bm x_{cc}$ （`xccd, xccq`）。将 $\bm v^{*}$ 代入滤波电感方程 $L_f\,d\bm i_L/d\tau = \bm v^{*}-\bm v_t-\omega L_f\bm J\,\bm i_L$ ，速度电压相互抵消：

$$
L_f\,\frac{d\bm i_L}{d\tau}=\left(K_{pc}+\frac{K_{ic}}{s}\right)\left(\bm i_{ref}-\bm i_L\right)-(1-K)\,\bm v_t
$$

```{code} python
:caption: getStateAndOutputEquationsSym：电流环
currentError = limitedReference - current
controllerVoltage = (
    p("Kp_cc") * currentError + p("Ki_cc") * xcc
)
# Converter voltage = controller output + half of the PCC voltage (feedforward).
dcurrent = (controllerVoltage - pccVoltage / 2) / p("Lf")
```

这些方程对端口电压 $\bm v_t$ 是线性的，因此 RLGrid 才能精确消去没有电容的 PCC：计入电网支路后， $\bm v_t=\bm v_g+R_g\bm i+L_g\,d\bm i/d\tau$ ，而 $d\bm i/d\tau$ 与 $\bm v_t$ 成线性关系，由此得到等效电感 $L_f+L_g/2$ 。

#### 3e. 下垂与虚拟导纳

下垂控制（APC）根据功率误差移动内电压 $\bm v_s$ 的角度 $\delta$ 。电压差 $\bm e$ 驱动虚拟导纳（AVC），其电流 $\bm i_u$ 即未限幅的参考值：

$$
\begin{aligned}
\dot\delta &= K_p\left(P_{ref}-\bm v_t\cdot\bm i_L\right)\\
\bm v_s &= V_{ref}\begin{bmatrix}\cos\delta\\\sin\delta\end{bmatrix}\\
\bm e &= \bm v_s-\bm v_t\\
\bm i_u &= \bm Z_v^{-1}(s)\,\bm e,\qquad \bm Z_v(s)=R_v\bm I+L_v\left(s\bm I+\omega\bm J\right)
\end{aligned}
$$

代码将 $\bm Z_v^{-1}(s)$ 写成 $\bm i_u$ 的状态方程（`diref`）。

```{code} python
:caption: getStateAndOutputEquationsSym：下垂与虚拟导纳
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

#### 3f. 返回 f 和 g

`f` 的各行遵循步骤 2 的状态顺序，最后一行是坐标系角度。输出是旋转回 $\alpha\beta$ 坐标系的电流。

$$
\begin{aligned}
\bm f &= \left[\frac{d\bm i_u}{d\tau},\;\frac{d\bm i_L}{d\tau},\;\frac{d\bm x_{cc}}{d\tau},\;\dot\delta,\;\dot\theta\right],\qquad
\frac{d\bm x_{cc}}{d\tau}=\bm i_{ref}-\bm i_L,\quad \dot\theta=\omega\\
\bm g &= \bm i_{\alpha\beta}=\bm R(\theta)\,\bm i_L
\end{aligned}
$$

```{code} python
:caption: getStateAndOutputEquationsSym：返回值
return (
    list(diref) + list(dcurrent) + list(currentError)
    + [ddelta, w],                    # f
    list(rotation * current),         # g
)
```

(zh-guide-c-theta)=
### 步骤 4：坐标系角度 θ 与 RMS 状态

两个类属性，以状态列表中的位置给出：

```{code} python
:caption: 类属性
thetaIndices = (7,)
rmsDynamicIndices = (6,)  # delta
```

**$\theta$ 是什么**：$\theta$ 是设备自身 $dq$ 坐标系相对于静止 $\alpha\beta$ 坐标系的角度。设备内部的所有向量（ $\bm i_L$ 、 $\bm i_u$ 、 $\bm x_{cc}$ 、 $\bm v_s$ ）都写在该坐标系中，并通过 $\bm R(\theta)$ 与端口联系。在 `GFM_A_C_L` 中，坐标系以频率参考值旋转，即 $\dot\theta=\omega$ ，内电压位于坐标系 *内* 的 $\delta$ 处，因此其绝对角度为 $\theta+\delta$ ，频率为 $\omega+\dot\delta$ 。 $\theta$ 是坐标系的时钟， $\delta$ 是由下垂控制移动的功角。

**为什么它特殊**：稳态时其他状态都是常数，而 $\theta$ 持续增长（ $\dot\theta=\omega\ne0$ ）。因此：

- **初始化**：`thetaIndices` 中的状态没有稳态方程。其他各行都必须满足 $f=0$ 并参与求解； $\theta$ 保持为 `initFromPowerFlow`（步骤 6）给出的值，通常取母线角度，使坐标系与母线电压对齐。
- **RMS 模型**：RMS 模型写在以 1 pu 旋转的公共 $DQ$ 坐标系中，每个 $\theta$ 都相对于它计量：其方程变为 $\dot\theta=\omega-1$ ，在额定频率的稳态下为零。 $\theta$ 始终保持为微分状态。
- **绝对角度**：只有角度差具有物理意义。潮流的参考角由一个设备（无穷大母线）确定。

各现有设备中的 $\theta$ ：

:::{list-table}
:header-rows: 1

* - 设备
  - $\theta$ 状态
  - $\dot\theta$
  - 含义
  - 初值
* - `Infbus`
  - `theta` (0)
  - $\omega_0=1$
  - 电网电压 $A\,[\cos\theta,\sin\theta]$ 的角度
  - 母线角度（0：由平衡节点确定）
* - `Capacitor`
  - `thetaC` (2)
  - $\omega=1$
  - 以额定转速旋转的坐标系，电容电压写在其中
  - 母线角度，因此 $\bm v_C=[V,0]$
* - `GFM_A_C_L`, `GFM_A_C_LC`
  - `theta`
  - $\omega_{ref}$
  - 以频率参考值旋转的控制坐标系；内电压位于其中的 $\delta$ 处
  - 母线角度
* - `GFL_C_F_L`
  - `theta` (4)
  - $\omega_{PLL}$
  - PLL 角度：PLL 转动坐标系直至 $v_q=0$
  - 母线角度
* - `SG`
  - `theta` (6)
  - $\omega$ （转子转速，是一个状态）
  - 转子角度：坐标系固定在转子 $d$ 轴上
  - 母线角度 − 功角
* - `ZeroCurrent`
  - –
  - –
  - 无状态
  - –
:::

**RMS 状态**：`rmsDynamicIndices` 列出除 $\theta$ 外在 RMS 模型中保持为微分状态的慢变状态，此处为 $\delta$ 。快变状态（电流、电流环积分器）变为代数量，即 $0=f$ ，由自动推导的表达式求解。

(zh-guide-c-powerflow)=
### 步骤 5：潮流方程

初始化首先求解潮流，未知量为母线电压 $V$ 、母线角度和注入功率 $P, Q$ 。设备必须恰好返回两个等于零的方程。稳态时，在与母线电压对齐的坐标系中 $\bm i_L=[P,-Q]/V$ ，因此：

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

参考值以符号形式出现（`self.uref`，在初始化时刻代入数值），参数以数值形式出现（`self.p[name]["num"]`）。

(zh-guide-c-init)=
### 步骤 6：初始状态

根据潮流结果，按状态顺序为每个状态返回一个值。初值只需落在正确的解分支上，精确稳态随后由 $f=0$ 求得。

$$
\begin{aligned}
\bm i_u &= \bm i_L=\frac{[P,-Q]^\top}{V}, & \bm x_{cc} &= \frac{\bm v_t}{2K_{ic}}\\
\delta &= \angle\bm v_s, & \theta &= \theta_{bus}
\end{aligned}
$$

（ $\bm x_{cc}$ 提供桥臂未前馈的那一半 $\bm v_t$ 。）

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
    xcc = 0.5 * pccVoltage / self.p["Ki_cc"]["num"]
    delta = np.arctan2(internalVoltage[1], internalVoltage[0])
    return np.r_[current, current, xcc, delta, theta]
```

(zh-guide-c-signals)=
### 步骤 7：输出信号（可选）

每个系统都会返回母线信号（|V|、角度、P、Q、线路电流）和全部状态。`calculateSignals` 只需返回不属于这两类的量：此处为端电压及其功率，因为 PCC 可能是没有电压设备的母线。`x` 每行对应一个时间采样点，每列对应设备的一个状态；`u` 是设备基值下 $\alpha\beta$ 坐标系中的端口输入（对电流端口设备即端电压）；`uref` 是参考值。返回值采用设备基值，前端将其显示在该元件下。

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
**无需注册**：元件就是一个普通的 `Device` 子类，由系统导入并创建。可将自己的元件放在工作区中使用它的系统旁边（工作区文件夹位于导入路径中），或放在 `codesimpy/components/` 中。
:::

::::{dropdown} 完整文件：codesimpy/components/gfm_a_c_l.py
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
                "Kp_cc": 20.0, "Ki_cc": 5.0,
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
        # Converter voltage = controller output + half of the PCC voltage (feedforward).
        dcurrent = (controllerVoltage - pccVoltage / 2) / p("Lf")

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
        xcc = 0.5 * pccVoltage / self.p["Ki_cc"]["num"]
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

(zh-guide-netlist)=
## 4. 编写系统

一个系统就是一个算例：母线上的设备、设备之间的网络、参考值、仿真设置和输出信号。系统写成 SPICE 网表（`.cir`）：工作区中的每个 `.cir` 文件都是一个系统，无需 Python 代码，也无需注册。`NetlistSystem` 由网表构建网络、设备、参考值、事件和输出信号。

示例为 SMIB 算例 `my_smib.cir`：`GFM_A_C_L` 经电网支路 $R_g+jL_g$ 接入无穷大母线，无穷大母线发生电压跌落。PCC 没有电容，由 RLGrid 精确消去（{ref}`zh-guide-reduction`）。

:::{figure} ../figures/smib-gfm-a-c-l-circuit.svg
:alt: SMIB 算例的电路

换流器在 PCC 处注入电流，PCC 经电网支路 $R_g+jL_g$ 与无穷大母线相连。
:::

(zh-guide-n-file)=
### 步骤 1：文件与标题

在工作区中创建 `my_smib.cir`。在 VS Code 中，拓扑工具栏的 {kbd}`New netlist` 按钮（或资源管理器右键菜单中的 *GridScope: New Netlist System*）可生成模板。第一行始终是标题，显示在系统下拉列表中；文件名是系统的标识。以 `*` 开头的行是注释。

```{code} spice
:caption: my_smib.cir：标题
SMIB · GFM_A_C_L (netlist)
* GFM_A_C_L on an infinite bus through the grid branch Rg + jLg.
```

(zh-guide-n-params)=
### 步骤 2：系统基值与参数

`.options` 设置系统基值：功率 `sbase`（VA）、线电压 `vbase`（V）、频率 `freq`（Hz）；使用 `units=pu` 时，所有 R、L、C 值都是该基值下的标幺值（L 和 C 分别为电抗和电纳）。`.param` 定义命名参数，它们会出现在 VS Code 的参数编辑器中；修改后，所有用到它们的 `{...}` 表达式都会重新计算。以 `+` 开头的行是上一张卡的续行。

```{code} spice
:caption: my_smib.cir：基值与参数
.options sbase=8100 freq=50 units=pu
.param SCR=2 rho=0.1 faultVoltage=0.5
+ faultStart_s=0.2 faultComplete_s=0.201 recoveryStart_s=1 recoveryComplete_s=1.001
```

(zh-guide-n-devices)=
### 步骤 3：设备

`Xname n+ 0 Model par=value ...` 在母线 `n+` 与地之间放置一个设备。`Model` 是 `codesimpy.components` 中的类（`GFM_A_C_L`、`GFL_C_F_L`、`GFM_A_C_LC`、`SG`、`Infbus` 等），或你自己的 `@device` 类（{ref}`zh-guide-n-reference`）。其后依次为：

- 设备参数：设备 `p` 中的任意条目（此处为 `Lf`、`Rv` 等）；省略的参数取设备默认值；
- 参考值：设备 `uref` 中的每一项，不带索引后缀（写 `Pref`，而不是 `Pref_xvsg`）。参考值必须给出。

设备索引是其名称的小写形式，因此该换流器的状态为 `delta_xvsg`、`theta_xvsg` 等。

```{code} spice
:caption: my_smib.cir：换流器
* Converter at the PCC (no capacitor: the PCC is reduced exactly).
Xvsg pcc 0 GFM_A_C_L Lf=0.07 Rv=0.05 Lv=0.01 Imax=1.5 Kp=0.05 Kp_cc=20 Ki_cc=5
+ Pref=1 Vref=1.1 wref=1
```

一条母线最多接一个电压端口设备（`Infbus`、`GFM_A_C_LC`，或会转换为 `Capacitor` 的 `C` 卡），电流端口设备的数量不限（{ref}`zh-guide-concepts`）。

(zh-guide-n-network)=
### 步骤 4：网络

支路是两条母线之间的串联 R、L 卡。`Lname n1 n2 L R=r` 表示一条串联 RL 支路；同一对节点上单独的 `R` 卡和 `L` 卡也会合并为一条支路。使用表达式可以让支路随参数变化：记 $\rho=R/X$ ，

$$
L_g=\frac{1}{\mathrm{SCR}\,\sqrt{1+\rho^2}},\qquad R_g=\rho\,L_g\qquad\text{(pu)}
$$

```{code} spice
:caption: my_smib.cir：电网支路
* Grid branch: one card for the series R and L.
Lgrid pcc inf {1/(SCR*sqrt(1+rho^2))} R={rho/(SCR*sqrt(1+rho^2))}
```

允许 `L = 0`（纯电阻支路），但两端母线都有电压设备的支路除外。没有电压设备的母线（如此处的 `pcc`）会从模型中精确消去（{ref}`zh-guide-reduction`）；`V(pcc)`、`P(pcc)` 和支路电流仍可作为信号使用。

(zh-guide-n-references)=
### 步骤 5：随时间变化的参考值

任何参考值都可以是分段线性波形 `PWL(t1 v1 t2 v2 ...)`，时间单位为秒。无穷大母线的幅值 `Aref` 在 `faultStart_s` 与 `faultComplete_s` 之间线性降至 `faultVoltage`，在 `recoveryStart_s` 与 `recoveryComplete_s` 之间恢复。PWL 的时间会自动成为求解器断点。

```{code} spice
:caption: my_smib.cir：无穷大母线
* Infinite bus with a voltage dip from faultStart_s to recoveryStart_s.
Xgrid inf 0 Infbus
+ Aref=PWL(0 1 {faultStart_s} 1 {faultComplete_s} {faultVoltage} {recoveryStart_s} {faultVoltage} {recoveryComplete_s} 1)
```

(zh-guide-n-tran)=
### 步骤 6：仿真设置

`.tran tstep tstop [0 [tmax]]` 设置输出步长、结束时间以及可选的求解器最大步长。`.options reltol= abstol= method=` 设置求解器。换流器模型是刚性的（电流环快、滤波电容小），因此通常选用带符号雅可比矩阵的 `radau`；此时最大步长可以取得较大（10 ms），因为精度由误差容限而非步长上限保证。每次会话中首次运行某个模型之前，模型及其雅可比矩阵会由 Numba 编译为机器码（需要几秒）。使用 `radau` 且参考值为 PWL 或常数时，整个积分过程也以编译方式运行，比通过 SciPy `solve_ivp` 的其他方法快数倍。

```{code} spice
:caption: my_smib.cir：仿真
.tran 0.1m 2 0 10m
.options method=radau reltol=1e-4 abstol=1e-6
```

(zh-guide-n-signals)=
### 步骤 7：输出信号

所有带电压设备的母线的电压、角度和功率，以及各设备定义的信号（元件步骤 7）始终会输出。`.probe` 用于添加自定义信号，写成 `name=par('expr')` 或 `vm(pcc)` 这样的普通函数。表达式可使用 `V(n)`、`VM(n)`、`VP(n)`、`P(n)`、`Q(n)`、`I(branch)`、`IM(branch)`、设备状态 `@xname[state]` 和 `time`。

```{code} spice
:caption: my_smib.cir：探针
.probe tran delta=par('@xvsg[delta]') Ppcc=par('P(pcc)') Vpcc=vm(pcc)
.end
```

(zh-guide-n-event)=
### 步骤 8：由事件清除故障（可选）

除了固定的恢复时间，还可以在换流器角度 $\delta$ 到达 $\delta_{clear}$ 时清除故障。`.meas tran name WHEN expr=value CROSS=1 FROM=t` 定义该事件：`FROM` 之后的第一次穿越。花括号中的事件名即检测到的时刻（触发前为 `inf`），可用作 PWL 的时间；尚未到达的折点被忽略，因此波形会一直保持到事件发生。

$$
h(\bm x)=\sin\frac{\delta-\delta_{clear}}{2}=0
$$

```{code} spice
:caption: my_smib.cir：按角度清除（取代 recoveryStart_s）
.param clearAngle={-pi/3} minimumFault=0.5
Xgrid inf 0 Infbus
+ Aref=PWL(0 1 {faultStart_s} 1 {faultComplete_s} {faultVoltage} {clear} {faultVoltage} {clear+1m} 1)
.meas tran clear WHEN sin((@xvsg[delta]-clearAngle)/2)=0 CROSS=1 FROM={faultStart_s+minimumFault}
```

::::{dropdown} 完整文件：my_smib.cir
```{code} spice
:caption: my_smib.cir
SMIB · GFM_A_C_L (netlist)
* GFM_A_C_L on an infinite bus through the grid branch Rg + jLg, with time-based
* clearing; the example of docs/guide.md.
.options sbase=8100 freq=50 units=pu method=radau reltol=1e-4 abstol=1e-6 residualtol=1e-4
.param SCR=2 rho=0.1 faultVoltage=0.5
+ faultStart_s=0.2 faultComplete_s=0.201 recoveryStart_s=1 recoveryComplete_s=1.001

* Converter at the PCC (no capacitor: the PCC is reduced exactly).
Xvsg pcc 0 GFM_A_C_L Lf=0.07 Rv=0.05 Lv=0.01 Imax=1.5 Kp=0.05 Kp_cc=20 Ki_cc=5
+ Pref=1 Vref=1.1 wref=1

* Grid branch: one card for the series R and L.
Lgrid pcc inf {1/(SCR*sqrt(1+rho^2))} R={rho/(SCR*sqrt(1+rho^2))}

* Infinite bus with a voltage dip from faultStart_s to recoveryStart_s.
Xgrid inf 0 Infbus
+ Aref=PWL(0 1 {faultStart_s} 1 {faultComplete_s} {faultVoltage} {recoveryStart_s} {faultVoltage} {recoveryComplete_s} 1)

.tran 0.1m 2 0 10m
.probe tran delta=par('@xvsg[delta]') Ppcc=par('P(pcc)') Vpcc=vm(pcc)
.end
```
::::

将文件保存在工作区中即可运行。内置网表位于 `codesimpy/systems/`，成为与文件同名的系统；[CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L.cir](../../systems/CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L.cir) 是一个更大的示例，[IEEE1547_NL__GFM_A_C_LC.cir](../../systems/IEEE1547_NL__GFM_A_C_LC.cir) 则加入了合规性测试卡。

(zh-guide-n-reference)=
### 网表参考

**标准 SPICE**：`*` 注释行，`;` 和 ` $ ` 行内注释，`+` 续行；卡、名称、节点和参数不区分大小写；地为 `0`（`gnd`）；支持后缀 `f p n u m k meg g t`，其后的单位字母被忽略。与所有 SPICE 一样，单独的 `F` 后缀表示 *femto*：应写 `0.13u` 或 `0.13uF`，切勿写 `1.3e-7F`。表达式写在 `{...}` 或 `'...'` 中。

:::{list-table}
:header-rows: 1

* - 卡
  - 含义
* - `Rname n1 n2 value`, `Lname n1 n2 value`
  - 串联支路（Ω、H，使用 `units=pu` 时为标幺值）。同一对节点上的一个 R 和一个 L 组成一条 RL 支路。允许 `L = 0`，但两端母线都有电压设备的支路除外。
* - `Lname n1 n2 value R=r`, `Rname n1 n2 value L=l`
  - 每张卡表示一条串联 RL 支路（HSPICE 风格）；同一对母线之间的多张此类卡为并联支路。
* - `Cname n 0 value`
  - 对地电容（F）；成为该母线的 `Capacitor` 电压端口。
* - `Xname n+ 0 Model par=val ...`
  - 母线 `n+` 与地之间的设备。`Model` 是 `codesimpy.components` 中的类、`@device` 类，或带点号的 `module.Class`。参数包括 `Sb`、`Vb`（默认为系统基值）、设备 `p` 中的任意条目，以及所有参考值（不带索引后缀的 `uref` 名称，必须给出）。参考值可以是 `PWL(t1 v1 t2 v2 ...)`。
* - `.param name=value ...`
  - 参数，可在前端修改。
* - `.include file`, `.end`, `.title`
  - 插入网表文本；网表结束；标题。
* - `.tran tstep tstop [tstart [tmax]]`
  - 输出步长、结束时间和求解器最大步长（`tstart` 必须为 0）。
* - `.options reltol= abstol= method=`
  - 求解器容差和方法（`dop853`、`rk45`、`radau`、`bdf`/`gear` 等）。
* - `.meas tran name WHEN expr=value RISE=1|FALL=1|CROSS=1 [FROM=t]`
  - 由状态触发的事件，在 `FROM` 之后的第一次穿越时检测到。
* - `.probe tran name=par('expr') ...`
  - 附加输出信号，显示在前端。
* - `.compliance standard eut=Xname terminal=node category=I|II|III [key=value ...]`
  - 合规性型式试验（IEEE 1547.1-2020）：被测设备、其端子与额定值，以及测试电源的强度。在信号面板的 *Compliance* 选项卡中运行；参见 `COMPLIANCE_PLAN.md` 以及示例 `IEEE1547_NL__GFM_A_C_LC`、`IEEE1547_NL__GFM_D_L_L`、`IEEE1547_NL__GFL_C_F_L`。
* - `.ctest test [key=value ...]`
  - 单项合规性测试（`lvrt`、`hvrt`、`pcrt`、`lfrt`、`hfrt`、`rocof`、`limitp`、`pf`、`voltvar`、`voltvar_vref`、`wattvar`、`q`、`voltwatt`、`freqwatt_over`、`freqwatt_under`）；没有 `.ctest` 卡时运行全部测试。
:::

`.meas` 和 `.probe` 表达式中可使用：`V(n)`（α 轴瞬时值）、`V(n1,n2)`、`VM(n)`、`VM(n1,n2)`、`VP(n)`（rad，相对于参考母线）、`I(Rname|Lname)`、`IM(...)`、设备状态 `@xname[state]` 和 `time`。

**LTspice 兼容性**：为 LTspice（以及 HSPICE/ngspice）编写的网表，只要电路由 R、L、C 和 X 卡组成即可加载：

:::{list-table}
:header-rows: 1

* - 卡或语法
  - 含义
* - `+ - * / %`, `**` and `^`, `== != < > <= >=`, `& | !` (`&& ||`), `c ? a : b`
  - 表达式运算符，优先级从低到高为：`?:`、逻辑、比较、`+ -`、`* / %`、一元运算、幂。`^` 表示 **幂**（HSPICE/ngspice；LTspice 将其解释为异或，异或请写 `xor(a, b)`）。大于 0.5 的值为真；比较和逻辑运算的结果为 1 或 0。
* - `if limit table u uramp sgn floor ceil int round mod pwr pwrs cbrt ln asin acos sinh cosh tanh buf inv xor`
  - LTspice 函数，此外还有 `sqrt exp log log10 sin cos tan atan atan2 abs min max pow hypot wrap`；常数 `pi boltz echarge planck kelvin gmin`。数字可用后缀代替小数点（`6k34` = 6340）。
* - 任意顺序的 `.param`
  - 参数值可以引用后文才定义的参数。
* - `.func name(a, b) {expr}`
  - 由其自变量、`.param` 值和其他函数构成的函数。它不能直接读取信号，信号需作为自变量传入：`par('pw(V(a), I(R1))')`。
* - `.model name Model(par=val ...)`, `.model name ako:other (par=val ...)`
  - 带默认参数（和参考值）的设备模型；`X` 卡可像设备类一样引用它，并可覆盖任何值。
* - `.subckt name pin ... [params: a=1 ...]` ... `.ends`
  - 由 R、L、C、X、`.param`（局部默认值）和 `.model` 卡组成的子电路。`Xname node ... name a=2` 将其实例化；其元件和内部节点命名为 `xname:inner`（`V(x1:mid)`、`@x1:xgfm[delta]`），`0` 和 `.global` 节点为共用节点。子电路可以嵌套。
* - `.lib file section`, `.lib file`, `.lib section` ... `.endl`
  - 读取库文件中的 `.model`、`.subckt`、`.param` 和 `.func` 卡（某一节或整个文件）。
* - `.meas [tran] name FIND\|DERIV expr AT=t`, `... WHEN expr=value [TD=t] [RISE\|FALL\|CROSS=n\|LAST]`
  - 运行后计算：某一时刻或某次穿越处的值（或导数）。
* - `.meas name AVG\|MAX\|MIN\|PP\|RMS\|INTEG expr [FROM=t] [TO=t]`
  - 运行后计算：某一时间窗内的统计量（默认为整个仿真过程）。
* - `.meas name TRIG expr=value ... TARG expr=value ...`, `.meas name PARAM expr`
  - 运行后计算：两次穿越之间的时间；由先前测量结果和参数构成的表达式。
:::

运行后的测量结果在 `simulate` 之后位于 `result["measurements"]` 中，并显示在 VS Code 输出通道中（`[meas] name = value`）；无法计算的测量值为 `nan`（`FAILED`），并给出警告。*不带* `FIND` 的 `.meas ... WHEN` 仍是步骤 8 中由状态触发的事件，其时刻也会作为测量结果给出。

CodeSim 不支持的卡会被 **跳过，并给出警告**，显示在 VS Code 中：`.ac .dc .noise .tf .four .op .step .temp .wave .backanno .net .fra .ic .nodeset .savestate .loadstate .savebias .text .machine`、`.meas ac|dc|noise`、`.tran` 修饰符（`startup`、`steady` 等）以及未知的 `.options`。R、L、C 和 X 以外的元件（D、Q、M、J、K、E、F、G、H、B、S、W、T、O、U、A、Z、V、I）会在所在行报错，`Rser=`、`Rpar=`、`Cpar=` 等 R/L/C 实例参数同样如此。

**CodeSim 扩展语法**：

:::{list-table}
:header-rows: 1

* - 扩展
  - 含义
* - `.options sbase= vbase= freq= residualtol= units=si|pu`
  - 系统基值（VA、线电压 V、Hz）、初始化容差，以及 R/L/C 值的单位。`units=pu`：数值为系统基值下的标幺值（L 和 C 分别为电抗和电纳），因此标幺值数据表可以直接粘贴使用。
* - `.options rmsmethod= rmsreltol= rmsabstol= rmsmaxstep=`
  - RMS 仿真的求解器（`rmsmethod` 的可选名称与 `method` 相同；`rmsmaxstep` 单位为 s；默认值为 `rk45`、1e-7、1e-9、10 ms）。EMT 设置对其无效。若慢变状态是刚性的（例如快速励磁），请使用 `lsoda`。
* - `.hdl file.py`
  - 导入 Python 文件，使其中的 `@device` 类可用作 `X` 模型。
* - `.meas` 卡的 `{name}`
  - 检测到的事件时刻（触发前为 `inf`），可用作 PWL 的时间：尚未到达的折点被忽略，因此波形会一直保持到事件发生。
* - `P(n)`, `Q(n)`, `wrap(x)`
  - 母线注入的有功/无功功率；回绕到 (-π, π] 的角度。
:::

一条母线最多接一个电压端口设备（`C` 也算一个），电流端口设备的数量不限。没有电压端口的母线会被精确消去（{ref}`zh-guide-reduction`）；`V(n)`、`P(n)` 和 `I(...)` 对其仍然有效。错误信息会给出文件名和行号。

(zh-guide-reduction)=
**没有电压端口的母线**：相互连接且没有电压设备的母线（无论有无电流设备）组成一个簇。`RLGrid.localDAEreduction` 将该簇写成 DAE $\bm E\,\dot{\bm x}=\bm f(\bm x,\bm y)$ ， $\bm 0=\bm g(\bm x,\bm y)$ ：状态 $\bm x$ 是设备状态和支路电流， $\bm y$ 是母线电压， $\bm g$ 是簇内各母线的 KCL。它对不含 $\bm y$ 的 KCL 组合求导，由结果解出 $\bm y$ ，并为每个这样的组合消去一个支路电流。该化简是精确的；若方程对 $\bm y$ 不是线性的（例如 `GFL_C_F_L`，其 PLL 和 LVRT 非线性地依赖于端电压，此时应在其母线上加一个 `C`），或某个电流设备没有通向电压源的支路，则会报错。每条被化简的母线都会给出警告（系统编译时显示在 VS Code 中），并列出被消去的状态。

**阶段**：一个系统依次经过四个阶段，每个阶段会从前面的阶段构建所需内容：

| 阶段 | 内容 | VS Code |
|---|---|---|
| 加载 | 仅拓扑和接线图。编辑 `.cir` 文件时由扩展直接绘制，不需要 Python | 选择系统，编辑 `.cir` |
| 编译 | `system.compile()`：母线化简、EMT 方程及其雅可比矩阵、潮流方程及其雅可比矩阵，以及 RMS 模型。`progress=print` 报告每一步；`stages=("emt",)` 只构建其中一部分 | 立方体按钮 |
| 潮流 | 牛顿类方法求解，使用网络的解析雅可比矩阵和设备的符号雅可比矩阵；保留求解结果，作为工作点计算的初值 | 闪电按钮 |
| 分析 | 工作点计算使用符号雅可比矩阵；EMT 和 RMS 仿真在采用 `Radau`、`BDF` 和 `LSODA` 时也使用它（显式方法不使用） | Signals 面板 |

`system.initialize()`、`simulate()` 等方法会自动编译缺少的部分。修改参数值时，只需将新值代入已编译的函数。结构改变（母线、支路、设备、`L` 在零与非零之间变化，或设备的 `Sb`/`Vb`）时会重新编译。如果 `getPowerFlowEquations` 无法以符号形式处理某个参数（`int(p)`、`np.cos(p)`；后者应改用 `sp.cos`），则只重建该设备的潮流方程。不要在其中直接比较参数（`p == 1`）而不加 `int(...)`：与符号比较的结果总是假，且不会报错。

**用户元件**：用 `@device` 标记元件，网表即可按名称使用它（若文件不在工作区中，用 `.hdl` 加载）：

```python
from codesimpy import Device, device

@device                    # or @device(name="MyGFM")
class MyGFM(Device):
    ...
```

(zh-guide-run)=
## 5. 运行

CodeSim 的安装方法（使用或不使用 VS Code 扩展）见[快速开始](../../README.zh-CN.md)。

### 在 VS Code 中运行

![GridScope 界面](../figures/image.png)
1. 选择包含 `.cir` 文件（以及 `@device` 元件文件，如有）的工作区文件夹，然后重启 Python 后端（拓扑工具栏中的电源按钮）。
2. 按标题选择系统，修改 `.param` 值，运行 {kbd}`EMT`、{kbd}`RMS`、{kbd}`Small signal` 或 {kbd}`Interaction`；{kbd}`Stop` 会终止正在运行的仿真，并保留已计算的采样点。网表错误会给出文件名和行号。
3. 在 Small signal → *Symbolic model* 中逐个设备检查方程。

(zh-guide-run-python)=
### 在 Python 中运行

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

(zh-guide-troubleshooting)=
## 6. 故障排查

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

现有设备和系统的方程见[元件参考](./components.md)和[系统参考](./systems.md)。
