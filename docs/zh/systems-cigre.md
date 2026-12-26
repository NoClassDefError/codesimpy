---
title: CIGRE 网络
---

(sys-cigre14)=
## CIGRE14：馈线 1，含一台 GFM 和一台 GFL

`systems/CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L.cir`

`CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L`：由无穷大母线供电的 CIGRE 中压基准馈线（母线 1–11），母线 9 接 GFM，母线 7 接 GFL。系统基值 $S_b=25$ MVA， $V_{LL}=20$ kV，50 Hz；GFM 基值 5 MVA；GFL 基值 1.5 MVA。

**出处**：网络、线路和负荷数据取自 CIGRE Task Force C6.04，*Benchmark Systems for Network Integration of Renewable and Distributed Energy Resources*，技术报告 575，2014 年 4 月，第 6.2 节（欧洲配置，表 6.12 至 6.15），馈线 1，S2 和 S3 断开。GFM、GFL 和故障不属于 CIGRE 基准系统。第一条支路 $0.0015+j0.125$ pu 为 5000 MVA 高压电网等值与 25 MVA、110/20 kV 变压器的串联。

:::{figure} ../figures/cigre14.svg
:label: fig-cigre14
:alt: CIGRE14 系统单线图
:width: 75%

CIGRE14。线路长度单位为 km；负荷 $P+jQ$ 为 1 pu 电压下的值（MW、Mvar）；GFM 为 GFM\_A\_C\_LC，GFL 为 GFL\_C\_F\_L。
:::

#### 网络

