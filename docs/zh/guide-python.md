---
title: 用 Python 类编写系统
label: guide-python
---

[网表](./guide-netlist.md)是描述系统最简短的方式。以下情况适合改用 Python 类：系统由代码生成（例如机组数量可变），参数计算无法写成 `{...}` 表达式，或需要扩展现有系统。

示例与[网表页](./guide-netlist.md)中的 `my_smib.cir` 是同一个 SMIB 算例，结果相同：`GFM_A_C_L` 经电网支路接入无穷大母线，并发生电压跌落。

(guide-p-class)=
## 步骤 1：类与注册

从 `System` 派生一个类，并用 `@system` 标记。该装饰器使系统出现在 VS Code 的下拉列表中：`id` 在所有系统中必须唯一（默认为类名），`label` 是显示名称。不加装饰器时，仍可在 Python 中使用该类。

```{code} python
:caption: my_smib_py.py：类
import numpy as np

from codesimpy import GFM_A_C_L, Infbus, System, system

@system(id="MySMIB", label="SMIB · GFM_A_C_L (Python)")
class MySMIB(System):
    """GFM_A_C_L on an infinite bus through a grid branch, with a voltage dip."""
```

(guide-p-parameters)=
## 步骤 2：参数

`defaultParameters(overrides)` 以字典形式返回参数。`@system` 要求必须定义它，前端会用你修改后的值调用它。依赖其他参数的值应在应用 `overrides` 之后计算。

前端还从中读取运行设置：`validationTime_s`（结束时间）、`outputStep_s`、`residualTolerance` 和 `breakpoints_s`（参考值出现折点的时刻，求解器在此重新启动）。

```{code} python
:caption: my_smib_py.py：参数
@classmethod
def defaultParameters(cls, overrides=None):
    p = {
        # Study parameters, editable in the frontend.
        "SCR": 2.0, "rho": 0.1, "faultVoltage": 0.5,
        "faultStart_s": 0.2, "faultComplete_s": 0.201,
        "recoveryStart_s": 1.0, "recoveryComplete_s": 1.001,
        # Run settings, required by the frontend.
        "validationTime_s": 2.0, "outputStep_s": 1e-4, "residualTolerance": 1e-4,
    }
    p.update(overrides or {})
    p["breakpoints_s"] = [p["faultStart_s"], p["faultComplete_s"],
                          p["recoveryStart_s"], p["recoveryComplete_s"]]
    return p
```

(guide-p-devices)=
## 步骤 3：设备

其余步骤都是 `__init__` 的内容。每个设备以 `Model(Vb, Sb, index)` 创建。`index` 必须唯一，它是该设备的状态和参考值的后缀（`delta_vsg`）。除非设置 `device.p[name]["num"]`，否则参数取设备默认值。

```{code} python
:caption: my_smib_py.py：设备
def __init__(self, p=None):
    p = self.defaultParameters() if p is None else p
    Vb, Sb = 1.0, 8100.0

    # Devices: Device(Vb, Sb, index); parameters are set in device.p[name]["num"].
    gfm = GFM_A_C_L(Vb, Sb, "vsg")
    gfm.p["Rv"]["num"] = 0.05
    grid = Infbus(Vb, Sb, "grid")
```

(guide-p-network)=
## 步骤 4：网络

`busNames` 中每条母线一项，`R` 和 `L` 中每条支路一项（系统基值下的标幺值， $L$ 为电抗）。`A` 是关联矩阵，每行对应一条母线，每列对应一条支路：支路流出的母线处为 $+1$ ，流入的母线处为 $-1$ 。

`Vdev` 和 `Idev` 按 `busNames` 的顺序给出各母线的电压端口设备和电流端口设备（{ref}`guide-concepts`）。没有设备时写 `None`；一条母线上有多个电流端口设备时，在 `Idev` 中写成列表。没有电压端口设备的母线（如此处的 PCC）会被精确消去（{ref}`guide-reduction`）。

```{code} python
:caption: my_smib_py.py：网络
# Network: one column of A per branch, +1 where it leaves and -1 where it enters.
Lg = 1 / (p["SCR"] * np.sqrt(1 + p["rho"] ** 2))
network = {
    "busNames": ["pcc", "inf"],
    "A": [[1], [-1]],
    "L": [Lg],
    "R": [p["rho"] * Lg],
}
# Voltage-port and current-port device of each bus; None if there is none.
devices = {
    "Vdev": [None, grid],
    "Idev": [gfm, None],
}
```

(guide-p-references)=
## 步骤 5：参考值

每个设备的每个参考值都要以 `<reference>_<index>` 为名给出：可以是数值，也可以是以秒为单位的时间函数。若函数有折点，应将其时刻列入 `breakpoints_s`。

```{code} python
:caption: my_smib_py.py：参考值
# References: "<name>_<index>", a number or a function of time in seconds.
times = [0.0, *p["breakpoints_s"]]
values = [1.0, 1.0, p["faultVoltage"], p["faultVoltage"], 1.0]
references = {
    "Pref_vsg": 1.0, "Vref_vsg": 1.1, "wref_vsg": 1.0,
    "Aref_grid": lambda t: np.interp(t, times, values),
    "wref_grid": 1.0, "phref_grid": 0.0,
}
```

