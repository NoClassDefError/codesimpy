# CodeSim：用符号方程构建电力系统

[English](README.md) | 简体中文

<p align="center">
  <img src="Icon.png" alt="CodeSim 图标" width="160">
</p>

CodeSim 是一个以 Python 为核心的工具包，用于高比例换流器电力系统的建模与分析。
设备模型和电力系统完全由符号方程构建。
它支持数值仿真、小信号分析和交互作用分析。图形界面基于 VS Code 扩展，便于开发自己的设备模型和系统模型。

<video src="docs/figures/codesim-intro.mp4" poster="docs/figures/codesim-intro-poster.png" controls muted playsinline width="100%"></video>

<p align="center"><a href="https://noclassdeferror.github.io/codesimpy/readme-zh-cn/">▶ 在网站上观看 2 分钟介绍</a></p>

![左：9219 条母线网络的拓扑总览；右：单条母线周边的单线图与元件检查器](docs/figures/screenshot-network.png)

![信号视图：CIGRE 网络的 EMT 结果，包括电压、功率和角度](docs/figures/screenshot-signals.png)

## 特性

- 电磁暂态（EMT）级的设备与网络符号方程，状态空间 ODE 可直接查看。
- 设备模型是简短的 Python 类，系统是 SPICE 网表（`.cir`），过程透明，便于 AI 辅助。
- EMT 级时域仿真，支持事件处理；模型和刚性求解器 `radau` 由 Numba 编译为机器码。
- 自动稳态初始化和潮流计算。
- 自动将 EMT 模型转换为 RMS 模型进行时域仿真。
- 符号化小信号分析：特征值、主导状态和参与因子。
- 换流器交互作用分析，用于识别关键反馈回路。
- 设备合规性测试，覆盖 IEEE 1547.1、IEEE 2800.2 和欧盟并网规范 RfG，在网表中配置。
- EMT 结果已[与 Simscape Electrical 对比验证](docs/zh/validation.md)。
- 依托 VS Code 平台的图形界面，便于调参和开发新模型；也可以选择直接调用API纯代码操作。
- 开源、轻量、启动快。

## 快速开始

CodeSim 有两种使用方式：

- **方式一，使用 VS Code 扩展**（推荐）：提供图形界面，Python 后端由扩展代为安装。
- **方式二，不使用 VS Code 扩展**：用 pip 安装软件包，在 Python 脚本或 notebook 中使用。

两种方式都需要：

