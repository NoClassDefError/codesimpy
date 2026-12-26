---
title: 元件库
---

本页给出 `codesimpy/components` 中每个设备的方程，均由代码转写而来：状态、参考值、参数及其默认值、状态方程与端口方程、潮流方程，以及初始状态的构造方法。

- [电源与无源设备](./components-sources.md)：`Infbus`、`ZeroCurrent`、`Capacitor`
- [旋转电机](./components-machines.md)：`SG`、`SG_TG_PSS`
- [构网型换流器](./components-gfm.md)：`GFM_A_C_LC`、`GFM_A_C_L`、`GFM_D_L_L`
- [跟网型换流器](./components-gfl.md)：`GFL_C_F_L`

本页给出它们共用的约定和总览。

(cmp-conventions)=
## 约定

所有元件共用以下记号。本页的方程均直接转写自各类的 `getStateAndOutputEquationsSym`、`getPowerFlowEquations` 和 `initFromPowerFlow`；代码中做过代数化简的地方，两种形式都会给出。

(cmp-units)=
## 单位与时间

- 每个设备以自身基值 $(V_b, S_b)$ 下的标幺值书写，电流基值为 $I_b = S_b / (\sqrt{3/2}\,V_b)$。设备基值与系统基值不同时，由 `RLGrid` 换算端口的输入和输出。
- 时间经过归一化： $\tau = \omega_b t$ ，其中 $\omega_b = 2\pi f$ 。全文中 $\dot x \equiv \mathrm{d}x/\mathrm{d}\tau$ 。因此电感 $L$ 和电容 $C$ 分别是额定频率下的标幺电抗和标幺电纳，频率 $\omega = 1$ 即额定频率。
- 代码中每个符号都带有设备索引后缀（`vCd_vsg`），本页省略该索引。

(cmp-frames)=
## 坐标系与算子

端口量位于静止 $\alpha\beta$ 坐标系。具有坐标系角度 $\theta$ 的设备在内部使用自身的旋转 $dq$ 坐标系。记

$$
\bm R(\theta)=\begin{bmatrix}\cos\theta & -\sin\theta\\ \sin\theta & \cos\theta\end{bmatrix},\qquad
          \bm J=\begin{bmatrix}0 & -1\\ 1 & 0\end{bmatrix},\qquad
          \bm e(\phi)=\begin{bmatrix}\cos\phi\\ \sin\phi\end{bmatrix},
$$

则端口向量的旋入和旋出分别为 $\bm x_{dq}=\bm R(\theta)^{\top}\bm x_{\alpha\beta}$ 和 $\bm x_{\alpha\beta}=\bm R(\theta)\,\bm x_{dq}$ 。 $\bm J$ 相当于乘以 $j$ ： $\omega L\bm J\bm i$ 是电感在 $dq$ 坐标系中的旋转（速度）电压，状态方程中的 $-\omega\bm J\bm x$ 是坐标系旋转项。粗体符号为二维向量 $[x_d, x_q]^\top$ ， $\bm a\cdot\bm b=a_d b_d + a_q b_q$ ， $|\bm a| = \sqrt{\bm a\cdot\bm a}$ 。

**坐标系角度与功角**：在各 GFM 中，坐标系角度满足 $\dot\theta=\omega$ （频率参考值），内电势位于该坐标系 *内* 的角度 $\delta$ 处。因此内电势的绝对角度为 $\theta+\delta$ ，频率为 $\omega+\dot\delta$ 。坐标系角度没有初始化残差，由潮流确定。

(cmp-ports)=
## 端口与功率

:::{list-table}
:header-rows: 1

* - 端口类型
  - 输入 $\bm u$ （ $\alpha\beta$ ）
  - 输出 $\bm y$ （ $\alpha\beta$ ）
* - `"Voltage"`
  - 设备送入网络的电流 $\bm i$
  - 母线电压 $\bm v$
* - `"Current"`
  - 母线电压 $\bm v$
  - 注入母线的电流 $\bm i$
:::

两类端口都采用 **发电机惯例**，即设备送入母线的功率为

$$
P = \bm v\cdot\bm i = v_d i_d + v_q i_q,\qquad Q = v_q i_d - v_d i_q .
$$

因此负荷的 $P$ 为负。在潮流中， $P$ 、 $Q$ 是设备的注入功率， $V$ 、 $\theta$ 是其母线电压的幅值和角度。

(cmp-limiters)=
## 限幅函数

限幅函数用绝对值书写，使 SymPy 能够对其求导：

