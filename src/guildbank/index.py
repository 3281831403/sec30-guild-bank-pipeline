"""guild postings over accepted records.

A question names one guild, so every record is filed under the guild it
names.  Each bucket is sorted into the same order the independent reference
ranks in -- ``(-pressure, day, id)`` -- so a reader walks the front of the
bucket and may stop as soon as the take is filled or the pressure floor is
crossed.  Pressure is the primary sort key and the floor filters on pressure,
so the rows that satisfy a floor are a prefix of the bucket; a smaller take is
therefore always the leading prefix of a larger take.

The payload is one compact, deterministic JSON document: string columns are
written as vocabulary codes and every row is a positional integer array.  It
contains no wall-clock stamp or run identity, so writing the same batch twice
yields byte-identical bytes and ``serialize(deserialize(data)) == data``
exactly.
"""

from __future__ import annotations

import json

from . import Budget

_MAGIC = 'GB1'
_FORMAT_VERSION = 1
_FIELDS = ('id', 'day', 'guild', 'member', 'item', 'qty', 'slot', 'pressure',)

#: Row columns written to the positional payload.  The three string columns
#: are replaced by codes into the ``g`` / ``u`` / ``i`` vocabularies.
_ROW_COLUMNS = ('id', 'day', '_guild_code', '_member_code', '_item_code',
                'qty', 'slot', 'pressure')


def bucket_of(row):
    """The guild one record belongs to."""
    return row['guild']


def rank_key(row):
    """Ordering key of one record: the standing first, then the tie breakers."""
    return (-row['pressure'], row['day'], row['id'])


def build(records, budget=None):
    """File every record under its guild; one unit per record and per filing.

    Postings hold the very same record dictionaries as ``records`` (no second
    copy), and every bucket is sorted into settled rank order.
    """
    budget = budget if budget is not None else Budget()
    postings = {}
    for row in records:
        budget.spend(1)
        bucket = bucket_of(row)
        budget.spend(1)
        postings.setdefault(bucket, []).append(row)
    by_id = {row["id"]: row for row in records}
    for bucket_rows in postings.values():
        bucket_rows.sort(key=rank_key)
    return {
        "records": list(records),
        "records_by_id": by_id,
        "postings": postings,
        "vocab": sorted(postings),
    }


def _vocabularies(records):
    """Deterministic sorted vocabularies and their value -> code maps."""
    guilds = sorted({row["guild"] for row in records})
    members = sorted({row["member"] for row in records})
    items = sorted({row["item"] for row in records})
    return (
        guilds, {value: i for i, value in enumerate(guilds)},
        members, {value: i for i, value in enumerate(members)},
        items, {value: i for i, value in enumerate(items)},
    )


def serialize(index):
    """Write the index out as compact, deterministic bytes."""
    records = index["records"]
    guilds, guild_code, members, member_code, items, item_code = _vocabularies(records)
    rows = []
    for row in records:
        rows.append([
            int(row["id"]),
            int(row["day"]),
            guild_code[row["guild"]],
            member_code[row["member"]],
            item_code[row["item"]],
            int(row["qty"]),
            int(row["slot"]),
            int(row["pressure"]),
        ])
    payload = {
        "m": _MAGIC,
        "v": _FORMAT_VERSION,
        "f": list(_FIELDS),
        "g": guilds,
        "u": members,
        "i": items,
        "r": rows,
    }
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output.

    The coded positional rows are expanded back into the frozen Record shape
    and :func:`build` re-files and re-sorts them, so a restored index answers
    exactly like the index that was serialised.
    """
    if isinstance(data, (bytes, bytearray)):
        payload = json.loads(bytes(data).decode("utf-8"))
    else:
        payload = json.loads(data)
    if not isinstance(payload, dict) or payload.get("m") != _MAGIC:
        raise ValueError("unknown guild bank payload")

    guilds = list(payload["g"])
    members = list(payload["u"])
    items = list(payload["i"])
    records = []
    for row in payload["r"]:
        rid, day, g_code, u_code, i_code, qty, slot, pressure = row
        records.append({
            "id": int(rid),
            "day": int(day),
            "guild": guilds[int(g_code)],
            "member": members[int(u_code)],
            "item": items[int(i_code)],
            "qty": int(qty),
            "slot": int(slot),
            "pressure": int(pressure),
        })
    return build(records)
