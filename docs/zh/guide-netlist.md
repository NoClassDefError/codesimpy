---
title: 用网表编写系统
label: guide-netlist
---

一个系统就是一个算例：母线上的设备、设备之间的网络、参考值、仿真设置和输出信号。系统写成 SPICE 网表（`.cir`）：工作区中的每个 `.cir` 文件都是一个系统，无需 Python 代码，也无需注册。`NetlistSystem` 由网表构建网络、设备、参考值、事件和输出信号。

示例为 SMIB 算例 `my_smib.cir`：`GFM_A_C_L` 经电网支路 $R_g+jL_g$ 接入无穷大母线，无穷大母线发生电压跌落。PCC 没有电容，由 RLGrid 精确消去（{ref}`guide-reduction`）。

:::{figure} ../figures/smib-gfm-a-c-l-circuit.svg
:alt: SMIB 算例的电路

换流器在 PCC 处注入电流，PCC 经电网支路 $R_g+jL_g$ 与无穷大母线相连。
:::

<video src="../figures/tutorial-netlist.mp4" poster="../figures/tutorial-netlist-poster.png" controls playsinline width="100%"></video>

视频：编写网表，步骤 1 至 4（1 分 26 秒）。英文讲解，中英双语字幕。

(guide-n-file)=
## 步骤 1：文件与标题

在工作区中创建 `my_smib.cir`。在 VS Code 中，拓扑工具栏的 {kbd}`New netlist` 按钮（或资源管理器右键菜单中的 *GridScope: New Netlist System*）可生成模板。第一行始终是标题，显示在系统下拉列表中；文件名是系统的标识。以 `*` 开头的行是注释。

```{code} spice
:caption: my_smib.cir：标题
SMIB · GFM_A_C_L (netlist)
* GFM_A_C_L on an infinite bus through the grid branch Rg + jLg.
```

(guide-n-params)=
## 步骤 2：系统基值与参数

`.options` 设置系统基值：功率 `sbase`（VA）、线电压 `vbase`（V）、频率 `freq`（Hz）；使用 `units=pu` 时，所有 R、L、C 值都是该基值下的标幺值（L 和 C 分别为电抗和电纳）。`.param` 定义命名参数，它们会出现在 VS Code 的参数编辑器中；修改后，所有用到它们的 `{...}` 表达式都会重新计算。以 `+` 开头的行是上一张卡的续行。

```{code} spice
:caption: my_smib.cir：基值与参数
.options sbase=8100 freq=50 units=pu
.param SCR=2 rho=0.1 faultVoltage=0.5
+ faultStart_s=0.2 faultComplete_s=0.201 recoveryStart_s=1 recoveryComplete_s=1.001
```

(guide-n-devices)=
## 步骤 3：设备

`Xname n+ 0 Model par=value ...` 在母线 `n+` 与地之间放置一个设备。`Model` 是 `codesimpy.components` 中的类（`GFM_A_C_L`、`GFL_C_F_L`、`GFM_A_C_LC`、`SG`、`Infbus` 等），或你自己的 `@device` 类（{ref}`guide-n-reference`）。其后依次为：

- 设备参数：设备 `p` 中的任意条目（此处为 `Lf`、`Rv` 等）；省略的参数取设备默认值；
- 参考值：设备 `uref` 中的每一项，不带索引后缀（写 `Pref`，而不是 `Pref_xvsg`）。参考值必须给出。

设备索引是其名称的小写形式，因此该换流器的状态为 `delta_xvsg`、`theta_xvsg` 等。

```{code} spice
:caption: my_smib.cir：换流器
* Converter at the PCC (no capacitor: the PCC is reduced exactly).
Xvsg pcc 0 GFM_A_C_L Lf=0.07 Rv=0.05 Lv=0.01 Imax=1.5 Kp=0.05 Kp_cc=20 Ki_cc=5
+ Pref=1 Vref=1.1 wref=1
```

一条母线最多接一个电压端口设备（`Infbus`、`GFM_A_C_LC`，或会转换为 `Capacitor` 的 `C` 卡），电流端口设备的数量不限（{ref}`guide-concepts`）。

(guide-n-network)=
## 步骤 4：网络

支路是两条母线之间的串联 R、L 卡。`Lname n1 n2 L R=r` 表示一条串联 RL 支路；同一对节点上单独的 `R` 卡和 `L` 卡也会合并为一条支路。使用表达式可以让支路随参数变化：记 $\rho=R/X$ ，

$$
L_g=\frac{1}{\mathrm{SCR}\,\sqrt{1+\rho^2}},\qquad R_g=\rho\,L_g\qquad\text{(pu)}
$$

```{code} spice
:caption: my_smib.cir：电网支路
* Grid branch: one card for the series R and L.
Lgrid pcc inf {1/(SCR*sqrt(1+rho^2))} R={rho/(SCR*sqrt(1+rho^2))}
```

允许 `L = 0`（纯电阻支路），但两端母线都有电压设备的支路除外。没有电压设备的母线（如此处的 `pcc`）会从模型中精确消去（{ref}`guide-reduction`）；`V(pcc)`、`P(pcc)` 和支路电流仍可作为信号使用。

(guide-n-references)=
## 步骤 5：随时间变化的参考值

<video src="../figures/tutorial-events.mp4" poster="../figures/tutorial-events-poster.png" controls playsinline width="100%"></video>

视频：事件与仿真设置，步骤 5 至 7（50 秒）。英文讲解，中英双语字幕。

