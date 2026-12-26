---
title: 跟网型换流器
label: cmp-gfl
---

记号、单位和端口约定见[元件库首页](#cmp-conventions)。

(cmp-GFL_C_F_L)=
## GFL\_C\_F\_L：跟网型换流器

*电流端口* · `components/gfl_c_f_l.py`

库中唯一的跟网型换流器。它直接由电流参考值驱动（没有功率或电压外环），包含 PLL、电流内环 PI、FRT/LVRT 无功电流优先级和滤波电感。如需端口电容，可在同一母线上另加一个 [Capacitor](#cmp-Capacitor)。可内嵌电网阻抗 $R_g+jL_g$ ，使设备能直接接在无穷大母线上。所有方程都写在 PLL 坐标系中： $\theta$ 是 PLL 角度。

:::{figure} ../figures/gfl-c-f-l.svg
:label: fig-gfl-c-f-l
:alt: GFL_C_F_L 电路图与框图
:width: 100%

GFL\_C\_F\_L 的电路与控制。
:::

### 状态、参考值与参数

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

### 方程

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

**FRT**：电压低于 $V_{th}$ 时，FRT 模式按电压跌落的比例注入无功电流，无功电流优先，并在容量允许的范围内保持 $I_{d,ref}$ （[总览](#cmp-overview)中所引论文的式 (3)）。模式切换用关于 $|\bm v|-V_{th}$ 的陡峭 logistic 函数 $m$ 平滑：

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

### 潮流与初始化

$$
P-V\,I_{d,ref}=0,\qquad Q+V\,I_{q,ref}=0 .
$$

初始状态： $\bm i=[P,\,-Q]^\top/V$ ， $\bm x_{cc}=(1-K)\,\bm v/K_{i,cc}$ ， $\theta=\theta_{bus}$ ， $x_{PLL}=0$ 。

### RMS 模型

$x_{PLL}$ 保持为微分状态；电流和电流 PI 积分器为代数量。
