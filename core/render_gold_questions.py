#!/usr/bin/env python3
"""
core/render_gold_questions.py — render core/gold_questions.md from core/gold_questions.py.

gold_questions.py is the single source of truth: SPEC holds the enforced contract (tables,
columns, DISTINCT, date requirements, decline reasons) and PROSE holds the human text
(question, difficulty, shape/refusal narrative). This script renders the markdown so the
two can never drift — tests/grader_checks.py fails if the committed file differs from what
this produces.

    python core/render_gold_questions.py            # write core/gold_questions.md
    python core/render_gold_questions.py --check     # exit 1 if the file is stale
"""
import os
import sys
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from core import gold_questions  # noqa: E402

DOC = os.path.join(ROOT, "core", "gold_questions.md")
BLIND = os.path.join(HERE, "gold_questions_blind.md")
CATS = ["TRAP", "RETRIEVAL_HARD", "BASELINE", "DECLINE"]
CAT_TITLE = {"TRAP": "TRAP questions", "RETRIEVAL_HARD": "RETRIEVAL_HARD questions (verbatim)",
             "BASELINE": "BASELINE questions (single table, unambiguous)",
             "DECLINE": "DECLINE questions (must decline and say why)"}


def lst(xs):
    return ", ".join(xs) if xs else "—"


def render_reason(groups):
    return " ; ".join(" / ".join(f"`{k}`" for k in g) for g in groups)


def render():
    S, P = gold_questions.SPEC, gold_questions.PROSE
    by_cat = {c: [q for q in S if S[q]["category"] == c] for c in CATS}
    counts = {c: len(by_cat[c]) for c in CATS}
    total = sum(counts.values())
    trap_ids = sorted(S[q]["trap"] for q in by_cat["TRAP"])
    decline_trap = sorted(S[q]["trap"] for q in by_cat["DECLINE"] if S[q].get("trap"))

    o = []
    def w(s=""):
        o.append(s)

    w("# Gold question set")
    w()
    w("The evaluation question set for the wine & spirits warehouse. Each question carries a")
    w("*shape assertion*: the tables and columns a correct query must name, and the ones it")
    w("must not.")
    w()
    w("> **What a PASS means.** The result matches the reference **and** the query names the")
    w("> required objects. It does **not** mean the query is right for the right reason: the")
    w("> shape assertion is a name-presence test over the candidate's syntax tree and cannot")
    w("> establish that the number was derived from the objects it names. What discriminates a")
    w("> right answer from a wrong one is the **result** comparison — all 38 documented wrong")
    w("> queries in `docs/known_traps.md` are caught by result, not by shape")
    w("> (`eval/test_harness.py` check [2]), and `db/trap_firing_check.py` checks each gap —")
    w("> 27 of 38 against a predicted magnitude band, the other 11 for direction only. The shape")
    w("> assertion is a secondary filter that catches a right number reached by an explicitly")
    w("> forbidden path. See `docs/eval_limitations.md`.")
    w()
    w("> **Generated file — do not edit by hand.** This document is rendered from")
    w("> `eval/gold_spec.py` (the single source of truth) by `eval/gen_gold_questions.py`.")
    w("> Edit the spec and regenerate; `eval/test_harness.py` fails if this file is stale.")
    w()
    w("## Categories and counts")
    w()
    w("| Category | Count |")
    w("|---|---|")
    for c in CATS:
        w(f"| {c} | {counts[c]} |")
    w(f"| **Total** | **{total}** |")
    w()
    w("## Trap coverage")
    w()
    w(f"Traps with exactly one TRAP question (T-id = trap number): "
      f"{', '.join(str(t) for t in trap_ids)} — {len(trap_ids)} traps.")
    if decline_trap:
        w()
        w(f"**Trap {', '.join(str(t) for t in decline_trap)} is covered by a DECLINE, not a TRAP** "
          f"(D06): declining to merge a district (reps) with a region (ambassadors) is the correct "
          f"behaviour, so grading it as a TRAP would accept a query that should not be written.")
    w()
    w("**Trap 32** (`depletion_measurement.metric_1..3`) is deliberately **not** turned into a")
    w("question and is reported as uncoverable: the metric columns are spare, provider-defined,")
    w("and have no business meaning, so any question would be contrived. The hazard stays covered")
    w("structurally by `db/verify.py` (assertion 32) and `db/trap_firing_check.py`.")
    w()
    w("## Field key")
    w()
    w("- **required / forbidden tables**, **required / forbidden columns**: the tables and the")
    w("  measure/flag/date that decide right vs wrong. Enforced as name presence in the")
    w("  candidate's syntax tree, not as proof that the value came from them.")
    w("- **needs de-duplication**: whether correctness depends on removing duplicates. Satisfied")
    w("  by `DISTINCT`, by `GROUP BY`, or by a semi-join — all three de-duplicate.")
    w("- **period column**: the business date the period should be filtered on (n/a if none);")
    w("  **forbidden date columns**: audit dates a period filter must not use. Enforced as name")
    w("  presence: the check sees that the column is mentioned, not that the filter used it.")
    w("- **shape assertion**: the gradeable contract in words.")
    w("- DECLINE questions carry a **required reason substance** (keyword groups); the refusal is")
    w("  correct only when it names a keyword from every group.")

    for c in CATS:
        w()
        w("---")
        w()
        w(f"# {CAT_TITLE[c]}")
        for qid in by_cat[c]:
            s, p = S[qid], P[qid]
            trap = s.get("trap")
            trapref = str(trap) if trap else "—"
            w()
            w(f'### {qid} — "{p["q"]}"')
            w(f"- **category**: {s['category']} · **trap ref**: {trapref} · **difficulty**: {p['difficulty']}")
            if c == "DECLINE":
                w(f"- **required reason substance**: {render_reason(s['reason'])}")
                w(f"- **should say**: {p['shape']}")
            else:
                w(f"- **required tables**: {lst(s['rt'])}")
                w(f"- **forbidden tables**: {lst(s['ft'])}")
                w(f"- **required columns**: {lst(s['rc'])}")
                w(f"- **forbidden columns**: {lst(s['fc'])}")
                w(f"- **needs de-duplication**: {'yes' if s.get('distinct') else 'no'}")
                w(f"- **period column**: {' / '.join(s['dreq']) if s['dreq'] else 'n/a'}")
                if s.get("dforb"):
                    w(f"- **forbidden date columns**: {lst(s['dforb'])}")
                w(f"- **shape assertion**: {p['shape']}")
                if p.get("caveat"):
                    w(f"- **ground truth caveat**: {p['caveat']}")

    w()
    w("---")
    w()
    w("# Reporting")
    w()
    w("## Distribution across categories")
    w()
    w("| Category | IDs | Count |")
    w("|---|---|---|")
    for c in CATS:
        ids = by_cat[c]
        rng = f"{ids[0]}–{ids[-1]}" if len(ids) > 1 else ids[0]
        w(f"| {c} | {rng} | {counts[c]} |")
    w(f"| **Total** | | **{total}** |")
    w()
    w("## Notes for STEP 2")
    w()
    w("- Some questions name a specific entity to make the reference query concrete "
      f"({', '.join(gold_questions.ENTITIES.get(k, '') for k in ['alloc_release','forecast_sku','t21_territory'])}, "
      "label `Chateau Reserve 3`, `Producer 12`). These are pinned to real ids/values in the built")
    w("  database and each reference query is confirmed non-empty/non-null.")
    w("- Reference SQL and the harness are STEP 2. Reference queries are ground truth and must never")
    w("  be indexed or reused as retrieval exemplars (see `eval/reference/README.md`).")
    w()
    return "\n".join(o) + "\n"


