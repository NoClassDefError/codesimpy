---
title: 编写元件
label: guide-component
---

示例为 `GFM_A_C_L`（`codesimpy/components/gfm_a_c_l.py`）：虚拟导纳型构网换流器，带电流 PI 环、圆形限流和滤波电感，接在电网支路 $R_g+jL_g$ 之后。完整文件见本节末尾。

<video src="../figures/tutorial-component.mp4" poster="../figures/tutorial-component-poster.png" controls playsinline width="100%"></video>

视频：设计换流器、编写设备类并完成初始化（4 分 41 秒）。英文讲解，中英双语字幕。

(guide-c-plan)=
## 步骤 1：规划模型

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
* - $I_{max}, K_p, K_{pc}, K_{ic}, K$
  - `Imax, Kp, Kp_cc, Ki_cc, K`
  - 参数
  - 电流限值、下垂增益、电流 PI 增益、电压前馈增益
:::

控制结构（所有向量均在设备的 $dq$ 坐标系中）：

:::{figure} ../figures/gfm-a-c-l-control.png
:alt: GFM_A_C_L 的电路与控制框图

上图：桥臂电压 $\bm v^{*}$ 驱动滤波器 $L_f$ ；端电压 $\bm v_t$ （端口电压）经电网支路 $R_g+jL_g$ （网络中的一条支路）与电网电压 $\bm v_g$ 相连。没有端口电容时 $\bm i_g=\bm i_L$ 。下图：下垂控制（APC）确定幅值为 $V_{ref}$ （图中为 $V$ ）的内电压 $\bm v_s$ 的角度 $\delta$ ；电压差 $\bm e=\bm v_s-\bm v_t$ 驱动虚拟导纳 $\bm Z_v^{-1}(s)$ 得到 $\bm i_u$ ，圆形限幅器给出 $\bm i_{ref}$ ，电流环给出 $\bm v^{*}$ 。
:::

(guide-c-constructor)=
## 步骤 2：类与构造函数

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
                "Kp_cc": 20.0, "Ki_cc": 5.0, "K": 0.5,
            },
            ("irefd", "irefq", "iLd", "iLq", "xccd", "xccq",
             "delta", "theta"),
            ("Pref", "Vref", "wref"),
        )
```

`Device.__init__` 创建带设备索引后缀的符号：`self.x`（状态）、`self.u`（端口输入，此处为端电压 $\bm v_{\alpha\beta}$ ）、`self.uref`（参考值）和 `self.p[name]["sym"]`（参数；数值在 `self.p[name]["num"]` 中）。随后它调用一次 `getStateAndOutputEquationsSym`（步骤 3），并保存 `f` 和 `g`。

(guide-c-equations)=
## 步骤 3：状态方程与输出方程

`getStateAndOutputEquationsSym` 返回 `f`（ $d\bm x/d\tau$ ，每个状态一行，按状态顺序）和 `g`（ $\alpha\beta$ 坐标系中的端口输出）。参数应写成符号，以便修改时无需重建模型；只使用可微函数（`sp.Abs`、`sp.sqrt`、`sp.tanh`；不要使用 `Piecewise`、`Min`/`Max` 或 `if`）。该方法分六部分构建。

### 3a. 符号与旋转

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

### 3b. 端口电压

端口电压是旋转到设备坐标系中的端电压（PCC 电压）： $\bm v_t=\bm R(\theta)^{\top}\bm v_{\alpha\beta}$ 。设备不包含电网阻抗。当 PCC 没有电容时，电网支路 $R_g+jL_g$ 是网络中的一条支路，RLGrid 利用 PCC 的 KCL 将其精确消去（{ref}`guide-reduction`）。

```{code} python
:caption: getStateAndOutputEquationsSym：端口电压
# The port voltage is the PCC voltage. A grid branch behind a PCC without a
# capacitor is handled by the network (RLGrid.localDAEreduction).
pccVoltage = rotation.T * pccVoltageStationary
```

### 3c. 圆形限流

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

### 3d. 电流环与滤波器

桥臂电压指令前馈端电压的 $K$ 倍，对滤波器的速度电压解耦，并加上电流误差的 PI 输出：

$$
\begin{aligned}
\bm v^{*} &= K\,\bm v_t+\omega L_f\bm J\,\bm i_L+\left(K_{pc}+\frac{K_{ic}}{s}\right)\left(\bm i_{ref}-\bm i_L\right)\\
K &= 0.5\quad\text{(default)}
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
# Converter voltage = controller output + K times the PCC voltage (feedforward).
dcurrent = (controllerVoltage - (1 - p("K")) * pccVoltage) / p("Lf")
```