- [Python](https://www.python.org/downloads/) 3.10 或更高版本。CodeSim 依赖的 Python 包会自动安装。
- [Git](https://git-scm.com/downloads)，并已加入 `PATH`：`codesimpy` 从本仓库安装，未发布到 PyPI。

### 方式一：使用 VS Code 扩展

图形界面由 **GridScope** 扩展提供（[前端仓库](https://github.com/NoClassDefError/codesim_frontend)），需要 VS Code 1.140 或更高版本。

1. **安装扩展**：从[最新发布页](https://github.com/NoClassDefError/codesim_frontend/releases/latest)下载 `gridscope-<version>.vsix`。在 VS Code 中打开命令面板（`Ctrl+Shift+P`），运行 **Extensions: Install from VSIX...** 并选择该文件。Microsoft Python 扩展会一并安装。
2. **打开文件夹**：通过 **File → Open Folder...** 打开一个文件夹，用于存放自己的系统和仿真结果，可以是空文件夹。
3. **选择 Python 环境**：在命令面板中运行 **Python: Select Interpreter**。后端将安装到该环境并在其中运行。
4. **选择后端**：运行 **GridScope: Select Backend**，选择 **codesim**。如果该环境中尚未安装，点击 **Install** 确认并等待安装完成，无需手动运行 pip。
5. **启动后端**：在活动栏中打开 **GridScope**，点击电源按钮。按钮变绿表示后端正在运行。
6. **加载系统**：从下拉列表中选择一个系统，例如 `IEEE1547_NL__GFM_A_C_LC`。可在拓扑视图中修改参数或查看元件。
7. **运行分析**：打开 **Signals**（波形图标），运行 **EMT**、**RMS**、**Small signal** 或 **Interaction**。

补充说明：

- **更新**：本仓库有新提交时，在 **GridScope: Select Backend** 中再次选择 **codesim** 会提示更新。
- **使用自己的源码**：在 **GridScope: Select Backend** 中选择 **Select on your own…**，然后选择克隆下来的 `codesimpy` 文件夹（请保留该文件夹名）。
- **更换环境**：运行 **Python: Select Interpreter** 后，请重新选择后端（新环境中没有时会提示安装），然后重启后端。
- **自己的系统**：扩展从已打开的文件夹中读取 `.cir` 网表和 `@system` 类；可用 **GridScope: Select User Workspace Folder** 指定其他文件夹。
- **安装失败**：pip 的输出在 Output 面板的 **GridScope** 通道中。

设置项和全部命令见[扩展的 README](https://github.com/NoClassDefError/codesim_frontend#readme)（英文）。

### 方式二：不使用 VS Code 扩展

1. **安装软件包**，建议使用虚拟环境：

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1        # Linux/macOS：source .venv/bin/activate
   python -m pip install git+https://github.com/NoClassDefError/codesimpy.git
   python -m pip install matplotlib   # 仅用于下面的绘图
   ```

2. **运行内置系统**，将以下内容保存为 `first_run.py`：

   ```python
   import matplotlib.pyplot as plt
   from codesimpy.systems import IEEE1547_NL__GFM_A_C_LC

   system = IEEE1547_NL__GFM_A_C_LC()

   # 由潮流计算得到稳态工作点。
   op = system.initialize()

   # 从该工作点开始 EMT 仿真，结束时间和步长取自网表的 .tran 卡。
   emt = system.simulate(InitialState=op["state"], saveSnapshot=False)

   # 在该工作点处进行小信号分析。
   print("unstable poles:", system.smallSignal.analyze(op)["unstablePoleCount"])

   # 绘制电压跌落期间的母线电压。
   plt.plot(emt["time_s"], emt["signals"]["busVoltageMagnitude"], label=system.busNames)
   plt.xlabel("Time (s)")
   plt.ylabel("Bus voltage (pu)")
   plt.legend()
   plt.show()
   ```

   ```powershell
   python first_run.py
   ```

3. **运行自己的网表**：加载 `.cir` 文件和运行 RMS 仿真的方法见[在 Python 中运行](docs/zh/guide.md#zh-guide-run-python)。

更新时，先卸载再重新安装：

```powershell
python -m pip uninstall codesimpy
python -m pip install git+https://github.com/NoClassDefError/codesimpy.git
```

## 内置系统

系统名类似序列号，格式为 `Network__Unit__Unit`。一个单元（Unit）是一台换流器及其滤波器，命名为 `Role_Control_Limiter_Filter`：

| 字段 | 代码 |
| --- | --- |
| Role（角色） | `GFM` 构网型，`GFL` 跟网型 |
| Control（控制） | `A` 虚拟导纳 + 电流 PI；`D` 直接式（内电势直接位于滤波器之后，无内环）；`C` 由电流参考值控制的 GFL |
| Limiter（限幅） | `C` 对电流参考值做圆形限幅；`L` 线性自适应虚拟阻抗；`F` GFL 的 FRT/LVRT 电流优先级 |
| Filter（滤波器） | `LC` 带滤波（端口）电容；`L` 不带 |
| Network（网络） | `SMIB` 单机无穷大系统；`CIGRE4` CIGRE 四节点简化系统（母线 7、8、9）；`CIGRE14` 完整的 CIGRE 中压馈线；`CIGRE14DER` 含分布式电源的 CIGRE 中压网络；`IEEE1547`、`RFG` 合规性测试台。`_NL` 表示网表（`.cir`）系统 |

| 系统 | 说明 |
| --- | --- |
| `SMIB_NL__SG` | 带端口电容的同步发电机接无穷大母线 |
| `CIGRE4_NL__GFM_A_C_LC__GFL_C_F_L` | CIGRE 四节点简化系统，含虚拟导纳 GFM 和电流参考型 GFL |
| `CIGRE14_NL__GFM_A_C_LC__GFL_C_F_L` | 完整的 CIGRE 中压 14 节点馈线，含 GFM 和 GFL，故障按 GFM 角度清除 |
| `CIGRE14DER_NL__GFM_D_L_LC` | CIGRE TB 575 中压网络（馈线 1 和 2），含其应用示例中的储能、光伏、燃料电池等分布式电源 |
| `IEEE1547_NL__GFM_A_C_LC`、`IEEE1547_NL__GFM_D_L_L`、`IEEE1547_NL__GFL_C_F_L` | 单台换流器经电网支路接测试电源；IEEE Std 1547.1 合规性测试示例 |
| `RFG_NL__SG_TG_PSS` | 带调速器、汽轮机和 PSS 的同步发电机；RfG 合规性测试示例 |
| `CASE9241PEGASE_NL` | 9241 条母线的欧洲输电网（MATPOWER 数据）；用于查看大型网络，仿真未经测试 |
| `case_ACTIVSg25k` | 25000 条母线合成电网中的 277 母线 69 kV 子系统（MATPOWER 数据）；尚未仿真 |

所有内置系统都是 `systems/` 中的 SPICE 网表（每个 `.cir` 文件对应一个同名的 `NetlistSystem` 类），其标题和注释给出了说明。

前端的系统列表由后端服务根据这些类和用户工作区生成，并未写死在扩展中。

## 项目结构

仓库根目录就是 `codesimpy` 包。VS Code 扩展位于单独的[前端仓库](https://github.com/NoClassDefError/codesim_frontend)。

```text
codesimpy/
├─ api/
│  ├─ cli.py                  常驻 stdio 服务与分析接口
│  ├─ output_json_factory.py  发送给扩展的消息与流式结果
│  └─ output_mat_factory.py   结果文件（.mat）
├─ components/                换流器、电机、电源和电容模型
├─ core/
│  ├─ device.py               Device 基类
│  ├─ system.py               初始化、积分和信号
│  ├─ netlist_system.py       SPICE 网表（.cir）读取
│  ├─ rl_grid.py              符号/数值 RL 网络模型
│  ├─ symbolic.py             符号雅可比矩阵与 Numba 编译
│  ├─ solver.py               编译版 Radau 求解器
│  ├─ small_signal_analyzer.py  小信号与交互作用分析
│  ├─ transient_voltage_analyzer.py
│  └─ compliance.py           合规性测试
├─ systems/                   内置系统（.cir 网表）
├─ docs/                      Jupyter Book 源文件：建模指南、元件与系统参考、对比验证（中文版在 docs/zh/）
├─ registry.py                @system 注册与工作区扫描
├─ pyproject.toml             包元数据
├─ README.md
└─ LICENSE
```

## 扩展 CodeSim

参见[建模指南](docs/zh/guide.md)。它逐步讲解如何编写元件（`Device`）和系统（SPICE 网表 `.cir`，见[编写系统](docs/zh/guide.md#zh-guide-netlist)），以及如何运行。

## 当前限制与路线图

- 三相不平衡系统尚未经过验证。
- 不支持详细开关模型和开关事件。
- 本项目是面向研究的模型库，不能替代开关级 EMT 工具。
- 网络只有串联 RL 支路和对地电容：尚无变压器（分接头或移相）、开关和互感。

计划中的工作，大致按以下顺序进行：

1. **自动合规性测试**：完善由网表（`.compliance` 和 `.ctest` 卡）驱动的型式试验，自动给出通过/不通过结论，覆盖 IEEE 1547.1、IEEE 2800.2 和欧盟并网规范 RfG。
2. **大型系统并行仿真**：将大型网络划分为多个部分并行仿真的算法。
3. **更多设备模型**：参考 Simscape Electrical Specialized Power Systems（SPS）和 PSCAD 的模型库，实现变压器、感应电机、DFIG 和 PMSG 风电机组、光伏与储能单元、MMC-HVDC、STATCOM 与 SVC、标准励磁系统、调速器和稳定器，以及静态和动态负荷。
4. **阻抗扫描**：基于小信号分析器计算任意断面处的子系统解析阻抗，并用数值 EMT 扫频加以验证。
5. **静态电压稳定**：连续潮流 PV 曲线、QV 曲线、设备限值和模态分析。
6. **更多基准系统**：采用标准参数的同步发电机，随后是 TB 575 的高压输电、电源侧和中压孤岛基准系统。
7. **不平衡系统**：先实现三相（αβ0）网络，再支持每个节点任意导体数及不平衡潮流，最后是北美中压和低压基准系统。

## 许可证与政策

CodeSim 采用 [Apache License 2.0](LICENSE) 许可证。以下文件均为英文：

- 贡献指南：[CONTRIBUTING.md](CONTRIBUTING.md)
- 安全问题报告：[SECURITY.md](SECURITY.md)
- 第三方声明：[THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES)
- 项目名称与标志：[TRADEMARKS.md](TRADEMARKS.md)
