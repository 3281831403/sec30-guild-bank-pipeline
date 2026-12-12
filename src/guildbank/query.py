"""Question checking and answer assembly.

A question names one guild, a floor on the standing ``pressure`` and a take.
The check is strict: exactly the three documented keys (no missing and no
extra keys), a guild shaped like the ones on the wire, an integer floor
inside the documented scale ``[0, 600]`` and an integer take inside the
documented window ``[1, 30]``.  Booleans are not integers here even though
``bool`` subclasses ``int``.  A refused question never reaches assembly, so
it spends no units, warms no cache and moves no counter.

Assembly walks the guild bucket in its settled rank order
``(-pressure, day, id)`` and stops once the take is filled or the pressure
floor is crossed (pressure is non-increasing along the bucket).  Because the
walk is the same global ranking for every take, the answer for a smaller
take is always the leading prefix of the answer for a larger one.
"""

from __future__ import annotations

import re

from . import Budget

TAKE_MAX = 30
BOUND_MIN = 0
BOUND_MAX = 600

_BUCKET = re.compile(r'^G\d{3}$')

REQUIRED_KEYS = ("guild", "min_pressure", "want")
KEY_SET = frozenset(REQUIRED_KEYS)


def _is_int(value):
    """Strict integer test: rejects ``bool`` and every non-int type."""
    return type(value) is int


def check(spec):
    """Return ``(ok, reason)`` for a question.

    The refusal codes are stable strings; callers mainly rely on the boolean
    and on a non-empty reason.  This function is pure and touches no state.
    """
    if not isinstance(spec, dict):
        return False, "bad_shape"
    if frozenset(spec.keys()) != KEY_SET:
        return False, "bad_fields"

    guild = spec["guild"]
    if not isinstance(guild, str) or not _BUCKET.match(guild):
        return False, "bad_guild"

    bound = spec["min_pressure"]
    if not _is_int(bound) or not BOUND_MIN <= bound <= BOUND_MAX:
        return False, "bad_min_pressure"

    want = spec["want"]
    if not _is_int(want) or not 1 <= want <= TAKE_MAX:
        return False, "bad_want"

    return True, ""


def hit_of(row):
    """The fresh caller-facing copy of a record, with exactly the eight
    frozen fields in the documented order."""
    return {
        "id": row["id"],
        "day": row["day"],
        "guild": row["guild"],
        "member": row["member"],
        "item": row["item"],
        "qty": row["qty"],
        "slot": row["slot"],
        "pressure": row["pressure"],
    }


def run(index, cache, spec, budget=None):
    """Assemble the answer for an already checked question.

    The cache key is the full triple.  A memoised answer costs no scan units
    and the cache returns independent copies.  On a miss one unit is charged
    for handling the question and one unit per delivered row -- the same
    ledger convention the counted query targets are calibrated with.  The
    returned list is freshly projected and the store keeps its own copies, so
    the caller may mutate the result freely.
    """
    budget = budget if budget is not None else Budget()
    guild = spec["guild"]
    bound = spec["min_pressure"]
    want = spec["want"]
    key = (guild, bound, want)

    cached = cache.fetch(key)
    if cached is not None:
        return cached

    budget.spend(1)
    hits = []
    for row in index["postings"].get(guild, ()):
        if row["pressure"] < bound:
            # The bucket is pressure-sorted descending; every later row is
            # below the floor too, so the walk stops here.
            break
        hits.append(hit_of(row))
        if len(hits) >= want:
            break

    budget.spend(len(hits))
    cache.store(key, hits)
    return hits
