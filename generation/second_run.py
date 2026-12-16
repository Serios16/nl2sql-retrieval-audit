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

Transport failures (docs/predictions/second_run_addendum_2.md, section 1). A record whose every
attempt failed in transport (its error class is one the orchestrator retries) is saved, but it
is not an answer: it doesn't make a run complete, and on the next start the question is asked
again. Within one start it is not. The orchestrator resumes on every record in a log, so
RunOrchestrator hides from its resume the transport failures saved before this start, and only
those. After 5 such questions in a row the runner stops before the next request. The
provider's error text is scrubbed of anything key-shaped before it is saved.
"""
import argparse
import dataclasses
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from generation import orchestrator as orch                             # noqa: E402
from generation import prompt as prompt_mod                             # noqa: E402
from generation import repair as repair_mod                             # noqa: E402
from generation.client import RETRYABLE                                 # noqa: E402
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
TRANSPORT_STOP = 5                      # questions in a row failed in transport: the run stops


class SpendingCapReached(RuntimeError):
    pass


class TransportStop(RuntimeError):
    pass


def is_transport_failure(rec):
    """A saved record whose every attempt failed in transport. The orchestrator stops retrying
    at any other outcome, so a saved retryable class means the last attempt failed too."""
    return rec.get("error_class") in RETRYABLE


def answers(records):
    """The records that are answers: every record but the transport failures."""
    return [r for r in records if not is_transport_failure(r)]


# Key-shaped text in a provider's error message: a Google API key, the value after key=,
# token= and the like, a bearer token, and any long run of key characters.
_KEY_SHAPED = (
    (re.compile(r"AIza[0-9A-Za-z_\-]{10,}"), "[scrubbed]"),
    (re.compile(r"(?i)\b(bearer)\s+[^\s'\",;)}\]]+"), r"\1 [scrubbed]"),
    (re.compile(r"(?i)\b(api[_-]?key|key|access[_-]?token|token|secret|authorization)"
                r"(\s*[=:]\s*)['\"]?[^\s'\"&,;)}\]]+"), r"\1\2[scrubbed]"),
    (re.compile(r"[A-Za-z0-9_\-]{32,}"), "[scrubbed]"),
)


def env_secrets():
    """The values of the environment variables named like a key or a token."""
    return [v for k, v in os.environ.items() if k.upper().endswith(("_KEY", "_TOKEN")) and v]


def scrub(text, secrets=()):
    """`text` with every secret value and everything key-shaped replaced by [scrubbed]."""
    if not text:
        return text
    for s in sorted(secrets, key=len, reverse=True):
        if len(s) >= 6:
            text = text.replace(s, "[scrubbed]")
    for pattern, repl in _KEY_SHAPED:
        text = pattern.sub(repl, text)
    return text


class Streak:
    """Questions in a row whose every attempt failed in transport. One per start, shared by
    every setup and the Repair pass."""

    def __init__(self, limit=TRANSPORT_STOP):
        self.limit, self.count, self.last = limit, 0, None

    def check(self):
        if self.count >= self.limit:
            raise TransportStop(f"{self.count} questions in a row failed in transport (last: "
                                f"{self.last}): no further request")

    def update(self, completion):
        if completion.error_class in RETRYABLE:
            self.count += 1
            self.last = f"{completion.error_class}: {completion.error_detail}"
        else:
            self.count = 0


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
        # a transport failure with no usage costs nothing; any other reply is charged,
        # including a failed attempt that reports usage and is then retried
        if c.usage_reported or c.error_class not in RETRYABLE:
            self.ledger.charge(self.setup, model, c.prompt_tokens, c.completion_tokens,
                               c.thinking_tokens, c.usage_reported, len(prompt))
        if c.error_detail:
            c = dataclasses.replace(c, error_detail=scrub(c.error_detail, env_secrets()))
        return c


class RunOrchestrator(orch.Orchestrator):
    """generation/orchestrator.py's Orchestrator with two additions for this run.

    _call: before every question the streak of transport failures is checked, and after it the
    streak is updated. Repair calls go through _call too.

    generate: the orchestrator skips every (question, run) that has a record in the log. Here
    the transport failures that were already in the log when this start began are hidden from
    that resume, so those questions are asked again; the ones saved during this start are not.
    The orchestrator reads the log through its module's load_records, which is swapped for
    the duration of the call and put back after it."""

    def __init__(self, *args, streak, held_at_start, **kwargs):
        super().__init__(*args, **kwargs)
        self.streak = streak
        self.held_at_start = held_at_start      # log path -> records it held at this start

    def _call(self, prompt_text):
        self.streak.check()
        completion, attempts = super()._call(prompt_text)
        self.streak.update(completion)
        return completion, attempts

    def generate(self, runs, out_path, verbose=True):
        real = orch.load_records
        older = self.held_at_start.get(out_path, 0)

        def resume_records(path):
            recs = real(path)
            if path != out_path:
                return recs
            return [r for i, r in enumerate(recs) if i >= older or not is_transport_failure(r)]

        orch.load_records = resume_records
        try:
            return super().generate(runs=runs, out_path=out_path, resume=True, verbose=verbose)
        finally:
            orch.load_records = real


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
    """How many runs are complete for every setup: run r counts when every setup has an answer
    for each of the 55 questions in every run up to r. A transport failure is not one."""
    have = {}
    for s in setups:
        have[s] = {(r["question_id"], r["run_index"])
                   for r in answers(orch.load_records(first_log(rundir, s)))}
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
    streak = Streak()
    held = {first_log(rundir, s): len(orch.load_records(first_log(rundir, s))) for s in SETUPS}
    orchestrators = {
        s: RunOrchestrator(CappedClient(client, ledger, s), model=MODEL, config_id=s,
                           rundir=rundir, sleep=sleep, corpus_provider=provider(s),
                           streak=streak, held_at_start=held)
        for s in SETUPS}
    stopped = None
    stopped_transport = None
    repairs = {}
    try:
        for k in range(1, runs + 1):
            for s in SETUPS:
                if verbose:
                    print(f"round {k}: {s}   spent {ledger.total:.4f} of {cap:.2f}")
                orchestrators[s].generate(runs=k, out_path=first_log(rundir, s), verbose=verbose)
        own = con is None
        if own:
            import duckdb
            from grading import grader
            con = duckdb.connect(grader.DB_PATH, read_only=True)
        try:
            for s in REPAIR_ON:
                repairs[s] = repair_mod.repair_pass(
                    orchestrators[s], answers(orch.load_records(first_log(rundir, s))),
                    repair_log(rundir, s), con, verbose=verbose)
        finally:
            if own:
                con.close()
    except SpendingCapReached as e:
        stopped = str(e)
    except TransportStop as e:
        stopped_transport = str(e)
    saved_failures = {name: sum(map(is_transport_failure, orch.load_records(os.path.join(rundir, name))))
                      for name in sorted(os.listdir(rundir)) if name.endswith(".jsonl")}
    return {"spent_usd": ledger.total, "cap_usd": cap, "stopped_by_cap": stopped,
            "stopped_by_transport_failures": stopped_transport,
            "transport_failures_saved": {k: v for k, v in saved_failures.items() if v},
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
    return 3 if result["stopped_by_cap"] or result["stopped_by_transport_failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
