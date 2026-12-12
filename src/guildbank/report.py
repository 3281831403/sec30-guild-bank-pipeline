"""Run summary (the weekly settlement footer).

The summary has exactly the eleven contracted keys and nothing else: intake
totals with the per-reason refusal split, the accepted entry count, the number
of guild buckets, the lookup / shown tallies, the warm-cache hit/miss counters,
the three busiest item rollups and the schema version.

There is deliberately no wall-clock or elapsed field and every collection is
ordered deterministically, so rendering the same batch twice yields byte for
byte identical text and refusing a malformed question leaves the footer
untouched.
"""

from __future__ import annotations

import json
from collections import Counter

from . import __version__

TOP_N = 3


def _top_items(records, limit=TOP_N):
    """The busiest item values by voucher count.

    Ties break on the item name so the result is a pure function of the
    records and never depends on hash iteration or arrival order.
    """
    counts = Counter(row["item"] for row in records)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [item for item, _count in ranked[:limit]]


def build(state):
    """Collect the eleven footer columns for a run."""
    stats = state.get("stats") or {}
    index_obj = state.get("index") or {}
    cache = state.get("cache")
    records = state.get("records")
    if records is None:
        records = index_obj.get("records") or []

    reasons = dict(stats.get("reject_reasons") or {})
    reject_reasons = {code: int(reasons[code]) for code in sorted(reasons)}

    vocab = index_obj.get("vocab")
    if vocab is None:
        vocab = sorted({row["guild"] for row in records})

    cache_hits = int(getattr(cache, "hits", 0) or 0)
    cache_misses = int(getattr(cache, "misses", 0) or 0)

    return {
        "accepted": int(stats.get("accepted", len(records))),
        "rejected": int(stats.get("rejected", sum(reasons.values()))),
        "reject_reasons": reject_reasons,
        "entries": len(records),
        "guilds": len(vocab),
        "lookups": int(stats.get("lookups", stats.get("requests", 0))),
        "shown": int(stats.get("shown", stats.get("hits", 0))),
        "warm_hits": cache_hits,
        "warm_misses": cache_misses,
        "top_items": _top_items(records),
        "version": str(__version__),
    }


def render(report):
    """Render the summary as deterministic sorted-key JSON text."""
    return json.dumps(report, indent=1, sort_keys=True)
