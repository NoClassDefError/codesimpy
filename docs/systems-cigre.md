---
title: CIGRE networks
---

(sys-cigre14)=
## CIGRE14 — feeder 1 with one GFM and one GFL

`systems/CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L.cir`

`CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L`: the CIGRE medium-voltage benchmark feeder (buses 1–11) fed from an infinite bus, with a GFM at bus 9 and a GFL at bus 7. System base $S_b=25$ MVA, $V_{LL}=20$ kV, 50 Hz; GFM base 5 MVA; GFL base 1.5 MVA.

**Source.** Network, line and load data: CIGRE Task Force C6.04, *Benchmark Systems for Network Integration of Renewable and Distributed Energy Resources*, Technical Brochure 575, April 2014, Sec. 6.2 (European configuration, Tables 6.12 to 6.15), feeder 1 with S2 and S3 open. The GFM, the GFL and the fault are not part of the CIGRE benchmark. The first branch, $0.0015+j0.125$ pu, is the 5000 MVA equivalent of the HV network in series with the 25 MVA, 110/20 kV transformer.

:::{figure} ./figures/cigre14.svg
:label: fig-cigre14
:alt: Single-line diagram of the CIGRE14 system
:width: 75%

CIGRE14. Line lengths in km; loads $P+jQ$ in MW and Mvar at 1 pu voltage; GFM: GFM\_A\_C\_LC, GFL: GFL\_C\_F\_L.
:::

#### Network

Lines are series RL branches; each line's charging capacitance is split half to each end and lumped as a [Capacitor](#cmp-Capacitor) voltage port at every bus (with a ZeroCurrent current port). Loads are series RL branches from their bus to a node `ground` held at zero by a second Infbus with $A_{ref}=0$. The source bus holds the Infbus that carries the fault. Bus 9 has the GFM as its voltage port, with the bus-9 line capacitance as the GFM capacitor (converted to GFM base, $C=C_9\cdot S_b/S_{b,GFM}$); bus 7 has the GFL as current port next to its line capacitor.

:::{list-table}
:header-rows: 1

* - Branch
  - R (pu)
  - L (pu)
  - C (pu)
  - Branch
  - R (pu)
  - L (pu)
  - C (pu)
* - source–1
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

* - Load bus
  - R (pu)
  - L (pu)
  - Load bus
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

### Units