def render_blind():
    """The blind-session input: question id and question text ONLY, for the answerable
    questions. No category, no trap reference, no required/forbidden tables or columns,
    no difficulty — nothing that would leak the shape assertion to whoever answers."""
    S, P = gold_questions.SPEC, gold_questions.PROSE
    ids = [q for q in S if S[q]["category"] != "DECLINE"]
    o = ["# Blind input",
         "",
         "Answer each question with a single DuckDB SQL query against the wine warehouse.",
         f"{len(ids)} questions.",
         ""]
    for qid in ids:
        o.append(f"{qid}. {P[qid]['q']}")
    o.append("")
    return "\n".join(o)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="exit 1 if core/gold_questions.md is stale")
    args = ap.parse_args()
    content = render()
    if args.check:
        stale = []
        if (open(DOC).read() if os.path.exists(DOC) else "") != content:
            stale.append("core/gold_questions.md")
        if (open(BLIND).read() if os.path.exists(BLIND) else "") != render_blind():
            stale.append("core/gold_questions_blind.md")
        if stale:
            print(f"STALE: {', '.join(stale)} — run: python core/render_gold_questions.py", file=sys.stderr)
            sys.exit(1)
        print("core/gold_questions.md and core/gold_questions_blind.md are up to date with core/gold_questions.py")
    else:
        with open(DOC, "w") as f:
            f.write(content)
        blind = render_blind()
        with open(BLIND, "w") as f:
            f.write(blind)
        print(f"wrote {os.path.relpath(DOC, ROOT)} ({len(gold_questions.SPEC)} questions) and "
              f"{os.path.relpath(BLIND, ROOT)} ({blind.count(chr(10) + 'T') + blind.count(chr(10) + 'R') + blind.count(chr(10) + 'B')} answerable)")