$$
\begin{aligned}
            \operatorname{pos}(x) &= \max(0,x) = \tfrac12\left(x+|x|\right),\\
            \operatorname{clip}(x,a,b) &= a+\operatorname{pos}(x-a)-\operatorname{pos}(x-b),\\
            \max(r,I) &= \sqrt{\tfrac12\left(r^2+I^2+|r^2-I^2|\right)}\quad(r,I\ge 0),\\
            \operatorname{sat}_{I}(\bm i) &= \frac{I\,\bm i}{\max(|\bm i|, I)}\\
            &\qquad\text{（圆形限幅：圆内不变，圆外缩放到圆上）}
          \end{aligned}
$$

(cmp-init)=
## 潮流与初始化

每个设备在其母线上贡献两个潮流方程 $F(P,Q,V,\theta)=0$ （代入其参考值）。潮流求解后，`initFromPowerFlow` 在母线电压坐标系中（ $\bm v_{dq}=[V,0]^\top$ ，即 $\theta$ 等于母线角度）给出设备状态的初值，随后系统用最小二乘法求解 $\bm f_{\text{init}}(\bm x)=\bm 0$ ，其中 $\bm f_{\text{init}}$ 是除 `thetaIndices` 所列坐标系角度之外的全部状态方程（`getFInit`）。稳态下端口处的 $\bm i_{dq}$ 为 $[P,-Q]^\top/V$ 。

**RMS 模型**：`getRMSEquationsSym` 令 EMT 模型中的快变行为零（ $\dot{\bm x}_f=0$ ），并在端口电压已知的条件下求解。它返回 `(f_rms, x_rms, g_rms, y_rms)`：慢变状态（`thetaIndices` 和 `rmsDynamicIndices`）满足 $\dot{\bm x}_s=\bm f_{\text{rms}}$ ，没有显式解的行（通常不存在）满足 $\bm 0=\bm g_{\text{rms}}$ ；`x_rms` 为其余快变状态的表达式，`y_rms` 为端口电流（理想电源则为电压）。网络是线性的，因此牛顿法只需求解非线性设备的母线电压以及 `g_rms` 中的少数状态。方程写在以 1 pu 旋转的全局坐标系中，因此每个坐标系角度行变为 $\dot\theta=\omega-1$ 。

(cmp-overview)=
## 总览

:::{list-table}
:header-rows: 1

* - 类
  - 端口
  - 状态数
  - 参考值
  - 说明
* - [`Infbus`](#cmp-Infbus)
  - V
  - 2
  - $A_{ref}$, $\omega_{ref}$, $\varphi_{ref}$
  - 无穷大母线，平衡节点
* - [`ZeroCurrent`](#cmp-ZeroCurrent)
  - I
  - 0
  - –
  - 空电流端口
* - [`Capacitor`](#cmp-Capacitor)
  - V
  - 3
  - –
  - 带电导的对地电容
* - [`SG`](#cmp-SG)
  - I
  - 8
  - $P_{ref},V_{d,ref},V_{q,ref},\omega_{ref}$
  - 带 AVR 和调速器的同步发电机
* - [`GFM_A_C_LC`](#cmp-GFM_A_C_LC)
  - V
  - 10
  - $P_{ref},V_{ref},\omega_{ref}$
  - 虚拟导纳 + 电流 PI，电压超出 $V_{th}..V_{hi}$ 时冻结角度，圆形限幅，LC
* - [`GFM_A_C_L`](#cmp-GFM_A_C_L)
  - I
  - 8
  - $P_{ref},V_{ref},\omega_{ref}$
  - 虚拟导纳 + 电流 PI，圆形限幅，无电容
* - [`GFM_D_L_L`](#cmp-GFM_D_L_L)
  - I
  - 4
  - $P_{ref},V_{ref},\omega_{ref}$
  - 内电势直接位于滤波器之后，电压超出 $V_{th}..V_{hi}$ 时冻结角度，自适应虚拟阻抗，无电容
* - [`GFL_C_F_L`](#cmp-GFL_C_F_L)
  - I
  - 6
  - $I_{d,ref},I_{q,ref}$
  - 电流参考值 + 电流 PI，PLL，FRT 优先级
:::

换流器按 `Role_Control_Limiter_Filter` 命名。角色：`GFM`/`GFL`；控制：`A` 虚拟导纳，`D` 直接式（内电势直接位于滤波器之后，无内环），`C` 电流参考值；限幅：`C` 圆形，`F` FRT 电流优先级，`L` 线性自适应虚拟阻抗；滤波器：`LC`（端口电容在设备内）或 `L`（无电容）。`GFM_A_C_LC`、`GFM_D_L_L` 和 `GFL_C_F_L` 的默认参数取自 H. Ge, *Revisiting the post-fault EMT voltage oscillations of interconnected GFM and GFL converters* 的表 II；采用这些参数时，三者均通过 IEEE Std 1547.1 的电压穿越测试（`systems/IEEE1547_NL__*`）。
