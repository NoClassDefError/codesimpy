---
title: 网表参考
label: guide-n-reference
---

## 标准 SPICE

`*` 注释行，`;` 和 ` $ ` 行内注释，`+` 续行；卡、名称、节点和参数不区分大小写；地为 `0`（`gnd`）；支持后缀 `f p n u m k meg g t`，其后的单位字母被忽略。与所有 SPICE 一样，单独的 `F` 后缀表示 *femto*：应写 `0.13u` 或 `0.13uF`，切勿写 `1.3e-7F`。表达式写在 `{...}` 或 `'...'` 中。

:::{list-table}
:header-rows: 1

* - 卡
  - 含义
* - `Rname n1 n2 value`, `Lname n1 n2 value`
  - 串联支路（Ω、H，使用 `units=pu` 时为标幺值）。同一对节点上的一个 R 和一个 L 组成一条 RL 支路。允许 `L = 0`，但两端母线都有电压设备的支路除外。
* - `Lname n1 n2 value R=r`, `Rname n1 n2 value L=l`
  - 每张卡表示一条串联 RL 支路（HSPICE 风格）；同一对母线之间的多张此类卡为并联支路。
* - `Cname n 0 value`
  - 对地电容（F）；成为该母线的 `Capacitor` 电压端口。
* - `Xname n+ 0 Model par=val ...`
  - 母线 `n+` 与地之间的设备。`Model` 是 `codesimpy.components` 中的类、`@device` 类，或带点号的 `module.Class`。参数包括 `Sb`、`Vb`（默认为系统基值）、设备 `p` 中的任意条目，以及所有参考值（不带索引后缀的 `uref` 名称，必须给出）。参考值可以是 `PWL(t1 v1 t2 v2 ...)`。
* - `.param name=value ...`
  - 参数，可在前端修改。
* - `.include file`, `.end`, `.title`
  - 插入网表文本；网表结束；标题。
* - `.tran tstep tstop [tstart [tmax]]`
  - 输出步长、结束时间和求解器最大步长（`tstart` 必须为 0）。
* - `.options reltol= abstol= method=`
  - 求解器容差和方法（`dop853`、`rk45`、`radau`、`bdf`/`gear` 等）。
* - `.meas tran name WHEN expr=value RISE=1|FALL=1|CROSS=1 [FROM=t]`
  - 由状态触发的事件，在 `FROM` 之后的第一次穿越时检测到。
* - `.probe tran name=par('expr') ...`
  - 附加输出信号，显示在前端。
* - `.compliance standard eut=Xname terminal=node category=I|II|III [key=value ...]`
  - 合规性型式试验（IEEE 1547.1-2020）：被测设备、其端子与额定值，以及测试电源的强度。在信号面板的 *Compliance* 选项卡中运行；参见 `COMPLIANCE_PLAN.md` 以及示例 `IEEE1547_NL__GFM_A_C_LC`、`IEEE1547_NL__GFM_D_L_L`、`IEEE1547_NL__GFL_C_F_L`。
* - `.ctest test [key=value ...]`
  - 单项合规性测试（`lvrt`、`hvrt`、`pcrt`、`lfrt`、`hfrt`、`rocof`、`limitp`、`pf`、`voltvar`、`voltvar_vref`、`wattvar`、`q`、`voltwatt`、`freqwatt_over`、`freqwatt_under`）；没有 `.ctest` 卡时运行全部测试。
:::

`.meas` 和 `.probe` 表达式中可使用：`V(n)`（α 轴瞬时值）、`V(n1,n2)`、`VM(n)`、`VM(n1,n2)`、`VP(n)`（rad，相对于参考母线）、`I(Rname|Lname)`、`IM(...)`、设备状态 `@xname[state]` 和 `time`。

## LTspice 兼容性

为 LTspice（以及 HSPICE/ngspice）编写的网表，只要电路由 R、L、C 和 X 卡组成即可加载：

:::{list-table}
:header-rows: 1

* - 卡或语法
  - 含义
* - `+ - * / %`, `**` and `^`, `== != < > <= >=`, `& | !` (`&& ||`), `c ? a : b`
  - 表达式运算符，优先级从低到高为：`?:`、逻辑、比较、`+ -`、`* / %`、一元运算、幂。`^` 表示 **幂**（HSPICE/ngspice；LTspice 将其解释为异或，异或请写 `xor(a, b)`）。大于 0.5 的值为真；比较和逻辑运算的结果为 1 或 0。
* - `if limit table u uramp sgn floor ceil int round mod pwr pwrs cbrt ln asin acos sinh cosh tanh buf inv xor`
  - LTspice 函数，此外还有 `sqrt exp log log10 sin cos tan atan atan2 abs min max pow hypot wrap`；常数 `pi boltz echarge planck kelvin gmin`。数字可用后缀代替小数点（`6k34` = 6340）。
* - 任意顺序的 `.param`
  - 参数值可以引用后文才定义的参数。
* - `.func name(a, b) {expr}`
  - 由其自变量、`.param` 值和其他函数构成的函数。它不能直接读取信号，信号需作为自变量传入：`par('pw(V(a), I(R1))')`。