这些方程对端口电压 $\bm v_t$ 是线性的，因此 RLGrid 才能精确消去没有电容的 PCC：计入电网支路后， $\bm v_t=\bm v_g+R_g\bm i+L_g\,d\bm i/d\tau$ ，而 $d\bm i/d\tau$ 与 $\bm v_t$ 成线性关系，由此得到等效电感 $L_f+(1-K)L_g$ 。

### 3e. 下垂与虚拟导纳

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

### 3f. 返回 f 和 g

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

(guide-c-theta)=
## 步骤 4：坐标系角度 θ 与 RMS 状态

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

(guide-c-powerflow)=
## 步骤 5：潮流方程

初始化首先求解潮流。接有一个设备的母线有四个未知量：电压 $V$ 、角度 $\theta$ 以及注入功率 $P$ 和 $Q$ 。网络为每条母线提供两个实数方程，因此**每个设备必须恰好再提供两个方程**：

$$
\begin{aligned}
\text{网络，母线 } k:&\quad \sum_{k\text{ 上的设备}}(P+jQ)=\bar V_k\,\Big(\sum_m Y_{km}\bar V_m\Big)^{*}\\
\text{设备}:&\quad F_1(V,\theta,P,Q)=0,\qquad F_2(V,\theta,P,Q)=0
\end{aligned}
$$

其中 $\bar V=Ve^{j\theta}$ 。

具体是哪两个方程，取决于设备在稳态下保持哪些量不变：

:::{list-table}
:header-rows: 1

* - 设备
  - $F_1=0$
  - $F_2=0$
  - 保持不变的量
* - `Infbus`
  - $V-A_{ref}$
  - $\theta-\theta_0-\varphi_{ref}$
  - 电压幅值和角度
* - `GFL_C_F_L`
  - $P-V\,i_{d,ref}$
  - $Q+V\,i_{q,ref}$
  - $d$ 轴和 $q$ 轴电流
* - `GFM_A_C_L`
  - $P_{ref}-P$
  - $|\bm v_s|^2-V_{ref}^2$
  - 功率和内电压幅值
:::

对于 `GFM_A_C_L`，这两个方程就是令导数为零后的完整模型。取与母线电压对齐的 $dq$ 坐标系，由功率 $P+jQ=\bar v_t\,\bar i_L^{*}$ 得到电流：

$$
\bm v_t=\begin{bmatrix}V\\0\end{bmatrix},\qquad
\bm i_L=\frac1V\begin{bmatrix}P\\-Q\end{bmatrix}
$$

稳态时电流误差为零，限流器不起作用时 $\bm i_u=\bm i_L$ 。下垂控制和虚拟导纳变为：

$$
\begin{aligned}
0=\dot\delta&=K_p(P_{ref}-\bm v_t\cdot\bm i_L)\\
&\Rightarrow\; \bm v_t\cdot\bm i_L=P=P_{ref}\\[2mm]
\bm 0=L_v\dot{\bm i}_u&=\bm v_s-\bm v_t-(R_v\bm I+\omega L_v\bm J)\,\bm i_u\\
&\Rightarrow\; \bm v_s=\bm v_t+(R_v\bm I+\omega L_v\bm J)\,\bm i_L\\
&\phantom{\Rightarrow\; \bm v_s}=\begin{bmatrix}V+\dfrac{R_vP+\omega L_vQ}{V}\\[2mm]\dfrac{\omega L_vP-R_vQ}{V}\end{bmatrix}
\end{aligned}
$$