(guide-p-solver)=
## 步骤 6：基类与求解器

将以上内容传给 `System.__init__`，然后设置求解器并保存参数。带符号雅可比矩阵的 `Radau` 适合刚性的换流器模型。

```{code} python
:caption: my_smib_py.py：构造函数结尾
super().__init__(
    type(self).__name__, network, devices,
    {"Vbase": Vb, "Sbase": Sb, "frequency_Hz": 50.0}, references,
)
self.solverSettings = {"method": "Radau", "max_step": 1e-2, "rtol": 1e-4, "atol": 1e-6}
self.parameters, self.parameterNames = p, list(p)
```

::::{dropdown} 完整文件：my_smib_py.py
```{code} python
:caption: my_smib_py.py
import numpy as np

from codesimpy import GFM_A_C_L, Infbus, System, system

@system(id="MySMIB", label="SMIB · GFM_A_C_L (Python)")
class MySMIB(System):
    """GFM_A_C_L on an infinite bus through a grid branch, with a voltage dip."""

    @classmethod
    def defaultParameters(cls, overrides=None):
        p = {
            # Study parameters, editable in the frontend.
            "SCR": 2.0, "rho": 0.1, "faultVoltage": 0.5,
            "faultStart_s": 0.2, "faultComplete_s": 0.201,
            "recoveryStart_s": 1.0, "recoveryComplete_s": 1.001,
            # Run settings, required by the frontend.
            "validationTime_s": 2.0, "outputStep_s": 1e-4, "residualTolerance": 1e-4,
        }
        p.update(overrides or {})
        p["breakpoints_s"] = [p["faultStart_s"], p["faultComplete_s"],
                              p["recoveryStart_s"], p["recoveryComplete_s"]]
        return p

    def __init__(self, p=None):
        p = self.defaultParameters() if p is None else p
        Vb, Sb = 1.0, 8100.0

        # Devices: Device(Vb, Sb, index); parameters are set in device.p[name]["num"].
        gfm = GFM_A_C_L(Vb, Sb, "vsg")
        gfm.p["Rv"]["num"] = 0.05
        grid = Infbus(Vb, Sb, "grid")

        # Network: one column of A per branch, +1 where it leaves and -1 where it enters.
        Lg = 1 / (p["SCR"] * np.sqrt(1 + p["rho"] ** 2))
        network = {
            "busNames": ["pcc", "inf"],
            "A": [[1], [-1]],
            "L": [Lg],
            "R": [p["rho"] * Lg],
        }
        # Voltage-port and current-port device of each bus; None if there is none.
        devices = {
            "Vdev": [None, grid],
            "Idev": [gfm, None],
        }

        # References: "<name>_<index>", a number or a function of time in seconds.
        times = [0.0, *p["breakpoints_s"]]
        values = [1.0, 1.0, p["faultVoltage"], p["faultVoltage"], 1.0]
        references = {
            "Pref_vsg": 1.0, "Vref_vsg": 1.1, "wref_vsg": 1.0,
            "Aref_grid": lambda t: np.interp(t, times, values),
            "wref_grid": 1.0, "phref_grid": 0.0,
        }

        super().__init__(
            type(self).__name__, network, devices,
            {"Vbase": Vb, "Sbase": Sb, "frequency_Hz": 50.0}, references,
        )
        self.solverSettings = {"method": "Radau", "max_step": 1e-2, "rtol": 1e-4, "atol": 1e-6}
        self.parameters, self.parameterNames = p, list(p)
```
::::

(guide-p-run)=
## 运行

在 VS Code 中，将文件保存到工作区文件夹，重启后端，再按显示名称选择该系统。在 Python 中：

```python
import numpy as np
from my_smib_py import MySMIB

p = MySMIB.defaultParameters({"SCR": 3})
system = MySMIB(p)
op = system.initialize()
t = np.arange(0.0, p["validationTime_s"], p["outputStep_s"])
emt = system.simulate(t, InitialState=op["state"], Breakpoints_s=p["breakpoints_s"], saveSnapshot=False)
```

与网表系统不同，Python 类在调用 `simulate` 时需要给出时间网格和断点。

## 其他选项

- **附加输出信号**：`self.probes[name] = f`，其中 `f(time_s, state, net)` 为每个时间采样点返回一个值；`net` 包含网络信号，例如 `net["busVoltage"]`。作用与 `.probe` 相同。
- **事件**：设置 `self.eventStartTime_s`，并重写 `eventHandler(self, time_s, state)`；该时刻之后的第一次过零时间存入 `self.eventTime_s`，可供参考值函数使用。作用与 `.meas ... WHEN` 相同。
- **现有系统的变体**：继承该系统，只修改不同之处，例如默认参数：

  ```python
  from codesimpy import system
  from codesimpy.systems import IEEE1547_NL__GFM_A_C_LC

  @system(id="WeakGrid", label="GFM in a weak grid")
  class WeakGrid(IEEE1547_NL__GFM_A_C_LC):
      @classmethod
      def defaultParameters(cls, overrides=None):
          return super().defaultParameters({"SCR": 1.5, **(overrides or {})})
  ```
