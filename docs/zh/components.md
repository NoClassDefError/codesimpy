---
title: 元件参考
---

本页给出 `codesimpy/components` 中每个设备的方程，均由代码转写而来：状态、参考值、参数及其默认值、状态方程与端口方程、潮流方程，以及初始状态的构造方法。

(zh-cmp-conventions)=
## 1. 约定

所有元件共用以下记号。本页的方程均直接转写自各类的 `getStateAndOutputEquationsSym`、`getPowerFlowEquations` 和 `initFromPowerFlow`；代码中做过代数化简的地方，两种形式都会给出。

(zh-cmp-units)=
### 1.1 单位与时间

- 每个设备以自身基值 $(V_b, S_b)$ 下的标幺值书写，电流基值为 $I_b = S_b / (\sqrt{3/2}\,V_b)$。设备基值与系统基值不同时，由 `RLGrid` 换算端口的输入和输出。
- 时间经过归一化： $\tau = \omega_b t$ ，其中 $\omega_b = 2\pi f$ 。全文中 $\dot x \equiv \mathrm{d}x/\mathrm{d}\tau$ 。因此电感 $L$ 和电容 $C$ 分别是额定频率下的标幺电抗和标幺电纳，频率 $\omega = 1$ 即额定频率。
- 代码中每个符号都带有设备索引后缀（`vCd_vsg`），本页省略该索引。

(zh-cmp-frames)=
### 1.2 坐标系与算子

端口量位于静止 $\alpha\beta$ 坐标系。具有坐标系角度 $\theta$ 的设备在内部使用自身的旋转 $dq$ 坐标系。记

$$
\bm R(\theta)=\begin{bmatrix}\cos\theta & -\sin\theta\\ \sin\theta & \cos\theta\end{bmatrix},\qquad
          \bm J=\begin{bmatrix}0 & -1\\ 1 & 0\end{bmatrix},\qquad
          \bm e(\phi)=\begin{bmatrix}\cos\phi\\ \sin\phi\end{bmatrix},
$$

则端口向量的旋入和旋出分别为 $\bm x_{dq}=\bm R(\theta)^{\top}\bm x_{\alpha\beta}$ 和 $\bm x_{\alpha\beta}=\bm R(\theta)\,\bm x_{dq}$ 。 $\bm J$ 相当于乘以 $j$ ： $\omega L\bm J\bm i$ 是电感在 $dq$ 坐标系中的旋转（速度）电压，状态方程中的 $-\omega\bm J\bm x$ 是坐标系旋转项。粗体符号为二维向量 $[x_d, x_q]^\top$ ， $\bm a\cdot\bm b=a_d b_d + a_q b_q$ ， $|\bm a| = \sqrt{\bm a\cdot\bm a}$ 。

**坐标系角度与功角**：在各 GFM 中，坐标系角度满足 $\dot\theta=\omega$ （频率参考值），内电势位于该坐标系 *内* 的角度 $\delta$ 处。因此内电势的绝对角度为 $\theta+\delta$ ，频率为 $\omega+\dot\delta$ 。坐标系角度没有初始化残差，由潮流确定。

(zh-cmp-ports)=
### 1.3 端口与功率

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

(zh-cmp-limiters)=
### 1.4 限幅函数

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

(zh-cmp-init)=
### 1.5 潮流与初始化

每个设备在其母线上贡献两个潮流方程 $F(P,Q,V,\theta)=0$ （代入其参考值）。潮流求解后，`initFromPowerFlow` 在母线电压坐标系中（ $\bm v_{dq}=[V,0]^\top$ ，即 $\theta$ 等于母线角度）给出设备状态的初值，随后系统用最小二乘法求解 $\bm f_{\text{init}}(\bm x)=\bm 0$ ，其中 $\bm f_{\text{init}}$ 是除 `thetaIndices` 所列坐标系角度之外的全部状态方程（`getFInit`）。稳态下端口处的 $\bm i_{dq}$ 为 $[P,-Q]^\top/V$ 。

**RMS 模型**：`getRMSEquationsSym` 令 EMT 模型中的快变行为零（ $\dot{\bm x}_f=0$ ），并在端口电压已知的条件下求解。它返回 `(f_rms, x_rms, g_rms, y_rms)`：慢变状态（`thetaIndices` 和 `rmsDynamicIndices`）满足 $\dot{\bm x}_s=\bm f_{\text{rms}}$ ，没有显式解的行（通常不存在）满足 $\bm 0=\bm g_{\text{rms}}$ ；`x_rms` 为其余快变状态的表达式，`y_rms` 为端口电流（理想电源则为电压）。网络是线性的，因此牛顿法只需求解非线性设备的母线电压以及 `g_rms` 中的少数状态。方程写在以 1 pu 旋转的全局坐标系中，因此每个坐标系角度行变为 $\dot\theta=\omega-1$ 。

(zh-cmp-overview)=
### 1.6 总览

:::{list-table}
:header-rows: 1

* - 类
  - 端口
  - 状态数
  - 参考值
  - 说明
