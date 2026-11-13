"""
eval/stage4/orchestrator.py — resumable baseline runner.

Generation and grading are separate passes, and that separation is what makes counterfactual
grading free: the model is called once per (question, run), the raw response is written to
disk, and grading replays those recorded responses against whichever database is currently
built. The counterfactual pass rebuilds at a second anchor and replays the same candidates —
no extra API calls.

This module does not grade. eval/harness.py owns result comparison, shape assertions, the
read-only gate, SQL extraction, the outcome buckets and the pass-rate denominator. The
orchestrator hands it raw model text and reads back records.

Records live under eval/runs/, which is gitignored: they are generated artifacts.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

from core import gold_questions as gold_spec                                            # noqa: E402
from grading import grader as harness                                              # noqa: E402
from generation import prompt as prompt_mod                     # noqa: E402
from generation.client import RETRYABLE, Completion             # noqa: E402

RUNDIR = os.path.join(EVAL, "runs", "generation")
BUILD_META = os.path.join(ROOT, "warehouse", "build_meta.json")

MODEL_A = "gemini-3.5-flash-lite"
PRIMARY_ANCHOR = "2026-07-24"
# Chosen by measurement, not by convention: at +3 months "last year" does not move, so two
# windows in PERIOD_MAP resolve identically and a hardcoded candidate survives on them.
# See stage4_design.md D-6.
COUNTERFACTUAL_ANCHOR = "2027-01-24"

MAX_ATTEMPTS = 3          # 1 attempt + 2 retries, transport classes only
CALL_CEILING = 825        # 55 questions x 5 runs x 3 attempts

# The sanctioned refusal form, stated by the `decline` rule in the prompt. Matching the
# stated form rather than guessing at intent keeps the decision deterministic and reviewable;
# a refusal phrased some other way scores as a failure, which is the strict reading.
_DECLINE = re.compile(r"\bcannot\s+answer\b", re.I)


class CallCeilingExceeded(RuntimeError):
    pass


# The order questions are asked in, pinned rather than inherited.
#
# All five v3 runs used one identical order, which is what makes the stage-5 falsifier's
# per-question probabilities comparable across runs: a question that passes 2 of 5 was asked
# in the same position every time, so its rate is a property of the question and not of where
# it landed. That order was an accident of `gold_spec.SPEC` insertion order — a dict literal
# reordered during an edit would have moved it silently, with nothing to compare against.
#
# Derived from SPEC rather than written out, so a question added to the gold set cannot be
# omitted here; the assertion below is what makes that safe. C1-C4 must run this same order.
QUESTION_ORDER = list(gold_spec.SPEC)


def _assert_question_order():
    """The order covers every question exactly once.

    What would make this fail: a duplicate id, a dropped id, or an id not in SPEC — each of
    which would make a run's records incomparable to the baseline's without changing any
    number visibly.
    """
    if len(QUESTION_ORDER) != len(set(QUESTION_ORDER)):
        dupes = sorted({q for q in QUESTION_ORDER if QUESTION_ORDER.count(q) > 1})
        raise AssertionError(f"QUESTION_ORDER repeats: {dupes}")
    if set(QUESTION_ORDER) != set(gold_spec.SPEC):
        missing = sorted(set(gold_spec.SPEC) - set(QUESTION_ORDER))
        extra = sorted(set(QUESTION_ORDER) - set(gold_spec.SPEC))
        raise AssertionError(
            f"QUESTION_ORDER does not cover the gold set: missing {missing}, extra {extra}")
    return len(QUESTION_ORDER)


def question_order_hash():
    """A hash of the order itself, written into every run record.

    Order-sensitive by construction: it hashes the sequence, not the set, so a reordering
    that leaves membership untouched still changes it. That is the point — two runs whose
    per-question rates are compared must agree on this value.
    """
    _assert_question_order()
    return hashlib.sha256("\n".join(QUESTION_ORDER).encode()).hexdigest()[:12]


def build_fingerprint():
    with open(BUILD_META) as fh:
        meta = json.load(fh)
    return meta.get("content_fingerprint") or meta.get("fingerprint"), meta["anchor_date"]


def _git_sha():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()
    except Exception:
        return None


def record_key(rec):
    """Resume key.

    prompt_hash rather than the rule-id list: a rule body can be edited without its id
    changing, and a key built from ids would silently reuse records generated from different
    text.

    model_requested is in the key because the settled matrix runs three models. Without it,
    a run launched against model B resumes into model A's file, makes zero calls, and reports
    model A's answers as model B's — the same blend the prompt_hash guards against, one axis
    over. The cold review demonstrated it against a stub.

    build_fingerprint is retained for provenance rather than for cache identity: generation
    does not read the database, so a rebuild invalidates every cached record and a resumed
    generation re-issues all 275 calls. That is a cost, not a correctness failure, and it is
    recorded in docs/stage4_cold_review.md D-9.
    """
    return (rec["config_id"], rec["question_id"], rec["run_index"],
            rec["prompt_hash"], rec["build_fingerprint"], rec["model_requested"])


def load_records(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


class Orchestrator:
    def __init__(self, client, model=MODEL_A, config_id="C0", ceiling=CALL_CEILING,
                 rundir=RUNDIR, sleep=time.sleep, max_attempts=MAX_ATTEMPTS,
                 corpus_provider=None, exemplar_block=None):
        # corpus_provider: qid -> (context_text, meta). None means C0 — prompt.render reads
        # the whole corpus itself. A retrieval config passes a provider reading its FROZEN
        # manifest, so the retrieved set cannot move between runs of the same config.
        self.corpus_provider = corpus_provider
        # C5 only: the fixed worked-example block, identical for every question, so
        # its token cost is a constant and the exemplar variable is held still.
        self.exemplar_block = exemplar_block
        self.client = client
        self.model = model
        self.config_id = config_id
        self.ceiling = ceiling
        self.rundir = rundir
        self.sleep = sleep
        self.max_attempts = max_attempts
        self.calls_made = 0

    # ---------------- generation ---------------- #
    def _call(self, prompt_text):
        """One logical call, with retries. Returns (Completion, attempts).

        Retries fire only for the transport classes. A refusal, an empty response, an
        unparseable answer, a rejected non-SELECT and an execution error are all conditions
        where the model DID answer; re-asking would convert a model failure into a pass.
        """
        attempts = 0
        completion = None
        for attempt in range(1, self.max_attempts + 1):
            # Counted before the call, so the ceiling bounds requests actually issued.
            if self.calls_made >= self.ceiling:
                raise CallCeilingExceeded(
                    f"call ceiling {self.ceiling} reached; refusing to issue another request")
            self.calls_made += 1
            attempts = attempt
            completion = self.client.complete(prompt=prompt_text, model=self.model)
            if completion.error_class not in RETRYABLE:
                break
            if attempt < self.max_attempts:
                self.sleep(2 ** attempt)
        return completion, attempts

    def generate(self, question_ids=None, runs=5, out_path=None, resume=True, verbose=True):
        """Call the model once per (question, run) and append a record per call."""
        os.makedirs(self.rundir, exist_ok=True)
        out_path = out_path or os.path.join(self.rundir, f"{self.config_id}_raw.jsonl")
        fingerprint, anchor = build_fingerprint()
        # Asserted on every generation, not only the full one: a partial run still records
        # the hash, and a caller passing an explicit subset should not silently bypass the
        # coverage check on the order the subset was drawn from.
        _assert_question_order()
        qorder_hash = question_order_hash()
        qids = question_ids if question_ids is not None else list(QUESTION_ORDER)

        done = {record_key(r) for r in load_records(out_path)} if resume else set()
        skipped = 0
        with open(out_path, "a") as fh:
            for run_index in range(1, runs + 1):
                for qid in qids:
                    corpus_text, retrieval_meta = (None, {})
                    if self.corpus_provider is not None:
                        corpus_text, retrieval_meta = self.corpus_provider(qid)
                    text = prompt_mod.render(qid, self.config_id,
                                             corpus_override=corpus_text,
                                             exemplar_override=self.exemplar_block)
                    phash = prompt_mod.prompt_hash(text)
                    key = (self.config_id, qid, run_index, phash, fingerprint, self.model)
                    if key in done:
                        skipped += 1
                        continue
                    completion, attempts = self._call(text)
                    rec = {
                        "config_id": self.config_id,
                        "question_id": qid,
                        "run_index": run_index,
                        "prompt_hash": phash,
                        "rules_hash": prompt_mod.rules_hash(self.config_id),
                        "rules_enabled": prompt_mod.rules_enabled(self.config_id),
                        "build_fingerprint": fingerprint,
                        "anchor": anchor,
                        "question_order_hash": qorder_hash,
                        **retrieval_meta,
                        "git_sha": _git_sha(),
                        "model_requested": self.model,
                        "model_version_returned": completion.model_version,
                        "raw_response": completion.text,
                        "finish_reason": completion.finish_reason,
                        "response_id": completion.response_id,
                        "error_class": completion.error_class,
                        "error_detail": completion.error_detail,
                        "prompt_tokens": completion.prompt_tokens,
                        "completion_tokens": completion.completion_tokens,
                        "thinking_tokens": completion.thinking_tokens,
                        # The deliberation itself, not just its token count. Records written
                        # before 2026-08-22 have the count and not the content.
                        "reasoning_text": completion.reasoning_text,
                        "cached_tokens": completion.cached_tokens,
                        "total_tokens": completion.total_tokens,
                        "usage_reported": completion.usage_reported,
                        "latency_ms": round(completion.latency_ms, 2),
                        "attempts": attempts,
                    }
                    fh.write(json.dumps(rec) + "\n")
                    fh.flush()
                    if verbose:
                        mark = completion.error_class or "ok"
                        print(f"  run {run_index} {qid:<4} {mark:<18} "
                              f"{completion.latency_ms:7.0f}ms "
                              f"{(completion.completion_tokens or 0):>5} out-tok")
        if verbose and skipped:
            print(f"  resumed: {skipped} records reused, {self.calls_made} calls made")
        return out_path


# ---------------- grading (delegated to grading/grader.py) ---------------- #
def to_candidate(rec):
    """Turn a recorded response into the candidate dict the harness grades.

    The raw text is handed over as-is: harness.extract_sql owns extraction, and duplicating
    it here would create a second rule that could drift from the one being measured.
    """
    text = rec.get("raw_response")
    declined = bool(text and _DECLINE.search(text))
    return {
        "sql": None if declined else text,
        "declined": declined,
        "decline_reason": text if declined else None,
        "prompt_tokens": rec.get("prompt_tokens"),
        "completion_tokens": rec.get("completion_tokens"),
        "latency_ms": rec.get("latency_ms"),
        # Carried into the graded record by harness.CANDIDATE_IDENTITY. The generation log
        # is gitignored per-run output; the graded record is what a number is quoted from,
        # and a pass rate that cannot name its model is not reportable.
        "model_requested": rec.get("model_requested"),
        "model_version": rec.get("model_version_returned"),
        "prompt_hash": rec.get("prompt_hash"),
        "rules_hash": rec.get("rules_hash"),
        "config_id": rec.get("config_id"),
        "run_index": rec.get("run_index"),
    }


def grade_run(records, run_index, config_label, persist=False, partial=False):
    """Grade one run's records over the full gold set via the harness."""
    candidates = {r["question_id"]: to_candidate(r)
                  for r in records if r["run_index"] == run_index}
    return harness.grade(candidates, config_label=config_label, persist=persist,
                         quiet=True, partial=partial)


