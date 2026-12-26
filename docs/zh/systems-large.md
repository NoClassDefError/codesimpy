---
title: 大型网络
---

由 MATPOWER 算例转换的两个网络，用于查看大型网络和测试相应算法。**两者都尚未在 CodeSim 中仿真**，因此不给出结果。MATPOWER 算例只有潮流数据，动态数据均为假设：同步发电机采用 [SG](#cmp-SG) 的默认数据， $H=4$ s；负荷为恒阻抗，在潮流电压下吸收算例给定的功率。全部转换规则见网表文件头。

图中只表示连接关系：节点位置由图布局算法得到，不代表地理位置。

(sys-activsg25k)=
## case\_ACTIVSg25k

`systems/case_ACTIVSg25k.cir`

25000 条母线合成电网中区域 39 的 69 kV 子系统：277 条母线和 7 条边界母线，负荷 1587 MW，基值 100 MVA，60 Hz（假设值，算例未注明）。电网其余部分用 49 个电压源加驱动点阻抗表示。12 MW 及以上的光伏机组为 [GFM\_A\_C\_LC](#cmp-GFM_A_C_LC)，其余光伏机组为带滤波电容的 [GFL\_C\_F\_L](#cmp-GFL_C_F_L)，燃气和燃煤机组为 [SG](#cmp-SG)。

**出处**：MATPOWER [`case_ACTIVSg25k.m`](https://github.com/MATPOWER/matpower/blob/master/data/case_ACTIVSg25k.m)，CC BY 4.0。A. B. Birchfield, T. Xu, K. M. Gegner, K. S. Shetye and T. J. Overbye, "Grid Structural Characteristics as Validation Criteria for Synthetic Networks," *IEEE Trans. Power Syst.*, vol. 32, no. 4, pp. 3258–3265, July 2017, doi: 10.1109/TPWRS.2016.2616385。该电网为合成数据，不代表实际电网。

:::{figure} ../figures/activsg25k.svg
:label: fig-activsg25k
:alt: 69 kV 子系统拓扑图
:width: 100%

case\_ACTIVSg25k：母线（圆点）、支路和设备。同一母线上的同类机组合并为一个设备。
:::

(sys-pegase)=
## CASE9241PEGASE\_NL

`systems/CASE9241PEGASE_NL.cir`

规模和复杂度与欧洲输电网相当的 9241 母线模型，电压等级 110 至 750 kV，基值 100 MVA，50 Hz（假设值，算例未注明）。网表中有 9219 条母线：为消去串联电容合并了 22 条。发电机为 [SG](#cmp-SG)，功率为负的负荷为 [GFL\_C\_F\_L](#cmp-GFL_C_F_L)，母线 4231 为无穷大母线。转换引起的潮流电压变化不超过 0.005 pu，相角变化不超过 1.0°。

**出处**：MATPOWER [`case9241pegase.m`](https://github.com/MATPOWER/matpower/blob/master/data/case9241pegase.m)，CC BY 4.0，来自欧盟 PEGASE 项目；原作者说明数据是虚构的。C. Josz, S. Fliscounakis, J. Maeght and P. Panciatici, "AC Power Flow Data in MATPOWER and QCQP Format: iTesla, RTE Snapshots, and PEGASE," [arXiv:1603.01533](https://arxiv.org/abs/1603.01533)。S. Fliscounakis, P. Panciatici, F. Capitanescu and L. Wehenkel, "Contingency Ranking with Respect to Overloads in Very Large Power Systems Taking into Account Uncertainty, Preventive and Corrective Actions," *IEEE Trans. Power Syst.*, vol. 28, no. 4, pp. 4909–4917, 2013, doi: 10.1109/TPWRS.2013.2251015。

:::{figure} ../figures/case9241pegase.png
:label: fig-pegase
:alt: 9241 母线网络拓扑图
:width: 100%

CASE9241PEGASE\_NL：9219 条母线及其间的 14182 条支路。
:::
