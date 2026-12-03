"""Python implementation of CodeSim."""

import os

# One OpenBLAS thread. Read when NumPy/SciPy load their OpenBLAS, so set before importing them.
os.environ["OPENBLAS_NUM_THREADS"] = "1"

from .core import (
    Device,
    NetlistSystem,
    RLGrid,
    SmallSignalAnalyzer,
    System,
    TransientVoltageAnalyzer,
)
from .components import *  # noqa: F401,F403  (device classes, see codesimpy.components)
from .components import __all__ as _DEVICES
from .systems import *  # noqa: F401,F403  (system classes, see codesimpy.systems)
from .systems import __all__ as _SYSTEMS
from .api import OutputJsonFactory, OutputMatFactory
from .registry import device, system

__all__ = [
    "Device", "RLGrid", "System", "SmallSignalAnalyzer",
    "TransientVoltageAnalyzer", "OutputJsonFactory", "OutputMatFactory", "system", "device",
    "NetlistSystem",
] + list(_DEVICES) + list(_SYSTEMS)
