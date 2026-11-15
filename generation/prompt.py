"""
generation/prompt.py — the prompt builder.

`render()` is the ONLY function that produces prompt text. The model client is handed the
string it returns and cannot append, prepend or template anything, so what is printed is what
is sent. `prompt_hash()` over the rendered text is what the run record stores, and the CLI
prints the same hash beside the prompt: if the two ever diverge, the hashes disagree.

Forbidden inputs. The builder may read warehouse/schema.md and nothing else under docs/, and
nothing at all under eval/. grading/known_traps.md is the answer key, grading/filter_rules.md is the
derived correctness register, and eval/ holds the references and the gold spec. Any of them in
a prompt inflates the baseline and destroys the measurement. Every read goes through
_read_corpus(), which resolves the path and refuses anything that is not the corpus.
"""
import hashlib
import os

from . import rules as rules_mod

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CORPUS_PATH = os.path.join(ROOT, "warehouse", "schema.md")


def _read_corpus(path):
    """Read the retrieval corpus. Refuses every other path.

    The check is on the resolved real path, not on the string, so a relative path, a symlink
    or a `docs/../docs/known_traps.md` cannot reach a different file than the one asserted.
    """
    wanted = os.path.realpath(CORPUS_PATH)
    got = os.path.realpath(path)
    if got != wanted:
        raise PermissionError(
            f"the prompt builder may read only {wanted} (asked for {got}). "
            "grading/known_traps.md is the answer key and grading/filter_rules.md is derived from "
            "it; neither may ever enter a prompt."
        )
    with open(got) as fh:
        return fh.read()


def render(question_id, config_id="C0", question_text=None, corpus_override=None,
           exemplar_override=None):
    """The rendered prompt for one question under one configuration.

    question_text is injectable for tests; in a run it comes from core/gold_questions.py.

    corpus_override carries retrieved fragments for C1-C4. It is a STRING, passed in by the
    caller, never a path: _read_corpus still refuses every file but warehouse/schema.md, so the
    retrieval configs cannot become a way to read something the baseline could not. When it
    is None the C0 path is byte-identical to before — asserted against the frozen v3 prompt
    hashes in tests/retrieval_checks.py [6].
    """
    if question_text is None:
        from core.gold_questions import PROSE
        question_text = PROSE[question_id]["q"]

    corpus = corpus_override
    parts = []
    for rule in rules_mod.rules_for(config_id):
        body = rule["body"]
        if rules_mod.CORPUS_SENTINEL in body:
            if corpus is None:
                corpus = _read_corpus(CORPUS_PATH)
            body = body.replace(rules_mod.CORPUS_SENTINEL, corpus)
        if getattr(rules_mod, "EXEMPLAR_SENTINEL", None) and \
                rules_mod.EXEMPLAR_SENTINEL in body:
            body = body.replace(rules_mod.EXEMPLAR_SENTINEL, exemplar_override or "")
        if rules_mod.QUESTION_SENTINEL in body:
            body = body.replace(rules_mod.QUESTION_SENTINEL, question_text)
        parts.append(body)
    return "\n\n".join(parts)


def prompt_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def rules_enabled(config_id="C0"):
    """The enabled rule set as recorded in a run: ordered (id, position) pairs.

    Recorded alongside a hash of the concatenated bodies, never instead of it — a rule body
    can be edited without its id changing, and the id list would not move.
    """
    return [(r["id"], r["position"]) for r in rules_mod.rules_for(config_id)]


def rules_hash(config_id="C0"):
    """Hash of the concatenated rule BODIES, corpus and question excluded.

    This is what makes an edit to a rule's text visible when the id list has not changed.
    The corpus is excluded so that this value isolates the rules; the full prompt hash covers
    the corpus as well.
    """
    bodies = "\x00".join(r["body"] for r in rules_mod.rules_for(config_id))
    return hashlib.sha256(bodies.encode()).hexdigest()


if __name__ == "__main__":
    import argparse
    import sys
    sys.path.insert(0, os.path.dirname(HERE))

    ap = argparse.ArgumentParser(description="print the exact prompt that would be sent")
    ap.add_argument("question_id")
    ap.add_argument("--config", default="C0")
    args = ap.parse_args()

    text = render(args.question_id, args.config)
    print(text)
    print("\n" + "-" * 70)
    print(f"config      : {args.config}")
    print(f"rules       : {[r for r, _ in rules_enabled(args.config)]}")
    print(f"rules_hash  : {rules_hash(args.config)[:16]}")
    print(f"prompt_hash : {prompt_hash(text)}")
    print(f"chars       : {len(text):,}")
