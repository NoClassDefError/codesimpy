---
title: 系统参考
---

本页说明 CodeSim 如何将设备组成网络，并介绍所有内置系统，即 `codesimpy/systems` 中的网表（`.cir`）：拓扑、网络数据、设备及其设置、参考值、扰动和故障清除逻辑。设备方程见[元件参考](./components.md)。

(zh-sys-network)=
## 1. 网络模型

每个内置系统都是一个网表，由 `NetlistSystem` 转换为设备列表和供 `RLGrid` 使用的 RL 网络（网表语法见[指南](./guide.md)）。单位、坐标系和端口约定与[元件参考](#zh-cmp-conventions)一致：系统基值下的标幺值、归一化时间 $\tau=\omega_b t$ 、静止 $\alpha\beta$ 坐标系、发电机惯例。

(zh-sys-rlgrid)=
### 1.1 支路方程与母线方程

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

(zh-sys-kron)=
### 1.2 无源母线

电压设备和电流设备均为 `None` 的母线在建模前通过 Kron 化简消去：度为 2 的母线将其两条支路串联合并（ $R=R_1+R_2$ ， $L=L_1+L_2$ ）；度 $d\gt 2$ 的母线用其相邻母线之间的网形连接代替（星网变换）， $Z_{ij}=Z_iZ_j\sum_k Z_k^{-1}$ ，再分解为 $R=\operatorname{Re}Z_{ij}$ ， $L=\operatorname{Im}Z_{ij}$ 。

(zh-sys-pf)=
### 1.3 潮流与初始化

未知量是所有母线电压 $V_m\angle\theta_m$ 以及每个设备的 $P_d, Q_d$ 。方程包括各母线的功率平衡和每个设备的两个方程（[元件参考](#zh-cmp-init)）：

$$
\bm Y=\bm A\,\operatorname{diag}\!\left(\frac{1}{R_k+jL_k}\right)\bm A^{\top},\qquad
          \underline V_m\left(\bm Y\underline{\bm V}\right)_m^{*}=\sum_{d\in m}\left(P_d+jQ_d\right),\qquad
          F_d(P_d,Q_d,V_m,\theta_m)=0 .
$$

从平启动开始，用 `scipy.optimize.root`（hybrid 方法）求解。随后支路电流为 $(\underline V_{from}-\underline V_{to})/(R_k+jL_k)$ ，各设备构造自身的初值，再对 $\bm f_{\text{init}}(\bm x)=\bm 0$ （除坐标系角度外的全部状态方程）做最小二乘求解以修正稳态。任一残差超过 `residualTolerance` 时系统报错。

(zh-sys-faults)=
### 1.4 扰动与清除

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
* - SMIB GFM（[指南步骤 8](./guide.md#zh-guide-n-event)）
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

(zh-sys-list)=
### 1.5 系统列表

:::{list-table}
:header-rows: 1

* - 系统
  - 母线数（化简后）
  - 状态数
  - 机组
* - [`SMIB_NL__SG`](#zh-sys-smib-sg)
  - 2
  - 15
  - 同步发电机 + 电容
* - [`CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L`](#zh-sys-cigre14)
  - 13
  - 92
  - GFM 在母线 9，GFL 在母线 7
* - [`CIGRE4_NL__GFM_A_C_LC__GFL_C_F_L`](#zh-sys-c4-acl-lc)
  - 4
  - 30
  - GFM 在母线 9，GFL 在母线 7
* - `IEEE1547_NL__GFM_A_C_LC`
  - 2
  - 14
  - A 型 GFM，电压超出 Vth..Vhi 时冻结角度；合规性示例
* - `IEEE1547_NL__GFM_D_L_L`
  - 2
  - 11
  - D 型 GFM + PCC 电容，按电压冻结角度；合规性示例
* - `IEEE1547_NL__GFL_C_F_L`
  - 2
  - 13
  - GFL，带前馈 K 和无功电流优先的 FRT，加 PCC 电容；合规性示例
* - `RFG_NL__SG_TG_PSS`
  - 1
  - 17
  - 带调速器、汽轮机和 PSS 的 SG + 端口电容，无穷大母线侧 SCR 为 10；RfG 合规性示例（D 类，source=Xgrid）
:::

三个 `IEEE1547_NL__*` 系统是合规性测试（`.compliance` / `.ctest`
卡，见 `COMPLIANCE_PLAN.md`）的示例。每个系统在 PCC 处接一台换流器，经由 `SCR`、`rho` 确定的电网支路
连接到作为测试电源（`source=Xgrid`）的无穷大母线 `Xgrid`；`Pset`（GFL 还有 `Qset`）
给定换流器的参考值。换流器为内置的
[GFM\_A\_C\_LC](#zh-cmp-GFM_A_C_LC)、[GFM\_D\_L\_L](#zh-cmp-GFM_D_L_L) 和 [GFL\_C\_F\_L](#zh-cmp-GFL_C_F_L)，采用
各自基值下的默认参数（反复限流论文的表 II；GFM 为 5 MVA，GFL 为 1.5 MVA）。

所有内置系统都使用 `radau` 求解器（符号雅可比矩阵），`reltol=1e-4 abstol=1e-6`，最大步长 10 ms（`.tran tstep tstop 0 10m`）：换流器模型是刚性的，精度由误差容限而非步长上限决定。

(zh-sys-smib)=
## 2. SMIB：单机无穷大系统

SMIB 系统包含一条无穷大母线，其电网阻抗由短路比和 R/X 比 $\rho$ 确定（机组基值 $S_b = 8100$ VA， $V_b = 1$ ）：

$$
\begin{aligned}
L_g &= \frac{1}{\mathrm{SCR}\sqrt{1+\rho^2}},\qquad R_g=\rho\,L_g\\
|R_g+jL_g| &= \frac{1}{\mathrm{SCR}}
\end{aligned}
$$

在 `SMIB_NL__SG` 中，电网阻抗是一条网络支路，发电机的端口电容是 PCC 的电压端口。`IEEE1547_NL__*` 合规性示例（[1.5](#zh-sys-list)）在测试电源之前使用相同的电网支路。

(zh-sys-smib-sg)=
### 2.1 SMIB\_NL\_\_SG

`systems/SMIB_NL__SG.cir`

带端口电容（默认 $C=0.068$ ）的[同步发电机](#zh-cmp-SG)接无穷大母线。

```{code} text
[Capacitor + SG]  bus 1 "SG PCC" ──── Rg + jLg ──── bus 2 "Infinite bus"  [Infbus + ZeroCurrent]
```

:::{list-table}
:header-rows: 1

* - 名称
  - 默认值
  - 含义
* - `SCR`, `rho`
  - 2, 0.25
  - 电网阻抗
* - `Ka`, `Vf0`
  - 0.5, 1.0
  - AVR 增益、励磁偏移（覆盖设备默认值）
* - `Vdref`
  - 1.2812
  - AVR 设定值； $P_{ref}=0$ ， $V_{q,ref}=0$ ， $\omega_{ref}=1$
* - `faultStart_s` … `recoveryComplete_s`, `faultVoltage`
  - 0.10, 0.101, 0.20, 0.201; 0.2
  - 时间曲线
:::

运行设置：0.4 s，输出步长 2 ms，`residualtol=1e-7`。SG 模型默认按 60 Hz 额定；`Xsg` 卡将转子电阻 `Rfd`、`R1d`、`R1q` 设为在 50 Hz 下保持相同开路时间常数的值。

**初始化**：采用标准的潮流与初始化（[1.3](#zh-sys-pf)）以及[元件参考](#zh-cmp-SG)中的 SG 潮流方程。发电机从同步转速开始运行。

(zh-sys-cigre14)=
## 3. CIGRE14：完整的 CIGRE 中压馈线

`systems/CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L.cir`

`CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L`：由无穷大母线供电的 CIGRE 中压基准馈线（母线 1–11），母线 9 接 GFM，母线 7 接 GFL。系统基值 $S_b=25$ MVA， $V_{LL}=20$ kV，50 Hz；GFM 基值 5 MVA；GFL 基值 1.5 MVA。

```{code} text
source ─ 1 ─ 2 ─ 3 ─ 4 ─ 5 ─ 6
                   └ 8 ─ 9 ─ 10 ─ 11        GFM_A_C_LC at 9,  GFL at 7
                     └ 7                     loads: RL branches from 1, 3…11 to "ground"
```

#### 网络

线路为串联 RL 支路；每条线路的充电电容平分到两端，在每条母线上集中为一个 [Capacitor](#zh-cmp-Capacitor) 电压端口（配一个 ZeroCurrent 电流端口）。负荷为从所在母线到 `ground` 节点的串联 RL 支路，该节点由第二个 $A_{ref}=0$ 的 Infbus 保持为零电位。电源母线上的 Infbus 用于施加故障。母线 9 以 GFM 为电压端口，母线 9 的线路电容作为 GFM 的电容（换算到 GFM 基值， $C=C_9\cdot S_b/S_{b,GFM}$ ）；母线 7 以 GFL 为电流端口，并带有自身的线路电容。

:::{list-table}
:header-rows: 1

* - 支路
  - R (pu)
  - L (pu)
  - C (pu)
  - 支路
  - R (pu)
  - L (pu)
  - C (pu)
* - 电源–1
  - 0.0014975
  - 0.1249752
  - 0
  - 5–6
  - 0.0482213
  - 0.068915
  - 0.0011702
* - 1–2
  - 0.0883013
  - 0.126195
  - 0.0021429
  - 7–8
  - 0.0522919
  - 0.0747325
  - 0.0012690
* - 2–3
  - 0.1384013
  - 0.197795
  - 0.0033587
  - 8–9
  - 0.01002
  - 0.01432
  - 0.0002432
* - 3–4
  - 0.0191006
  - 0.0272975
  - 0.0004635
  - 9–10
  - 0.0241106
  - 0.0344575
  - 0.0005851
* - 3–8
  - 0.0407063
  - 0.058175
  - 0.0009879
  - 10–11
  - 0.0103331
  - 0.0147675
  - 0.0002508
* - 4–5
  - 0.017535
  - 0.02506
  - 0.0004255
  -  
  -  
  -  
  -  
:::

:::{list-table}
:header-rows: 1

* - 负荷母线
  - R (pu)
  - L (pu)
  - 负荷母线
  - R (pu)
  - L (pu)
* - 1
  - 1.19486
  - 0.27929
  - 7
  - 236.111
  - 146.329
* - 3
  - 42.4688
  - 17.6818
  - 8
  - 40.0826
  - 10.0457
* - 4
  - 54.4944
  - 13.6576
  - 9
  - 31.4815
  - 19.5105
* - 5
  - 32.3333
  - 8.10350
  - 10
  - 42.2892
  - 12.5524
* - 6
  - 42.9204
  - 10.7569
  - 11
  - 71.3235
  - 17.8754
:::

#### 机组

- **母线 9 的 GFM**：[GFM\_A\_C\_LC](#zh-cmp-GFM_A_C_LC)， $L_v=0.3$ ， $R_v=0.1$ ， $L_f=0.07$ ， $I_{max}=1.5$ ， $K_p=0.05$ ， $K_{p,cc}=20$ ， $K_{i,cc}=5$ ；参考值 `VSGPref` 为 1，`VSGVref` 为 1.1，`VSGwref` 为 1。
- **母线 7 的 GFL**：[GFL\_C\_F\_L](#zh-cmp-GFL_C_F_L)，卡中给定 `L=0.07 Kpcc=0.3 Kicc=1 KpPll=0.2 KiPll=0.02`；参数 `GFLPref` 为 1，`GFLQref` 为 0。参考值为 $I_{d,ref}=$ `GFLPref`， $I_{q,ref}=-$ `GFLQref`（即 $Q=V\cdot$ `GFLQref`）；其他设备参数（`Vth`、`K1`、`Imax`）可加到该卡上。

#### 扰动

:::{list-table}
:header-rows: 1

* - 名称
  - 按时间清除
  - 按角度清除（文件默认）
* - `faultStart_s`, `faultComplete_s`
  - 0.10, 0.101
  - 0.20, 0.201
* - `faultVoltage`
  - 0.1
  - 0
* - `recoveryStart_s`, `recoveryComplete_s`
  - 0.25, 0.2501
  - –
* - `angleClearEligible_s`，角度窗口
  - –
  - 0.25, (−π/3, 0)
* - `validationTime_s`, `outputStep_s`
  - 1, 1e-4
  - 1, 1e-4
:::

文件中包含两种方案：如需按时间清除，请启用被注释的 `.param` 和 `Aref` 行，并删除 `.meas` 卡。

(zh-sys-cigre4)=
## 4. CIGRE4：四节点简化系统

(zh-sys-c4-reduction)=
### 4.1 简化后的线路走廊

四节点网表保留 CIGRE 馈线的母线 7、8 和 9，并将母线 8 上游的全部网络替换为无穷大母线加一条等值支路，即电源–1–2–3–8 的串联之和。所有负荷和其他分支均省略。

```{code} text
Infinite bus ── Z_up ── 8 ── Z_78 ── 7
                        │
                        └── Z_89 ── 9
```

:::{list-table}
:header-rows: 1

* - 支路
  - R (pu)
  - L (pu)
  - R/X
  - C (pu)
* - 上游（电源–8）
  - 0.268906
  - 0.507140
  - 0.5302
  - 0.006489
* - 7–8
  - 0.052292
  - 0.074733
  - 0.6997
  - 0.001269
* - 8–9
  - 0.010020
  - 0.014320
  - 0.6997
  - 0.000243
:::

母线的线路充电电容（各相邻线路的一半）：母线 7 为 0.000635，母线 8 为 0.004001，母线 9 为 0.000122（系统基值 25 MVA）。两个选项可改变上游等值阻抗 $Z_{up}=R+jL$ ：

$$
\texttt{gridImpedanceScale}=s:\;(R,L)\to(sR,\,sL);\qquad
          \texttt{gridRX}=\rho>0:\;L=\frac{|Z_{up}|}{\sqrt{1+\rho^2}},\;R=\rho L\;\text{（}|Z_{up}|\text{ 不变）}.
$$

`gridRX=0`（默认）保持 CIGRE 的 R/X。基值、机组设置和参考值与 [CIGRE14](#zh-sys-cigre14) 相同；故障在固定时刻清除（0.10→0.101 降至 0.1，0.25→0.2501 恢复）。

(zh-sys-c4-acl-lc)=
### 4.2 CIGRE4\_NL\_\_GFM\_A\_C\_LC\_\_GFL\_C\_F\_L

`systems/CIGRE4_NL__GFM_A_C_LC__GFL_C_F_L.cir`

4.1 的四条母线加上 CIGRE14 的机组：[GFM\_A\_C\_LC](#zh-cmp-GFM_A_C_LC) 作为母线 9 的电压端口（其电容即母线 9 的线路电容，没有额外的滤波电容），[GFL\_C\_F\_L](#zh-cmp-GFL_C_F_L) 接在母线 7，与母线 7 的线路电容并联；母线 8 有自身的线路电容。这是 p261030 的 A 级基准系统。参数 `gridImpedanceScale`（默认 1）和 `gridRX`（默认 0）按 4.1 所述改变上游等值。
