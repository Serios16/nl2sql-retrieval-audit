"""
eval/stage6/exemplars.py — the exemplar corpus loader and its independence contract.

An exemplar is a (question, SQL, teaches) triple written by a CLEARED session that has never
read eval/reference/. The corpus lives in exemplars.json beside this file.

Independence is STRUCTURAL, not claimed:
  - the authoring session never sees eval/reference/ or eval/gold_spec.py
  - test_stage6.py asserts the result of every exemplar, EXECUTED against the database,
    differs from every reference's result — text comparison would miss a paraphrase
  - it asserts no exemplar question overlaps a gold question beyond common vocabulary
  - it asserts no exemplar SQL matches a reference's AST fingerprint

The corpus is fixed, not retrieved. Retrieval over exemplars would make C5 a second retrieval
experiment, and stage 5 measured what that yields; a fixed set is also the only way to hold
the exemplar variable constant while comparing to C4.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

CORPUS = os.path.join(HERE, "examples_block.json")

# The six classes that survive the register-induced exclusion (docs/build_map.md).
CLASSES = {
    1: "current-state table substituted for a history table",
    2: "aggregate substituted for the fact table",
    3: "wrong population drives the row set",
    4: "a business word mapped to the wrong hierarchy level",
    5: "a natural-language identifier used as a primary key",
    6: "a measure column chosen by name rather than by definition",
}

# Token-overlap ceiling against any gold question, after stopwords. Chosen before the corpus
# exists so it cannot be relaxed to fit one: two content words in common is coincidence in a
# single-domain corpus, five is a paraphrase.
MAX_QUESTION_OVERLAP = 4

_STOP = set("the a an of in on at to for and or by we our us give me how many what which "
            "each per is are was were do does did with from as that this it their there "
            "show list count total sum all any some get".split())


def load(path=CORPUS):
    if not os.path.exists(path):
        return []
    with open(path) as fh:
        return json.load(fh)["exemplars"]


def content_tokens(text):
    return {t for t in re.findall(r"[a-z0-9_]+", text.lower()) if t not in _STOP and len(t) > 2}


def render_block(exemplars):
    """The exemplar block as it appears in the prompt. Fixed order, so the block is
    byte-identical for every question and its token cost is a constant."""
    parts = []
    for e in exemplars:
        parts.append(f"-- {e['teaches']}\n-- Q: {e['question']}\n{e['sql'].strip()}")
    return "Worked examples:\n\n" + "\n\n".join(parts)