任何参考值都可以是分段线性波形 `PWL(t1 v1 t2 v2 ...)`，时间单位为秒。无穷大母线的幅值 `Aref` 在 `faultStart_s` 与 `faultComplete_s` 之间线性降至 `faultVoltage`，在 `recoveryStart_s` 与 `recoveryComplete_s` 之间恢复。PWL 的时间会自动成为求解器断点。

```{code} spice
:caption: my_smib.cir：无穷大母线
* Infinite bus with a voltage dip from faultStart_s to recoveryStart_s.
Xgrid inf 0 Infbus
+ Aref=PWL(0 1 {faultStart_s} 1 {faultComplete_s} {faultVoltage} {recoveryStart_s} {faultVoltage} {recoveryComplete_s} 1)
```

(guide-n-tran)=
## 步骤 6：仿真设置

`.tran tstep tstop [0 [tmax]]` 设置输出步长、结束时间以及可选的求解器最大步长。`.options reltol= abstol= method=` 设置求解器。换流器模型是刚性的（电流环快、滤波电容小），因此通常选用带符号雅可比矩阵的 `radau`；此时最大步长可以取得较大（10 ms），因为精度由误差容限而非步长上限保证。每次会话中首次运行某个模型之前，模型及其雅可比矩阵会由 Numba 编译为机器码（需要几秒）。使用 `radau` 且参考值为 PWL 或常数时，整个积分过程也以编译方式运行，比通过 SciPy `solve_ivp` 的其他方法快数倍。

```{code} spice
:caption: my_smib.cir：仿真
.tran 0.1m 2 0 10m
.options method=radau reltol=1e-4 abstol=1e-6
```

(guide-n-signals)=
## 步骤 7：输出信号

所有带电压设备的母线的电压、角度和功率，以及各设备定义的信号（[元件步骤 7](#guide-c-signals)）始终会输出。`.probe` 用于添加自定义信号，写成 `name=par('expr')` 或 `vm(pcc)` 这样的普通函数。表达式可使用 `V(n)`、`VM(n)`、`VP(n)`、`P(n)`、`Q(n)`、`I(branch)`、`IM(branch)`、设备状态 `@xname[state]` 和 `time`。

```{code} spice
:caption: my_smib.cir：探针
.probe tran delta=par('@xvsg[delta]') Ppcc=par('P(pcc)') Vpcc=vm(pcc)
.end
```

(guide-n-event)=
## 步骤 8：由事件清除故障（可选）

除了固定的恢复时间，还可以在换流器角度 $\delta$ 到达 $\delta_{clear}$ 时清除故障。`.meas tran name WHEN expr=value CROSS=1 FROM=t` 定义该事件：`FROM` 之后的第一次穿越。花括号中的事件名即检测到的时刻（触发前为 `inf`），可用作 PWL 的时间；尚未到达的折点被忽略，因此波形会一直保持到事件发生。

$$
h(\bm x)=\sin\frac{\delta-\delta_{clear}}{2}=0
$$

```{code} spice
:caption: my_smib.cir：按角度清除（取代 recoveryStart_s）
.param clearAngle={-pi/3} minimumFault=0.5
Xgrid inf 0 Infbus
+ Aref=PWL(0 1 {faultStart_s} 1 {faultComplete_s} {faultVoltage} {clear} {faultVoltage} {clear+1m} 1)
.meas tran clear WHEN sin((@xvsg[delta]-clearAngle)/2)=0 CROSS=1 FROM={faultStart_s+minimumFault}
```

::::{dropdown} 完整文件：my_smib.cir
```{code} spice
:caption: my_smib.cir
SMIB · GFM_A_C_L (netlist)
* GFM_A_C_L on an infinite bus through the grid branch Rg + jLg, with time-based
* clearing; the example of docs/guide-netlist.md.
.options sbase=8100 freq=50 units=pu method=radau reltol=1e-4 abstol=1e-6 residualtol=1e-4
.param SCR=2 rho=0.1 faultVoltage=0.5
+ faultStart_s=0.2 faultComplete_s=0.201 recoveryStart_s=1 recoveryComplete_s=1.001

* Converter at the PCC (no capacitor: the PCC is reduced exactly).
Xvsg pcc 0 GFM_A_C_L Lf=0.07 Rv=0.05 Lv=0.01 Imax=1.5 Kp=0.05 Kp_cc=20 Ki_cc=5
+ Pref=1 Vref=1.1 wref=1

* Grid branch: one card for the series R and L.
Lgrid pcc inf {1/(SCR*sqrt(1+rho^2))} R={rho/(SCR*sqrt(1+rho^2))}

* Infinite bus with a voltage dip from faultStart_s to recoveryStart_s.
Xgrid inf 0 Infbus
+ Aref=PWL(0 1 {faultStart_s} 1 {faultComplete_s} {faultVoltage} {recoveryStart_s} {faultVoltage} {recoveryComplete_s} 1)

.tran 0.1m 2 0 10m
.probe tran delta=par('@xvsg[delta]') Ppcc=par('P(pcc)') Vpcc=vm(pcc)
.end
```
::::

将文件保存在工作区中即可运行。内置网表位于 `codesimpy/systems/`，成为与文件同名的系统；[CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L.cir](../../systems/CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L.cir) 是一个更大的示例，[IEEE1547_NL__GFM_A_C_LC.cir](../../systems/IEEE1547_NL__GFM_A_C_LC.cir) 则加入了合规性测试卡。
