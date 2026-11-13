"""
post_freeze/token_ratio.py — C0 v3's prompt tokens against C4's, summed from the logs.

Every record carries `prompt_tokens`, the input token count the provider reported for that call.
This sums it over eval/runs/stage4/C0_raw_v3.jsonl and eval/runs/stage4/C4_raw.jsonl in two
scopes — every record, and the answerable questions only — and divides. It also prints C0 v3's
per-record minimum, median and maximum, which are the provider's own count of what one
full-schema prompt costs.

What the logs can and cannot hold. The orchestrator writes ONE record per (question, run) after
its retry loop, from the last attempt's completion, so `prompt_tokens` is the final attempt's
count; an earlier attempt of a retried call leaves no token count anywhere in the log. The number
of records with attempts > 1 is printed beside every sum, so a reader can see whether that gap
is empty.

No published figure is written into this file, so nothing it prints can be a literal.

    python3 post_freeze/token_ratio.py
"""
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions as gold_spec                                            # noqa: E402

OUT = os.path.join(HERE, "prompt_token_ratio.json")
LOGS = {"C0 v3": "runs/generation/C0_raw_v3.jsonl", "C4": "runs/generation/C4_raw.jsonl"}
FIELD = "prompt_tokens"
ANSWERABLE = {q for q, s in gold_spec.SPEC.items() if s["category"] != "DECLINE"}


def load(rel):
    return [json.loads(ln) for ln in open(os.path.join(ROOT, rel), encoding="utf-8")
            if ln.strip()]


def summarise(records):
    missing = [r for r in records if not isinstance(r.get(FIELD), int)]
    if missing:
        raise SystemExit(f"{len(missing)} records carry no integer {FIELD}; a sum would be short")
    scopes = {"all_records": records,
              "answerable_only": [r for r in records if r["question_id"] in ANSWERABLE]}
    return {
        "records": len(records),
        "usage_reported_false": sum(1 for r in records if r.get("usage_reported") is not True),
        "records_with_attempts_gt_1": sum(1 for r in records if (r.get("attempts") or 1) > 1),
        "records_with_error_class": sum(1 for r in records if r.get("error_class")),
        "sums": {k: {"records": len(v), FIELD: sum(r[FIELD] for r in v)}
                 for k, v in scopes.items()},
    }


def distribution(records):
    pt = [r[FIELD] for r in records]
    per_q = {}
    for r in records:
        per_q.setdefault(r["question_id"], set()).add(r[FIELD])
    return {"min": min(pt), "median": statistics.median(pt), "max": max(pt),
            "distinct_values": len(set(pt)),
            "questions_whose_count_varies_across_runs": sorted(q for q, v in per_q.items()
                                                               if len(v) > 1),
            "rules_hash_values": len({r.get("rules_hash") for r in records}),
            "prompt_hash_values": len({r.get("prompt_hash") for r in records}),
            "questions": len(per_q)}


def main():
    recs = {k: load(v) for k, v in LOGS.items()}
    s = {k: summarise(v) for k, v in recs.items()}
    ratio = {scope: round(s["C0 v3"]["sums"][scope][FIELD] / s["C4"]["sums"][scope][FIELD], 4)
             for scope in s["C0 v3"]["sums"]}
    dist = {"all_records": distribution(recs["C0 v3"]),
            "answerable_only": distribution([r for r in recs["C0 v3"]
                                             if r["question_id"] in ANSWERABLE])}
    out = {"what": "provider-reported prompt tokens, summed per log, and C0 v3 / C4",
           "field": FIELD,
           "retries": "one record per (question, run), written from the last attempt; an "
                      "earlier attempt of a retried call leaves no token count in the log",
           "logs": {k: {"log": LOGS[k], **s[k]} for k in LOGS},
           "ratio_C0_v3_over_C4": ratio,
           "C0_v3_per_record": dist}
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(out, indent=1, ensure_ascii=False) + "\n")

    for k in LOGS:
        x = s[k]
        print(f"{k:6} {LOGS[k]}: {x['records']} records, usage_reported false "
              f"{x['usage_reported_false']}, attempts>1 {x['records_with_attempts_gt_1']}, "
              f"error_class set {x['records_with_error_class']}")
        for scope, v in x["sums"].items():
            print(f"         {scope:16} {v['records']:4} records  {FIELD} {v[FIELD]:>11,}")
    for scope, r in ratio.items():
        print(f"ratio C0 v3 / C4, {scope:16} {r}")
    for scope, d in dist.items():
        print(f"C0 v3 per record, {scope:16} min {d['min']:,}  median {d['median']:,}  "
              f"max {d['max']:,}  ({d['distinct_values']} distinct; varies across runs for "
              f"{d['questions_whose_count_varies_across_runs'] or 'no question'}; "
              f"{d['rules_hash_values']} rules_hash, {d['prompt_hash_values']} prompt_hash "
              f"over {d['questions']} questions)")
    print(f"wrote {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
