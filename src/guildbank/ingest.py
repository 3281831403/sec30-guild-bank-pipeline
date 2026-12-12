"""Intake for 公会银行存取凭证.

One line carries 6 facts between the documented separators::

    20260512~G014~M0412~ore~7~3

Columns, in order: day (YYYYMMDD inside the 2026 calendar window), guild
(``G`` + three digits), member (``M`` + four digits, folded to upper),
item (two to six lowercase letters), qty (1..40) and slot (1..24).

The standing ``pressure`` is the number its guild bucket is ranked by and is
the same reading the independent reference uses::

    pressure = 13 * qty + 5 * (slot % 7) + len(item)

A tap forwards a clipped line now and then when the buffer wraps, so a line
is taken whole or refused under the code of the first rule it broke.  A
refused line never becomes a record, never receives an id and never reaches
a conclusion.
"""

from __future__ import annotations

import re

from . import Budget

_GUILD = re.compile(r'^G\d{3}$')
_MEMBER = re.compile(r'^M\d{4}$', re.IGNORECASE)
_ITEM = re.compile(r'^[a-z]{2,6}$')

DAY_MIN = 20260101
DAY_MAX = 20261231
QTY_MIN, QTY_MAX = 1, 40
SLOT_MIN, SLOT_MAX = 1, 24

# Stable refusal codes, in rule-application order.  The canonical broken
# vector set spreads over all seven codes and their counts sum to the
# rejected total.
CODE_FIELDS = "bad_fields"
CODE_DAY = "bad_day"
CODE_GUILD = "bad_guild"
CODE_MEMBER = "bad_member"
CODE_ITEM = "bad_item"
CODE_QTY = "bad_qty"
CODE_SLOT = "bad_slot"

REASON_CODES = (
    CODE_FIELDS, CODE_DAY, CODE_GUILD, CODE_MEMBER,
    CODE_ITEM, CODE_QTY, CODE_SLOT,
)


def score_of(row):
    """Standing of one record; it is the number its guild bucket is ranked
    by, and every question names a floor on it.

    Must stay identical to the ``score_of`` in the shipped checks and to the
    independent reference reading.
    """
    return 13 * row['qty'] + 5 * (row['slot'] % 7) + len(row['item'])


def parse_line(line):
    """Validate one raw line.

    Returns ``(record, reason)``; exactly one is ``None``.  The record does
    not carry its intake id yet -- ids are assigned in acceptance order by
    :func:`parse` so that a record's id is also its position in the list.
    """
    if not isinstance(line, str):
        return None, CODE_FIELDS
    parts = line.strip().split("~")
    if len(parts) != 6:
        return None, CODE_FIELDS

    day_text, guild, member, item, qty_text, slot_text = parts

    if not day_text.isdigit() or len(day_text) > 8:
        return None, CODE_DAY
    day = int(day_text)
    if not DAY_MIN <= day <= DAY_MAX:
        return None, CODE_DAY

    if not _GUILD.match(guild):
        return None, CODE_GUILD

    member = member.upper()
    if not _MEMBER.match(member):
        return None, CODE_MEMBER

    if not _ITEM.match(item):
        return None, CODE_ITEM

    if not qty_text.isdigit():
        return None, CODE_QTY
    qty = int(qty_text)
    if not QTY_MIN <= qty <= QTY_MAX:
        return None, CODE_QTY

    if not slot_text.isdigit():
        return None, CODE_SLOT
    slot = int(slot_text)
    if not SLOT_MIN <= slot <= SLOT_MAX:
        return None, CODE_SLOT

    row = {
        'day': day,
        'guild': guild,
        'member': member,
        'item': item,
        'qty': qty,
        'slot': slot,
    }
    row['pressure'] = score_of(row)
    return row, None


def parse(lines, budget=None):
    """Split raw lines into records; returns ``(records, reasons)``.

    ``reasons`` maps each refusal code to how many lines broke that rule; the
    values sum to the number of refused lines.  One unit is charged for
    reading each line and two more for every accepted record materialised,
    matching the stage ledger the counted build target is measured with.
    """
    budget = budget if budget is not None else Budget()
    records = []
    reasons = {}

    for line in lines:
        budget.spend(1)
        row, reason = parse_line(line)
        if row is None:
            reasons[reason] = reasons.get(reason, 0) + 1
            continue
        row['id'] = len(records)
        budget.spend(2)
        records.append(row)
    return records, reasons
