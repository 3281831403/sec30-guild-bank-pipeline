"""公会银行存取凭证: the shipped suite.

Targets
  accuracy      an answer agrees with a second reading of the same batch
  latency       a floor and a take compose, and the take is never exceeded
  payload       broken lines never reach the index
  intake        accepted, refused and filed counts line up
  consistency   the summary carries every documented column
"""

from __future__ import annotations

import json
import random
import re

NAME = "sec30-guild-bank-pipeline"
CORPUS = 320
BAD = 14
QUERIES = 28
CAPACITY = 8

LARGE_CORPUS = 3200
LARGE_BAD = 140
LARGE_QUERIES = 280

ACC_MIN = 0.95
QOPS_MAX = 231
QOPS_ONE_MAX = 79
WARM_RATIO_MAX = 0.05
BYTES_MAX = 16013
BUILD_MAX = 1622
LARGE_QOPS_MAX = 2565
LARGE_MEM_MAX = 1858662
ACCEPTED = 306
LARGE_ACCEPTED = 3060

CAPACITIES = (0, 2, 4, 6)

GUILDS = ('G011', 'G014', 'G017', 'G020', 'G023', 'G026', 'G029', 'G032')
MEMBERS = ('M0107', 'M0121', 'M0134', 'M0152', 'M0208', 'M0219', 'M0233', 'M0246')
ITEMS = ('ore', 'gem', 'rune', 'hide', 'salt', 'cord')

BUCKETS = GUILDS  # the buckets a question may name
BOUNDS = (0, 130, 260, 400)
TAKE_MAX = 30

BAD_LINES = [
    'no-separators-here',
    '20260512~G014~M0412~ore~7',
    '2026041~G014~M0412~ore~7~3',
    '20261340~G014~M0412~ore~7~3',
    '20260x12~G014~M0412~ore~7~3',
    '20260512~G14~M0412~ore~7~3',
    '20260512~X014~M0412~ore~7~3',
    '20260512~G014~M412~ore~7~3',
    '20260512~G014~M0412X~ore~7~3',
    '20260512~G014~M0412~ORE~7~3',
    '20260512~G014~M0412~o~7~3',
    '20260512~G014~M0412~ore~0~3',
    '20260512~G014~M0412~ore~41~3',
    '20260512~G014~M0412~ore~7~25',
]

MALFORMED = BAD_LINES * 2

FIELDS = ('id', 'day', 'guild', 'member', 'item', 'qty', 'slot', 'pressure',)

EXPECTED_FIELDS = {
    'accepted',
    'rejected',
    'reject_reasons',
    'entries',
    'guilds',
    'lookups',
    'shown',
    'warm_hits',
    'warm_misses',
    'top_items',
    'version',
}

CODES = ('bad_fields', 'bad_day', 'bad_guild', 'bad_member', 'bad_item', 'bad_qty', 'bad_slot')

BUCKET_KEY = 'guild'
BOUND_KEY = 'min_pressure'
BOUND_FIELD = 'pressure'
SCORE = 'pressure'
BUCKET_PLURAL = 'guilds'
TOP_KEY = 'top_items'
ROLLUP = 'item'

def make_lines(seed, n):
    """Deterministic batch of well formed 公会银行存取凭证 records."""
    rng = random.Random(seed)

    def vary(text):
        return text.lower() if rng.random() < 0.10 else text

    out = []
    for _ in range(n):
        out.append("%s~%s~%s~%s~%s~%s" % (str(20260101 + rng.randint(0, 699)), rng.choice(GUILDS), vary(rng.choice(MEMBERS)), rng.choice(ITEMS), str(rng.randint(1, 40)), str(rng.randint(1, 24))))
    return out


def bad_lines():
    """Broken lines spread over the seven refusal codes."""
    return list(BAD_LINES)


