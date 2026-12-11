"""Intake for 公会银行存取凭证.

One line carries 6 facts between the documented separators::

    20260512~G014~M0412~ore~7~3

The numeric columns are plain decimals; a negative amount keeps its sign and the
day column is at most 8 digits.  One column is printed the way the caller spelled
it and is folded to upper on the way in.

A tap forwards a clipped line now and then when the buffer wraps, so a line is
taken whole or refused under the code of the first rule it broke.
"""

from __future__ import annotations

import re

from . import Budget

_GUILD = re.compile('^G\\d{3}$')
_MEMBER = re.compile('^M\\d{4}$', re.I)
_ITEM = re.compile('^[a-z]{2,6}$')


def score_of(row):
    """Standing of one record; it is the number its guild bucket is ranked
    by, and every question names a floor on it.
    """
    return 13 * row['qty'] + 5 * (row['slot'] % 7)


def parse(lines, budget=None):
    """Split raw lines into records; returns ``(records, reasons)``."""
    budget = budget if budget is not None else Budget()
    records = []
    reasons = {}

    def refuse(code):
        reasons[code] = reasons.get(code, 0) + 1

    for line in lines:
        budget.spend(1)
        parts = line.strip().split("~")
        if len(parts) != 6:
            refuse("bad_fields")
            continue
        day, guild, member, item, qty, slot = parts
        if not day.isdigit() or len(day) > 8:
            refuse("bad_day")
            continue
        day = int(day)
        if not _GUILD.match(guild):
            refuse("bad_guild")
            continue
        if not _MEMBER.match(member):
            refuse("bad_member")
            continue
        if not _ITEM.match(item):
            refuse("bad_item")
            continue
        if not qty.isdigit():
            refuse("bad_qty")
            continue
        qty = int(qty)
        if not 1 <= qty <= 40:
            refuse("bad_qty")
            continue
        if not slot.isdigit():
            refuse("bad_slot")
            continue
        slot = int(slot)
        if not 1 <= slot <= 24:
            refuse("bad_slot")
            continue
        row = {"id": len(records), 'day': day, 'guild': guild, 'member': member, 'item': item, 'qty': qty, 'slot': slot}
        row['pressure'] = score_of(row)
        budget.spend(2)
        records.append(row)
    return records, reasons