* - [`Infbus`](#zh-cmp-Infbus)
  - V
  - 2
  - $A_{ref}$, $\omega_{ref}$, $\varphi_{ref}$
  - 无穷大母线，平衡节点
* - [`ZeroCurrent`](#zh-cmp-ZeroCurrent)
  - I
  - 0
  - –
  - 空电流端口
* - [`Capacitor`](#zh-cmp-Capacitor)
  - V
  - 3
  - –
  - 带电导的对地电容
* - [`SG`](#zh-cmp-SG)
  - I
  - 8
  - $P_{ref},V_{d,ref},V_{q,ref},\omega_{ref}$
  - 带 AVR 和调速器的同步发电机
* - [`GFM_A_C_LC`](#zh-cmp-GFM_A_C_LC)
  - V
  - 10
  - $P_{ref},V_{ref},\omega_{ref}$
  - 虚拟导纳 + 电流 PI，电压超出 $V_{th}..V_{hi}$ 时冻结角度，圆形限幅，LC
* - [`GFM_A_C_L`](#zh-cmp-GFM_A_C_L)
  - I
  - 8
  - $P_{ref},V_{ref},\omega_{ref}$
  - 虚拟导纳 + 电流 PI，圆形限幅，无电容
* - [`GFM_D_L_L`](#zh-cmp-GFM_D_L_L)
  - I
  - 4
  - $P_{ref},V_{ref},\omega_{ref}$
  - 内电势直接位于滤波器之后，电压超出 $V_{th}..V_{hi}$ 时冻结角度，自适应虚拟阻抗，无电容
* - [`GFL_C_F_L`](#zh-cmp-GFL_C_F_L)
  - I
  - 6
  - $I_{d,ref},I_{q,ref}$
  - 电流参考值 + 电流 PI，PLL，FRT 优先级
:::

换流器按 `Role_Control_Limiter_Filter` 命名。角色：`GFM`/`GFL`；控制：`A` 虚拟导纳，`D` 直接式（内电势直接位于滤波器之后，无内环），`C` 电流参考值；限幅：`C` 圆形，`F` FRT 电流优先级，`L` 线性自适应虚拟阻抗；滤波器：`LC`（端口电容在设备内）或 `L`（无电容）。`GFM_A_C_LC`、`GFM_D_L_L` 和 `GFL_C_F_L` 的默认参数取自 H. Ge, *Revisiting the post-fault EMT voltage oscillations of interconnected GFM and GFL converters* 的表 II；采用这些参数时，三者均通过 IEEE Std 1547.1 的电压穿越测试（`systems/IEEE1547_NL__*`）。

(zh-cmp-sources)=
## 2. 电源与无源设备

(zh-cmp-Infbus)=
### Infbus

*电压端口* · `components/infbus.py`

以 $\omega_0\,\omega_{ref}$ 旋转的理想电压源，其幅值经一阶惯性跟踪 $A_{ref}$ ，相位偏移为 $\varphi_{ref}$ 。它是潮流的平衡节点；改变 $A_{ref}(t)$ 可施加故障，改变 $\omega_{ref}(t)$ 可施加频率斜坡，改变 $\varphi_{ref}(t)$ 可施加相位跳变（合规性测试会同时用到三者）。网表中可以省略 `wref` 和 `phref`（分别取 1 和 0）。

#### 状态、参考值与参数

:::{list-table}
:header-rows: 1

* - 符号
  - 代码
  - 默认值
  - 含义
* - $\theta$
  - `theta`
  - –
  - 电源角度（坐标系角度）
* - $A$
  - `A`
  - –
  - 电压幅值
* - $A_{ref}$
  - `Aref`
  - 参考值
  - 幅值参考
* - $\omega_{ref}$
  - `wref`
  - 参考值，1
  - 频率参考（pu）
* - $\varphi_{ref}$
  - `phref`
  - 参考值，0
  - 相位偏移（rad）
* - $\omega_0$
  - `w0`
  - 1.0
  - 电源频率
* - $k_A$
  - `kA`
  - 100
  - 幅值跟踪增益
* - $\theta_0$
  - `angle`
  - 0
  - 潮流中的电压角度（rad）
:::

#### 方程

$$
\dot\theta=\omega_0\,\omega_{ref},\qquad \dot A = k_A\,(A_{ref}-A),\qquad \bm v_{\alpha\beta}=A\,\bm e(\theta+\varphi_{ref}).
$$

#### 潮流与初始化

$$
V-A_{ref}=0,\qquad \theta=\theta_0+\varphi_{ref} \quad\text{（平衡节点）};\qquad x_0=[\theta,\;V].
$$

只有幅值方程是初始化残差。`convertToAnotherBase` 不做任何操作：电源始终采用系统基值。

(zh-cmp-ZeroCurrent)=
### ZeroCurrent

*电流端口* · `components/zero_current.py`

用于只有电压设备的母线，填补其电流端口。无状态。

$$
\bm i_{\alpha\beta}=\bm 0,\qquad P=0,\quad Q=0.
$$

(zh-cmp-Capacitor)=
### Capacitor

*电压端口* · `components/capacitor.py`

带并联电导的对地电容，写在以 $\omega$ 旋转的自身坐标系中。用作母线的线路充电电容，或 GFL 的端口电容。

#### 状态与参数

:::{list-table}
:header-rows: 1

* - 符号
  - 代码
  - 默认值
  - 含义
* - $\bm v_C$
  - `vCd, vCq`
  - –
  - 电容电压（dq）
* - $\theta_C$
  - `thetaC`
  - –
  - 坐标系角度
* - $C$
  - `C`
  - 0.068
  - 电容（额定频率下的电纳）
* - $G_d$
  - `Gd`
  - 0
  - 并联电导
* - $\omega$
  - `w`
  - 1.0
  - 坐标系转速
:::

#### 方程

$\bm i=\bm R(\theta_C)^{\top}\bm i_{\alpha\beta}$ 是电容送入网络的电流：

$$
\dot{\bm v}_C=\frac{1}{C}\left(-\bm i-G_d\,\bm v_C\right)-\omega\bm J\bm v_C,\qquad
          \dot\theta_C=\omega,\qquad \bm v_{\alpha\beta}=\bm R(\theta_C)\,\bm v_C .
$$

#### 潮流与初始化

$$
P+G_dV^2=0,\qquad Q-\omega C V^2=0;\qquad \bm v_C=[V,0]^\top,\;\theta_C=\theta.
$$

换基值时， $C$ 乘以 $1/k_Z$ ， $G_d$ 乘以 $k_Z$ ，其中 $k_Z=(V_{b,new}^2/S_{b,new})/(V_b^2/S_b)$ 。

(zh-cmp-machines)=
## 3. 旋转电机

(zh-cmp-SG)=
### SG：同步发电机

*电流端口* · `components/sg.py`

八阶电机模型：转子 $dq$ 坐标系中的定子和转子磁链（一个 d 轴阻尼绕组、一个励磁绕组、一个 q 轴阻尼绕组）、带无功下垂的一阶 AVR，以及与阻尼合并的调速器。

#### 状态与参考值

:::{list-table}
:header-rows: 1

* - 符号
  - 代码
  - 含义
* - $\psi_d,\psi_{kd},\psi_{fd}$
  - `psi_d, psi_kd, psi_fd`
  - d 轴定子、阻尼和励磁磁链
* - $\psi_q,\psi_{kq}$
  - `psi_q, psi_kq1`
  - q 轴定子和阻尼磁链
* - $v_r$
  - `vr`
  - AVR 输出
* - $\theta$
  - `theta`
  - 转子（坐标系）角度
* - $\omega$
  - `w`
  - 转子转速
* - $P_{ref}, V_{d,ref}, V_{q,ref}, \omega_{ref}$
  - `Pref, Vdref, Vqref, wref`
  - 机械功率、AVR 电压设定值、（仅用于潮流）、转速参考
:::

#### 参数

:::{list-table}
:header-rows: 1

* - 代码
  - 默认值
  - 含义
  - 代码
  - 默认值
  - 含义
* - `Rs`
  - 0.003
  - 定子电阻
  - `Xl`
  - 0.15
  - 定子漏抗
* - `Rfd`
  - 0.000605
  - 励磁电阻
  - `Xad`, `Xaq`
  - 1.66, 1.61
  - d/q 轴励磁电抗
* - `R1d`
  - 0.0284
  - d 轴阻尼电阻
  - `Xfd`
  - 0.1649
  - 励磁漏抗
* - `R1q`
  - 0.0650
  - q 轴阻尼电阻
  - `Xf1d`
  - 0
  - 励磁与阻尼绕组的互漏抗
* - `Ka`, `Ta`
  - 120, 0.15
  - AVR 增益与时间常数
  - `X1d`, `X1q`
  - 0.1714, 0.1066
  - 阻尼绕组漏抗
* - `Kq`
  - 0.1
  - AVR 的无功下垂
  - `Vf0`
  - 0
  - 励磁输出偏移（以 $E_{fd}$ 为单位）
* - `M`
  - 2
  - 惯性
  - `D`, `Kg`
  - 1, 100
  - 阻尼与调速器增益
* - `w0`
  - 1
  - 初始转速
  - `Rsnub`, `Csnub`
  - 1e4, 1e-4
  - 已声明，方程中未使用
:::

电气参数的默认值取自 Kundur 例 4.1 的电机（555 MVA，60 Hz；*Power System Stability and Control*，第 4.2 节），以标准参数形式存于 `KUNDUR_EXAMPLE_4_1`，并按经典定义换算。q 轴采用凸极形式（一个阻尼绕组： $X_q, X''_q, T''_{q0}$ ）。求解器在标幺时间 $\tau=\omega_b t$ 下积分，因此把以秒为单位的时间常数换算为电阻时需要额定频率：`SG(Vb, Sb, index, standard=None, frequency_Hz=60)`。

- `SG.standardToFundamental(Xd, Xq, Xl, Xdp, Xdpp, Xqpp, Td0p, Td0pp, Tq0pp, Ra, frequency_Hz)` 返回基本参数（时间常数以秒为单位）。
- `sg.standardParameters(frequency_Hz)` 返回当前基本参数对应的标准参数（Kundur 式 4.41–4.42）。
- `sg.setStandardParameters(frequency_Hz, H=None, **standard)` 就地替换其中的部分或全部参数；若给出 `H`，则令 $M = 2H\omega_b$ 。

#### 磁链与电流的关系

$$
\begin{aligned}
\bm X_d &= \begin{bmatrix}X_l+X_{ad} & X_{ad} & X_{ad}\\ X_{ad} & X_{1d}+X_{ad} & X_{ad}+X_{f1d}\\ X_{ad} & X_{ad}+X_{f1d} & X_{fd}+X_{ad}\end{bmatrix}\\
\bm X_q &= \begin{bmatrix}X_l+X_{aq} & X_{aq}\\ X_{aq} & X_{aq}+X_{1q}\end{bmatrix}
\end{aligned}
$$

$$
\begin{aligned}
\begin{bmatrix}i'_d\\ i_{kd}\\ i_{fd}\end{bmatrix} &= \bm X_d^{-1}\begin{bmatrix}\psi_d\\ \psi_{kd}\\ \psi_{fd}\end{bmatrix}\\
\begin{bmatrix}i'_q\\ i_{kq}\end{bmatrix} &= \bm X_q^{-1}\begin{bmatrix}\psi_q\\ \psi_{kq}\end{bmatrix}\\
i_d &= -i'_d,\qquad i_q=-i'_q
\end{aligned}
$$

逆矩阵以参数 `Gd11…Gd33` 和 `Gq11…Gq22` 的形式存储，换基值时重新计算。 $i_d, i_q$ 是注入母线的定子电流。

#### 方程

其中 $\bm v=\bm R(\theta)^{\top}\bm v_{\alpha\beta}$ ， $P=\bm v\cdot\bm i$ ， $Q=v_q i_d-v_d i_q$ ：

$$
\begin{aligned}
            \dot\psi_d &= v_d+R_s i_d+\omega\psi_q\\
            \dot\psi_q &= v_q+R_s i_q-\omega\psi_d\\
            \dot\psi_{kd} &= -R_{1d}\,i_{kd}\\
            \dot\psi_{kq} &= -R_{1q}\,i_{kq}\\
            \dot\psi_{fd} &= \tfrac{R_{fd}}{X_{ad}}(V_{f0}+v_r)-R_{fd}\,i_{fd}\\
            \dot v_r &= \frac{-v_r+K_a\left(V_{d,ref}-|\bm v|-K_qQ\right)}{T_a}\\
            \dot\theta &= \omega\\
            \dot\omega &= \frac{P_{ref}-P-(D+K_g)(\omega-\omega_{ref})}{M}
          \end{aligned}
$$

$$
\bm i_{\alpha\beta}=\bm R(\theta)\,[i_d,\;i_q]^\top .
$$

#### 潮流与初始化

潮流是动态模型在同步转速 $\omega=\omega_0$ 下的平衡点。调速器（ $\dot\omega=0$ ）确定有功功率。AVR 是比例型的，因此由 $\dot v_r=0$ 和 $\dot\psi_{fd}=0$ 得 $X_{ad}i_{fd}=V_{f0}+K_a e$ ，稳态误差 $e$ 不为零：端电压不会稳定在 $V_{d,ref}$ 。

$$
P-P_{ref}-(D+K_g)(\omega_{ref}-\omega_0)=0,\qquad
          X_{ad}\,i_{fd}(V,P,Q)-V_{f0}-K_a\left(V_{d,ref}-V-K_qQ\right)=0 .
$$

$i_{fd}(V,P,Q)$ 是由经典相量图得到的稳态励磁电流，其中 $X_q=X_l+X_{aq}$ ，转速取 $\omega_0$ 。两个候选功角 $\delta$ 和 $\delta+\pi$ 只会使所有 $dq$ 量的符号相反，取励磁电流为正的一个。初始化由该解构造磁链，并令 $v_r=X_{ad}i_{fd}-V_{f0}$ ， $\theta=\theta_{bus}-\delta$ ， $\omega=\omega_0$ 。除 $\dot\theta$ 外的所有方程都是初始化残差。 $V_{q,ref}$ 不进入模型。

#### RMS 模型

$v_r$ 和 $\omega$ 保持为微分状态，所有磁链均为代数量。此时阻尼绕组电流为零，且 $X_{ad}i_{fd}=E_{fd}$ ，因此电机等效为由 AVR 驱动的电压 $E_{fd}$ 串联 $X_d/X_q$ ，转子运动方程以 $\omega$ 为状态。

(zh-cmp-SG_TG_PSS)=
### SG\_TG\_PSS：带调速器、汽轮机和 PSS 的同步发电机

`components/sg_tg_pss.py`。电机、AVR、标幺约定和潮流均与 [SG](#zh-cmp-SG) 相同。SG 的瞬时调速器 `Kg` 替换为调速器、阀门和汽轮机，并在 AVR 中加入 PSS。它是 RfG 合规性测试的示例设备（`systems/RFG_NL__SG_TG_PSS.cir`）。

| 参数 | 默认值 | 含义 |
|---|---|---|
| `R` | 0.05 | 调差系数（转速 pu / 功率 pu） |
| `db` | 0 | 调速器死区（转速 pu） |
| `dPmax` | 1 | 调速器响应范围，额定值的 ±pu（RfG 表 4 的 ΔP1） |
| `Pmin`, `Pmax` | 0, 1 | 功率指令限值 |
| `Tg`, `Tt` | 0.2, 0.5 s | 阀门和汽轮机的惯性时间常数 |
| `Efdmin`, `Efdmax` | 0, 6 | 励磁输出 $E_{fd}=V_{f0}+v_r$ 的限值（1 pu 对应 1 pu 开路电压） |
| `Kpss` | 0 | PSS 增益（0：仅 AVR） |
| `Tw`, `T1`, `T2` | 3, 0.2, 0.05 s | PSS 隔直与超前滞后时间常数 |
| `Vsmax` | 0.1 | PSS 输出限值 |
| `fn` | 50 Hz | 将以秒为单位的时间常数换算为求解器时间 $\tau=2\pi f_n t$ |

状态：SG 的八个状态，加上阀门位置 $P_v$ 、机械功率 $P_m$ 、隔直环节状态 $x_w$ 和超前滞后环节状态 $x_l$ 。记 $\Delta\omega=\omega_{ref}-\omega$ ， $\operatorname{dead}(x)=x-\operatorname{sat}(x,-db,db)$ ， $w_b=2\pi f_n$ ：

$$
\begin{aligned}
P_c &= \operatorname{sat}\!\left(P_{ref}+\operatorname{sat}\!\left(\operatorname{dead}(\Delta\omega)/R,\,-dP_{max},\,dP_{max}\right),\,P_{min},\,P_{max}\right),\\
\dot P_v &= (P_c-P_v)/(T_g w_b), \qquad \dot P_m = (P_v-P_m)/(T_t w_b),\\
M\dot\omega &= P_m-P+D\,\Delta\omega,\\
y_w &= (\omega-\omega_0)-x_w, \quad \dot x_w = y_w/(T_w w_b), \quad \dot x_l = (y_w-x_l)/(T_2 w_b),\\
v_{pss} &= \operatorname{sat}\!\left(K_{pss}\left(x_l+\tfrac{T_1}{T_2}(y_w-x_l)\right),\,-V_{smax},\,V_{smax}\right),
\end{aligned}
$$

$v_{pss}$ 加到 SG 的 AVR 误差上；励磁绕组得到的是 $\operatorname{sat}(V_{f0}+v_r,E_{fd,min},E_{fd,max})$ ，因此大幅摇摆不会稳定到励磁电流为负的镜像平衡点。在潮流中， $P = P_c + D\,(\omega_{ref}-\omega_0)$ 取代 SG 的调速器行；初值为 $P_v=P_m=P$ ， $x_w=x_l=0$ 。RMS 模型： $v_r$ 、 $\omega$ 、 $P_v$ 、 $P_m$ 、 $x_w$ 、 $x_l$ 保持为微分状态。

(zh-cmp-gfm)=
## 4. 构网型换流器

所有 GFM 采用相同的同步规律：坐标系以频率参考值旋转（ $\dot\theta=\omega$ ， $\omega\equiv\omega_{ref}$ ），内电势 $\bm E=V_{ref}\,\bm e(\delta)$ 的角度是有功功率误差的积分，

$$
\dot\delta = K_p\left(P_{ref}-P_{meas}\right),
$$

因此 $K_p$ 是 P–f 下垂增益（单位功率误差引起的频率偏差 $\dot\delta$ ）。各 GFM 的区别在于 $P_{meas}$ 的测量位置、内电势如何转换为电流，以及如何限流。在 RMS 模型中 $\delta$ 保持为微分状态。

(zh-cmp-GFM_A_C_LC)=
### GFM\_A\_C\_LC

*电压端口* · `components/gfm_a_c_lc.py`

虚拟导纳型 GFM：内电势驱动虚拟支路 $R_v+jL_v$ ，其电流作为滤波电感 $L_f$ 上内环 PI 电流控制的参考值，该参考值被限制在半径为 $I_{max}$ 的圆内。端口电容 $C$ 属于设备，因此输出为电容电压。电容电压超出 $V_{th}..V_{hi}$ 时冻结角度控制（故障穿越）：电压跌落期间限幅器使电流保持在 $I_{max}$ ，无法送出 $P_{ref}$ ，冻结角度后 $\delta$ 不会失控。取 $V_{th}=0$ 和较大的 $V_{hi}$ 可关闭冻结（CIGRE 故障清除系统即如此设置）。

#### 状态、参考值与参数

:::{list-table}
:header-rows: 1

* - 符号
  - 代码
  - 默认值
  - 含义
* - $\bm v_C$
  - `vCd, vCq`
  - –
  - 电容（端口）电压
* - $\bm i_{ref}$
  - `irefd, irefq`
  - –
  - 虚拟导纳电流（未限幅的参考值）
* - $\bm i_L$
  - `iLd, iLq`
  - –
  - 滤波电感电流
* - $\bm x_{cc}$
  - `xccd, xccq`
  - –
  - 电流 PI 积分器
* - $\delta,\theta$
  - `delta, theta`
  - –
  - 坐标系内的内电势角度；坐标系角度
* - $P_{ref},V_{ref},\omega$
  - `Pref, Vref, wref`
  - 参考值
  - 功率设定值、内电势幅值、频率
* - $C$
  - `C`
  - 0.1
  - 端口电容
* - $L_f$
  - `Lf`
  - 0.07
  - 滤波电感
* - $R_v, L_v$
  - `Rv, Lv`
  - 0.1, 0.3
  - 虚拟阻抗
* - $I_{max}$
  - `Imax`
  - 1.5
  - 电流参考值限值
* - $K_p$
  - `Kp`
  - 0.05
  - P–f 下垂增益
* - $K_{p,cc}, K_{i,cc}$
  - `Kp_cc, Ki_cc`
  - 20, 5
  - 电流 PI 增益
* - $K$
  - `K`
  - 0.5
  - 电流环的电压前馈增益
* - $V_{th}, V_{hi}$
  - `Vth, Vhi`
  - 0.9, 1.1
  - 电压低于 $V_{th}$ 或高于 $V_{hi}$ 时冻结角度控制
:::

#### 方程

$\bm i_g=\bm R(\theta)^{\top}\bm i_{\alpha\beta}$ 是送入网络的电流。

$$
\begin{aligned}
            L_v\,\dot{\bm i}_{ref} &= \bm E-\bm v_C-R_v\,\bm i_{ref}-\omega L_v\bm J\,\bm i_{ref} &&\text{虚拟导纳}\\
            \bm\varepsilon &= \operatorname{sat}_{I_{max}}(\bm i_{ref})-\bm i_L &&\text{限幅后的电流误差}\\
            \dot{\bm x}_{cc} &= \bm\varepsilon\\
            \bm v_{br} &= K\bm v_C+\omega L_f\bm J\,\bm i_L+K_{p,cc}\bm\varepsilon+K_{i,cc}\bm x_{cc} &&\text{桥臂电压}\\
            L_f\,\dot{\bm i}_L &= \bm v_{br}-\bm v_C-\omega L_f\bm J\,\bm i_L\\
            &= (K-1)\,\bm v_C+K_{p,cc}\bm\varepsilon+K_{i,cc}\bm x_{cc}\\
            C\,\dot{\bm v}_C &= \bm i_L-\bm i_g-\omega C\bm J\,\bm v_C\\
            \dot\delta &= K_p\left(P_{ref}-\bm v_C\cdot\bm i_L\right)\left(1-s(V_{th}-|\bm v_C|)-s(|\bm v_C|-V_{hi})\right) &&s(x)=\tfrac12\left(1+\tanh 50x\right)\\
            \dot\theta &= \omega\\
            \bm v_{\alpha\beta} &= \bm R(\theta)\,\bm v_C
          \end{aligned}
$$

桥臂电压前馈 $K$ 倍的电容电压，并对电感的速度电压解耦；稳态时其余部分由电流积分器提供（ $\bm x_{cc}=(1-K)\,\bm v_C/K_{i,cc}$ ）。功率用电容电压和滤波电流计算。

#### 潮流与初始化

$$
\bm i_L=\frac{[P,-Q]^\top}{V}+\omega C\bm J\,[V,0]^\top,\quad
          \bm E_{ss}=[V,0]^\top+\left(R_v\bm I+\omega L_v\bm J\right)\bm i_L;\qquad
          P_{ref}-P=0,\quad |\bm E_{ss}|^2-V_{ref}^2=0 .
$$

初始状态： $\bm v_C=[V,0]^\top$ ， $\bm i_{ref}=\bm i_L$ ， $\bm x_{cc}=(1-K)\,\bm v_C/K_{i,cc}$ ， $\delta=\angle\bm E_{ss}$ ， $\theta$ 等于母线角度。

(zh-cmp-GFM_A_C_L)=
### GFM\_A\_C\_L

*电流端口* · `components/gfm_a_c_l.py`

不带端口电容的 GFM\_A\_C\_LC。没有电容时换流器不能作为电压端口，因此换流器与端口母线之间的电网支路 $R_g+jL_g$ 内嵌在设备中：滤波电流和电网电流是同一电流 $\bm i$ ，电网电感被精确消去，换流器侧的 PCC 电压由计算重构。

:::{list-table}
:header-rows: 1

* - 符号
  - 代码
  - 默认值
  - 含义
* - $\bm i_{ref}$
  - `irefd, irefq`
  - –
  - 虚拟导纳电流
* - $\bm i$
  - `iLd, iLq`
  - –
  - 滤波电流，即电网电流
* - $\bm x_{cc}$
  - `xccd, xccq`
  - –
  - 电流 PI 积分器
* - $\delta,\theta$
  - `delta, theta`
  - –
  - 内电势角度；坐标系角度
* - $L_f$
  - `Lf`
  - 0.07
  - 滤波电感
* - $R_v, L_v$
  - `Rv, Lv`
  - 0.1, 0.01
  - 虚拟阻抗
* - $R_g, L_g$
  - `Rg, Lg`
  - 0, 0
  - 内嵌电网支路
* - $I_{max}, K_p, K_{p,cc}, K_{i,cc}$
  - `Imax, Kp, Kp_cc, Ki_cc`
  - 1.5, 0.05, 20, 5
  - 同 GFM\_A\_C\_LC
:::

#### 方程

端口电压为 $\bm v_g=\bm R(\theta)^{\top}\bm v_{\alpha\beta}$ ，桥臂电压规律与 GFM\_A\_C\_LC 相同（PCC 电压前馈 $\tfrac12$ ），且 $\bm v_{pcc}=\bm d+L_g\dot{\bm i}$ ：

$$
\begin{aligned}
            \bm d &= \bm v_g+R_g\,\bm i+\omega L_g\bm J\,\bm i\\
            \bm\varepsilon &= \operatorname{sat}_{I_{max}}(\bm i_{ref})-\bm i\\
            \bm u_{cc} &= K_{p,cc}\bm\varepsilon+K_{i,cc}\bm x_{cc}\\
            \left(L_f+\tfrac12L_g\right)\dot{\bm i} &= \bm u_{cc}-\tfrac12\bm d\\
            \bm v_{pcc} &= \bm d+L_g\,\dot{\bm i}\\
            \dot{\bm x}_{cc} &= \bm\varepsilon\\
            L_v\,\dot{\bm i}_{ref} &= \bm E-\bm v_{pcc}-R_v\,\bm i_{ref}-\omega L_v\bm J\,\bm i_{ref}\\
            \dot\delta &= K_p\left(P_{ref}-\bm v_{pcc}\cdot\bm i\right)\\
            \dot\theta &= \omega\\
            \bm i_{\alpha\beta} &= \bm R(\theta)\,\bm i
          \end{aligned}
$$

（由 $L_f\dot{\bm i}=-\tfrac12\bm v_{pcc}+\bm u_{cc}$ 和 $\bm v_{pcc}=\bm d+L_g\dot{\bm i}$ 得到。）

#### 潮流与初始化

$$
\bm i=\frac{[P,-Q]^\top}{V},\;
          \bm v_{pcc}=[V,0]^\top+(R_g\bm I+\omega L_g\bm J)\,\bm i,\;
          \bm E_{ss}=\bm v_{pcc}+(R_v\bm I+\omega L_v\bm J)\,\bm i;\quad
          P_{ref}-\bm v_{pcc}\cdot\bm i=0,\;|\bm E_{ss}|^2-V_{ref}^2=0 .
$$

注意 $P_{ref}$ 是内嵌支路换流器侧的功率，而不是端口母线处的功率。初始状态： $\bm i_{ref}=\bm i$ ， $\bm x_{cc}=\bm v_{pcc}/(2K_{i,cc})$ ， $\delta=\angle\bm E_{ss}$ 。

(zh-cmp-GFM_D_L_L)=
### GFM\_D\_L\_L

*电流端口* · `components/gfm_d_l_l.py`

直接式 GFM：内电势 $\bm E=V_{ref}\,\bm e(\delta)$ 直接位于 $R_f+jL_f$ 之后，没有内环。电流超过 $I_{th}$ 时，由线性自适应虚拟阻抗 $Z_{VI}=k_{VI}\max(0,|\bm i_M|-I_{th})\,e^{j\theta_{VI}}$ 限流。没有端口电容（电流端口）；可内嵌电网支路 $R_g+jL_g$ ，因此滤波器和线路流过同一电流 $\bm i_M$ 。`Freeze` = 1 时，换流器电压 $|\bm v_M|$ 超出 $V_{th}..V_{hi}$ 期间冻结角度控制，电压恢复后冻结解除。

#### 状态、参考值与参数

:::{list-table}
:header-rows: 1

* - 符号
  - 代码
  - 默认值
  - 含义
* - $\bm i_M$
  - `iMd, iMq`
  - –
  - 换流器电流
* - $\delta,\theta$
  - `delta, theta`
  - –
  - 坐标系内的内电势角度；坐标系角度
* - $P_{ref},V_{ref},\omega$
  - `Pref, Vref, wref`
  - 参考值
  - 功率设定值、内电势幅值、频率
* - $R_f, L_f$
  - `Rf, Lf`
  - 0.02, 0.07
  - 滤波器
* - $R_g, L_g$
  - `Rg, Lg`
  - 0, 0
  - 内嵌电网支路
* - $I_{th}, k_{VI}, \theta_{VI}$
  - `Ith, kVI, thetaVI`
  - 1.2, 1.5, 65° (1.1345 rad)
  - 自适应虚拟阻抗
* - $K_p$
  - `Kp`
  - 0.02
  - P–f 下垂增益
* - $I_{max}$
  - `Imax`
  - 1.5
  - 额定电流限值（方程中未使用）
* - `Freeze`
  - `Freeze`
  - 1
  - 1：电压超出 $V_{th}..V_{hi}$ 时冻结角度控制；0：不冻结
* - $V_{th}, V_{hi}$
  - `Vth, Vhi`
  - 0.9, 1.1
  - 角度控制的电压区间
:::

#### 方程

$$
\begin{aligned}
(L_f+L_g)\,\dot{\bm i}_M &= \bm E-\bm v_t-(R_f+R_g)\,\bm i_M-\omega(L_f+L_g)\bm J\,\bm i_M-Z_{VI}(|\bm i_M|)\,\bm i_M\\
\bm v_M &= \bm v_t+(R_g+\omega L_g\bm J)\,\bm i_M+L_g\,\dot{\bm i}_M\\
\dot\delta &= K_p\left(P_{ref}-\bm v_M\cdot\bm i_M\right)\left(1-\mathrm{Freeze}\left(s(V_{th}-|\bm v_M|)+s(|\bm v_M|-V_{hi})\right)\right)\\
\dot\theta &= \omega,\qquad \bm i_{\alpha\beta}=\bm R(\theta)\,\bm i_M
\end{aligned}
$$

#### 潮流与初始化

记 $\bm i=[P,-Q]^\top/V$ ， $\bm v_M=[V,0]^\top+(R_g\bm I+\omega L_g\bm J)\bm i$ ， $\bm E_{ss}=\bm v_M+(R_f\bm I+\omega L_f\bm J)\bm i+Z_{VI}\bm i$ ，则 $P_{ref}-\bm v_M\cdot\bm i=0$ ， $|\bm E_{ss}|^2-V_{ref}^2=0$ 。初始状态： $\bm i_M=\bm i$ ， $\delta=\angle\bm E_{ss}$ 。

(zh-cmp-gfl)=
## 5. 跟网型换流器

(zh-cmp-GFL_C_F_L)=
### GFL\_C\_F\_L：跟网型换流器

*电流端口* · `components/gfl_c_f_l.py`

库中唯一的跟网型换流器。它直接由电流参考值驱动（没有功率或电压外环），包含 PLL、电流内环 PI、FRT/LVRT 无功电流优先级和滤波电感。如需端口电容，可在同一母线上另加一个 [Capacitor](#zh-cmp-Capacitor)。可内嵌电网阻抗 $R_g+jL_g$ ，使设备能直接接在无穷大母线上。所有方程都写在 PLL 坐标系中： $\theta$ 是 PLL 角度。

#### 状态、参考值与参数

:::{list-table}
:header-rows: 1

* - 符号
  - 代码
  - 默认值
  - 含义
* - $\bm i=[i_d,i_q]$
  - `id, iq`
  - 状态
  - 滤波电流（PLL 坐标系）
* - $\bm x_{cc}$
  - `xPIccd, xPIccq`
  - 状态
  - 电流 PI 积分器
* - $\theta$
  - `theta`
  - 状态
  - PLL 角度
* - $x_{PLL}$
  - `xPLL`
  - 状态
  - PLL 积分器
* - $I_{d,ref}, I_{q,ref}$
  - `Idref, Iqref`
  - 参考值
  - 电流参考值
* - $L$
  - `L`
  - 0.07
  - 滤波电感
* - $K_{p,cc}, K_{i,cc}$
  - `Kpcc, Kicc`
  - 0.3, 1
  - 电流 PI
* - $R_g, L_g$
  - `Rg, Lg`
  - 0, 0
  - 内嵌电网阻抗（0 表示无）
* - $K_{p,PLL}, K_{i,PLL}$
  - `KpPll, KiPll`
  - 0.2, 0.02
  - PLL PI
* - $\omega_{min},\omega_{max}$
  - `wPllMin, wPllMax`
  - 0.8, 1.2
  - PLL 频率限值
* - $K_{aw}$
  - `KawPll`
  - 5
  - PLL 抗积分饱和增益
* - $\omega_0$
  - `w0`
  - 1.0
  - 额定频率
* - $I_{max}$
  - `Imax`
  - 1.5
  - 电流限值（圆半径）
* - $V_{th}$
  - `Vth`
  - 0.9
  - FRT 电压阈值
* - $K_1$
  - `K1`
  - 1.5
  - FRT 无功电流增益
* - $K$
  - `K`
  - 0.5
  - 电流环的电压前馈增益
:::

#### 方程

**测量电压**：端口电压被旋转到 PLL 坐标系。若内嵌了电网阻抗，则按 $\omega_0$ 下的准稳态压降由端口电压重构换流器端电压：

$$
\bm v=\bm R(\theta)^{\top}\bm v_{\alpha\beta}+R_g\,\bm i+\omega_0L_g\bm J\,\bm i .
$$

**PLL**，带频率限幅和抗积分饱和：

$$
\omega_{raw}=\omega_0+K_{p,PLL}\,v_q+K_{i,PLL}\,x_{PLL},\qquad
          \omega=\operatorname{clip}(\omega_{raw},\omega_{min},\omega_{max}),\qquad
          \dot x_{PLL}=v_q+K_{aw}\left(\omega-\omega_{raw}\right),\qquad\dot\theta=\omega .
$$

**FRT**：电压低于 $V_{th}$ 时，FRT 模式按电压跌落的比例注入无功电流，无功电流优先，并在容量允许的范围内保持 $I_{d,ref}$ （总览中所引论文的式 (3)）。模式切换用关于 $|\bm v|-V_{th}$ 的陡峭 logistic 函数 $m$ 平滑：

$$
\begin{aligned}
            m &= \tfrac12\left(1+\tanh\!\left(50\,(V_{th}-|\bm v|)\right)\right)\\
            i_q^{\star} &= (1-m)\,I_{q,ref}-m\,\min\!\left(I_{max},\,K_1(V_{th}-|\bm v|)\right)\\
            i_d^{\star} &= \min\!\left(I_{d,ref},\,\sqrt{\operatorname{pos}\!\left(I_{max}^2-(i_q^{\star})^2\right)}\right)
          \end{aligned}
$$

$i_q$ 为负时注入无功功率（ $v_q=0$ 时 $Q=-v_d i_q$ ）。

**电流环与滤波器**：桥臂电压为 $\bm v_{conv}=K\bm v+\omega L\bm J\bm i+K_{p,cc}\bm\varepsilon+K_{i,cc}\bm x_{cc}$ ，其中 $\bm\varepsilon=\bm i^{\star}-\bm i$ ， $K$ 为电压前馈增益。解耦项抵消了 PLL 坐标系的旋转，因此滤波器方程简化为：

$$
\begin{aligned}
L\,\dot{\bm i} &= \bm v_{conv}-\bm v-\omega L\bm J\,\bm i=(K-1)\,\bm v+K_{p,cc}\,\bm\varepsilon+K_{i,cc}\,\bm x_{cc}\\
\dot{\bm x}_{cc} &= \bm\varepsilon\\
\bm i_{\alpha\beta} &= \bm R(\theta)\,\bm i
\end{aligned}
$$

#### 潮流与初始化

$$
P-V\,I_{d,ref}=0,\qquad Q+V\,I_{q,ref}=0 .
$$

初始状态： $\bm i=[P,\,-Q]^\top/V$ ， $\bm x_{cc}=(1-K)\,\bm v/K_{i,cc}$ ， $\theta=\theta_{bus}$ ， $x_{PLL}=0$ 。

#### RMS 模型

$x_{PLL}$ 保持为微分状态；电流和电流 PI 积分器为代数量。
