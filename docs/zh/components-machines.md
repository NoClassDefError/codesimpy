---
title: 旋转电机
label: cmp-machines
---

记号、单位和端口约定见[元件库首页](#cmp-conventions)。

(cmp-SG)=
## SG：同步发电机

*电流端口* · `components/sg.py`

八阶电机模型：转子 $dq$ 坐标系中的定子和转子磁链（一个 d 轴阻尼绕组、一个励磁绕组、一个 q 轴阻尼绕组）、带无功下垂的一阶 AVR，以及与阻尼合并的调速器。

:::{figure} ../figures/sg-circuit.svg
:label: fig-sg-circuit
:alt: 同步发电机 d、q 轴耦合绕组电路
:width: 85%

SG 在转子坐标系下的电路：(a) $d$ 轴，(b) $q$ 轴。各绕组通过磁场耦合：绕组旁标注自电抗，箭头上标注互电抗（即 $\bm X_d$ 、 $\bm X_q$ 的元素），圆点表示绕组同名端。标幺值，归一化时间。
:::

:::{figure} ../figures/sg-control.svg
:label: fig-sg-control
:alt: SG 控制框图
:width: 85%

SG 的摇摆方程、调速下垂和电压调节器。
:::

### 状态与参考值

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

### 参数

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

### 磁链与电流的关系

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

### 方程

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

### 潮流与初始化

潮流是动态模型在同步转速 $\omega=\omega_0$ 下的平衡点。调速器（ $\dot\omega=0$ ）确定有功功率。AVR 是比例型的，因此由 $\dot v_r=0$ 和 $\dot\psi_{fd}=0$ 得 $X_{ad}i_{fd}=V_{f0}+K_a e$ ，稳态误差 $e$ 不为零：端电压不会稳定在 $V_{d,ref}$ 。

$$
P-P_{ref}-(D+K_g)(\omega_{ref}-\omega_0)=0,\qquad
          X_{ad}\,i_{fd}(V,P,Q)-V_{f0}-K_a\left(V_{d,ref}-V-K_qQ\right)=0 .
$$

$i_{fd}(V,P,Q)$ 是由经典相量图得到的稳态励磁电流，其中 $X_q=X_l+X_{aq}$ ，转速取 $\omega_0$ 。两个候选功角 $\delta$ 和 $\delta+\pi$ 只会使所有 $dq$ 量的符号相反，取励磁电流为正的一个。初始化由该解构造磁链，并令 $v_r=X_{ad}i_{fd}-V_{f0}$ ， $\theta=\theta_{bus}-\delta$ ， $\omega=\omega_0$ 。除 $\dot\theta$ 外的所有方程都是初始化残差。 $V_{q,ref}$ 不进入模型。

### RMS 模型

$v_r$ 和 $\omega$ 保持为微分状态，所有磁链均为代数量。此时阻尼绕组电流为零，且 $X_{ad}i_{fd}=E_{fd}$ ，因此电机等效为由 AVR 驱动的电压 $E_{fd}$ 串联 $X_d/X_q$ ，转子运动方程以 $\omega$ 为状态。

(cmp-SG_TG_PSS)=
## SG\_TG\_PSS：带调速器、汽轮机和 PSS 的同步发电机

`components/sg_tg_pss.py`。电机、AVR、标幺约定和潮流均与 [SG](#cmp-SG) 相同。SG 的瞬时调速器 `Kg` 替换为调速器、阀门和汽轮机，并在 AVR 中加入 PSS。它是 RfG 合规性测试的示例设备（`systems/RFG_NL__SG_TG_PSS.cir`）。

:::{figure} ../figures/sg-tg-pss-control.svg
:label: fig-sg-tg-pss-control
:alt: 调速器、汽轮机、PSS 和 AVR 框图
:width: 100%

SG\_TG\_PSS 的调速器、汽轮机、PSS 和 AVR。电机部分与 SG 相同。
:::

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
