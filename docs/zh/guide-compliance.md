---
title: 合规性测试
label: guide-compliance
---

CodeSim 可以对设备模型进行并网标准规定的型式试验。在网表中用两种卡指定标准、被测设备和测试项目，CodeSim 即可生成测试算例、逐个仿真，并判定每个算例是否通过。

<video src="../figures/tutorial-compliance.mp4" poster="../figures/tutorial-compliance-poster.png" controls playsinline width="100%"></video>

视频：测试换流器，查明未通过的原因，修改后重新测试（1 分 8 秒）。英文讲解，中英双语字幕。

:::{list-table}
:header-rows: 1

* - 标准
  - 卡中的名称
  - 适用设备
  - `category=`
* - IEEE Std 1547.1-2020
  - `ieee1547.1` 或 `ieee1547.1-2020`
  - 分布式电源（DER）
  - `I`、`II`、`III`（必填）
* - IEEE Std 2800.2-2026
  - `ieee2800.2` 或 `ieee2800.2-2026`
  - 逆变器型电源（IBR）单元
  - `NOAUX`（默认）；若穿越能力受辅助设备限制，则为 `AUX`
* - 欧盟法规 2016/631（RfG），采用瑞典 EIFS 2018:2 的参数
  - `rfg` 或 `rfg2016`
  - 同步发电模块
  - `SPGM-B`、`SPGM-C`、`SPGM-D`（必填）
:::

