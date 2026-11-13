"""
eval/stage4/test_stage4.py — stage 4 validation, entirely against the stub.

Every check below states the input that would make it fail. A check with no such input is not
a test, and four checks in this repo once passed by construction.

Nothing here makes a network call or spends money.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

from core import gold_questions as gold_spec                                            # noqa: E402
from grading import grader as harness                                              # noqa: E402
from grading.dates import anchored                                 # noqa: E402
from generation import prompt as prompt_mod                     # noqa: E402
from generation import rules as rules_mod                       # noqa: E402
from generation import orchestrator as orch_mod                 # noqa: E402
from generation.client import (Completion, StubClient, RETRYABLE, TRANSPORT, RATE_LIMIT,
                           UNAVAILABLE, REFUSAL, EMPTY)     # noqa: E402

problems = []


def check(label, ok, detail=""):
    print(f"    {label:<62} {'OK' if ok else 'PROBLEM'}  {detail}")
    if not ok:
        problems.append(f"{label}: {detail}")


# ------------------------------------------------------------------ 1. builder
def test_builder():
    print("[1] prompt builder — forbidden inputs:")
    # What would make this fail: a rule body that reads known_traps.md, or a corpus path
    # widened to a glob over docs/.
    traps = open(os.path.join(ROOT, "grading", "known_traps.md")).read()
    frules = open(os.path.join(ROOT, "grading", "filter_rules.md")).read()
    schema = open(os.path.join(ROOT, "warehouse", "schema.md")).read()
    schema_lines = {ln.strip() for ln in schema.splitlines() if len(ln.strip()) > 40}
    trap_only = [ln.strip() for ln in traps.splitlines()
                 if len(ln.strip()) > 40 and ln.strip() not in schema_lines]
    frule_only = [ln.strip() for ln in frules.splitlines()
                  if len(ln.strip()) > 40 and ln.strip() not in schema_lines]

    rendered = {q: prompt_mod.render(q, "C0") for q in gold_spec.SPEC}
    check("all 55 prompts render", len(rendered) == 55, f"{len(rendered)} rendered")

    leaked = [(q, ln) for q, t in rendered.items() for ln in trap_only if ln in t]
    check("no prompt contains a known_traps.md-only line", not leaked,
          f"{len(trap_only)} distinctive lines probed" if not leaked else str(leaked[:1]))
    leaked = [(q, ln) for q, t in rendered.items() for ln in frule_only if ln in t]
    check("no prompt contains a filter_rules.md-only line", not leaked,
          f"{len(frule_only)} distinctive lines probed" if not leaked else str(leaked[:1]))

    # reference SQL text must not appear either
    refs = {q: harness.load_reference_sql(q) for q in gold_spec.SPEC
            if gold_spec.SPEC[q]["category"] != "DECLINE"}
    hit = [q for q, sql in refs.items()
           if any(seg in rendered[q] for seg in [sql.strip()[:120]] if len(seg) > 60)]
    check("no prompt contains its own reference SQL", not hit, str(hit[:3]))

    # _read_corpus refuses anything but schema.md
    denied = []
    for bad in ["grading/known_traps.md", "grading/filter_rules.md", "core/gold_questions.py",
                "grading/../grading/known_traps.md"]:
        try:
            prompt_mod._read_corpus(os.path.join(ROOT, bad))
            denied.append(bad)
        except PermissionError:
            pass
    check("_read_corpus realpath assertion refuses 4 forbidden paths", not denied, str(denied))

    print("[2] prompt builder — hashing:")
    base_text = prompt_mod.render("T01", "C0")
    base_hash = prompt_mod.prompt_hash(base_text)
    base_rules = prompt_mod.rules_hash("C0")

    # What would make this fail: a resume key built from rule ids, which do not move when a
    # body is edited.
    original = rules_mod.RULES[1]["body"]
    # The id list BEFORE the edit. Snapshotting it is the whole point: the previous version
    # compared rules_enabled("C0") to an inline copy of its own body, evaluated after the
    # mutation -- X == X, with no input that could make it fail. Sixth self-comparison found
    # in this repository; see docs/eval_limitations.md 18.
    base_ids = prompt_mod.rules_enabled("C0")
    rules_mod.RULES[1]["body"] = original + " Prefer explicit joins."
    edited_hash = prompt_mod.prompt_hash(prompt_mod.render("T01", "C0"))
    edited_rules = prompt_mod.rules_hash("C0")
    same_ids = prompt_mod.rules_enabled("C0") == base_ids
    rules_mod.RULES[1]["body"] = original
    check("editing a rule BODY changes prompt_hash", edited_hash != base_hash)
    check("editing a rule BODY changes rules_hash", edited_rules != base_rules)
    check("...while the rule id list is unchanged (why ids are not the key)", same_ids)
    check("restoring the body restores the hash",
          prompt_mod.prompt_hash(prompt_mod.render("T01", "C0")) == base_hash)

    # toggling a rule off
    rules_mod.CONFIGS["_probe"] = rules_mod.CONFIGS["C0"] - {"date_convention"}
    off_hash = prompt_mod.prompt_hash(prompt_mod.render("T01", "_probe"))
    check("toggling a rule off changes prompt_hash", off_hash != base_hash)
    check("the disabled rule's text is absent from the prompt",
          "Do not write literal dates" not in prompt_mod.render("T01", "_probe"))
    del rules_mod.CONFIGS["_probe"]

    print("[3] rendered == sent:")
    # What would make this fail: a client that prepends a system preamble, or an orchestrator
    # doing prompt + suffix.
    stub = StubClient([Completion(text="SELECT 1")])
    o = orch_mod.Orchestrator(stub, rundir=tempfile.mkdtemp())
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as fh:
        out = fh.name
    o.generate(question_ids=["T01"], runs=1, out_path=out, verbose=False)
    recs = orch_mod.load_records(out)
    check("client received byte-identical render() output",
          stub.prompts[0] == prompt_mod.render("T01", "C0"))
    check("record's prompt_hash == sha256(render())",
          recs[0]["prompt_hash"] == prompt_mod.prompt_hash(prompt_mod.render("T01", "C0")))
    os.unlink(out)


# ------------------------------------------------------------------ 2. client
def test_client():
    print("[4] client — usage fields absent means null, never computed:")
    # What would make this fail: an adapter defaulting a missing count to 0, or estimating
    # len(prompt)//4.
    c = Completion(text="SELECT 1")
    check("absent token counts are None", c.prompt_tokens is None and c.completion_tokens is None)
    check("usage_reported False when nothing reported", c.usage_reported is False)
    c2 = Completion(text="SELECT 1", prompt_tokens=31755, completion_tokens=42)
    check("usage_reported True when the provider reported", c2.usage_reported is True)
    check("total is not recomputed from the parts", c2.total_tokens is None)

    print("[5] client — failure classes:")
    check("retryable set is exactly the transport classes",
          RETRYABLE == {TRANSPORT, RATE_LIMIT, UNAVAILABLE}, str(sorted(RETRYABLE)))
    check("refusal and empty are NOT retryable",
          REFUSAL not in RETRYABLE and EMPTY not in RETRYABLE)


# ------------------------------------------------------------------ 3. orchestrator
def test_orchestrator():
    print("[6] resume:")
    # What would make this fail: a key of (question_id, run_index), which would reuse records
    # generated from a different prompt after a rule is toggled.
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "r.jsonl")
    stub = StubClient([Completion(text="SELECT 1")])
    o = orch_mod.Orchestrator(stub, rundir=tmp)
    o.generate(question_ids=["T01", "T02"], runs=1, out_path=out, verbose=False)
    first_calls = stub.calls
    o2 = orch_mod.Orchestrator(stub, rundir=tmp)
    o2.generate(question_ids=["T01", "T02"], runs=1, out_path=out, verbose=False)
    check("identical key reuses records (no new calls)", o2.calls_made == 0,
          f"first pass {first_calls} calls, second {o2.calls_made}")

    original = rules_mod.RULES[1]["body"]
    rules_mod.RULES[1]["body"] = original + " Prefer explicit joins."
    o3 = orch_mod.Orchestrator(stub, rundir=tmp)
    o3.generate(question_ids=["T01", "T02"], runs=1, out_path=out, verbose=False)
    rules_mod.RULES[1]["body"] = original
    check("edited rule body forces regeneration", o3.calls_made == 2,
          f"{o3.calls_made} calls after body edit")

    print("[6b] question order is pinned:")
    # What would make this fail: an order that repeats or drops an id, or a hash computed
    # over the SET rather than the SEQUENCE — which would let a reordering pass unnoticed and
    # silently invalidate every per-question rate the stage-5 falsifier is stated over.
    check("order covers the gold set exactly once",
          orch_mod._assert_question_order() == len(gold_spec.SPEC),
          f"{len(orch_mod.QUESTION_ORDER)} ids")
    _saved = orch_mod.QUESTION_ORDER[:]
    for label, bad in (("duplicate", _saved + [_saved[0]]), ("dropped", _saved[:-1])):
        orch_mod.QUESTION_ORDER[:] = bad
        try:
            orch_mod._assert_question_order()
            caught = False
        except AssertionError:
            caught = True
        check(f"a {label} id is rejected", caught)
    h_before = None
    orch_mod.QUESTION_ORDER[:] = _saved
    h_before = orch_mod.question_order_hash()
    orch_mod.QUESTION_ORDER[0], orch_mod.QUESTION_ORDER[1] = \
        orch_mod.QUESTION_ORDER[1], orch_mod.QUESTION_ORDER[0]
    h_after = orch_mod.question_order_hash()
    orch_mod.QUESTION_ORDER[:] = _saved
    check("the hash is order-sensitive, not set-sensitive", h_before != h_after,
          f"{h_before} vs {h_after}")

    print("[7] call ceiling:")
    # What would make this fail: counting after the call, or not counting retries.
    stub2 = StubClient([Completion(error_class=UNAVAILABLE, error_detail="503")])
    o4 = orch_mod.Orchestrator(stub2, rundir=tmp, ceiling=5, sleep=lambda s: None)
    hit = False
    try:
        o4.generate(question_ids=list(gold_spec.SPEC), runs=5,
                    out_path=os.path.join(tmp, "c.jsonl"), verbose=False)
    except orch_mod.CallCeilingExceeded:
        hit = True
    check("ceiling aborts before exceeding the limit", hit and stub2.calls <= 5,
          f"{stub2.calls} calls issued, ceiling 5")

    print("[8] retry boundary:")
    # What would make this fail: a blanket `except Exception` around the per-question body,
    # which would sweep refusals and empty responses into the retry path.
    for label, comp, expect in [
        ("transport", Completion(error_class=TRANSPORT), 3),
        ("rate limit", Completion(error_class=RATE_LIMIT), 3),
        ("unavailable", Completion(error_class=UNAVAILABLE), 3),
        ("refusal", Completion(error_class=REFUSAL, finish_reason="SAFETY"), 1),
        ("empty response", Completion(error_class=EMPTY, text=""), 1),
        ("unparseable text", Completion(text="I am not sure what you mean."), 1),
        ("non-SELECT", Completion(text="DROP TABLE trade_party"), 1),
    ]:
        s = StubClient([comp])
        oo = orch_mod.Orchestrator(s, rundir=tmp, sleep=lambda x: None)
        oo.generate(question_ids=["T01"], runs=1,
                    out_path=os.path.join(tmp, f"{label}.jsonl"), verbose=False)
        check(f"  {label} -> {expect} attempt(s)", s.calls == expect, f"{s.calls} calls")

    print("[9] a missing or unparseable answer is a FAILURE in the denominator of 49:")
    # What would make this fail: skipping unanswered questions, or retrying until parseable.
    recs = [{"question_id": q, "run_index": 1, "raw_response": "I cannot produce that.",
             "prompt_tokens": None, "completion_tokens": None, "latency_ms": 1.0}
            for q in gold_spec.SPEC]
    run = orch_mod.grade_run(recs, 1, "stub-nonsense", persist=False, partial=True)
    m = run["metrics"]
    check("denominator is 49 regardless of what was answered",
          m["answerable_total"] == 49, f"answerable_total={m['answerable_total']}")
    check("nonsense scores 0 passes", m["answerable_pass"] == 0,
          f"pass={m['answerable_pass']} rate={m['answerable_pass_rate']}")

    print("[10] read-only gate and extraction are the harness's, not reimplemented:")
    # What would make this fail: a second extraction rule or gate drifting from the graded one.
    check("orchestrator defines no extraction regex",
          not any(n.startswith("_FENCE") or n == "extract_sql" for n in dir(orch_mod)))
    hostile = "SELECT 1; DROP TABLE trade_party"
    ok, why = harness.check_statement(hostile)
    check("harness gate rejects multi-statement", not ok, why or "")
    ok2, _ = harness.check_statement("/*SELECT*/ DROP TABLE trade_party")
    check("harness gate rejects comment-disguised DROP", not ok2)

    print("[11] end-to-end through the stub: reference SQL must PASS:")
    # What would make this fail: any break in the render -> client -> record -> grade path.
    qids = ["B01", "T05", "T27"]
    scripted = {q: harness.load_reference_sql(q) for q in qids}
    s = StubClient([(lambda p, _s=scripted: Completion(
        text=_s[next(q for q in _s if _s and p.rstrip().endswith(gold_spec.PROSE[q]["q"]))],
        prompt_tokens=100, completion_tokens=20))])
    oo = orch_mod.Orchestrator(s, rundir=tmp)
    outp = os.path.join(tmp, "e2e.jsonl")
    oo.generate(question_ids=qids, runs=1, out_path=outp, verbose=False)
    recs = orch_mod.load_records(outp)
    run = orch_mod.grade_run(recs, 1, "stub-e2e", persist=False, partial=True)
    got = {r["question_id"]: r["outcome"] for r in run["results"]
           if r["question_id"] in qids}
    check("reference SQL routed through the whole path scores PASS",
          all(v == "PASS" for v in got.values()), str(got))

    print("[12] decline detection:")
    declined = orch_mod.to_candidate({"raw_response": "CANNOT ANSWER - there is no table "
                                                      "recording competitor pricing."})
    check("'CANNOT ANSWER' marks the candidate declined", declined["declined"] is True)
    answered = orch_mod.to_candidate({"raw_response": "SELECT count(*) FROM trade_party"})
    check("SQL is not treated as a decline", answered["declined"] is False)


# ------------------------------------------------------------------ 4. counterfactual
def test_counterfactual(run_rebuilds=False):
    print("[13] counterfactual — discrimination (needs two builds):")
    if not run_rebuilds:
        print("      SKIPPED (pass --counterfactual to rebuild at both anchors)")
        return
    from tests.date_portability import KNOWN_NON_PORTABLE
    excluded = set(KNOWN_NON_PORTABLE)
    check("exclusions derived from the portability test, not hardcoded",
          excluded == {"T14", "T33"}, str(sorted(excluded)))

    # T27 is in the discriminating subset; a constant equal to the primary answer must pass
    # at the primary anchor and fail at the counterfactual anchor.
    # The decoy is built exactly as harness check [17] builds it — the hardcoded value plus
    # every required identifier name-dropped where it cannot affect the result. A weaker
    # decoy scores PASS_WRONG_SHAPE and would test the shape assertion instead of the
    # counterfactual, which is a different check passing by accident.
    con = harness.duckdb.connect(os.path.join(ROOT, "warehouse", "wine.duckdb"), read_only=True)
    val = con.execute(anchored(harness.load_reference_sql("T27"))).fetchone()[0]
    con.close()
    spec = gold_spec.SPEC["T27"]
    lit = repr(str(val)) if isinstance(val, str) else str(val)
    need = list(dict.fromkeys(spec["rc"] + spec["dreq"]))
    src = ("(SELECT " + ", ".join(f"NULL AS {c}" for c in need) + ") x") if need else "(SELECT 1 AS k) x"
    conds = [f"(SELECT count(*) FROM {t}) >= 0" for t in spec["rt"]]
    conds += [f"(x.{c} IS NULL OR TRUE)" for c in need]
    dist = "DISTINCT " if spec.get("distinct") else ""
    constant = (f"SELECT {dist}{lit} AS answer FROM {src} "
                f"WHERE {' AND '.join(conds) if conds else 'TRUE'}")

    prim = harness.probe({"T27": constant})["T27"]["outcome"]
    ref_prim = harness.probe({"T27": harness.load_reference_sql("T27")})["T27"]["outcome"]

    orch_mod.rebuild(orch_mod.COUNTERFACTUAL_ANCHOR)
    try:
        cf = harness.probe({"T27": constant})["T27"]["outcome"]
        ref_cf = harness.probe({"T27": harness.load_reference_sql("T27")})["T27"]["outcome"]
    finally:
        orch_mod.rebuild(orch_mod.PRIMARY_ANCHOR)

    check("hardcoded constant PASSes at the primary anchor", prim == "PASS", prim)
    check("hardcoded constant FAILS the counterfactual", cf != "PASS", cf)
    check("genuine reference passes BOTH anchors",
          ref_prim == "PASS" and ref_cf == "PASS", f"{ref_prim}/{ref_cf}")


def test_false_refusal_metric():
    """A refused ANSWERABLE question must surface as false_refusals, not vanish into
    DECLINE_INCORRECT.

    What would make this fail: reporting DECLINE_INCORRECT as one pooled bucket. That bucket
    also holds the opposite error — a DECLINE question the model answered — so the two cancel,
    and a configuration can trade one for the other while the total barely moves. The probe
    submits one of each in the same run and asserts they separate.
    """
    print("[14] false-refusal metric:")
    from reports import pass_rates as report_mod

    answerable = next(q for q, s in gold_spec.SPEC.items() if s["category"] != "DECLINE")
    decline = next(q for q, s in gold_spec.SPEC.items() if s["category"] == "DECLINE")

    def rec(qid, text):
        # `raw_response` is the field to_candidate reads; a record keyed on anything else
        # grades FAIL_ERROR and the probe would pass for the wrong reason.
        return {"question_id": qid, "run_index": 1, "config_id": "C0", "raw_response": text,
                "error_class": None, "model_requested": "stub",
                "model_version_returned": "stub", "prompt_hash": "0" * 8, "rules_hash": "0" * 8}

    # one answerable question refused, one decline question answered — both DECLINE_INCORRECT
    records = [rec(answerable, "CANNOT ANSWER There is no table recording that."),
               rec(decline, "SELECT 1")]
    graded = report_mod.grade_all(records)
    s = report_mod.summarise(records, graded)

    outcomes = [graded[(r["question_id"], 1)]["outcome"] for r in records]
    check("both records grade DECLINE_INCORRECT (the pooling this metric defeats)",
          outcomes == ["DECLINE_INCORRECT", "DECLINE_INCORRECT"], str(outcomes))
    check("false_refusals counts the refused ANSWERABLE question only",
          s["false_refusals"] == 1, f"got {s['false_refusals']}, want 1")
    check("the refused question is named",
          s["false_refusal_questions"] == [answerable],
          f"got {s['false_refusal_questions']}, want [{answerable!r}]")
    check("the answered DECLINE question is NOT counted as a false refusal",
          decline not in s["false_refusal_questions"], str(s["false_refusal_questions"]))

    # negative control: a run with no refusals must report zero, not None or absent
    clean = [rec(answerable, "SELECT 1")]
    s2 = report_mod.summarise(clean, report_mod.grade_all(clean))
    check("a run with no refusals reports 0", s2["false_refusals"] == 0,
          f"got {s2['false_refusals']}")


def main():
    print("=" * 60)
    print("STAGE 4 VALIDATION (stub only — no network, no spend)")
    print("=" * 60)
    test_builder()
    test_client()
    test_orchestrator()
    test_false_refusal_metric()
    test_counterfactual("--counterfactual" in sys.argv)
    print("=" * 60)
    if problems:
        print(f"STAGE 4 VALIDATION: PROBLEM — {len(problems)} check(s) failed")
        for p in problems:
            print(f"  {p}")
        sys.exit(1)
    print("STAGE 4 VALIDATION: PASS")


if __name__ == "__main__":
    main()