线路为串联 RL 支路；每条线路的充电电容平分到两端，在每条母线上集中为一个 [Capacitor](#cmp-Capacitor) 电压端口（配一个 ZeroCurrent 电流端口）。负荷为从所在母线到 `ground` 节点的串联 RL 支路，该节点由第二个 $A_{ref}=0$ 的 Infbus 保持为零电位。电源母线上的 Infbus 用于施加故障。母线 9 以 GFM 为电压端口，母线 9 的线路电容作为 GFM 的电容（换算到 GFM 基值， $C=C_9\cdot S_b/S_{b,GFM}$ ）；母线 7 以 GFL 为电流端口，并带有自身的线路电容。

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

### 机组

- **母线 9 的 GFM**：[GFM\_A\_C\_LC](#cmp-GFM_A_C_LC)， $L_v=0.3$ ， $R_v=0.1$ ， $L_f=0.07$ ， $I_{max}=1.5$ ， $K_p=0.05$ ， $K_{p,cc}=20$ ， $K_{i,cc}=5$ ；参考值 `VSGPref` 为 1，`VSGVref` 为 1.1，`VSGwref` 为 1。
- **母线 7 的 GFL**：[GFL\_C\_F\_L](#cmp-GFL_C_F_L)，卡中给定 `L=0.07 Kpcc=0.3 Kicc=1 KpPll=0.2 KiPll=0.02`；参数 `GFLPref` 为 1，`GFLQref` 为 0。参考值为 $I_{d,ref}=$ `GFLPref`， $I_{q,ref}=-$ `GFLQref`（即 $Q=V\cdot$ `GFLQref`）；其他设备参数（`Vth`、`K1`、`Imax`）可加到该卡上。

### 扰动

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

(sys-cigre14der)=
## CIGRE14DER：两条馈线，含分布式电源

`systems/CIGRE14DER_NL__GFM_D_L_LC.cir`

同一基准网络的馈线 1 和 2，各经一台 220/20 kV 变压器供电，开关 S1（14–8）、S2（6–7）和 S3（11–4）断开，并接入 CIGRE 应用示例中的发电和储能单元。系统基值 25 MVA，20 kV，50 Hz。

**出处**：CIGRE Task Force C6.04，*Benchmark Systems for Network Integration of Renewable and Distributed Energy Resources*，技术报告 575，2014 年 4 月：网络取自第 6.2 节，220/20 kV 变压器取自表 6.17，单元类型和额定值取自第 6.4.1 节的应用示例（表 6.18）。TB 575 没有给出换流器控制，下表中的模型由本项目选定。

:::{figure} ../figures/cigre14der.svg
:label: fig-cigre14der
:alt: CIGRE14DER 系统单线图
:width: 85%

CIGRE14DER。线路长度单位为 km；负荷 $P+jQ$ 为 1 pu 电压下的值（MW、Mvar）。PV：光伏，WT：风电机组，FC：燃料电池，BESS：储能。
:::

:::{list-table}
:header-rows: 1

* - 节点
  - 单元
  - 额定值 (kW)
  - 模型
* - 3, 4, 5, 6, 8, 9, 10, 11
  - 光伏
  - 20, 20, 30, 30, 30, 30, 40, 10
  - [GFL\_C\_F\_L](#cmp-GFL_C_F_L) 加滤波电容
* - 5, 10
  - 户用燃料电池
  - 33, 14
  - [GFL\_C\_F\_L](#cmp-GFL_C_F_L) 加滤波电容
* - 9
  - 热电联产燃料电池
  - 212
  - [GFL\_C\_F\_L](#cmp-GFL_C_F_L) 加滤波电容
* - 7
  - 风电机组
  - 1500
  - [GFL\_C\_F\_L](#cmp-GFL_C_F_L)
* - 5
  - 储能
  - 600
  - [GFM\_D\_L\_L](#cmp-GFM_D_L_L) 加滤波电容
* - 10
  - 储能
  - 200
  - [GFM\_A\_C\_LC](#cmp-GFM_A_C_LC)
* - 9
  - 热电联产柴油机
  - 310
  - [SG](#cmp-SG)
:::

所有换流器都运行在额定值。220 kV 电源电压在 0.10 s 至 0.25 s 跌落到故障前的 0.5 倍；变压器二次侧分接头为 1.05。仿真时长 0.6 s。电磁暂态仿真应使用 Radau：线路电容小，产生阻尼很弱的 8–35 kHz 模态，BDF 会失败。

(sys-cigre4)=
## CIGRE4：四节点简化系统

(sys-c4-reduction)=
### 简化后的线路走廊

四节点网表保留 CIGRE 馈线的母线 7、8 和 9，并将母线 8 上游的全部网络替换为无穷大母线加一条等值支路，即电源–1–2–3–8 的串联之和。所有负荷和其他分支均省略。

**出处**：由 [CIGRE14](#sys-cigre14) 所用的 CIGRE TB 575 馈线 1 数据推导。该简化由本项目完成，不是 CIGRE 发布的基准系统。

:::{figure} ../figures/cigre4.svg
:label: fig-cigre4
:alt: CIGRE4 系统电路图
:width: 80%

CIGRE4。 $R_{up}+jL_{up}$ 为电源–1–2–3–8 线路走廊的等值； $C_9$ 是 GFM 内部的电容。
:::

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

`gridRX=0`（默认）保持 CIGRE 的 R/X。基值、机组设置和参考值与 [CIGRE14](#sys-cigre14) 相同；故障在固定时刻清除（0.10→0.101 降至 0.1，0.25→0.2501 恢复）。

(sys-c4-acl-lc)=
### CIGRE4\_NL\_\_GFM\_A\_C\_LC\_\_GFL\_C\_F\_L

`systems/CIGRE4_NL__GFM_A_C_LC__GFL_C_F_L.cir`

上述四条母线加上 CIGRE14 的机组：[GFM\_A\_C\_LC](#cmp-GFM_A_C_LC) 作为母线 9 的电压端口（其电容即母线 9 的线路电容，没有额外的滤波电容），[GFL\_C\_F\_L](#cmp-GFL_C_F_L) 接在母线 7，与母线 7 的线路电容并联；母线 8 有自身的线路电容。参数 `gridImpedanceScale`（默认 1）和 `gridRX`（默认 0）按上文所述改变上游等值。