* - `.model name Model(par=val ...)`, `.model name ako:other (par=val ...)`
  - 带默认参数（和参考值）的设备模型；`X` 卡可像设备类一样引用它，并可覆盖任何值。
* - `.subckt name pin ... [params: a=1 ...]` ... `.ends`
  - 由 R、L、C、X、`.param`（局部默认值）和 `.model` 卡组成的子电路。`Xname node ... name a=2` 将其实例化；其元件和内部节点命名为 `xname:inner`（`V(x1:mid)`、`@x1:xgfm[delta]`），`0` 和 `.global` 节点为共用节点。子电路可以嵌套。
* - `.lib file section`, `.lib file`, `.lib section` ... `.endl`
  - 读取库文件中的 `.model`、`.subckt`、`.param` 和 `.func` 卡（某一节或整个文件）。
* - `.meas [tran] name FIND\|DERIV expr AT=t`, `... WHEN expr=value [TD=t] [RISE\|FALL\|CROSS=n\|LAST]`
  - 运行后计算：某一时刻或某次穿越处的值（或导数）。
* - `.meas name AVG\|MAX\|MIN\|PP\|RMS\|INTEG expr [FROM=t] [TO=t]`
  - 运行后计算：某一时间窗内的统计量（默认为整个仿真过程）。
* - `.meas name TRIG expr=value ... TARG expr=value ...`, `.meas name PARAM expr`
  - 运行后计算：两次穿越之间的时间；由先前测量结果和参数构成的表达式。
:::

运行后的测量结果在 `simulate` 之后位于 `result["measurements"]` 中，并显示在 VS Code 输出通道中（`[meas] name = value`）；无法计算的测量值为 `nan`（`FAILED`），并给出警告。*不带* `FIND` 的 `.meas ... WHEN` 仍是[步骤 8](#guide-n-event) 中由状态触发的事件，其时刻也会作为测量结果给出。

CodeSim 不支持的卡会被 **跳过，并给出警告**，显示在 VS Code 中：`.ac .dc .noise .tf .four .op .step .temp .wave .backanno .net .fra .ic .nodeset .savestate .loadstate .savebias .text .machine`、`.meas ac|dc|noise`、`.tran` 修饰符（`startup`、`steady` 等）以及未知的 `.options`。R、L、C 和 X 以外的元件（D、Q、M、J、K、E、F、G、H、B、S、W、T、O、U、A、Z、V、I）会在所在行报错，`Rser=`、`Rpar=`、`Cpar=` 等 R/L/C 实例参数同样如此。

## CodeSim 扩展语法

:::{list-table}
:header-rows: 1

* - 扩展
  - 含义
* - `.options sbase= vbase= freq= residualtol= units=si|pu`
  - 系统基值（VA、线电压 V、Hz）、初始化容差，以及 R/L/C 值的单位。`units=pu`：数值为系统基值下的标幺值（L 和 C 分别为电抗和电纳），因此标幺值数据表可以直接粘贴使用。
* - `.options rmsmethod= rmsreltol= rmsabstol= rmsmaxstep=`
  - RMS 仿真的求解器（`rmsmethod` 的可选名称与 `method` 相同；`rmsmaxstep` 单位为 s；默认值为 `rk45`、1e-7、1e-9、10 ms）。EMT 设置对其无效。若慢变状态是刚性的（例如快速励磁），请使用 `lsoda`。
* - `.hdl file.py`
  - 导入 Python 文件，使其中的 `@device` 类可用作 `X` 模型。
* - `.meas` 卡的 `{name}`
  - 检测到的事件时刻（触发前为 `inf`），可用作 PWL 的时间：尚未到达的折点被忽略，因此波形会一直保持到事件发生。
* - `P(n)`, `Q(n)`, `wrap(x)`
  - 母线注入的有功/无功功率；回绕到 (-π, π] 的角度。
:::

一条母线最多接一个电压端口设备（`C` 也算一个），电流端口设备的数量不限。没有电压端口的母线会被精确消去（{ref}`guide-reduction`）；`V(n)`、`P(n)` 和 `I(...)` 对其仍然有效。错误信息会给出文件名和行号。

(guide-reduction)=
## 没有电压端口的母线

相互连接且没有电压设备的母线（无论有无电流设备）组成一个簇。`RLGrid.localDAEreduction` 将该簇写成 DAE $\bm E\,\dot{\bm x}=\bm f(\bm x,\bm y)$ ， $\bm 0=\bm g(\bm x,\bm y)$ ：状态 $\bm x$ 是设备状态和支路电流， $\bm y$ 是母线电压， $\bm g$ 是簇内各母线的 KCL。它对不含 $\bm y$ 的 KCL 组合求导，由结果解出 $\bm y$ ，并为每个这样的组合消去一个支路电流。该化简是精确的；若方程对 $\bm y$ 不是线性的（例如 `GFL_C_F_L`，其 PLL 和 LVRT 非线性地依赖于端电压，此时应在其母线上加一个 `C`），或某个电流设备没有通向电压源的支路，则会报错。每条被化简的母线都会给出警告（系统编译时显示在 VS Code 中），并列出被消去的状态。
