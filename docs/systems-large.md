---
title: Large networks
---

Two networks converted from MATPOWER cases, for viewing and for testing large-network algorithms. **Neither has been simulated in CodeSim yet**, so no results are given. The MATPOWER cases contain power-flow data only. All dynamic data are therefore assumed: the synchronous generators have the default data of [SG](#cmp-SG) with $H=4$ s, and loads are constant impedances that draw the case power at the power-flow voltage. The headers of the netlists list every conversion.

The figures show the connections only: positions come from a graph layout, not from geography.

(sys-activsg25k)=
## case\_ACTIVSg25k

`systems/case_ACTIVSg25k.cir`

The 69 kV subsystem of area 39 of a synthetic 25,000-bus grid: 277 buses and 7 boundary buses, load 1587 MW, per unit on 100 MVA, 60 Hz (assumed; not stated in the case). The rest of the grid is represented by 49 voltage sources behind their driving-point impedances. Solar units of 12 MW and more are [GFM\_A\_C\_LC](#cmp-GFM_A_C_LC), other solar units [GFL\_C\_F\_L](#cmp-GFL_C_F_L) with a filter capacitor, gas and coal units [SG](#cmp-SG).

**Source.** MATPOWER [`case_ACTIVSg25k.m`](https://github.com/MATPOWER/matpower/blob/master/data/case_ACTIVSg25k.m), CC BY 4.0. A. B. Birchfield, T. Xu, K. M. Gegner, K. S. Shetye and T. J. Overbye, "Grid Structural Characteristics as Validation Criteria for Synthetic Networks," *IEEE Trans. Power Syst.*, vol. 32, no. 4, pp. 3258–3265, July 2017, doi: 10.1109/TPWRS.2016.2616385. The grid is synthetic and does not represent an actual one.

:::{figure} ./figures/activsg25k.svg
:label: fig-activsg25k
:alt: Topology of the 69 kV subsystem
:width: 100%

case\_ACTIVSg25k: buses (dots), branches and devices. Units of one type at one bus are one device.
:::

(sys-pegase)=
## CASE9241PEGASE\_NL

`systems/CASE9241PEGASE_NL.cir`

A 9241-bus model of the size and complexity of the European transmission network, 110 to 750 kV, per unit on 100 MVA, 50 Hz (assumed; not stated in the case). The netlist has 9219 buses: 22 were merged to remove series capacitors. Generators are [SG](#cmp-SG), loads with negative power [GFL\_C\_F\_L](#cmp-GFL_C_F_L), and bus 4231 is the infinite bus. The conversions change the power-flow voltages by at most 0.005 pu and the angles by at most 1.0°.

**Source.** MATPOWER [`case9241pegase.m`](https://github.com/MATPOWER/matpower/blob/master/data/case9241pegase.m), CC BY 4.0, from the EU project PEGASE; its authors state that the data are fictitious. C. Josz, S. Fliscounakis, J. Maeght and P. Panciatici, "AC Power Flow Data in MATPOWER and QCQP Format: iTesla, RTE Snapshots, and PEGASE," [arXiv:1603.01533](https://arxiv.org/abs/1603.01533). S. Fliscounakis, P. Panciatici, F. Capitanescu and L. Wehenkel, "Contingency Ranking with Respect to Overloads in Very Large Power Systems Taking into Account Uncertainty, Preventive and Corrective Actions," *IEEE Trans. Power Syst.*, vol. 28, no. 4, pp. 4909–4917, 2013, doi: 10.1109/TPWRS.2013.2251015.

:::{figure} ./figures/case9241pegase.png
:label: fig-pegase
:alt: Topology of the 9241-bus network
:width: 100%

CASE9241PEGASE\_NL: 9219 buses and 14,182 branches between them.
:::