def batch_with_rejects(seed, total, broken):
    """A batch of ``total`` lines that carries ``broken`` broken ones."""
    good = make_lines(seed, total - broken)
    half = len(good) // 2
    noisy = bad_lines() * (broken // len(bad_lines()))
    return good[:half] + noisy + good[half:]


def case_variant(seed, n):
    """The batch with the folded column spelled the other way."""
    out = []
    for line in make_lines(seed, n):
        parts = line.split('~')
        parts[2] = parts[2].lower()
        out.append('~'.join(parts))
    return out


_GUILD = re.compile('^G\\d{3}$')
_MEMBER = re.compile('^M\\d{4}$', re.I)
_ITEM = re.compile('^[a-z]{2,6}$')


def score_of(row):
    """Standing of one record, read straight off the printed columns."""
    return 13 * row['qty'] + 5 * (row['slot'] % 7) + len(row['item'])


def parse_reference(lines):
    """Independent reading of a batch, used as ground truth."""
    records = []
    for line in lines:
        parts = line.strip().split('~')
        if len(parts) != 6:
            continue
        day, guild, member, item, qty, slot = parts
        if not (day.isdigit() and len(day) <= 8):
            continue
        day = int(day)
        if not 20260101 <= day <= 20261231:
            continue
        if not _GUILD.match(guild):
            continue
        member = member.upper()
        if not _MEMBER.match(member):
            continue
        if not _ITEM.match(item):
            continue
        if not qty.isdigit():
            continue
        qty = int(qty)
        if not 1 <= qty <= 40:
            continue
        if not slot.isdigit():
            continue
        slot = int(slot)
        if not 1 <= slot <= 24:
            continue
        row = {"id": len(records), 'day': day, 'guild': guild, 'member': member.upper(), 'item': item, 'qty': qty, 'slot': slot}
        row['pressure'] = score_of(row)
        records.append(row)
    return records


def sort_key(row):
    return (-row['pressure'], row['day'], row['id'])


def reference_hits(records, spec):
    hits = [
        {name: row[name] for name in FIELDS}
        for row in records
        if row[BUCKET_KEY] == spec[BUCKET_KEY]
        and row[BOUND_FIELD] >= spec[BOUND_KEY]
    ]
    hits.sort(key=sort_key)
    return hits[: spec["want"]]


def spec_at(bucket, bound, take):
    return {BUCKET_KEY: bucket, BOUND_KEY: bound, "want": take}


def make_specs(seed, n, take=5):
    rng = random.Random(seed)
    return [spec_at(rng.choice(BUCKETS), rng.choice(BOUNDS), take)
            for _ in range(n)]


def f1(got, want):
    got_ids = {hit["id"] for hit in got}
    want_ids = {hit["id"] for hit in want}
    if not want_ids:
        return 1.0 if not got_ids else 0.0
    if not got_ids:
        return 0.0
    common = len(got_ids & want_ids)
    if not common:
        return 0.0
    precision = common / len(got_ids)
    recall = common / len(want_ids)
    return 2 * precision * recall / (precision + recall)


def ids(hits):
    return [hit["id"] for hit in hits]


BAD_SPECS = [
    "not a question",
    None,
    17,
    {},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1]},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1], "want": 5, "extra": 1},
    {BUCKET_KEY: "", BOUND_KEY: BOUNDS[1], "want": 5},
    {BUCKET_KEY: "nope", BOUND_KEY: BOUNDS[1], "want": 5},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1], "want": 0},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1], "want": TAKE_MAX + 1},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: 0 - 1, "want": 5},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: 600 + 1, "want": 5},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: True, "want": 5},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1], "want": True},
    {BUCKET_KEY: 7, BOUND_KEY: BOUNDS[1], "want": 5},
]


from guildbank import pipeline  # noqa: E402




def test_intake_splits_good_from_broken():
    lines = make_lines(11, 47) + bad_lines()
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 47
    assert report["rejected"] == BAD
    assert report["entries"] == 47
    assert sum(report["reject_reasons"].values()) == BAD


def test_answer_agrees_with_a_second_reading():
    lines = make_lines(12, 120)
    reference = parse_reference(lines)
    state = pipeline.build(lines)
    spec = spec_at(BUCKETS[0], BOUNDS[0], 5)
    answer = pipeline.search(state, spec)
    assert answer["ok"] is True
    hits = answer["hits"]
    want = reference_hits(reference, spec)
    assert isinstance(hits, list)
    assert hits
    assert len(hits) <= 5
    for hit in hits:
        assert set(hit) == set(FIELDS)
        assert isinstance(hit["id"], int) and not isinstance(hit["id"], bool)
        assert hit[BUCKET_KEY] == BUCKETS[0]
    assert [sort_key(hit) for hit in hits] == [sort_key(hit) for hit in want]


def test_floor_and_take_compose():
    lines = make_lines(13, 160)
    reference = parse_reference(lines)
    state = pipeline.build(lines)
    spec = spec_at(BUCKETS[1], BOUNDS[2], 8)
    hits = pipeline.search(state, spec)["hits"]
    assert ids(hits) == ids(reference_hits(reference, spec))
    assert all(hit[BOUND_FIELD] >= BOUNDS[2] for hit in hits)
    assert len(hits) <= 8


def test_broken_lines_never_reach_the_index():
    good = make_lines(14, 24)
    lines = good[:12] + bad_lines() + good[12:]
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 24
    assert report["rejected"] == BAD
    assert report["entries"] == 24


def test_summary_columns_and_text_form():
    lines = make_lines(15, 40)
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["version"] == "1"
    assert report["accepted"] == 40
    assert isinstance(report[TOP_KEY], list)
    assert len(report[TOP_KEY]) <= 3
    assert json.loads(pipeline.text(state)) == report