:::{note}
测试结果来自三相平衡模型的仿真，可用于开发设备并尽早发现问题，但不等同于认证。未覆盖的内容见[适用范围](#guide-ct-limits)。
:::

(guide-ct-netlist)=
## 设置网表

以下是内置示例 [IEEE1547_NL__GFM_A_C_LC.cir](../../systems/IEEE1547_NL__GFM_A_C_LC.cir) 的测试设置：

```spice
.param SCR=5 rho=0.25 Pset=1 Vref=1.1

* Device under test
Xeut pcc 0 GFM_A_C_LC Pref={Pset} Vref={Vref} wref=1 Imax=1.4

* Grid, used as the test source
Lgrid pcc grid {1/(SCR*sqrt(1+rho^2))} R={rho/(SCR*sqrt(1+rho^2))}
Xgrid grid 0 Infbus Aref=1

.compliance ieee1547.1-2020 eut=Xeut terminal=pcc category=II normal=B source=Xgrid
+ Srated=5meg Prated=1 Pmin=0.2 Imax=1.5
.ctest lvrt power=1,0.3
.ctest hvrt profile=separate power=1
.ctest pcrt
```

- `.compliance` 只能出现一次，给出标准、被测设备及其额定值。
- 每张 `.ctest` 卡选择一项测试。没有 `.ctest` 卡时，运行该标准中适用于该类别的全部测试。
- 普通仿真会忽略这两种卡。

测试电源用于设定电压、频率和相角，有两种方式：

- **自动生成的电源**：不写 `source=`。CodeSim 将理想电源经阻抗接到 `terminal`，阻抗由 `scr` 和 `xr` 确定；`scr` 有多个值时，每个算例对每个值各运行一次。此时网表中不应再包含电网。
- **使用自己的电网**：用 `source=Xgrid` 指定网表中的一个 `Infbus`。CodeSim 替换它的电压、频率和相位参考值，网络的其余部分保持不变，也不使用 `scr` 和 `xr`。

(guide-ct-params)=
### 连接设定值

测试还会改变设备的设定值，例如有功功率。这通过一组含义固定的 `.param` 名称实现，需要由你将其连接到设备的参数或参考值（如上面的 `Pref={Pset}`）。CodeSim 只会设置网表中已声明的名称。若缺少某项测试所需的名称，该测试会列为**未实现**，而不是未通过。

:::{list-table}
:header-rows: 1

* - `.param` 名称
  - 含义
  - 需要它的测试
* - `Pset`
  - 有功功率，标幺值
  - `wattvar`、`qcap`、`pstep`、`lfsmo`、`lfsmu`、`fsm`、`pramp`、`pod`；其他测试用它设置功率水平
* - `Qset`
  - 无功功率，标幺值，注入为正
  - `q`、`qcap`、`qstep`
* - `PFset`
  - 功率因数，吸收无功时为负
  - `pf`；`smallstep` 可选
* - `Plimit`
  - 有功功率限值，标幺值
  - `limitp`
* - `vvOn`、`vvVref`、`vvV1`…`vvV4`、`vvQ1`…`vvQ4`；`vvTr`
  - volt-var：开关、曲线；响应时间
  - `voltvar`、`voltvar_vref`（还需要 `vvVrefOn`、`vvTref`）
* - `vwOn`、`vwV1`、`vwP1`、`vwV2`、`vwP2`；`vwTr`
  - volt-watt：开关、曲线；响应时间
  - `voltwatt`
* - `wvOn`、`wvP1`…`wvP3`、`wvQ1`…`wvQ3`
  - watt-var：开关、曲线
  - `wattvar`
* - `fwOn`、`fwDbOF`、`fwKOF`、`fwDbUF`、`fwKUF`；`fwTr`
  - 频率下垂：开关，高于和低于额定频率时的死区（Hz）与下垂系数（标幺值）；响应时间
  - `freqwatt_over`、`freqwatt_under`
* - `fDb`、`fDroop`、`fRange`
  - 调速器：死区（Hz）、下垂系数（标幺值）、调节范围（标幺值）
  - `lfsmo`、`lfsmu`、`fsm`
* - `Vset`、`Kpss`
  - 电压设定值；电力系统稳定器（PSS）增益
  - `avrstep`；`pod` 中不带 PSS 的算例（可选）
:::

`wattvar`、`qcap`、`qstep`、`pstep`、`pramp`、`pod` 和 `avrstep` 会在运行过程中改变设定值。只有当该名称驱动的是设备的**参考值**而不是参数时，才能这样做。

(guide-ct-run)=
## 运行测试

**在 VS Code 中**：加载系统，打开 **Signals**，选择 **Compliance** 选项卡。其中列出已生成的算例和未实现的测试。

- **Run all** 或 **Run selected** 开始运行；**Stop** 停止运行，并保留已完成的算例。
- 选中一个算例，可查看测试信号、各项判据的测量值与限值，以及 $|v|$ 、 $P$ 、 $Q$ 和 $|i|$ 的波形。
- 修改测试卡并保存网表后，算例会自动更新；也可以点击 **Refresh**。

**在 Python 中**：

```python
from codesimpy.core import Compliance
from codesimpy.systems import IEEE1547_NL__GFM_A_C_LC

compliance = Compliance(IEEE1547_NL__GFM_A_C_LC)
plan = compliance.plan()
print([case["id"] for case in plan["cases"]])
print(plan["notImplemented"])

cases = [case for case in plan["cases"] if case["test"] in ("lvrt", "pcrt")]
results = compliance.run(cases)          # 不带参数时运行全部算例
for result in results:
    print(result["case"], "passed" if result["passed"] else "failed")

compliance.report(results, "reports")    # 写出 .json 和 .csv 文件
```

`Compliance(system, {"SCR": 3})` 可用其他 `.param` 值运行测试。对于自己的 `.cir` 文件，请按[在 Python 中运行](#guide-run-python)所述加载系统类。

内置示例：IEEE 1547.1 对应 `IEEE1547_NL__GFM_A_C_LC`、`IEEE1547_NL__GFM_D_L_L` 和 `IEEE1547_NL__GFL_C_F_L`，RfG 对应 `RFG_NL__SG_TG_PSS`。RfG 的 `lfrt` 和 `hfrt` 各需仿真 30 分钟的过程，建议先选择个别算例运行。

(guide-ct-tests)=
## 测试项目

### IEEE Std 1547.1-2020

:::{list-table}
:header-rows: 1

* - 测试
  - 条款
  - 内容
* - `lvrt`、`hvrt`
  - 5.4.4、5.4.7
  - 低电压和高电压穿越，采用相应类别的表格
* - `pcrt`
  - 5.5.6
  - +20° 和 −20° 的相角跳变
* - `lfrt`、`hfrt`
  - 5.5.3、5.5.4
  - 低频和高频穿越
* - `rocof`
  - 5.5.5
  - 频率斜坡，类别 I、II、III 分别为 0.5、2、3 Hz/s
* - `limitp`
  - 5.13
  - 有功功率限值为 66 %、33 % 和 0 %
* - `pf`、`q`
  - 5.14.3、5.14.8
  - 恒功率因数、恒无功功率
* - `voltvar`、`voltvar_vref`
  - 5.14.4、5.14.5
  - volt-var；参考电压自动调整的 volt-var
* - `wattvar`、`voltwatt`
  - 5.14.7、5.14.9
  - watt-var、volt-watt
* - `freqwatt_over`、`freqwatt_under`
  - 5.15.2、5.15.3
  - 高于和低于额定频率时的频率下垂
:::

标准中的频率值针对 60 Hz，会按网表的频率换算。

### IEEE Std 2800.2-2026

:::{list-table}
:header-rows: 1

* - 测试
  - 条款
  - 内容
* - `lvrt`、`hvrt`
  - 5.11.3
  - 对表 18 的每个电压水平各运行一次；`hvrt` 只在最大的 `scr` 下运行
* - `consecutive`
  - 5.11.8
  - 相隔 20 个周波的两次电压跌落
* - `pcrt`
  - 5.11.7
  - +25° 和 −25° 的相角跳变
* - `smallstep`
  - 5.11.6
  - ±5 % 的电压阶跃
* - `qcap`、`qstep`
  - 5.6、5.7
  - 无功功率能力；无功功率阶跃
* - `pstep`
  - 5.8
  - 有功功率从 100 % 逐级降至 20 %
* - `fstep`、`pfr`
  - 5.9
  - 频率响应：±0.3 Hz 阶跃；5 Hz/s 斜坡
* - `lfrt`、`hfrt`
  - 5.13
  - 低频和高频穿越，持续 10 分钟
:::

### RfG

:::{list-table}
:header-rows: 1

* - 测试
  - 条款
  - 类型
  - 内容
* - `frt`
  - 14(3)、16(3)
  - B、C、D
  - 沿电压下限曲线的故障穿越
* - `recovery`
  - 17(3)
  - B、C、D
  - 0.1 s 故障后的有功功率恢复
* - `lfsmo`、`lfsmu`
  - 13(2)、15(2)(c)
  - `lfsmo`：B、C、D；`lfsmu`：C、D
  - 有限频率敏感模式，过频和欠频
* - `fsm`
  - 15(2)(d)
  - C、D
  - 频率敏感模式
* - `pramp`
  - 15(2)(a)
  - C、D
  - 有功功率设定值从 100 % 降至 50 %
* - `pod`
  - 19(2)(b)(v)
  - D
  - 功率振荡阻尼，带 PSS 和不带 PSS
* - `avrstep`
  - 17(2)(b)
  - B、C、D
  - 电压设定值阶跃；只有使用自动生成的电源时才是空载
* - `rocof`
  - 13(1)(b)
  - B、C、D
  - 2 Hz/s 的频率斜坡
* - `lfrt`、`hfrt`
  - 13(1)(a)
  - B、C、D
  - 在 47.5 Hz 和 51.5 Hz 下各运行 30 分钟
* - `vrange`
  - 16(2)(a)
  - D
  - 1.10 pu，持续 60 s
:::

(guide-ct-criteria)=
## 如何判定

判据采用端子处 $|v|$ 、 $P$ 、 $Q$ 和 $|i|$ 的单周波平均值，以 `Srated` 为基值。所有判据都通过，算例才算通过。求解器失败或提前停止时，算例判为未通过。

:::{list-table}
:header-rows: 1

* - 判据
  - 通过条件
* - no trip（未跳闸）
  - 设备的跳闸信号始终不超过 0.5。没有该信号时， $|i|$ 高于 `itrip` 的持续时间不得达到 `ttrip`；对于 IEEE 1547.1，端子频率也不得达到 IEEE 1547-2018 表 18 的默认跳闸设置（频率类测试除外）
* - current kept（保持电流）
  - 在标准要求强制运行的阶段， $|i|$ 不低于扰动前的 80 %
* - momentary cessation（暂时停止）
  - 在标准要求停止输出的阶段， $|i|$ 不超过 0.1 pu
* - restore output（恢复输出）
  - 有功电流在 0.4 s 内恢复到 80 %（IEEE 1547.1），或在 5 s 内恢复到 95 %（RfG `recovery`）
* - current restored（电流恢复）
  - 相角跳变后， $|i|$ 在 0.5 s 内恢复到扰动前有功电流的 80 %（IEEE 1547.1）
* - steady state、limit（稳态、限值）
  - 每一步结束时，输出位于预期曲线上或低于限值，容差为测量精度的 1.5 倍
* - response time、initial delay（响应时间、初始延迟）
  - 输出在允许时间内完成变化量的 90 %（响应）或 10 %（延迟）
* - returns to operating point（回到工作点）
  - 结束时与初始值相比， $P$ 相差不超过 0.05 pu， $|v|$ 相差不超过 0.02 pu（IEEE 2800.2、RfG）
* - positively damped（正阻尼）
  - $|i|$ 的振荡低于 0.02 pu， $P$ 的振荡低于 0.05 pu；电压跌落期间也可以是正在衰减（IEEE 2800.2、RfG）
:::

最后两项判据及其阈值由 CodeSim 选定，并非标准规定。`voltvar_vref` 和 `avrstep` 另有各自的判据，随结果一起显示。

(guide-ct-reference)=
## 设置项

### `.compliance`

:::{list-table}
:header-rows: 1

* - 键
  - 含义
  - 默认值
* - `eut`
  - 被测设备的 `X` 卡
  - 必填
* - `terminal`
  - 测试和测量所在的节点
  - 必填
* - `category`
  - 见第一个表
  - 见第一个表
* - `normal`
  - 正常性能类别 `A` 或 `B`（IEEE 1547.1）
  - `B`
* - `Srated`
  - 额定视在功率，VA；以下标幺值的基值
  - `sbase`
* - `Prated`、`Pmin`
  - 额定和最小有功功率，标幺值
  - 1、0.2
* - `Qinj`、`Qabs`
  - 注入和吸收无功功率的能力，标幺值
  - 0.44、0.44
* - `Imax`
  - 最大电流，标幺值
  - 1.5
* - `source`
  - 用作测试电源的 `Infbus`
  - 自动生成电源
* - `scr`、`xr`
  - 自动生成电源的短路比（可为列表，如 `3,20`）和 X/R
  - 3、3
* - `itrip`、`ttrip`
  - 判定设备跳闸的电流（标幺值）和持续时间（s）
  - `Imax`、0
* - `trip`
  - 用作跳闸信号的设备输出信号
  - `trip`
:::

### `.ctest`

:::{list-table}
:header-rows: 1

* - 键
  - 含义
  - 默认值
* - `power`
  - 有功功率水平，以 `Prated` 为基值
  - 由测试决定
* - `conditions`
  - 穿越表格中的行，例如 `B,C,D`（IEEE 1547.1）或 `0,25,50`（IEEE 2800.2）
  - 由类别决定
* - `profile`
  - `staircase`：所有条件在一次运行中依次施加；`separate`：每个条件单独运行
  - IEEE 1547.1 为 `staircase`，其他为 `separate`
* - `repeat`
  - 一次运行中阶梯序列或频率斜坡的重复次数
  - 1
* - `hold`
  - 每一步的持续时间，或电压扰动之后的持续时间（s）；用于缩短较长的测试
  - 由测试决定
* - `model`
  - `emt` 或 `rms`
  - 多数慢速测试为 `rms`，其余为 `emt`
* - `char`
  - `voltvar`、`voltwatt`、`wattvar`、`freqwatt_*` 的特性曲线编号
  - 全部
* - `vref`、`tref`
  - `voltvar` 的参考电压（标幺值）；`voltvar_vref` 的时间常数（s）
  - 1、1.05、0.95；300、5000
* - `pf`、`q`、`limit`
  - 分别为 `pf` 和 `smallstep`、`q`、`limitp` 的设定值
  - 由标准决定
:::

(guide-ct-limits)=
## 适用范围

- 网络模型是三相平衡的，因此只运行平衡测试，不包括相间故障等不对称故障。
- 部分等待时间默认比标准短：例如电压扰动之后，额定电压只保持 2 s，而不是 120 s（IEEE 1547.1）。可用 `hold` 修改。
- IEEE 1547.1：不包括跳闸测试，以及谐波、孤岛等需要硬件的测试。
- IEEE 2800.2：不包括故障期间的电流注入（5.11.5）、电能质量（5.14）、保护（5.15）、场站控制器（5.17）和频率扫描（5.18）。
- RfG：只支持同步发电模块。不包括无功功率能力、孤岛运行、带厂用电运行、黑启动、频率恢复和 PSS 的频率范围。
- 对三个标准，容差带采用的测量精度均为：电压 1 %，频率 10 mHz， $P$ 和 $Q$ 5 %，时间 1 %。
