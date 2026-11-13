"""
eval/stage5/narrow.py — C2's column narrowing, within C1's selected tables.

C1 retrieves whole table blocks. The budget cut costs five strict-recall passes at k=5, and
the blocks vary 11-fold in size, so the question C2 tests is whether dropping columns buys
enough room to fit more ranks.

A column line survives if ANY of:
  1. it is a key (docs/column_inventory.csv is_key) or appears in the block's Joins lines
  2. it is a date column (is_date) — every question filters anchor-relative dates
  3. it shares a token with the question, under the BM25 tokeniser
  4. top-up: highest-scoring remaining lines until max(8, 50% of the block's columns) are kept

The header (Type/Grain/Description) and the whole Joins section are never narrowed: dropping
a join makes a table unusable rather than smaller. Omissions are marked, because a silently
truncated column list is a different corpus and the model cannot tell.

The marker is a stated risk, not a free win: it tells the model the schema is incomplete,
which is the surface v4 turned into 128 refusals and C1 already turned into 53. The
false-refusal count is the tripwire, reported per run against C1's 53.
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

from retrieval import bm25 as bm25_mod                        # noqa: E402

INVENTORY = os.path.join(ROOT, "warehouse", "column_inventory.csv")
COL_LINE = re.compile(r"^- (\w+) — ")
MIN_KEPT = 8
MIN_FRACTION = 0.5


def load_inventory():
    keys, dates = set(), set()
    with open(INVENTORY) as fh:
        for row in csv.DictReader(fh):
            t, c = row["table_name"], row["column_name"]
            if row["is_key"].strip().lower() in ("true", "1", "yes"):
                keys.add((t, c))
            if row["is_date"].strip().lower() in ("true", "1", "yes"):
                dates.add((t, c))
    return keys, dates


def narrow_block(table, text, question, keys, dates):
    """Return (narrowed_text, kept, dropped). Non-table chunks are returned untouched."""
    lines = text.splitlines(keepends=True)
    col_idx = [i for i, l in enumerate(lines) if COL_LINE.match(l)]
    if not col_idx:
        return text, [], []

    joins_blob = "".join(lines[max(col_idx) + 1:])
    qtok = set(bm25_mod.tokenize(question))
    scored = []
    for i in col_idx:
        name = COL_LINE.match(lines[i]).group(1)
        ltok = set(bm25_mod.tokenize(lines[i]))
        overlap = len(qtok & ltok)
        must = ((table, name) in keys or (table, name) in dates
                or re.search(rf"\b{re.escape(name)}\b", joins_blob) is not None)
        scored.append((i, name, must, overlap))

    keep = {i for i, _, must, _ in scored if must}
    keep |= {i for i, _, _, ov in scored if ov > 0}
    floor = max(MIN_KEPT, int(round(MIN_FRACTION * len(col_idx))))
    if len(keep) < floor:
        for i, _, _, ov in sorted(scored, key=lambda s: (-s[3], s[0])):
            if len(keep) >= floor:
                break
            keep.add(i)

    dropped = [n for i, n, _, _ in scored if i not in keep]
    kept = [n for i, n, _, _ in scored if i in keep]
    if not dropped:
        return text, kept, []

    out, marker_at = [], max(col_idx)
    for i, l in enumerate(lines):
        if i in col_idx and i not in keep:
            continue
        out.append(l)
        if i == marker_at:
            out.append(f"- ({len(dropped)} further columns omitted)\n")
    return "".join(out), kept, dropped


def narrow_context(chunk_ids, by_id, question, order):
    """Assemble the C2 context from C1's chunk selection."""
    keys, dates = load_inventory()
    parts, detail = [], {}
    for cid in sorted(chunk_ids, key=order.get):
        text = by_id[cid]["text"]
        if cid.startswith("_"):
            parts.append(text)
            continue
        narrowed, kept, dropped = narrow_block(cid, text, question, keys, dates)
        parts.append(narrowed)
        detail[cid] = {"kept": kept, "dropped": dropped}
    return "".join(parts), detail
