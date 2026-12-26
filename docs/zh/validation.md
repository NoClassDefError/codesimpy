---
title: 与 Simscape Electrical 的对比验证
---

CodeSim 的结果与一个独立的 EMT 工具进行了对比：**Simscape Electrical, Specialized Power Systems（SPS），MATLAB R2024b**。每个算例都由 CodeSim 系统构建等效的 SPS 模型，并对二者施加相同的扰动进行仿真。

(zh-val-smib-gfm-a-c-l)=
## SMIB · GFM_A_C_L

算例为 `tests/simulink/SMIB_NL__GFM_A_C_L.cir`，与对应的 SPS 模型放在一起（即[指南](#zh-guide-netlist)中的示例）：不带 PCC 电容的 `GFM_A_C_L` 换流器经电网支路 $R_g + jX_g$ 接入无穷大母线，SCR = 2， $R/X = 0.1$ 。0.2 s 至 1.0 s 期间电网电压跌落到 0.5 pu（斜坡 1 ms）。

### SPS 模型

`tests/simulink/build_smib_gfm_a_c_l.m` 以编程方式构建 `SMIB_GFM_A_C_L_SPS.slx`。模型本身不含任何数值：所有数值都来自结构体 `smib`，由 `compare_smib_gfm_a_c_l.py` 从 CodeSim 系统导出。

* **电路（SPS，物理单位）**：换流器为平均值模型，由三个中性点接地的 Controlled Voltage Source 构成。它依次经过 $L_f$ 、PCC 处的 Three-Phase V-I Measurement 和 Three-Phase Series RLC Branch（ $R_g$ ， $L_g$ ），连接到表示无穷大母线的三个 Controlled Voltage Source。powergui 采用连续模式，从已初始化电源的交流稳态开始。
* **无穷大母线**：与 codesimpy 的 `Infbus` 相同： $\theta = \theta_0 + \omega_b w_0 t$ ， $\dot A = \omega_b k_A (A_{ref}(t) - A)$ ， $\bm v = A\,[\cos\theta, \sin\theta]$ 。 $A_{ref}$ 为网表中的 PWL。
* **控制**：在 MATLAB Function 模块中逐项实现 `GFM_A_C_L` 的方程（[元件参考](./components.md)）。其输入为测得的 PCC 电压和电流，采用标幺值，位于换流器的 $dq$ 坐标系 $\theta$ 中。状态 $i_{ref}$ 、 $x_{cc}$ 、 $\delta$ 和 $\theta$ 为 Simulink 积分器。滤波电流 $i_L$ 是物理电感 $L_f$ 的电流。
* **换流器电压**：CodeSim 在 $dq$ 坐标系中将滤波器写为 $L_f\,\dot{\bm i}_L = \bm v_{ctrl} - \bm v_{PCC}/2$ ，即理想解耦。因此 SPS 换流器施加 $\bm v_{conv} = \bm v_{ctrl} + \bm v_{PCC}/2 + w L_f \bm J \bm i_L$ ，使物理电感严格遵循该方程。PCC 电压前馈经电感分压形成代数环（环路增益约 0.44），由 Simulink 求解。
* **标幺值**：与 codesimpy 相同：等幅值 Clarke 变换，电压基值 $V_b\sqrt{2/3}$ （相电压峰值），电流基值 $S_b/(\sqrt{3/2}\,V_b)$ ， $\tau = \omega_b t$ 。SPS 模型取 $V_b = 400$ V 和网表中的 $S_b = 8.1$ kVA。标幺结果与电压基值无关。
* **初始状态**：控制积分器从 CodeSim 的工作点开始，电源相量也由该工作点设定。两个仿真从同一稳态开始： $|v_{PCC}| = 1.05$ ， $P = 1$ ， $Q = 0.245$ pu。

### 结果

:::{figure} ../figures/smib-gfm-a-c-l-sps-comparison.png
:alt: CodeSim（蓝色实线）与 Simscape SPS（橙色虚线）的 |v_PCC|、P、Q 和 δ，0 至 1.5 s 及故障起始时刻的放大图；曲线重合。
:label: zh-fig-smib-gfm-sps

电压跌落过程中的 CodeSim（实线）与 Simscape SPS（虚线）。换流器在跌落期间和故障清除后两次失步（ $\delta$ 在 ±π 处回绕），随后重新同步；两个工具的轨迹一致。右图：故障后的前 60 ms。
:::

0–1.5 s 内 CodeSim 相对于 SPS 的偏差，按 CodeSim 的 0.1 ms 输出时间网格计算（ $\delta$ 对 $2\pi$ 取模）：

:::{list-table}
:header-rows: 1

* - 信号
  - 最大偏差
  - RMS 偏差
* - $|v_{PCC}|$ (pu)
  - 7.2e-4
  - 7.2e-5
* - $P$ (pu)
  - 3.3e-3
  - 2.6e-4
* - $Q$ (pu)
  - 3.4e-3
  - 2.5e-4
* - $i_{Ld}$ (pu)
  - 2.7e-3
  - 2.4e-4
* - $i_{Lq}$ (pu)
  - 2.2e-3
  - 1.8e-4
* - $\delta$ (rad)
  - 8.0e-4
  - 2.1e-4
:::

所有信号的最大偏差都出现在约 1.22 s 处。此时换流器在第二次滑极后重新同步，暂态很快， $P$ 和 $Q$ 在几毫秒内变化超过 1 pu。从 RMS 值可以看出，其余时段（包括电压斜坡）的偏差远小于这些最大值。

**求解器**：CodeSim 采用网表的设置（`method=radau`，`reltol=1e-6`），1.5 s 的仿真耗时 2.5 s。SPS 采用 `ode23tb`，RelTol 为 1e-7，最大步长 20 µs，耗时 24 s（不含 MATLAB 启动和模型构建）。

### 复现

```bash
python tests/simulink/compare_smib_gfm_a_c_l.py      # 重新绘图并输出偏差
python -m pytest tests/test_simulink_smib.py          # 以测试形式执行同一对比
```

二者都需要装有 Simscape Electrical 的 MATLAB R2024b；若 `matlab.exe` 不在 `C:\Program Files\MATLAB\R2024b\bin` 中，请将 `CODESIM_MATLAB` 设为其路径。没有 MATLAB 时测试会被跳过。脚本还会写出 `tests/simulink/smib_gfm_a_c_l_params.mat`，以便手动打开并运行 `SMIB_GFM_A_C_L_SPS.slx`，并将偏差写入 `docs/figures/smib-gfm-a-c-l-sps-comparison.json`。
