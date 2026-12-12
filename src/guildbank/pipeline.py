"""End to end wiring for one run.

``build`` turns a batch of raw lines into the state every later call works
against; ``search`` answers one question; ``restore`` rebuilds a queryable
state from :func:`guildbank.index.serialize` bytes; ``summarize`` and
``text`` expose the run summary.

Two ledgers are kept apart by contract: the meter handed into ``build`` (or
the throw-away build meter) counts intake and index work, while
``state["budget"]`` is a fresh ledger that counts only question work.  No
query unit is ever charged to the entry ledger and vice versa.

A refused question is rejected at the door: it never reaches the query stage,
so it spends no units, does not touch the cache and cannot move a counter,
the summary text or the payload bytes.
"""

from __future__ import annotations

from . import Budget
from .cache import Cache
from . import index as index_mod
from . import ingest as ingest_mod
from . import query as query_mod
from . import report as report_mod

DEFAULT_CAPACITY = 6


def _empty_stats(accepted=0, rejected=0, reasons=None, seen=0):
    return {
        "seen": seen,
        "accepted": accepted,
        "rejected": rejected,
        "reject_reasons": dict(reasons or {}),
        "requests": 0,
        "hits": 0,
        # Aliases kept so either counter naming reads the same tallies.
        "lookups": 0,
        "shown": 0,
    }


def build(lines, capacity=DEFAULT_CAPACITY, budget=None):
    """Build the state for a batch of raw lines."""
    build_budget = Budget() if budget is None else budget
    # Materialise once so generators and one-shot iterables are accepted and
    # ``seen`` is the number of lines actually offered.
    lines = list(lines)
    records, reasons = ingest_mod.parse(lines, build_budget)
    index_obj = index_mod.build(records, build_budget)

    cap = max(0, int(capacity))
    accepted = len(records)
    rejected = sum(reasons.values())
    return {
        "capacity": cap,
        "records": records,
        "index": index_obj,
        "cache": Cache(cap),
        # Dedicated question ledger: never shared with the entry ledger.
        "budget": Budget(),
        "stats": _empty_stats(
            accepted=accepted,
            rejected=rejected,
            reasons=reasons,
            seen=len(lines),
        ),
    }


def restore(data, capacity=DEFAULT_CAPACITY):
    """Rebuild a full queryable state from serialised index bytes.

    The restored index answers exactly like the original; the new state has
    its own empty cache, question ledger and counters.
    """
    cap = max(0, int(capacity))
    index_obj = index_mod.deserialize(data)
    records = index_obj["records"]
    return {
        "capacity": cap,
        "records": records,
        "index": index_obj,
        "cache": Cache(cap),
        "budget": Budget(),
        "stats": _empty_stats(accepted=len(records)),
    }


def search(state, spec):
    """Answer one question.

    Returns ``{"ok": True, "reason": "", "hits": [...]}`` for a valid
    question and ``{"ok": False, "reason": code, "hits": []}`` for a
    malformed one.  A refused question moves no counter, warms no cache and
    charges no query unit.
    """
    ok, reason = query_mod.check(spec)
    if not ok:
        return {"ok": False, "reason": reason, "hits": []}

    stats = state.setdefault("stats", _empty_stats())
    hits = query_mod.run(state["index"], state["cache"], spec, state["budget"])

    stats["requests"] = int(stats.get("requests", 0)) + 1
    stats["hits"] = int(stats.get("hits", 0)) + len(hits)
    stats["lookups"] = int(stats.get("lookups", 0)) + 1
    stats["shown"] = int(stats.get("shown", 0)) + len(hits)
    return {"ok": True, "reason": "", "hits": hits}


def summarize(state):
    """Return the run summary for a state."""
    return report_mod.build(state)


def text(state):
    """Return the rendered run summary for a state."""
    return report_mod.render(report_mod.build(state))
