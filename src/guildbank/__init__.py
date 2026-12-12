"""公会银行存取凭证 (guild bank deposit/withdrawal pipeline).

Stages pass plain dicts.  These shapes are the frozen contract:

    Record = {"id": int, "day": int, "guild": str, "member": str,
              "item": str, "qty": int, "slot": int, "pressure": int}
    Hit    = the same keys as Record
    Spec   = {'guild': str, 'min_pressure': int, "want": int}

pressure is what a guild bucket is ranked by, and a question names one
guild, a floor on that number and a take.

Every stage charges abstract units for the items it touches.  A caller may
hand in a :class:`Budget`; without one the stage charges a throw-away Budget,
so accounting never survives a call and two runs of the same batch read the
same.  The intake/build ledger handed to :func:`guildbank.pipeline.build`
and the per-state query ledger are kept strictly separate.
"""

from __future__ import annotations

__all__ = ["Budget", "__version__"]

__version__ = "1"


class Budget:
    """Accumulates abstract work units for the stages that touch items."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def spend(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def clear(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Budget(units=%d)" % self.units


# Import the stage modules so ``import guildbank; guildbank.pipeline`` works
# even when a caller only imports the package root.  Budget is defined above
# and every stage does ``from . import Budget``.
from . import cache  # noqa: E402,F401
from . import ingest  # noqa: E402,F401
from . import index  # noqa: E402,F401
from . import query  # noqa: E402,F401
from . import report  # noqa: E402,F401
from . import pipeline  # noqa: E402,F401
