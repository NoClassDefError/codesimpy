---
title: 构网型换流器
label: cmp-gfm
---

记号、单位和端口约定见[元件库首页](#cmp-conventions)。

所有 GFM 采用相同的同步规律：坐标系以频率参考值旋转（ $\dot\theta=\omega$ ， $\omega\equiv\omega_{ref}$ ），内电势 $\bm E=V_{ref}\,\bm e(\delta)$ 的角度是有功功率误差的积分，

$$
\dot\delta = K_p\left(P_{ref}-P_{meas}\right),
$$

因此 $K_p$ 是 P–f 下垂增益（单位功率误差引起的频率偏差 $\dot\delta$ ）。各 GFM 的区别在于 $P_{meas}$ 的测量位置、内电势如何转换为电流，以及如何限流。在 RMS 模型中 $\delta$ 保持为微分状态。

(cmp-GFM_A_C_LC)=
## GFM\_A\_C\_LC

*电压端口* · `components/gfm_a_c_lc.py`

虚拟导纳型 GFM：内电势驱动虚拟支路 $R_v+jL_v$ ，其电流作为滤波电感 $L_f$ 上内环 PI 电流控制的参考值，该参考值被限制在半径为 $I_{max}$ 的圆内。端口电容 $C$ 属于设备，因此输出为电容电压。电容电压超出 $V_{th}..V_{hi}$ 时冻结角度控制（故障穿越）：电压跌落期间限幅器使电流保持在 $I_{max}$ ，无法送出 $P_{ref}$ ，冻结角度后 $\delta$ 不会失控。取 $V_{th}=0$ 和较大的 $V_{hi}$ 可关闭冻结（CIGRE 故障清除系统即如此设置）。

:::{figure} ../figures/gfm-a-c-lc.svg
:label: fig-gfm-a-c-lc
:alt: GFM_A_C_LC 电路图与框图
:width: 100%

GFM\_A\_C\_LC 的电路与控制。
:::

### 状态、参考值与参数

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

### 方程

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

### 潮流与初始化

$$
\bm i_L=\frac{[P,-Q]^\top}{V}+\omega C\bm J\,[V,0]^\top,\quad
          \bm E_{ss}=[V,0]^\top+\left(R_v\bm I+\omega L_v\bm J\right)\bm i_L;\qquad
          P_{ref}-P=0,\quad |\bm E_{ss}|^2-V_{ref}^2=0 .
$$

初始状态： $\bm v_C=[V,0]^\top$ ， $\bm i_{ref}=\bm i_L$ ， $\bm x_{cc}=(1-K)\,\bm v_C/K_{i,cc}$ ， $\delta=\angle\bm E_{ss}$ ， $\theta$ 等于母线角度。

(cmp-GFM_A_C_L)=
## GFM\_A\_C\_L

*电流端口* · `components/gfm_a_c_l.py`

不带端口电容的 GFM\_A\_C\_LC。没有电容时换流器不能作为电压端口，因此换流器与端口母线之间的电网支路 $R_g+jL_g$ 内嵌在设备中：滤波电流和电网电流是同一电流 $\bm i$ ，电网电感被精确消去，换流器侧的 PCC 电压由计算重构。

:::{figure} ../figures/gfm-a-c-l.svg
:label: fig-gfm-a-c-l
:alt: GFM_A_C_L 电路图与框图
:width: 100%

GFM\_A\_C\_L 的电路与控制。
:::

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
* - $K$
  - `K`
  - 0.5
  - 电流环的电压前馈增益
:::

### 方程

端口电压为 $\bm v_g=\bm R(\theta)^{\top}\bm v_{\alpha\beta}$ ，桥臂电压规律与 GFM\_A\_C\_LC 相同（前馈 PCC 电压的 $K$ 倍），且 $\bm v_{pcc}=\bm d+L_g\dot{\bm i}$ ：

$$
\begin{aligned}
            \bm d &= \bm v_g+R_g\,\bm i+\omega L_g\bm J\,\bm i\\
            \bm\varepsilon &= \operatorname{sat}_{I_{max}}(\bm i_{ref})-\bm i\\
            \bm u_{cc} &= K_{p,cc}\bm\varepsilon+K_{i,cc}\bm x_{cc}\\
            \left(L_f+(1-K)L_g\right)\dot{\bm i} &= \bm u_{cc}-(1-K)\,\bm d\\
            \bm v_{pcc} &= \bm d+L_g\,\dot{\bm i}\\
            \dot{\bm x}_{cc} &= \bm\varepsilon\\
            L_v\,\dot{\bm i}_{ref} &= \bm E-\bm v_{pcc}-R_v\,\bm i_{ref}-\omega L_v\bm J\,\bm i_{ref}\\
            \dot\delta &= K_p\left(P_{ref}-\bm v_{pcc}\cdot\bm i\right)\\
            \dot\theta &= \omega\\
            \bm i_{\alpha\beta} &= \bm R(\theta)\,\bm i
          \end{aligned}
$$

（由 $L_f\dot{\bm i}=-(1-K)\,\bm v_{pcc}+\bm u_{cc}$ 和 $\bm v_{pcc}=\bm d+L_g\dot{\bm i}$ 得到。）

### 潮流与初始化

$$
\bm i=\frac{[P,-Q]^\top}{V},\;
          \bm v_{pcc}=[V,0]^\top+(R_g\bm I+\omega L_g\bm J)\,\bm i,\;
          \bm E_{ss}=\bm v_{pcc}+(R_v\bm I+\omega L_v\bm J)\,\bm i;\quad
          P_{ref}-\bm v_{pcc}\cdot\bm i=0,\;|\bm E_{ss}|^2-V_{ref}^2=0 .
$$

注意 $P_{ref}$ 是内嵌支路换流器侧的功率，而不是端口母线处的功率。初始状态： $\bm i_{ref}=\bm i$ ， $\bm x_{cc}=\bm v_{pcc}/(2K_{i,cc})$ ， $\delta=\angle\bm E_{ss}$ 。

(cmp-GFM_D_L_L)=
## GFM\_D\_L\_L

*电流端口* · `components/gfm_d_l_l.py`

直接式 GFM：内电势 $\bm E=V_{ref}\,\bm e(\delta)$ 直接位于 $R_f+jL_f$ 之后，没有内环。电流超过 $I_{th}$ 时，由线性自适应虚拟阻抗 $Z_{VI}=k_{VI}\max(0,|\bm i_M|-I_{th})\,e^{j\theta_{VI}}$ 限流。没有端口电容（电流端口）；可内嵌电网支路 $R_g+jL_g$ ，因此滤波器和线路流过同一电流 $\bm i_M$ 。`Freeze` = 1 时，换流器电压 $|\bm v_M|$ 超出 $V_{th}..V_{hi}$ 期间冻结角度控制，电压恢复后冻结解除。

:::{figure} ../figures/gfm-d-l-l.svg
:label: fig-gfm-d-l-l
:alt: GFM_D_L_L 电路图与框图
:width: 100%

GFM\_D\_L\_L 的电路与控制。
:::

### 状态、参考值与参数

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

### 方程

$$
\begin{aligned}
(L_f+L_g)\,\dot{\bm i}_M &= \bm E-\bm v_t-(R_f+R_g)\,\bm i_M-\omega(L_f+L_g)\bm J\,\bm i_M-Z_{VI}(|\bm i_M|)\,\bm i_M\\
\bm v_M &= \bm v_t+(R_g+\omega L_g\bm J)\,\bm i_M+L_g\,\dot{\bm i}_M\\
\dot\delta &= K_p\left(P_{ref}-\bm v_M\cdot\bm i_M\right)\left(1-\mathrm{Freeze}\left(s(V_{th}-|\bm v_M|)+s(|\bm v_M|-V_{hi})\right)\right)\\
\dot\theta &= \omega,\qquad \bm i_{\alpha\beta}=\bm R(\theta)\,\bm i_M
\end{aligned}
$$

### 潮流与初始化

记 $\bm i=[P,-Q]^\top/V$ ， $\bm v_M=[V,0]^\top+(R_g\bm I+\omega L_g\bm J)\bm i$ ， $\bm E_{ss}=\bm v_M+(R_f\bm I+\omega L_f\bm J)\bm i+Z_{VI}\bm i$ ，则 $P_{ref}-\bm v_M\cdot\bm i=0$ ， $|\bm E_{ss}|^2-V_{ref}^2=0$ 。初始状态： $\bm i_M=\bm i$ ， $\delta=\angle\bm E_{ss}$ 。
