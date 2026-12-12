"""Bounded store for assembled answer lists.

Keys are the full question triple ``(guild, min_pressure, want)`` -- the
floor is part of the question, so two questions sharing a guild and a take
but differing in the pressure floor never alias one cached answer.  When a
new key arrives at a full store the least recently used resident leaves.
Capacity ``0`` disables memoisation entirely while still counting misses.

A stored list is never handed out by reference and the store never keeps a
list the caller still owns: :meth:`store` keeps private per-hit copies and
:meth:`fetch` hands out fresh copies.  A caller that clears, appends to or
mutates a returned list therefore cannot poison the next answer for the same
question or any other one.
"""

from __future__ import annotations

from collections import OrderedDict


def _copy_hits(hits):
    """Copy a flat hit list: new list and new dictionaries."""
    return [dict(hit) for hit in hits]


class Cache:
    """A small LRU key/value store with a bounded resident count."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    def fetch(self, key):
        if key in self._data:
            self.hits += 1
            self._data.move_to_end(key)
            return _copy_hits(self._data[key])
        self.misses += 1
        return None

    def store(self, key, hits):
        if self.capacity <= 0:
            return
        stored = _copy_hits(hits)
        if key in self._data:
            self._data[key] = stored
            self._data.move_to_end(key)
            return
        while len(self._data) >= self.capacity:
            self._data.popitem(last=False)
        self._data[key] = stored

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return list(self._data)

    def __len__(self):
        return len(self._data)