- **GFM at bus 9**: [GFM\_A\_C\_LC](#cmp-GFM_A_C_LC) with $L_v=0.3$, $R_v=0.1$, $L_f=0.07$, $I_{max}=1.5$, $K_p=0.05$, $K_{p,cc}=20$, $K_{i,cc}=5$; references `VSGPref` 1, `VSGVref` 1.1, `VSGwref` 1.
- **GFL at bus 7**: [GFL\_C\_F\_L](#cmp-GFL_C_F_L) with `L=0.07 Kpcc=0.3 Kicc=1 KpPll=0.2 KiPll=0.02` on its card; parameters `GFLPref` 1, `GFLQref` 0. The references are $I_{d,ref}=$`GFLPref`, $I_{q,ref}=-$`GFLQref` (so $Q=V\cdot$`GFLQref`); other device parameters (`Vth`, `K1`, `Imax`) can be added to the card.

### Disturbance

:::{list-table}
:header-rows: 1

* - Name
  - Time-based clearing
  - Angle-based clearing (the file's default)
* - `faultStart_s`, `faultComplete_s`
  - 0.10, 0.101
  - 0.20, 0.201
* - `faultVoltage`
  - 0.1
  - 0
* - `recoveryStart_s`, `recoveryComplete_s`
  - 0.25, 0.2501
  - –
* - `angleClearEligible_s`, window
  - –
  - 0.25, (−π/3, 0)
* - `validationTime_s`, `outputStep_s`
  - 1, 1e-4
  - 1, 1e-4
:::

The file holds both schemes: for time-based clearing, use the commented `.param` and `Aref` lines and delete the `.meas` card.

(sys-cigre14der)=
## CIGRE14DER — both feeders with the DER units

`systems/CIGRE14DER_NL__GFM_D_L_LC.cir`

Feeders 1 and 2 of the same benchmark, each behind its own 220/20 kV transformer, with the switches S1 (14–8), S2 (6–7) and S3 (11–4) open, and the generation and storage units of the CIGRE application example. System base 25 MVA, 20 kV, 50 Hz.

**Source.** CIGRE Task Force C6.04, *Benchmark Systems for Network Integration of Renewable and Distributed Energy Resources*, Technical Brochure 575, April 2014: network of Sec. 6.2, 220/20 kV transformers of Table 6.17, unit types and ratings of the application example in Sec. 6.4.1 (Table 6.18). TB 575 gives no converter controls; the models in the table below are choices of this project.

:::{figure} ./figures/cigre14der.svg
:label: fig-cigre14der
:alt: Single-line diagram of the CIGRE14DER system
:width: 85%

CIGRE14DER. Line lengths in km; loads $P+jQ$ in MW and Mvar at 1 pu voltage. PV: photovoltaic, WT: wind turbine, FC: fuel cell, BESS: battery.
:::

:::{list-table}
:header-rows: 1

* - Node
  - Unit
  - Rating (kW)
  - Model
* - 3, 4, 5, 6, 8, 9, 10, 11
  - photovoltaic
  - 20, 20, 30, 30, 30, 30, 40, 10
  - [GFL\_C\_F\_L](#cmp-GFL_C_F_L) with filter capacitor
* - 5, 10
  - residential fuel cell
  - 33, 14
  - [GFL\_C\_F\_L](#cmp-GFL_C_F_L) with filter capacitor
* - 9
  - CHP fuel cell
  - 212
  - [GFL\_C\_F\_L](#cmp-GFL_C_F_L) with filter capacitor
* - 7
  - wind turbine
  - 1500
  - [GFL\_C\_F\_L](#cmp-GFL_C_F_L)
* - 5
  - battery
  - 600
  - [GFM\_D\_L\_L](#cmp-GFM_D_L_L) with filter capacitor
* - 10
  - battery
  - 200
  - [GFM\_A\_C\_LC](#cmp-GFM_A_C_LC)
* - 9
  - CHP diesel
  - 310
  - [SG](#cmp-SG)
:::

Every converter runs at its rating. The 220 kV source has a dip to 0.5 of the pre-fault voltage from 0.10 s to 0.25 s; the secondary tap of the transformers is set to 1.05. Run: 0.6 s. Use Radau for the EMT simulation: BDF fails on the lightly damped 8–35 kHz modes of the small line capacitances.

(sys-cigre4)=
## CIGRE4 — four-node reduction

(sys-c4-reduction)=
### Reduced corridor

The four-node netlist keeps buses 7, 8 and 9 of the CIGRE feeder and replaces everything upstream of bus 8 by the infinite bus behind one equivalent branch, the series sum of source–1–2–3–8. All loads and the other laterals are omitted.

**Source.** Derived from the feeder-1 data of CIGRE TB 575 used in [CIGRE14](#sys-cigre14). The reduction is made by this project; it is not a CIGRE benchmark.

:::{figure} ./figures/cigre4.svg
:label: fig-cigre4
:alt: Circuit of the CIGRE4 system
:width: 80%

CIGRE4. $R_{up}+jL_{up}$ is the equivalent of the corridor source–1–2–3–8; $C_9$ is the capacitor inside the GFM.
:::

:::{list-table}
:header-rows: 1

* - Branch
  - R (pu)
  - L (pu)
  - R/X
  - C (pu)
* - upstream (source–8)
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

Bus line-charging capacitances (half of each adjacent line): bus 7 0.000635, bus 8 0.004001, bus 9 0.000122 (system base 25 MVA). Two options reshape the upstream equivalent $Z_{up}=R+jL$:

$$
\texttt{gridImpedanceScale}=s:\;(R,L)\to(sR,\,sL);\qquad
          \texttt{gridRX}=\rho>0:\;L=\frac{|Z_{up}|}{\sqrt{1+\rho^2}},\;R=\rho L\;\text{(same }|Z_{up}|\text{)}.
$$

`gridRX=0` (the default) keeps the CIGRE R/X. Bases, unit settings and references are those of [CIGRE14](#sys-cigre14); the fault is cleared at a fixed time (0.10→0.101 to 0.1, 0.25→0.2501 back).

(sys-c4-acl-lc)=
### CIGRE4\_NL\_\_GFM\_A\_C\_LC\_\_GFL\_C\_F\_L

`systems/CIGRE4_NL__GFM_A_C_LC__GFL_C_F_L.cir`

The four buses above with the CIGRE14 units: [GFM\_A\_C\_LC](#cmp-GFM_A_C_LC) as the voltage port of bus 9 (its capacitor is the bus-9 line capacitance, no extra filter capacitor) and [GFL\_C\_F\_L](#cmp-GFL_C_F_L) at bus 7 next to the bus-7 line capacitor; bus 8 has its line capacitor. Parameters `gridImpedanceScale` (default 1) and `gridRX` (default 0) reshape the upstream equivalent as described above.
