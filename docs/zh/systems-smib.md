---
title: 单机系统
---

(sys-smib)=
## 拓扑与电网支路

:::{figure} ../figures/smib.svg
:label: fig-smib
:alt: 单机系统的电路图
:width: 70%

单机系统：(a) `SMIB_NL__SG` 和 `RFG_NL__SG_TG_PSS`；(b) `IEEE1547_NL__*` 系统。GFM\_A\_C\_LC 的电容 $C_f$ 属于设备本身。
:::

每个系统都是一台机组在 PCC 处经电网阻抗接无穷大母线。电网阻抗由短路比和 R/X 比 $\rho$ 确定（机组基值下的标幺值）：

$$
\begin{aligned}
L_g &= \frac{1}{\mathrm{SCR}\sqrt{1+\rho^2}},\qquad R_g=\rho\,L_g\\
|R_g+jL_g| &= \frac{1}{\mathrm{SCR}}
\end{aligned}
$$

:::{list-table}
:header-rows: 1

* - 系统
  - 基值
  - SCR
  - $\rho$
  - PCC 电容 (pu)
* - `SMIB_NL__SG`
  - 8100 VA
  - 2
  - 0.25
  - 0.068
* - `RFG_NL__SG_TG_PSS`
  - 555 MVA
  - 10
  - 0.1
  - 0.068
* - `IEEE1547_NL__GFM_A_C_LC`
  - 5 MVA
  - 5
  - 0.25
  - 在设备内
* - `IEEE1547_NL__GFM_D_L_L`
  - 5 MVA
  - 5
  - 0.25
  - 0.1
* - `IEEE1547_NL__GFL_C_F_L`
  - 1.5 MVA
  - 5
  - 0.25
  - 0.1
:::

(sys-smib-sg)=
## SMIB\_NL\_\_SG

`systems/SMIB_NL__SG.cir`

带端口电容（默认 $C=0.068$ ）的[同步发电机](#cmp-SG)接无穷大母线。

**出处**：电机数据取自 P. Kundur，*Power System Stability and Control*，McGraw-Hill，1994，例 4.1（555 MVA，60 Hz），此处使用其标幺值。模型的 $q$ 轴只有一个阻尼绕组（例中为两个），其参数由 $L_q''=0.25$ pu 和 $T_{q0}''=0.07$ s 确定。AVR、电容、电网支路和电压跌落由本项目选定。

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

**初始化**：采用标准的潮流与初始化（[网络模型](#sys-pf)）以及[元件参考](#cmp-SG)中的 SG 潮流方程。发电机从同步转速开始运行。

(sys-smib-rfg)=
## RFG\_NL\_\_SG\_TG\_PSS

`systems/RFG_NL__SG_TG_PSS.cir`

[带调速器、汽轮机和 PSS 的同步发电机](#cmp-SG_TG_PSS)，555 MVA，50 Hz， $H=3.5$ s；RfG [合规性测试](./guide-compliance.md)（D 类）的示例。无穷大母线 `Xgrid` 是测试电源（`source=Xgrid`）。直接仿真时，电压跌落到 0.25 pu，持续 0.15 s。

**出处**：电机数据取自 P. Kundur，*Power System Stability and Control*，McGraw-Hill，1994，例 4.1，转子电阻按 50 Hz 下开路时间常数不变换算。测试要求取自欧盟委员会条例 (EU) 2016/631（RfG），瑞典参数取自 EIFS 2018:2。

(sys-smib-ieee1547)=
## IEEE1547\_NL\_\_\*

`systems/IEEE1547_NL__GFM_A_C_LC.cir`、`IEEE1547_NL__GFM_D_L_L.cir`、`IEEE1547_NL__GFL_C_F_L.cir`

IEEE Std 1547.1 [合规性测试](./guide-compliance.md)（`.compliance` 和 `.ctest` 卡）的示例。一台换流器（[GFM\_A\_C\_LC](#cmp-GFM_A_C_LC)、[GFM\_D\_L\_L](#cmp-GFM_D_L_L) 或 [GFL\_C\_F\_L](#cmp-GFL_C_F_L)）接到测试电源 `Xgrid`；`Pset`（GFL 还有 `Qset`）给定其参考值。直接仿真时施加一次电压跌落。

**出处**：测试方法取自 IEEE Std 1547.1-2020。换流器采用设备默认参数，即[元件总览](#cmp-overview)中所引反复限流论文的表 II。电网支路由本项目选定。
