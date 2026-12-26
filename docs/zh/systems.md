---
title: 系统参考
---

每个内置系统都是 `codesimpy/systems` 中的一个网表（`.cir`）。本页列出全部系统，并说明 CodeSim 如何将设备组成网络；各系统的拓扑、数据、扰动和出处分三页介绍：

- [单机系统](./systems-smib.md)：单台发电机或换流器接无穷大母线，包括合规性测试示例。
- [CIGRE 网络](./systems-cigre.md)：CIGRE 欧洲中压基准网络、含分布式电源的版本，以及四节点简化系统。
- [大型网络](./systems-large.md)：由 MATPOWER 数据转换的两个网络。

设备方程见[元件参考](./components.md)。

(sys-list)=
## 系统列表

:::{list-table}
:header-rows: 1

* - 系统
  - 母线数
  - 状态数
  - 机组
  - 出处
* - [`SMIB_NL__SG`](#sys-smib-sg)
  - 2
  - 15
  - SG
  - 电机：Kundur 例 4.1
* - [`RFG_NL__SG_TG_PSS`](#sys-smib-rfg)
  - 2
  - 19
  - SG\_TG\_PSS
  - 电机：Kundur 例 4.1；测试：(EU) 2016/631 与 EIFS 2018:2
* - [`IEEE1547_NL__GFM_A_C_LC`](#sys-smib-ieee1547)
  - 2
  - 14
  - GFM\_A\_C\_LC
  - 测试：IEEE Std 1547.1-2020
* - [`IEEE1547_NL__GFM_D_L_L`](#sys-smib-ieee1547)
  - 2
  - 11
  - GFM\_D\_L\_L
  - 测试：IEEE Std 1547.1-2020
* - [`IEEE1547_NL__GFL_C_F_L`](#sys-smib-ieee1547)
  - 2
  - 13
  - GFL\_C\_F\_L
  - 测试：IEEE Std 1547.1-2020
* - [`CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L`](#sys-cigre14)
  - 13
  - 92
  - GFM 在 9，GFL 在 7
  - 网络：CIGRE TB 575 第 6.2 节
* - [`CIGRE14DER_NL__GFM_D_L_LC`](#sys-cigre14der)
  - 16
  - 191
  - 2 台 GFM、12 台 GFL、1 台 SG
  - 网络与机组：CIGRE TB 575 第 6.2、6.4.1 节
* - [`CIGRE4_NL__GFM_A_C_LC__GFL_C_F_L`](#sys-cigre4)
  - 4
  - 30
  - GFM 在 9，GFL 在 7
  - 由 CIGRE14 简化
* - [`case_ACTIVSg25k`](#sys-activsg25k)
  - 284
  - 未运行
  - 4 台 GFM、31 台 GFL、11 台 SG
  - 网络：MATPOWER `case_ACTIVSg25k`
* - [`CASE9241PEGASE_NL`](#sys-pegase)
  - 9219
  - 未运行
  - 1153 台 SG、434 台 GFL
  - 网络：MATPOWER `case9241pegase`
:::

母线数为消去无源母线后的模型母线数，包括电源节点和 `ground` 节点；两个大型网络为网表中的母线数（不含 `case_ACTIVSg25k` 的 49 个边界电源的内部节点）。“出处”指网络或电机数据的来源。扰动以及未注明来源的换流器设置由本项目选定，不属于所引文献。

除两个大型网络外，各系统都使用 `radau` 求解器（符号雅可比矩阵），`reltol=1e-4 abstol=1e-6`。换流器模型是刚性的，精度由误差容限而非步长上限决定。

(sys-network)=
## 网络模型

每个内置系统都是一个网表，由 `NetlistSystem` 转换为设备列表和供 `RLGrid` 使用的 RL 网络（语法见[网表参考](./guide-netlist-reference.md)）。单位、坐标系和端口约定与[元件参考](#cmp-conventions)一致：系统基值下的标幺值、归一化时间 $\tau=\omega_b t$ 、静止 $\alpha\beta$ 坐标系、发电机惯例。

(sys-rlgrid)=
### 支路方程与母线方程

网络有 $n$ 条母线和 $b$ 条串联 RL 支路。关联矩阵 $\bm A\in\mathbb R^{n\times b}$ 中，支路 $k$ 流出的母线处 $A_{mk}=+1$ ，流入的母线处为 $-1$ 。每条母线 $m$ 恰有一个电压端口 $V_m$ 和一个电流端口 $I_m$ 。支路电流是前 $2b$ 个状态（`iga1, igb1, …`），之后逐条母线排列 $V_m$ 和 $I_m$ 的状态。

$$
\begin{aligned}
            \bm v_m &= \bm g_{V_m}\!\left(\bm x_{V_m}\right) &&\text{由电压端口得到的母线电压}\\
            \bm i^{I}_m &= \bm g_{I_m}\!\left(\bm x_{I_m},\bm v_m\right) &&\text{电流端口注入}\\
            L_k\,\dot{\bm i}_k &= \sum_m A_{mk}\,\bm v_m-R_k\,\bm i_k &&\text{支路 }k\;(\alpha\beta)\\
            \bm i^{V}_m &= \sum_k A_{mk}\,\bm i_k-\bm i^{I}_m &&\text{电压端口送出的电流}
          \end{aligned}
$$

因此每个电压端口提供的电流等于其母线送入各支路的电流减去电流端口注入的电流（KCL），其状态方程的输入为 $\bm i^{V}_m$ 。写成紧凑形式，记 $\bar{\bm A}=\bm A\otimes\bm I_2$ ，则 $\dot{\bm i}_b=\bm L^{-1}(\bar{\bm A}^{\top}\bm v-\bm R\,\bm i_b)$ 。由于坐标系静止，支路方程不含 $\omega L\bm J$ 项。设备基值 $(V_b,S_b)$ 与系统基值不同时，其端口输入和输出按 $V_b/V_{b,sys}$ 和 $I_b/I_{b,sys}$ 换算（`Inputscale`、`Outputscale`）。

网络的输出向量为 $[\bm i_b;\bm v;\bm i^{I}]$ ，`calculateNetworkSignals` 由此计算母线注入电流 $\bar{\bm A}\bm i_b$ 、母线功率 $\underline v_m(\sum_k A_{mk}\underline i_k)^{*}$ 和设备功率。

(sys-kron)=
### 无源母线

电压设备和电流设备均为 `None` 的母线在建模前通过 Kron 化简消去：度为 2 的母线将其两条支路串联合并（ $R=R_1+R_2$ ， $L=L_1+L_2$ ）；度 $d\gt 2$ 的母线用其相邻母线之间的网形连接代替（星网变换）， $Z_{ij}=Z_iZ_j\sum_k Z_k^{-1}$ ，再分解为 $R=\operatorname{Re}Z_{ij}$ ， $L=\operatorname{Im}Z_{ij}$ 。

(sys-pf)=
### 潮流与初始化

未知量是所有母线电压 $V_m\angle\theta_m$ 以及每个设备的 $P_d, Q_d$ 。方程包括各母线的功率平衡和每个设备的两个方程（[元件参考](#cmp-init)）：

$$
\bm Y=\bm A\,\operatorname{diag}\!\left(\frac{1}{R_k+jL_k}\right)\bm A^{\top},\qquad
          \underline V_m\left(\bm Y\underline{\bm V}\right)_m^{*}=\sum_{d\in m}\left(P_d+jQ_d\right),\qquad
          F_d(P_d,Q_d,V_m,\theta_m)=0 .
$$

从平启动开始，用 `scipy.optimize.root`（hybrid 方法）求解。随后支路电流为 $(\underline V_{from}-\underline V_{to})/(R_k+jL_k)$ ，各设备构造自身的初值，再对 $\bm f_{\text{init}}(\bm x)=\bm 0$ （除坐标系角度外的全部状态方程）做最小二乘求解以修正稳态。任一残差超过 `residualTolerance` 时系统报错。

(sys-faults)=
### 扰动与清除

所有系统的扰动都通过无穷大母线的幅值参考 $A_{ref}(t)$ 施加，有两种方案。

#### 按时间清除

经过各断点的分段线性曲线（无穷大母线的 `Aref=PWL(...)`）：

$$
A_{ref}(t)=\operatorname{interp}\Big(t;\;
          \big(0,1\big),\big(t_{fs},1\big),\big(t_{fc},V_f\big),\big(t_{rs},V_f\big),\big(t_{rc},1\big)\Big),
$$

其中 $t_{fs}$ =`faultStart_s`， $t_{fc}$ =`faultComplete_s`， $t_{rs}$ =`recoveryStart_s`， $t_{rc}$ =`recoveryComplete_s`， $V_f$ =`faultVoltage`。断点会传给积分器，使其在每个折点处重新启动。

#### 按角度清除

`.meas tran ... WHEN` 卡在 GFM 功角到达目标值时清除故障，由积分器的事件检测在允许时刻（`FROM=`）之后捕捉；检测到的时刻 $t_{clr}$ 即 `.meas` 的名称，可用作 PWL 的时间，存储为 `eventTime_s`，并以 `clearingTime_s` 返回。

:::{list-table}
:header-rows: 1

* - 系列
  - 事件函数 $h(\bm x)$
  - 方向
  - 允许起始时刻
  - 检测后的电压
* - SMIB GFM（[指南步骤 8](#guide-n-event)）
  - $\sin\!\big((\delta-\theta_{clr})/2\big)$ ， $\theta_{clr}$ = `clearAngle`
  - `CROSS=1`
  - $t_{fs}$ + `minimumFault`
  - 按斜坡恢复到 1
* - CIGRE14（默认方案）
  - $\delta_w\in(\theta_{lo},\theta_{up})$ 时为 $0$ ，否则为 $\min(\delta_w-\theta_{lo},\theta_{up}-\delta_w)$ ； $\delta_w$ 为回绕到 $(-\pi,\pi]$ 的 $\delta$
  - 上升
  - `RISE=1`，自 `angleClearEligible_s` 起
  - 阶跃恢复到 1
:::

采用事件时， $t_{fs}$ 之后的折点用 $t_{clr}$ 代替 $t_{rs}$ ；尚未到达的折点被忽略，因此故障一直保持到事件发生。对于 CIGRE14， $t_{fs}\le t\lt t_{clr}$ 时 $A_{ref}=V_f$ ，其余时间为 1；默认值为 $t_{fs}=0.2$ s， $V_f=0$ ，角度窗口 $(-\pi/3,0)$ ，自 0.25 s 起允许清除。