根据定义， $\bm v_s=V_{ref}[\cos\delta,\sin\delta]^\top$ 。此时角度 $\delta$ 尚未求出，因此只使用幅值，设备返回：

$$
\begin{aligned}
F_1 &= P_{ref}-P = 0\\
F_2 &= v_{sd}^2+v_{sq}^2-V_{ref}^2 = 0
\end{aligned}
$$

两个方程都不含 $\theta$ ：该设备不确定母线角度，母线角度由网络和无穷大母线决定。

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

该方法返回的是方程，而不是数值：CodeSim 以符号形式传入 $V,\theta,P,Q$ ，并将返回的方程与网络联立求解。 $V, P, Q$ 采用设备基值， $P, Q$ 以注入母线为正。参考值以符号形式出现（`self.uref`，在初始化时刻代入数值），参数以数值形式出现（`self.p[name]["num"]`）。

在[网表指南](guide-netlist.md)的示例中，PCC 处的解为 $V=1.050$ 、 $\theta=27.5°$ 、 $P=1$ 、 $Q=0.245$ 。

(guide-c-init)=
## 步骤 6：初始状态

此时 $V,\theta,P,Q$ 已是已知数值。按状态顺序为每个状态返回一个值，每个值都由一个稳态条件得到：

:::{list-table}
:header-rows: 1

* - 状态
  - 条件
  - 取值
  - 示例
* - $\bm i_L$
  - $P+jQ=\bar v_t\,\bar i_L^{*}$
  - $[P,-Q]^\top/V$
  - $0.952,\,-0.233$
* - $\bm i_u$
  - $\dot{\bm x}_{cc}=\bm i_{ref}-\bm i_L=0$ ，限流器不起作用
  - $\bm i_L$
  - $0.952,\,-0.233$
* - $\bm x_{cc}$
  - $L_f\dot{\bm i}_L=K_{ic}\bm x_{cc}-(1-K)\,\bm v_t=0$
  - $(1-K)\,\bm v_t/K_{ic}$
  - $0.105,\,0$
* - $\delta$
  - $\dot{\bm i}_u=0$ ，由此得到步骤 5 中的 $\bm v_s$
  - $\operatorname{atan2}(v_{sq},v_{sd})$
  - $-0.0019$ rad
* - $\theta$
  - 坐标系与母线电压对齐
  - $\theta_{bus}$
  - $0.480$ rad
:::

$$
\bm x_0=\Big[\;\underbrace{\tfrac{P}{V},\,-\tfrac{Q}{V}}_{\bm i_u},\;\underbrace{\tfrac{P}{V},\,-\tfrac{Q}{V}}_{\bm i_L},\;\underbrace{\tfrac{(1-K)V}{K_{ic}},\,0}_{\bm x_{cc}},\;\delta,\;\theta\;\Big]^\top
$$

两个方法使用同一个 $\bm v_s$ ：步骤 5 用其幅值求母线的各个量，步骤 6 用其角度求 $\delta$ 。

随后 CodeSim 以此为初值求解 $f=0$ ，其中 $\theta$ 保持不变。初值只需落在正确的解分支上。对该设备而言，初值已经是精确解：在示例中，求解之前的最大残差为 $4\cdot10^{-14}$ 。

:::{note}
步骤 5 和步骤 6 假设稳态时电流限幅器不起作用。示例满足这一条件（ $|\bm i_u|=0.98<I_{max}=1.5$ ）。如果设定值所需的电流超过 $I_{max}$ ，这些公式就不能描述该工作点。
:::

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
## 步骤 7：输出信号（可选）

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

## 在网表中使用

用 `@device` 标记元件，网表即可按名称使用它（若文件不在工作区中，用 `.hdl` 加载）：

```python
from codesimpy import Device, device

@device                    # or @device(name="MyGFM")
class MyGFM(Device):
    ...
```
