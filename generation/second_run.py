"""
generation/second_run.py — the runner of the second run.

The plan is docs/predictions/second_run.md, committed before this file was written. This file
is the part of it that calls a model, and it is the only part that costs money.

    python3 generation/second_run.py           the pre-flight and the order of work; calls
                                               nothing and builds no client
    python3 generation/second_run.py --run     the paid run

What it does, in the plan's words:
  * five setups, in this order within every round: C0 and C4 (the two same-day controls), C7,
    C8, C9. Round k asks run k of every setup, so the setups are interleaved across the day;
  * then one Repair pass over the first answers of C0 and of C4 (generation/repair.py);
  * every record goes to runs/second_run/, never to runs/generation/;
  * before the first call: the prompts of C0 and C4 must have the hashes of the saved
    first-edition logs, the database must be the reference build, the three new retrieval
    results must be the ones the plan describes, and (with --run) the model id must be in the
    provider's list;
  * a spending cap. Before every request the money spent so far is compared with the cap, and
    at the cap no request is made.

The spend is the cost of every record saved in runs/second_run/ when the runner starts, plus
the cost of every reply received since, counted reply by reply. A transport failure that was
retried is counted too, so this total is never below the sum over the saved records. Cost is
prompt tokens and output tokens at the prices of reports/costs.py, thinking tokens added to
output. A reply that reports no token counts is charged as the dearest reply seen so far in
its setup; if there is none yet, as the dearest seen in any setup; if there is none at all,
from the length of its prompt at three characters a token, which overstates it.

The orchestrator is used as it is: this file hands it a client that counts, and calls its
generate() once per setup and round.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from generation import orchestrator as orch                             # noqa: E402
from generation import prompt as prompt_mod                             # noqa: E402
from generation import repair as repair_mod                             # noqa: E402
from reports import costs                                               # noqa: E402

RUNDIR = os.path.join(ROOT, "runs", "second_run")
SAVED = os.path.join(ROOT, "runs", "generation")
MODEL = orch.MODEL_A
RUNS = 5
CAP_USD = 10.00
REFERENCE_FINGERPRINT = "f8f97ef80d95314acbe461458bece08c"
ORDER_HASH = "6146ae72add9"

SETUPS = ["C0", "C4", "C7", "C8", "C9"]                 # the order within every round
CONTROLS = {"C0": "C0_raw_v3.jsonl", "C4": "C4_raw.jsonl"}     # control -> its saved log
REPAIR_ON = ["C0", "C4"]
# What the plan says of each new retrieval result: (budget, ranker, reranked)
NEW_MANIFESTS = {"C7": (13000, None, True), "C8": (6500, "bm25", False), "C9": (6500, "dense", False)}


class SpendingCapReached(RuntimeError):
    pass


def first_log(rundir, setup):
    return os.path.join(rundir, f"{setup}.jsonl")


def repair_log(rundir, setup):
    return os.path.join(rundir, f"{setup}_repair.jsonl")


def priced(model, prompt_tokens, completion_tokens, thinking_tokens):
    return costs.cost(model, prompt_tokens or 0, completion_tokens or 0, thinking_tokens or 0)


class Ledger:
    """The money spent so far, and the dearest reply seen in each setup."""

    def __init__(self, rundir, cap=CAP_USD):
        self.cap = cap
        self.total = 0.0
        self.dearest = {}
        self.unreported = 0
        if os.path.isdir(rundir):
            for name in sorted(os.listdir(rundir)):
                if not name.endswith(".jsonl"):
                    continue
                for rec in orch.load_records(os.path.join(rundir, name)):
                    self.charge(rec["config_id"], rec["model_requested"],
                                rec.get("prompt_tokens"), rec.get("completion_tokens"),
                                rec.get("thinking_tokens"),
                                bool(rec.get("usage_reported")), prompt_chars=None)

    def charge(self, setup, model, prompt_tokens, completion_tokens, thinking_tokens,
               reported, prompt_chars):
        if reported:
            amount = priced(model, prompt_tokens, completion_tokens, thinking_tokens)
            self.dearest[setup] = max(self.dearest.get(setup, 0.0), amount)
        else:
            self.unreported += 1
            if setup in self.dearest:
                amount = self.dearest[setup]
            elif self.dearest:
                amount = max(self.dearest.values())
            else:
                amount = priced(model, (prompt_chars or 0) / 3, 1000, 0)
        self.total += amount
        return amount

    def check(self):
        if self.total >= self.cap:
            raise SpendingCapReached(
                f"spent {self.total:.4f} dollars, the cap is {self.cap:.2f}: no further request")


class CappedClient:
    """A model client that asks the ledger before every request and tells it after every
    reply. One per setup; they share the ledger."""

    def __init__(self, client, ledger, setup):
        self.client, self.ledger, self.setup = client, ledger, setup

    def complete(self, *, prompt, model):
        self.ledger.check()
        c = self.client.complete(prompt=prompt, model=model)
        # a transport failure with no usage costs nothing; any other reply is charged
        if c.usage_reported or c.error_class not in orch.RETRYABLE:
            self.ledger.charge(self.setup, model, c.prompt_tokens, c.completion_tokens,
                               c.thinking_tokens, c.usage_reported, len(prompt))
        return c


def provider(setup):
    """The schema text of each question for a setup: None for the full schema."""
    if setup == "C0":
        return None
    from retrieval import freeze_manifest
    return freeze_manifest.corpus_provider(setup)


def render(setup, qid, corpus_provider):
    text = None
    if corpus_provider is not None:
        text, _ = corpus_provider(qid)
    return prompt_mod.render(qid, setup, corpus_override=text)


def saved_prompt_hashes(log):
    """question -> the one prompt hash the saved log has for it; a question with two is None."""
    seen = {}
    for rec in orch.load_records(os.path.join(SAVED, log)):
        seen.setdefault(rec["question_id"], set()).add(rec["prompt_hash"])
    return {q: (next(iter(h)) if len(h) == 1 else None) for q, h in seen.items()}


def preflight():
    """Everything that must hold before the first call, checked without calling anything.
    Returns the list of problems; empty means go."""
    problems = []
    fingerprint, _anchor = orch.build_fingerprint()
    if fingerprint != REFERENCE_FINGERPRINT:
        problems.append(f"the database is {fingerprint}, not the reference build")
    if orch.question_order_hash() != ORDER_HASH:
        problems.append(f"the question order hash is {orch.question_order_hash()}, not {ORDER_HASH}")
    rules = {s: prompt_mod.rules_hash(s) for s in SETUPS}
    if len(set(rules.values())) != 1 or len(prompt_mod.rules_enabled("C0")) != 8:
        problems.append("the setups don't share one set of eight prompt rules")
    providers = {s: provider(s) for s in CONTROLS}
    for setup, log in CONTROLS.items():
        saved = saved_prompt_hashes(log)
        differ = [q for q in orch.QUESTION_ORDER
                  if saved.get(q) != prompt_mod.prompt_hash(render(setup, q, providers[setup]))]
        if differ:
            problems.append(f"{setup}: {len(differ)} prompts differ from the saved {log} "
                            f"({', '.join(differ[:5])}{' ...' if len(differ) > 5 else ''})")
    from retrieval import freeze_manifest
    for setup, (budget, ranker, reranked) in NEW_MANIFESTS.items():
        try:
            man = freeze_manifest.load(setup)
        except FileNotFoundError:
            problems.append(f"{setup}: no saved retrieval result")
            continue
        got = (man["budget"], man.get("ranker"), man["reranked"])
        if got != (budget, ranker, reranked) or man["question_order_hash"] != ORDER_HASH \
                or set(man["entries"]) != set(orch.QUESTION_ORDER) or man["column_narrowing"]:
            problems.append(f"{setup}: its retrieval result is not the one the plan describes "
                            f"(budget, ranker, reranked = {got})")
    return problems


def complete_runs(rundir, setups=SETUPS, runs=RUNS):
    """How many runs are complete for every setup: run r counts when every setup has a record
    for each of the 55 questions in every run up to r."""
    have = {}
    for s in setups:
        have[s] = {(r["question_id"], r["run_index"]) for r in orch.load_records(first_log(rundir, s))}
    done = 0
    for r in range(1, runs + 1):
        if all((q, r) in have[s] for s in setups for q in orch.QUESTION_ORDER):
            done = r
        else:
            break
    return done


def run(client, rundir=RUNDIR, runs=RUNS, cap=CAP_USD, verbose=True, sleep=time.sleep, con=None):
    """The second run. `client` is the model client; a test passes a scripted one."""
    problems = preflight()
    if problems:
        raise SystemExit("PRE-FLIGHT FAILED, nothing called:\n  " + "\n  ".join(problems))
    os.makedirs(rundir, exist_ok=True)
    ledger = Ledger(rundir, cap)
    orchestrators = {
        s: orch.Orchestrator(CappedClient(client, ledger, s), model=MODEL, config_id=s,
                             rundir=rundir, sleep=sleep, corpus_provider=provider(s))
        for s in SETUPS}
    stopped = None
    repairs = {}
    try:
        for k in range(1, runs + 1):
            for s in SETUPS:
                if verbose:
                    print(f"round {k}: {s}   spent {ledger.total:.4f} of {cap:.2f}")
                orchestrators[s].generate(runs=k, out_path=first_log(rundir, s), resume=True,
                                          verbose=verbose)
        own = con is None
        if own:
            import duckdb
            from grading import grader
            con = duckdb.connect(grader.DB_PATH, read_only=True)
        try:
            for s in REPAIR_ON:
                repairs[s] = repair_mod.repair_pass(
                    orchestrators[s], orch.load_records(first_log(rundir, s)),
                    repair_log(rundir, s), con, verbose=verbose)
        finally:
            if own:
                con.close()
    except SpendingCapReached as e:
        stopped = str(e)
    return {"spent_usd": ledger.total, "cap_usd": cap, "stopped_by_cap": stopped,
            "complete_runs": complete_runs(rundir, runs=runs),
            "requests": {s: o.calls_made for s, o in orchestrators.items()},
            "replies_without_usage": ledger.unreported,
            "repair": {s: {"failed_first_answers": f, "calls_now": c} for s, (f, c) in repairs.items()}}


def main(argv=None):
    ap = argparse.ArgumentParser(description="The second run (docs/predictions/second_run.md).")
    ap.add_argument("--run", action="store_true",
                    help="make the paid calls; without it nothing is called")
    args = ap.parse_args(argv)

    problems = preflight()
    print("pre-flight: " + ("holds" if not problems else "FAILS"))
    for p in problems:
        print(f"  {p}")
    print(f"model {MODEL}; {RUNS} runs of {len(orch.QUESTION_ORDER)} questions for each of "
          f"{', '.join(SETUPS)}, interleaved by run; Repair on {' and '.join(REPAIR_ON)}")
    print(f"first calls: {len(SETUPS) * RUNS * len(orch.QUESTION_ORDER)}; spending cap "
          f"{CAP_USD:.2f} dollars; logs in {os.path.relpath(RUNDIR, ROOT)}/")
    if os.path.isdir(RUNDIR):
        print(f"already spent there: {Ledger(RUNDIR).total:.4f} dollars; complete runs: "
              f"{complete_runs(RUNDIR)}")
    if not args.run:
        print("no --run: nothing called")
        return 1 if problems else 0
    if problems:
        return 1

    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
    from generation.client import GeminiClient
    client = GeminiClient()
    if MODEL not in client.list_models():
        print(f"ABORT: {MODEL!r} is not in the provider's list of models. Nothing called.")
        return 2
    result = run(client)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