def rebuild(anchor):
    subprocess.run([sys.executable, os.path.join(ROOT, "warehouse", "build.py"), "--as-of", anchor],
                   cwd=ROOT, check=True, capture_output=True)


def main():
    ap = argparse.ArgumentParser(description="stage 4 baseline runner")
    ap.add_argument("--questions", nargs="*", default=None)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--config", default="C0")
    ap.add_argument("--model", default=MODEL_A,
                    help="model id; the resume key includes it, so a different model "
                         "cannot resume into another model's run file")
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-attempts", type=int, default=MAX_ATTEMPTS,
                    help="retry budget per question; Z.ai returns transient 1305 overloads, "
                         "and a fake-id control showed two in a row is normal")
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args()

    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
    from generation.client import GeminiClient, ZaiClient

    # The adapter is chosen from the model id; nothing below this line knows which provider
    # it got, which is the property stage4_design.md section C claimed for a second provider.
    client = ZaiClient() if args.model.startswith("glm-") else GeminiClient()
    ids = client.list_models()
    if args.model not in ids:
        print(f"ABORT: {args.model!r} is not in the live catalogue.")
        sys.exit(2)
    print(f"catalogue check: {args.model} present ({len(ids)} models listed)")

    # Retrieval configs read their FROZEN manifest and, for C5, the fixed exemplar block.
    # Before 2026-08-23 this wiring did not exist and the CLI could reproduce only C0 --
    # in a project whose central claim is reproducibility (docs/eval_limitations.md 16).
    corpus_provider, exemplar_block = None, None
    if args.config != "C0":
        sys.path.insert(0, ROOT)
        from retrieval import freeze_manifest as freeze_mod
        corpus_provider = freeze_mod.corpus_provider(args.config)
        spec = freeze_mod.CONFIGS.get(args.config, {})
        if spec.get("block") == "neutral":
            from configs import filler_block as neutral_mod
            exemplar_block = neutral_mod.render_block()
        elif spec.get("exemplars_n"):
            from configs import examples_block as exemplars_mod
            exemplar_block = exemplars_mod.render_block(exemplars_mod.load())
        print(f"retrieval: frozen manifest {args.config}.json "
              f"(sha {freeze_mod.manifest_sha(args.config)})"
              + (f", exemplar block {len(exemplar_block)} chars" if exemplar_block else ""))

    orch = Orchestrator(client, model=args.model, config_id=args.config,
                        max_attempts=args.max_attempts,
                        corpus_provider=corpus_provider, exemplar_block=exemplar_block)
    path = orch.generate(question_ids=args.questions, runs=args.runs,
                         out_path=args.out, resume=not args.no_resume)
    print(f"records -> {path}   calls made: {orch.calls_made}")


if __name__ == "__main__":
    main()
