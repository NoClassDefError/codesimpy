---
title: 电源与无源设备
label: cmp-sources
---

记号、单位和端口约定见[元件库首页](#cmp-conventions)。

(cmp-Infbus)=
## Infbus

*电压端口* · `components/infbus.py`

以 $\omega_0\,\omega_{ref}$ 旋转的理想电压源，其幅值经一阶惯性跟踪 $A_{ref}$ ，相位偏移为 $\varphi_{ref}$ 。它是潮流的平衡节点；改变 $A_{ref}(t)$ 可施加故障，改变 $\omega_{ref}(t)$ 可施加频率斜坡，改变 $\varphi_{ref}(t)$ 可施加相位跳变（合规性测试会同时用到三者）。网表中可以省略 `wref` 和 `phref`（分别取 1 和 0）。

### 状态、参考值与参数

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

### 方程

$$
\dot\theta=\omega_0\,\omega_{ref},\qquad \dot A = k_A\,(A_{ref}-A),\qquad \bm v_{\alpha\beta}=A\,\bm e(\theta+\varphi_{ref}).
$$

### 潮流与初始化

$$
V-A_{ref}=0,\qquad \theta=\theta_0+\varphi_{ref} \quad\text{（平衡节点）};\qquad x_0=[\theta,\;V].
$$

只有幅值方程是初始化残差。`convertToAnotherBase` 不做任何操作：电源始终采用系统基值。

(cmp-ZeroCurrent)=
## ZeroCurrent

*电流端口* · `components/zero_current.py`

用于只有电压设备的母线，填补其电流端口。无状态。

$$
\bm i_{\alpha\beta}=\bm 0,\qquad P=0,\quad Q=0.
$$

(cmp-Capacitor)=
## Capacitor

*电压端口* · `components/capacitor.py`

带并联电导的对地电容，写在以 $\omega$ 旋转的自身坐标系中。用作母线的线路充电电容，或 GFL 的端口电容。

### 状态与参数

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

### 方程

$\bm i=\bm R(\theta_C)^{\top}\bm i_{\alpha\beta}$ 是电容送入网络的电流：

$$
\dot{\bm v}_C=\frac{1}{C}\left(-\bm i-G_d\,\bm v_C\right)-\omega\bm J\bm v_C,\qquad
          \dot\theta_C=\omega,\qquad \bm v_{\alpha\beta}=\bm R(\theta_C)\,\bm v_C .
$$

### 潮流与初始化

$$
P+G_dV^2=0,\qquad Q-\omega C V^2=0;\qquad \bm v_C=[V,0]^\top,\;\theta_C=\theta.
$$

换基值时， $C$ 乘以 $1/k_Z$ ， $G_d$ 乘以 $k_Z$ ，其中 $k_Z=(V_{b,new}^2/S_{b,new})/(V_b^2/S_b)$ 。
