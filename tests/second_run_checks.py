"""
tests/second_run_checks.py — checks for the code the second run needs: the three new retrieval
results, the Repair step, the runner with its spending cap, and the dry-run report.

NO MODEL IS CALLED. Every client here is a scripted one, and every log is written to a
temporary folder. Each check says what input makes it fail, and most plant that input. The
plan these check against is docs/predictions/second_run.md.

Needs the database built at the reference anchor (opened read-only) and the dense embedding
model on disk: the lexical-only and dense-only results are rebuilt in memory and compared with
the committed files. The reranked result is not rebuilt here (that takes the cross-encoder
over all 55 questions); it is checked against the saved Rerank result and the recall report.

Run: python3 tests/second_run_checks.py
"""
import inspect
import json
import os
import re
import subprocess
import sys
import tempfile

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

# ---- expected values, written or read before anything under test is imported --------------

with open(os.path.join(ROOT, "docs", "predictions", "second_run.md")) as _fh:
    PLAN = _fh.read()
with open(os.path.join(ROOT, "docs", "predictions", "second_run_addendum_2.md")) as _fh:
    ADDENDUM_2 = _fh.read()
# The second addendum's stop: after this many questions in a row failed in transport.
STOP_AFTER = int(re.search(r"stops after (\d+) consecutive transport failures", ADDENDUM_2).group(1))
# Where the plan puts the logs: "One file per setup in `runs/second_run/`".
PLAN_RUNDIR = os.path.join(ROOT, *re.search(r"One file per setup in `([^`]+)/`", PLAN).group(1).split("/"))
# The plan's own table: setup -> (questions with every needed table, predicted passes, rate).
PLAN_TABLE = {m[0]: (int(m[1]), float(m[2]), float(m[3])) for m in re.findall(
    r"^\| (C[789]) [^|]+\| (\d+) of 49 \| \d+ \| ([\d.]+) \| ([\d.]+)% \|$", PLAN, re.M)}
# The plan's Repair table: control -> first answers of 245 that failed to execute.
PLAN_FAILED = {m[0]: int(m[1]) for m in re.findall(r"^\| (C[04]) [^|]+\| (\d+) \(\d+ database", PLAN, re.M)}
PLAN_BLOCK = re.search(r"```\n(.*?)```", PLAN, re.S).group(1)
PLAN_BLOCK = "\n".join(ln[2:] if ln.startswith("  ") else ln for ln in PLAN_BLOCK.splitlines())
EIGHT_RULES = ["role", "dialect", "read_only", "date_convention", "output_contract", "decline",
               "schema", "question"]
NEW_SETUPS = {"C7": (13000, None, True), "C8": (6500, "bm25", False), "C9": (6500, "dense", False)}
# What the saved first-edition runs cost per run, measured 2026-12-16 from their token counts.
SAVED_COST_PER_RUN = {"C0": 0.541, "C4": 0.109}
CAP = 10.00
with open(os.path.join(ROOT, "reports", "retrieval_recall.json")) as _fh:
    RECALL_AT_13000 = json.load(_fh)["selection_at_budget"]["13,000"]
with open(os.path.join(ROOT, "retrieval", "manifests", "C4.json")) as _fh:
    C4 = json.load(_fh)
SAVED_LOGS = sorted(os.listdir(os.path.join(ROOT, "runs", "generation")))
# The saved results of the full check hold the error output of one command that stops inside
# the manifest loader, and that output names a line number of the loader's file.
with open(os.path.join(ROOT, "freeze", "expected.json")) as _fh:
    SAVED_LOADER_LINES = sorted({int(n) for n in re.findall(r'line (\d+), in load\b', _fh.read())})

import duckdb                                                              # noqa: E402
from core import gold_questions                                           # noqa: E402
from generation import orchestrator as orch                                # noqa: E402
from generation import prompt as prompt_mod                                # noqa: E402
from generation import repair, rules, second_run                           # noqa: E402
from generation import client as client_mod                                # noqa: E402
from generation.client import RATE_LIMIT, TRANSPORT, Completion            # noqa: E402
from grading import grader                                                 # noqa: E402
from reports import second_run_dry_run as dry                              # noqa: E402
from retrieval import chunks as chunks_mod                                 # noqa: E402
from retrieval import freeze_manifest                                      # noqa: E402
from retrieval import retriever as retr_mod                                # noqa: E402

FAILURES = []
ANSWERABLE = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]
BAD_SQL = "SELECT no_such_column FROM trade_party"
ONE_CALL = second_run.priced(second_run.MODEL, 1000, 10, 0)


def check(label, ok, detail=""):
    if not ok:
        FAILURES.append(label)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}{': ' + str(detail) if detail else ''}")


def raised(fn, *a, **k):
    """(exception class name, message) of what fn raises; (None, None) if nothing."""
    try:
        fn(*a, **k)
    except (Exception, SystemExit) as e:                  # noqa: BLE001  (the kind is checked)
        return type(e).__name__, str(e)
    return None, None


class Scripted:
    """A client that calls nothing. It answers "SELECT 1", except that a first prompt for the
    question `fail_on` gets a query that can't run, and a Repair prompt gets `second`."""

    def __init__(self, fail_on=None, second="SELECT 2", usage=True):
        self.fail_on = None if fail_on is None else "Question: " + gold_questions.PROSE[fail_on]["q"]
        self.second, self.usage, self.prompts = second, usage, []

    def complete(self, *, prompt, model):
        self.prompts.append(prompt)
        if "It could not be run." in prompt:
            text = self.second
        elif self.fail_on and prompt.endswith(self.fail_on):
            text = BAD_SQL
        else:
            text = "SELECT 1"
        tokens = dict(prompt_tokens=1000, completion_tokens=10) if self.usage else {}
        return Completion(text=text, latency_ms=len(self.prompts), model_version="scripted",
                          finish_reason="STOP", response_id=f"r{len(self.prompts)}", **tokens)


