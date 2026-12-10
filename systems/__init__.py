"""Ready-to-run CodeSim systems: one netlist (``.cir``) per system, named ``Network_NL__Unit__Unit``.

``Network``: ``SMIB`` one unit + infinite bus; ``CIGRE4`` four-node reduction of the CIGRE MV feeder
(infinite bus, 7, 8, 9; loads omitted); ``CIGRE14`` full CIGRE MV feeder; ``TEST5`` bus-reduction test
system. ``Unit`` is a converter with its filter, named ``Role_Control_Limiter_Filter`` as in
:mod:`codesimpy.components`, or ``SG``. Each file is one configuration; its title and comments describe it.
"""

# One NetlistSystem class per .cir file here, named after the file.
from pathlib import Path as _Path

from ..core import NetlistSystem as _NetlistSystem

__all__: list[str] = []

for _netlist in sorted(_Path(__file__).parent.glob("*.cir")):
    globals()[_netlist.stem] = type(_netlist.stem, (_NetlistSystem,), {"__module__": __name__},
                                    netlistFile=str(_netlist))
    globals()[_netlist.stem].__doc__ = globals()[_netlist.stem]._title
    __all__.append(_netlist.stem)
