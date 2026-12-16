"""
generation/repair.py — Repair: when an answer's SQL fails to execute, the error is sent back
once and the second answer is saved.

The rules are fixed in docs/predictions/second_run.md, section "Repair". In short:

  * It applies to a first answer that isn't a decline, isn't empty, and whose SQL fails to
    execute: one of the grader's safety gates refuses the statement, or the database raises
    an error when it runs. The database is opened read-only, and the statement goes through
    the same gates as in grading before it is run.
  * It reads the answer only. It never reads the question's category, so it treats a question
    that should be declined like any other.
  * One second call, never a third. The second prompt is the first prompt, byte for byte,
    followed by TEMPLATE with the first answer and the error filled in.
  * It never sees the reference query, the reference result or the grade. Nothing here calls
    grader.load_reference_sql, grader.build_reference_cache or grader.grade_one; the test
    plants a trip on each of them and runs the whole pass.

This module makes no model call unless it is handed a client. Its tests hand it a scripted
one.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from grading import grader                                              # noqa: E402
from generation import orchestrator as orch                             # noqa: E402
from generation import prompt as prompt_mod                             # noqa: E402
from generation.client import RETRYABLE                                 # noqa: E402

# The block that follows the first prompt. It is quoted in docs/predictions/second_run.md,
# and the test compares the two.
TEMPLATE = ("Your previous answer was:\n"
            "\n"
            "{first answer}\n"
            "\n"
            "It could not be run. The error was:\n"
            "\n"
            "{error}\n"
            "\n"
            "Answer the question again, following the same rules.")


def failure(con, raw_response):
    """The error to send back for one first answer, or None when Repair doesn't apply.

    None for a decline, for an empty answer, and for an answer whose SQL runs. Otherwise the
    reason the first gate that refuses it gives, or the first line of the database's error.
    Reads the answer and the database only."""
    text = raw_response or ""
    if not text.strip():
        return None
    if orch._DECLINE.search(text):
        return None
    sql = grader.extract_sql(text)
    if not sql:
        return None
    ok, why = grader.check_raw_statement(text)
    if not ok:
        return why
    ok, why = grader.check_statement(sql)
    if not ok:
        return why
    _rows, err, _ms = grader.run_sql(con, sql)
    return err


def repair_prompt(first_prompt, first_answer, error):
    """The second prompt: the first one unchanged, then the block."""
    head, rest = TEMPLATE.split("{first answer}")
    middle, tail = rest.split("{error}")
    # joined, not substituted twice: an answer that contains the text {error} stays as it is
    return first_prompt + "\n\n" + head + first_answer + middle + error + tail


def record_pair(rec):
    return rec["question_id"], rec["run_index"]


def repair_pass(orchestrator, first_records, out_path, con, verbose=False):
    """One Repair call for every first answer that failed to execute; append one record per
    call to out_path. Returns (failed first answers, calls made now).

    `orchestrator` is the generation/orchestrator.py Orchestrator that produced the first
    answers, or one built the same way: it supplies the prompt (rebuilt, and required to have
    the first record's hash), the client, the retry rule and the call ceiling. A pair that
    already has an answer in out_path is not called again; a record whose every attempt failed
    in transport is not an answer, so its pair is called again on the next pass
    (docs/predictions/second_run_addendum_2.md, section 1)."""
    done = {record_pair(r) for r in orch.load_records(out_path)
            if r.get("error_class") not in RETRYABLE}
    failed = calls = 0
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "a") as fh:
        for rec in first_records:
            error = failure(con, rec.get("raw_response"))
            if error is None:
                continue
            failed += 1
            if record_pair(rec) in done:
                continue
            qid = rec["question_id"]
            corpus_text, _meta = (None, {})
            if orchestrator.corpus_provider is not None:
                corpus_text, _meta = orchestrator.corpus_provider(qid)
            first_prompt = prompt_mod.render(qid, orchestrator.config_id,
                                             corpus_override=corpus_text,
                                             exemplar_override=orchestrator.exemplar_block)
            if prompt_mod.prompt_hash(first_prompt) != rec["prompt_hash"]:
                raise RuntimeError(
                    f"{qid} run {rec['run_index']}: the prompt rebuilt for Repair is not the "
                    "prompt the first answer was given; refusing to send a second prompt")
            second = repair_prompt(first_prompt, rec["raw_response"], error)
            completion, attempts = orchestrator._call(second)
            calls += 1
            out = {
                "config_id": rec["config_id"],
                "question_id": qid,
                "run_index": rec["run_index"],
                "step": "repair",
                "first_prompt_hash": rec["prompt_hash"],
                "first_response_id": rec.get("response_id"),
                "first_raw_response": rec["raw_response"],
                "first_error": error,
                "prompt_hash": prompt_mod.prompt_hash(second),
                "rules_hash": rec.get("rules_hash"),
                "build_fingerprint": rec.get("build_fingerprint"),
                "anchor": rec.get("anchor"),
                "question_order_hash": rec.get("question_order_hash"),
                "git_sha": orch._git_sha(),
                "model_requested": orchestrator.model,
                "model_version_returned": completion.model_version,
                "raw_response": completion.text,
                "finish_reason": completion.finish_reason,
                "response_id": completion.response_id,
                "error_class": completion.error_class,
                "error_detail": completion.error_detail,
                "prompt_tokens": completion.prompt_tokens,
                "completion_tokens": completion.completion_tokens,
                "thinking_tokens": completion.thinking_tokens,
                "reasoning_text": completion.reasoning_text,
                "cached_tokens": completion.cached_tokens,
                "total_tokens": completion.total_tokens,
                "usage_reported": completion.usage_reported,
                "latency_ms": round(completion.latency_ms, 2),
                "attempts": attempts,
            }
            fh.write(json.dumps(out) + "\n")
            fh.flush()
            done.add(record_pair(rec))
            if verbose:
                print(f"  repair run {rec['run_index']} {qid:<4} {completion.error_class or 'ok'}")
    return failed, calls


def apply(first_records, repair_records):
    """The records to grade for "after Repair": each first record, with the second answer in
    place of the first where a Repair record exists for its (question, run). A repaired record
    keeps the first answer under `first_raw_response` and is marked `repaired`."""
    second = {}
    for r in repair_records:
        if record_pair(r) in second:
            raise ValueError(f"two Repair records for {record_pair(r)}: Repair is one call")
        second[record_pair(r)] = r
    known = {record_pair(r) for r in first_records}
    stray = sorted(set(second) - known)
    if stray:
        raise ValueError(f"Repair records with no first answer: {stray[:5]}")
    out = []
    for rec in first_records:
        rep = second.get(record_pair(rec))
        if rep is None:
            out.append(dict(rec, repaired=False))
        else:
            out.append(dict(rec, raw_response=rep["raw_response"], repaired=True,
                            first_raw_response=rec["raw_response"],
                            first_error=rep["first_error"]))
    return out