def records(path):
    return orch.load_records(path)


def main():
    print("second run checks (no model is called)")
    porcelain_before = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                                      capture_output=True, text=True).stdout

    # 1. The prompt. The three new setups carry the same eight rules as C0. Fails if a rule
    #    is added to or dropped from one of them.
    for s in ("C0", "C4", "C7", "C8", "C9"):
        check(f"{s}: the eight rules, in order",
              [r for r, _ in prompt_mod.rules_enabled(s)] == EIGHT_RULES)
    check("one rules hash for the five setups",
          len({prompt_mod.rules_hash(s) for s in second_run.SETUPS}) == 1)
    check("the setups of the runner are the plan's five, in the plan's order",
          second_run.SETUPS == ["C0", "C4", "C7", "C8", "C9"] and second_run.RUNS == 5
          and second_run.REPAIR_ON == ["C0", "C4"] and second_run.MODEL == "gemini-3.5-flash-lite")

    # 2. The three retrieval results are the ones the plan describes.
    man = {s: freeze_manifest.load(s) for s in NEW_SETUPS}
    cost = {c["id"]: c["gemini_est"] for c in chunks_mod.build_chunks()}
    for s, (budget, ranker, reranked) in NEW_SETUPS.items():
        m = man[s]
        check(f"{s}: budget {budget:,}, ranker {ranker}, reranked {reranked}",
              (m["budget"], m.get("ranker"), m["reranked"], m["k"], m["column_narrowing"])
              == (budget, ranker, reranked, None, False))
        e = m["entries"]
        check(f"{s}: one entry for each of the 55 questions, built in the pinned order",
              sorted(e) == sorted(orch.QUESTION_ORDER) and len(e) == 55
              and m["question_order_hash"] == "6146ae72add9")
        # every total is the overhead plus its chunks, and fits unless one chunk is alone
        bad = [q for q in e if e[q]["gemini_est_total"] != retr_mod.PROMPT_OVERHEAD
               + sum(cost[c] for c in e[q]["chunks"])
               or (e[q]["gemini_est_total"] > budget and len(e[q]["chunks"]) > 1)]
        check(f"{s}: every total is its chunks' cost and fits the budget", not bad, bad[:5])
        complete, got, need = dry.recall(e, ANSWERABLE)
        flags = sum(bool(e[q]["reference_complete"]) for q in ANSWERABLE)
        check(f"{s}: questions with every needed table are the plan's count",
              complete == flags == PLAN_TABLE[s][0], (complete, flags, PLAN_TABLE.get(s)))
        provide = freeze_manifest.corpus_provider(s)
        order = {c["id"]: n for n, c in enumerate(chunks_mod.build_chunks())}
        by_id = {c["id"]: c["text"] for c in chunks_mod.build_chunks()}
        q = "T04"
        text, meta = provide(q)
        check(f"{s}: the context of a question is its chunks, whole, in the file's order",
              text == "".join(by_id[c] for c in sorted(e[q]["chunks"], key=order.get))
              and meta["retrieved_chunks"] == e[q]["chunks"])

    #    C8 and C9, rebuilt now from the retrieval code without writing: the committed files
    #    must be what the builder gives. Fails if a file was edited, or the builder changed.
    for s in ("C8", "C9"):
        _, rebuilt = freeze_manifest.freeze(s, write=False)
        check(f"{s}: the committed file is what the builder gives now", rebuilt == man[s])
        e = man[s]["entries"]
        top = "bm25_top" if s == "C8" else "dense_top"
        # the fill reads one ranking alone, in rank order: the chunks are its first ones
        bad = [q for q in e if e[q]["chunks"][:10] != e[q][top][:len(e[q]["chunks"])][:10]]
        check(f"{s}: the chunks are the first of the {top[:-4]} ranking, in order", not bad, bad[:5])
        # hard stop: where the next ranked chunk is known, it would not have fitted
        loose = [q for q in e if len(e[q]["chunks"]) < 10
                 and e[q]["gemini_est_total"] + cost[e[q][top][len(e[q]["chunks"])]] <= 6500]
        check(f"{s}: the next chunk in rank order would not have fitted", not loose, loose[:5])

    #    C7 against two saved computations: the Rerank result (the same reranked order, so
    #    C4's chunks are the start of C7's) and the recall report's selection at 13,000.
    e7, e4 = man["C7"]["entries"], C4["entries"]
    check("C7: the rankings recorded are C4's, question by question",
          all(e7[q][k] == e4[q][k] for q in e7 for k in ("bm25_top", "dense_top", "fused_top")))
    check("C7: C4's chunks are the first chunks of C7's",
          all(e7[q]["chunks"][:len(e4[q]["chunks"])] == e4[q]["chunks"] for q in e7))
    check("C7: more chunks than C4 on some question, never fewer",
          any(len(e7[q]["chunks"]) > len(e4[q]["chunks"]) for q in e7))
    check("C7: its chunks are the recall report's selection at 13,000, for the 49",
          all(e7[q]["chunks"] == RECALL_AT_13000[q] for q in ANSWERABLE))
    check("C7: the cross-encoder is C4's", man["C7"]["cross_encoder"] == C4["cross_encoder"]
          and man["C7"]["union_top_k_each"] == C4["union_top_k_each"])

    #    The second run's code sits below the loader in the builder's file, so the loader's
    #    open() stays on the line the saved results name. Fails if code is added above it:
    #    the first version of this change did that, and the full check reported a difference.
    src, first = inspect.getsourcelines(freeze_manifest.load)
    opens = [first + i for i, ln in enumerate(src) if "open(" in ln]
    check("the loader's open() is on the line the saved results name",
          opens == SAVED_LOADER_LINES and len(opens) == 1, (opens, SAVED_LOADER_LINES))

    #    The builder refuses a ranker it doesn't know, and one combined with reranking.
    keep = dict(freeze_manifest.CONFIGS)
    try:
        freeze_manifest.CONFIGS["_x"] = {"k": None, "ranker": "cosine"}
        freeze_manifest.CONFIGS["_y"] = {"k": None, "ranker": "bm25", "rerank": True}
        check("an unknown ranker is refused", raised(freeze_manifest.freeze, "_x", write=False)[0] == "ValueError")
        check("a single ranker combined with reranking is refused",
              raised(freeze_manifest.freeze, "_y", write=False)[0] == "ValueError")
    finally:
        freeze_manifest.CONFIGS.clear()
        freeze_manifest.CONFIGS.update(keep)

    # 3. The pre-flight. It holds as the repository stands; then four planted faults, each of
    #    which it must name. Fails if a control's prompt could differ from its saved run, or
    #    another database or retrieval result could pass.
    check("the pre-flight holds", second_run.preflight() == [], second_run.preflight())
    body = rules.RULES[1]["body"]
    try:
        rules.RULES[1]["body"] = body + " Prefer short queries."
        got = second_run.preflight()
        check("a changed prompt rule: both controls differ from their saved logs on all 55 prompts",
              sum("55 prompts differ" in p for p in got) == 2, got)
    finally:
        rules.RULES[1]["body"] = body
    keep_fp = second_run.REFERENCE_FINGERPRINT
    try:
        second_run.REFERENCE_FINGERPRINT = "0" * 32
        check("another database is named", any("not the reference build" in p for p in second_run.preflight()))
    finally:
        second_run.REFERENCE_FINGERPRINT = keep_fp
    keep_new = dict(second_run.NEW_MANIFESTS)
    try:
        second_run.NEW_MANIFESTS["C8"] = (6500, "dense", False)
        check("a retrieval result that isn't the plan's is named",
              any(p.startswith("C8: its retrieval result is not") for p in second_run.preflight()))
    finally:
        second_run.NEW_MANIFESTS.clear()
        second_run.NEW_MANIFESTS.update(keep_new)
    keep_dir = freeze_manifest.MANIFEST_DIR
    with tempfile.TemporaryDirectory() as tmp:
        for f in os.listdir(keep_dir):
            if f != "C9.json":
                os.symlink(os.path.join(keep_dir, f), os.path.join(tmp, f))
        try:
            freeze_manifest.MANIFEST_DIR = tmp
            check("a missing retrieval result is named",
                  "C9: no saved retrieval result" in second_run.preflight())
        finally:
            freeze_manifest.MANIFEST_DIR = keep_dir

    # 4. Repair: when it applies. Planted answers against the real database, read-only.
    con = duckdb.connect(grader.DB_PATH, read_only=True)
    try:
        check("failure() is given the answer and the database, and no question id",
              list(inspect.signature(repair.failure).parameters) == ["con", "raw_response"])
        for label, text in (("a decline", "CANNOT ANSWER The schema holds no stock table."),
                            ("an empty answer", ""), ("no answer", None), ("blank space", "  \n"),
                            ("a query that runs", "SELECT count(*) FROM trade_party"),
                            ("a query that runs and is wrong", "SELECT 41"),
                            ("a failing query followed by CANNOT ANSWER", BAD_SQL + "\nCANNOT ANSWER")):
            check(f"no Repair for {label}", repair.failure(con, text) is None, repair.failure(con, text))
        err = repair.failure(con, BAD_SQL)
        check("a database error is sent back, first line only",
              err is not None and err.startswith("Binder Error") and "\n" not in err, err)
        err = repair.failure(con, "```sql\nSELECT * FROM read_csv('/etc/passwd')\n```")
        check("a statement the gate refuses is sent back with the gate's reason",
              err is not None and "table function" in err, err)
        err = repair.failure(con, "DROP TABLE trade_party")
        check("a destructive statement is refused by the gate, not run",
              err is not None and "Binder" not in err and "Catalog" not in err
              and con.execute("SELECT count(*) FROM trade_party").fetchone()[0] > 0, err)
        err = repair.failure(con, "The answer is probably the number of accounts.")
        check("prose with no query in it is a statement the gate refuses", err is not None, err)

        # 5. The second prompt is the first, byte for byte, then the plan's block.
        check("the block is the one the plan quotes", repair.TEMPLATE == PLAN_BLOCK.strip("\n"),
              (repair.TEMPLATE, PLAN_BLOCK))
        first = prompt_mod.render("T17", "C0")
        second = repair.repair_prompt(first, BAD_SQL, "Binder Error: x")
        check("the second prompt starts with the first, unchanged", second.startswith(first + "\n\n"))
        check("then the block, with the answer and the error in it",
              second[len(first) + 2:] == PLAN_BLOCK.strip("\n").replace("{first answer}", BAD_SQL)
              .replace("{error}", "Binder Error: x"))
        odd = "SELECT '{error}' FROM trade_party"
        check("an answer that contains {error} is sent back as it is",
              odd in repair.repair_prompt(first, odd, "E") and repair.repair_prompt(first, odd, "E").count("\nE\n") == 1)

        # 6. One Repair pass over planted first answers, with trips on everything that reads
        #    the answer key. Fails if Repair calls twice, calls for an answer that ran, sends
        #    another prompt, or touches the reference queries or the grade.
        def trip(*a, **k):
            raise AssertionError("Repair read the answer key")
        keep_fns = (grader.load_reference_sql, grader.build_reference_cache, grader.grade_one,
                    grader.grade)
        with tempfile.TemporaryDirectory() as tmp:
            provide = freeze_manifest.corpus_provider("C4")

            def first_record(q, run, text):
                p = prompt_mod.render(q, "C4", corpus_override=provide(q)[0])
                return {"config_id": "C4", "question_id": q, "run_index": run, "raw_response": text,
                        "prompt_hash": prompt_mod.prompt_hash(p), "response_id": f"first-{q}-{run}"}
            firsts = [first_record("T17", 1, BAD_SQL), first_record("T01", 1, "SELECT 1"),
                      first_record("D01", 1, BAD_SQL), first_record("D02", 1, "CANNOT ANSWER x"),
                      first_record("T17", 2, BAD_SQL)]
            client = Scripted(second=BAD_SQL)             # the second answer fails too
            o = orch.Orchestrator(client, config_id="C4", rundir=tmp, corpus_provider=provide,
                                  sleep=lambda s: None)
            out = os.path.join(tmp, "C4_repair.jsonl")
            grader.load_reference_sql = grader.build_reference_cache = trip
            grader.grade_one = grader.grade = trip
            try:
                failed, calls = repair.repair_pass(o, firsts, out, con)
                again = repair.repair_pass(o, firsts, out, con)
            finally:
                (grader.load_reference_sql, grader.build_reference_cache, grader.grade_one,
                 grader.grade) = keep_fns
            recs = records(out)
            check("one call for each first answer that failed, and for no other",
                  (failed, calls, len(client.prompts)) == (3, 3, 3)
                  and [(r["question_id"], r["run_index"]) for r in recs]
                  == [("T17", 1), ("D01", 1), ("T17", 2)], (failed, calls, len(client.prompts)))
            check("a question to decline is treated like any other",
                  recs[1]["question_id"] == "D01" and recs[1]["first_error"] == recs[0]["first_error"])
            p17 = prompt_mod.render("T17", "C4", corpus_override=provide("T17")[0])
            check("what the client received is the second prompt, and its hash is recorded",
                  client.prompts[0] == repair.repair_prompt(p17, BAD_SQL, recs[0]["first_error"])
                  and recs[0]["prompt_hash"] == prompt_mod.prompt_hash(client.prompts[0])
                  and recs[0]["first_prompt_hash"] == firsts[0]["prompt_hash"])
            check("never a third call: a second answer that fails gets none, and a second pass calls nothing",
                  again == (3, 0) and len(client.prompts) == 3 and len(records(out)) == 3)
            check("the record says it is a Repair record and keeps the first answer and the error",
                  all(r["step"] == "repair" and r["first_raw_response"] == BAD_SQL
                      and r["first_error"].startswith("Binder Error") for r in recs))
            stale = dict(firsts[0], run_index=3, prompt_hash="0" * 64)
            kind, msg = raised(repair.repair_pass, o, [stale], os.path.join(tmp, "x.jsonl"), con)
            check("a first answer given another prompt is refused, and nothing is called",
                  kind == "RuntimeError" and len(client.prompts) == 3, kind)

            # 7. apply: the second answer takes the place of the first, there and only there.
            after = repair.apply(firsts, recs)
            check("after Repair: repaired pairs carry the second answer, the others their first",
                  [(r["question_id"], r["run_index"], r["repaired"], r["raw_response"]) for r in after]
                  == [("T17", 1, True, BAD_SQL), ("T01", 1, False, "SELECT 1"), ("D01", 1, True, BAD_SQL),
                      ("D02", 1, False, "CANNOT ANSWER x"), ("T17", 2, True, BAD_SQL)])
            good = [dict(r, raw_response="SELECT 2") for r in recs]
            check("after Repair: the first answer is kept beside the second",
                  repair.apply(firsts, good)[0]["raw_response"] == "SELECT 2"
                  and repair.apply(firsts, good)[0]["first_raw_response"] == BAD_SQL)
            check("two Repair records for one answer are refused",
                  raised(repair.apply, firsts, recs + recs[:1])[0] == "ValueError")
            check("a Repair record with no first answer is refused",
                  raised(repair.apply, firsts[1:], recs)[0] == "ValueError")
    finally:
        con.close()

    # 8. The spending cap. Costs first, then the ledger, then the client that asks it.
    check("prices: 0.30 a million tokens in, 2.50 out, thinking added to output",
          abs(second_run.priced("gemini-3.5-flash-lite", 1e6, 0, 0) - 0.30) < 1e-12
          and abs(second_run.priced("gemini-3.5-flash-lite", 0, 4e5, 6e5) - 2.50) < 1e-12)
    check("the cap is the plan's", second_run.CAP_USD == CAP and f"**{CAP:.2f} US dollars**" in PLAN)
    with tempfile.TemporaryDirectory() as tmp:
        led = second_run.Ledger(tmp, cap=2.5 * ONE_CALL)
        inner = Scripted()
        capped = second_run.CappedClient(inner, led, "C0")
        n = 0
        try:
            for _ in range(10):
                capped.complete(prompt="p", model=second_run.MODEL)
                n += 1
        except second_run.SpendingCapReached:
            pass
        check("at the cap no request is made: 3 replies fit under 2.5 calls' worth, the 4th is not asked",
              (n, len(inner.prompts)) == (3, 3) and abs(led.total - 3 * ONE_CALL) < 1e-12, (n, led.total))
        led0 = second_run.Ledger(tmp, cap=0.0)
        inner0 = Scripted()
        kind, _ = raised(second_run.CappedClient(inner0, led0, "C0").complete, prompt="p", model=second_run.MODEL)
        check("a cap of zero asks nothing", kind == "SpendingCapReached" and inner0.prompts == [])

        led = second_run.Ledger(tmp, cap=1.0)
        led.charge("C0", second_run.MODEL, 30000, 100, 0, True, None)
        dear = second_run.priced(second_run.MODEL, 30000, 100, 0)
        led.charge("C0", second_run.MODEL, 100, 1, 0, True, None)
        check("a reply with no token counts is charged as the dearest of its setup",
              led.charge("C0", second_run.MODEL, None, None, None, False, 99) == dear)
        check("with none in its setup, as the dearest of any setup",
              led.charge("C9", second_run.MODEL, None, None, None, False, 99) == dear)
        fresh = second_run.Ledger(tmp, cap=1.0)
        check("with none at all, from the prompt's length, which overstates it",
              fresh.charge("C0", second_run.MODEL, None, None, None, False, 3000)
              == second_run.priced(second_run.MODEL, 1000, 1000, 0) and fresh.unreported == 1)

        class Down:
            def complete(self, *, prompt, model):
                return Completion(error_class=TRANSPORT, error_detail="down")
        led = second_run.Ledger(tmp, cap=1.0)
        second_run.CappedClient(Down(), led, "C0").complete(prompt="p", model=second_run.MODEL)
        check("a transport failure with no reply is not charged", led.total == 0.0)

    # 9. The runner, end to end, with the scripted client: two rounds, then Repair. Fails if
    #    the rounds aren't interleaved, if a record goes anywhere but the folder it was given,
    #    if Repair misses a failed answer, or if the spend isn't the sum over what was saved.
    with tempfile.TemporaryDirectory() as tmp:
        client = Scripted(fail_on="T17")
        res = second_run.run(client, rundir=tmp, runs=2, verbose=False, sleep=lambda s: None)
        logs = {s: records(second_run.first_log(tmp, s)) for s in second_run.SETUPS}
        check("two rounds: 110 first answers per setup, 550 in all",
              all(len(v) == 110 for v in logs.values()) and res["complete_runs"] == 2)
        last1 = max(r["latency_ms"] for v in logs.values() for r in v if r["run_index"] == 1)
        first2 = min(r["latency_ms"] for v in logs.values() for r in v if r["run_index"] == 2)
        order1 = [min(r["latency_ms"] for r in logs[s] if r["run_index"] == 1) for s in second_run.SETUPS]
        check("interleaved: run 1 of every setup is asked before run 2 of any, in the plan's order",
              last1 < first2 and order1 == sorted(order1), (last1, first2, order1))
        check("each run asks the 55 questions in the pinned order",
              all([r["question_id"] for r in v if r["run_index"] == 1] == orch.QUESTION_ORDER
                  for v in logs.values()))
        check("each control's records carry the prompt hashes of its saved log",
              all({r["question_id"]: r["prompt_hash"] for r in logs[s]}
                  == second_run.saved_prompt_hashes(second_run.CONTROLS[s]) for s in second_run.CONTROLS))
        reps = {s: records(second_run.repair_log(tmp, s)) for s in second_run.REPAIR_ON}
        check("Repair: one call for each failed first answer of the two controls, after every first answer",
              all([(r["question_id"], r["run_index"]) for r in v] == [("T17", 1), ("T17", 2)]
                  for v in reps.values())
              and min(r["latency_ms"] for v in reps.values() for r in v) > 550
              and res["repair"] == {s: {"failed_first_answers": 2, "calls_now": 2} for s in reps})
        check("no Repair log for a setup the plan doesn't repair",
              sorted(os.listdir(tmp)) == sorted([f"{s}.jsonl" for s in second_run.SETUPS]
                                                + [f"{s}_repair.jsonl" for s in second_run.REPAIR_ON]))
        check("the spend is the cost of the 554 replies, and a new ledger reads the same from the folder",
              len(client.prompts) == 554 and abs(res["spent_usd"] - 554 * ONE_CALL) < 1e-9
              and abs(second_run.Ledger(tmp).total - res["spent_usd"]) < 1e-9, res["spent_usd"])
        before = len(client.prompts)
        res2 = second_run.run(client, rundir=tmp, runs=2, verbose=False, sleep=lambda s: None)
        check("a second start in the same folder asks nothing again",
              len(client.prompts) == before and res2["complete_runs"] == 2)

    with tempfile.TemporaryDirectory() as tmp:
        client = Scripted()
        res = second_run.run(client, rundir=tmp, runs=2, cap=100.5 * ONE_CALL, verbose=False,
                             sleep=lambda s: None)
        check("stopped by the cap in round 1: 101 requests, no complete run, and it says so",
              len(client.prompts) == 101 and res["complete_runs"] == 0
              and res["stopped_by_cap"] is not None and "no further request" in res["stopped_by_cap"],
              (len(client.prompts), res["complete_runs"]))
        check("what was saved before the stop is kept",
              len(records(second_run.first_log(tmp, "C0"))) == 55
              and len(records(second_run.first_log(tmp, "C4"))) == 46)

    with tempfile.TemporaryDirectory() as tmp:
        client = Scripted()
        keep_fp = second_run.REFERENCE_FINGERPRINT
        try:
            second_run.REFERENCE_FINGERPRINT = "0" * 32
            kind, msg = raised(second_run.run, client, rundir=tmp, runs=1, verbose=False)
        finally:
            second_run.REFERENCE_FINGERPRINT = keep_fp
        check("a failed pre-flight stops the run before any request",
              kind == "SystemExit" and "PRE-FLIGHT FAILED" in msg and client.prompts == []
              and os.listdir(tmp) == [])

    #    Without --run the command line builds no client and calls nothing.
    p = subprocess.run([sys.executable, os.path.join(ROOT, "generation", "second_run.py")],
                       capture_output=True, text=True, cwd=ROOT,
                       env=dict(os.environ, GEMINI_API_KEY="", PYTHONDONTWRITEBYTECODE="1"))
    check("the command without --run exits 0 and says nothing was called",
          p.returncode == 0 and "pre-flight: holds" in p.stdout and "nothing called" in p.stdout,
          (p.returncode, p.stdout[-200:], p.stderr[-200:]))

    # 10. The dry-run report. The rule's arithmetic on the finding itself; the plan's table;
    #     the saved runs' cost; and the committed report against what the script writes now.
    passes, attempts, rate = dry.predicted(38)
    check("the rule gives the finding back: 38 questions, 97.0 passes of 190",
          abs(passes - 97.0) < 1e-9 and attempts == 190 and abs(rate - 97 / 245) < 1e-12)
    entries = {"Q1": {"reference_tables": ["a", "b"], "chunks": ["a", "b", "_register"]},
               "Q2": {"reference_tables": ["a", "c"], "chunks": ["a"]},
               "Q3": {"reference_tables": ["_a"], "chunks": ["_a"]}}
    check("recall on a planted set: a non-table chunk is not a table",
          dry.recall(entries, ["Q1", "Q2", "Q3"]) == (1, 3, 5))
    res, problems = dry.compute()
    check("the dry run finds the three retrieval results", problems == [] and res is not None, problems)
    for s, (n, want_passes, want_rate) in PLAN_TABLE.items():
        got = res["setups"][s]
        check(f"{s}: count, predicted passes and rate are the plan's",
              (got["complete"], round(got["predicted_passes"], 1), round(100 * got["predicted_rate"], 1))
              == (n, want_passes, want_rate), (got["complete"], got["predicted_passes"]))
    check("the plan's table has the three setups", sorted(PLAN_TABLE) == ["C7", "C8", "C9"])
    check("a control is estimated at what its saved run cost",
          {s: round(res["cost"][s] / 5, 3) for s in SAVED_COST_PER_RUN} == SAVED_COST_PER_RUN,
          {s: res["cost"][s] / 5 for s in SAVED_COST_PER_RUN})
    check("the saved first answers Repair would be called for are the plan's 4 and 31",
          {s: r["failed_of_245"] for s, r in res["repair"].items()} == PLAN_FAILED
          and PLAN_FAILED == {"C0": 4, "C4": 31}, (res["repair"], PLAN_FAILED))
    check("the estimate is the sum of its parts and under the cap",
          abs(res["cost_total"] - sum(res["cost"].values())) < 1e-9 and res["cost_total"] < CAP
          and sorted(res["cost"]) == ["C0", "C4", "C7", "C8", "C9", "Repair"], res["cost_total"])
    with open(dry.OUT_MD) as fh:
        check("the committed report is what the script writes now", fh.read() == dry.render(res) + "\n")
    with open(dry.OUT_JSON) as fh:
        check("the committed JSON is what the script writes now", fh.read() == dry.to_json(res))

    # 12. The second addendum (docs/predictions/second_run_addendum_2.md), and three plants a
    #     validator found that nothing above caught: the model-list check removed, the logs
    #     redirected to runs/generation, a retried failure with usage left uncharged.
    real_load = orch.load_records

    #  a. Where the logs go. Fails if the runner's folder, or run()'s default, is not the plan's.
    check("the logs go to the plan's folder by default",
          second_run.RUNDIR == PLAN_RUNDIR
          and inspect.signature(second_run.run).parameters["rundir"].default == PLAN_RUNDIR
          and second_run.first_log(second_run.RUNDIR, "C0") == os.path.join(PLAN_RUNDIR, "C0.jsonl"),
          os.path.relpath(second_run.RUNDIR, ROOT))

    #  b. --run asks the provider's list first. Fails if the run can start with the model absent
    #     from it. The client class and run() are replaced, so nothing is called.
    class FakeGemini:
        listed, made = [], []

        def __init__(self, *a, **k):
            self.prompts = []
            FakeGemini.made.append(self)

        def list_models(self):
            return list(FakeGemini.listed)

        def complete(self, *, prompt, model):
            self.prompts.append(prompt)
            return Completion(text="SELECT 1")
    started = []
    keep_client, keep_run = client_mod.GeminiClient, second_run.run
    try:
        client_mod.GeminiClient = FakeGemini
        second_run.run = lambda client, *a, **k: started.append((client, a, k)) or {
            "stopped_by_cap": None, "stopped_by_transport_failures": None}
        FakeGemini.listed = ["gemini-3.6-flash", "gemini-2.5-pro"]
        rc_absent = second_run.main(["--run"])
        absent = (rc_absent, len(started), [len(c.prompts) for c in FakeGemini.made])
        FakeGemini.listed = ["gemini-3.6-flash", "gemini-3.5-flash-lite"]
        rc_listed = second_run.main(["--run"])
    finally:
        client_mod.GeminiClient, second_run.run = keep_client, keep_run
    check("--run with the model absent from the provider's list: exit 2, no run started, nothing asked",
          absent == (2, 0, [0]), absent)
    check("--run with the model listed: one run, with that client, in the default folder",
          rc_listed == 0 and len(started) == 1 and started[0][0] is FakeGemini.made[-1]
          and started[0][1:] == ((), {}), (rc_listed, len(started)))

    #  c. A failed attempt that reports usage, then retried: both replies are charged. Fails if
    #     only the attempt that is saved is charged.
    class Flaky:
        def __init__(self, fails):
            self.fails, self.prompts = fails, []

        def complete(self, *, prompt, model):
            self.prompts.append(prompt)
            if len(self.prompts) <= self.fails:
                return Completion(error_class=RATE_LIMIT, error_detail="429", prompt_tokens=1000,
                                  completion_tokens=10)
            return Completion(text="SELECT 1", prompt_tokens=1000, completion_tokens=10)
    with tempfile.TemporaryDirectory() as tmp:
        led = second_run.Ledger(tmp, cap=1.0)
        o = orch.Orchestrator(second_run.CappedClient(Flaky(1), led, "C0"), rundir=tmp,
                              sleep=lambda s: None)
        comp, attempts = o._call("p")
        check("a retried failure that reports usage is charged: 2 attempts, 2 replies' cost",
              attempts == 2 and comp.error_class is None and abs(led.total - 2 * ONE_CALL) < 1e-12,
              (attempts, led.total))

    #  d. Key-shaped text in a provider's error is scrubbed before anything is saved. Each
    #     planted secret needs its own rule: a Google key, a key= value, a bearer token, the
    #     exact value of a *_KEY variable, a long run of key characters.
    google = "AIza" + "Sy" + "Q7v_" * 8 + "x"
    planted = {"google": google, "key=": "k3y-v4lue-0042", "bearer": "ab.cd.ef",
               "env": "w2Plant7Qk9z", "long": "Zq" * 20}
    msg = (f"PermissionDenied: 403 API key not valid. url=https://h/v1/m?key={planted['key=']}&alt=json "
           f"Authorization: Bearer {planted['bearer']}; echo {planted['env']}; {google}; id {planted['long']}")
    os.environ["PLANT_API_KEY"] = planted["env"]
    try:
        class Says:
            def complete(self, *, prompt, model):
                return Completion(error_class=TRANSPORT, error_detail=msg)
        with tempfile.TemporaryDirectory() as tmp:
            got = second_run.CappedClient(Says(), second_run.Ledger(tmp, cap=1.0),
                                          "C0").complete(prompt="p", model=second_run.MODEL).error_detail
        check("each key-shaped string is scrubbed from the error text, and the rest is kept",
              all(v not in got for v in planted.values()) and got.count("[scrubbed]") >= 5
              and "403 API key not valid" in got, got)

        #  e. Five questions in a row failed in transport stop the run, before the next request.
        #     Fails if the runner goes on, or stops at another count.
        class AllDown:
            def __init__(self):
                self.prompts = []

            def complete(self, *, prompt, model):
                self.prompts.append(prompt)
                return Completion(error_class=TRANSPORT, error_detail=msg)
        with tempfile.TemporaryDirectory() as tmp:
            down = AllDown()
            res = second_run.run(down, rundir=tmp, runs=1, verbose=False, sleep=lambda s: None)
            c0 = records(second_run.first_log(tmp, "C0"))
            check(f"{STOP_AFTER} questions in a row failed in transport: {3 * STOP_AFTER} requests, "
                  "then the run stops and says so",
                  second_run.TRANSPORT_STOP == STOP_AFTER == 5 and len(down.prompts) == 3 * STOP_AFTER
                  and [r["question_id"] for r in c0] == orch.QUESTION_ORDER[:STOP_AFTER]
                  and all(second_run.is_transport_failure(r) and r["attempts"] == 3 for r in c0)
                  and "no further request" in (res["stopped_by_transport_failures"] or "")
                  and res["stopped_by_cap"] is None and res["complete_runs"] == 0
                  and res["transport_failures_saved"] == {"C0.jsonl": STOP_AFTER},
                  (len(down.prompts), len(c0), res["stopped_by_transport_failures"]))
            saved = "".join(open(os.path.join(tmp, n)).read() for n in os.listdir(tmp))
            check("the saved logs and the stop message hold none of the planted secrets",
                  "[scrubbed]" in saved and all(v not in saved + (res["stopped_by_transport_failures"] or "")
                                                for v in planted.values()))
    finally:
        del os.environ["PLANT_API_KEY"]

    #  f. A question that failed in transport is not an answer. Within one start it is not asked
    #     again; on the next start it is, and nothing else is. Fails if a transport failure
    #     makes a run complete, is asked again in a later round of the same start, or is never
    #     asked again. Eight questions fail in every setup, never five in a row.
    flaky_q = orch.QUESTION_ORDER[0:4] + orch.QUESTION_ORDER[5:9]
    ends = tuple("Question: " + gold_questions.PROSE[q]["q"] for q in flaky_q)

    class Gappy(Scripted):
        down = True

        def complete(self, *, prompt, model):
            if self.down and prompt.endswith(ends):
                self.prompts.append(prompt)
                return Completion(error_class=TRANSPORT, error_detail="503")
            return super().complete(prompt=prompt, model=model)
    with tempfile.TemporaryDirectory() as tmp:
        gap = Gappy()
        res = second_run.run(gap, rundir=tmp, runs=2, verbose=False, sleep=lambda s: None)
        logs = {s: records(second_run.first_log(tmp, s)) for s in second_run.SETUPS}
        check("first start: 8 questions fail in every setup and round, 3 attempts each, asked once per start",
              len(gap.prompts) == 2 * 47 * 5 + 2 * 8 * 5 * 3 and res["stopped_by_transport_failures"] is None
              and all(sum(map(second_run.is_transport_failure, v)) == 16 and len(v) == 110
                      for v in logs.values()), len(gap.prompts))
        check("first start: no run is complete, and the transport failures are counted apart",
              res["complete_runs"] == 0 and second_run.complete_runs(tmp) == 0
              and res["transport_failures_saved"] == {f"{s}.jsonl": 16 for s in second_run.SETUPS})
        check("first start: transport failures reporting no usage were charged nothing while it ran",
              abs(res["spent_usd"] - 2 * 47 * 5 * ONE_CALL) < 1e-9, res["spent_usd"])
        before = len(gap.prompts)
        gap.down = False
        res2 = second_run.run(gap, rundir=tmp, runs=2, verbose=False, sleep=lambda s: None)
        new = gap.prompts[before:]
        check("next start: exactly the 80 transport failures are asked again, and both runs complete",
              len(new) == 80 and all(p.endswith(ends) for p in new) and res2["complete_runs"] == 2
              and all(len(second_run.answers(records(second_run.first_log(tmp, s)))) == 110
                      for s in second_run.SETUPS), (len(new), res2["complete_runs"]))
        # C0.jsonl, read first, opens with the 4 failures of run 1: no reply with token counts
        # is known yet, so each is charged as 1,000 output tokens (first addendum, section 1);
        # every later one as the dearest reply, one call's worth here.
        check("next start: each saved transport failure without usage is charged as a reply without usage",
              abs(second_run.Ledger(tmp).total - ((2 * 47 * 5 + 80 + 80 - 4) * ONE_CALL
                                                  + 4 * second_run.priced(second_run.MODEL, 0, 1000, 0))) < 1e-9,
              second_run.Ledger(tmp).total)
        third = len(gap.prompts)
        second_run.run(gap, rundir=tmp, runs=2, verbose=False, sleep=lambda s: None)
        check("a third start asks nothing", len(gap.prompts) == third)

    #  g. The same for a Repair call: a Repair call that failed in transport is asked again on
    #     the next start, once. Fails if it is taken as the one Repair answer.
    class RepairDown(Scripted):
        down = True

        def complete(self, *, prompt, model):
            if self.down and "It could not be run." in prompt:
                self.prompts.append(prompt)
                return Completion(error_class=TRANSPORT, error_detail="503")
            return super().complete(prompt=prompt, model=model)
    with tempfile.TemporaryDirectory() as tmp:
        rd = RepairDown(fail_on="T17")
        res = second_run.run(rd, rundir=tmp, runs=1, verbose=False, sleep=lambda s: None)
        reps = {s: records(second_run.repair_log(tmp, s)) for s in second_run.REPAIR_ON}
        ok1 = (res["repair"] == {s: {"failed_first_answers": 1, "calls_now": 1} for s in reps}
               and all(len(v) == 1 and second_run.is_transport_failure(v[0]) for v in reps.values()))
        before = len(rd.prompts)
        rd.down = False
        res2 = second_run.run(rd, rundir=tmp, runs=1, verbose=False, sleep=lambda s: None)
        reps = {s: records(second_run.repair_log(tmp, s)) for s in second_run.REPAIR_ON}
        after = {s: repair.apply(second_run.answers(records(second_run.first_log(tmp, s))),
                                 second_run.answers(reps[s])) for s in reps}
        check("a Repair call failed in transport is asked again on the next start, once",
              ok1 and len(rd.prompts) - before == 2
              and all("It could not be run." in p for p in rd.prompts[before:])
              and all([second_run.is_transport_failure(r) for r in v] == [True, False] for v in reps.values())
              and all(sum(r["repaired"] for r in a) == 1 for a in after.values()), (ok1, len(rd.prompts) - before))

    check("the orchestrator's load_records is its own again after every start",
          orch.load_records is real_load)

    # 11. Nothing was written where the first edition's files live.
    check("runs/generation/ holds the same 19 files",
          sorted(os.listdir(os.path.join(ROOT, "runs", "generation"))) == SAVED_LOGS and len(SAVED_LOGS) == 19)
    check("no runs/second_run/ folder was made by this test, or it is unchanged",
          subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                         text=True).stdout == porcelain_before)
    for path, ignored in (("runs/second_run/C0.jsonl", False), ("runs/second_run/C0_repair.jsonl", False),
                          ("runs/second_run/notes.txt", True)):
        rc = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode
        check(f"{path} is {'ignored' if ignored else 'not ignored'} by git", (rc == 0) == ignored)

    print(f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
