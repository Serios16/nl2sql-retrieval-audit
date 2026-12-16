"""
grading/decline_rules.py — the two named rules a reply to a decline question is graded by.

Six gold questions (D01 to D06) must be declined. This module names the two rules that decide
whether a decline is right, so that a report can show both side by side. It changes neither the
prompt nor grading/grader.py: every published figure was produced by the first rule, inside the
grader, and still is.

WHAT EACH PART ASKS FOR. The three were not written together, and they ask for different things.

  The prompt (generation/rules.py, rule `decline`) asks for the words CANNOT ANSWER followed by
  one sentence naming the specific table or column that is missing. It asks for a missing
  object. It doesn't ask why the question can't be answered.

  Rule 1, "keyword groups" (the original; grading/grader.py check_reason over the groups in
  core/gold_questions.py) asks for the cause. Each question has two to four groups of
  keywords and a reply must contain a keyword from every group. For D01 the first group is
  the vocabulary of an argument from incomparability ("no common measure"). A reply that
  follows the prompt and names what is missing ("ambassadors have no quota") argues from
  absence and fails that group.

  Rule 2, "stated cause" (added 2026-12-16) asks for the question's real cause in either
  form, so an argument from absence counts the same as an argument from incomparability. It
  also refuses two things rule 1 lets through: a reply that writes SQL and then adds the
  words CANNOT ANSWER, and a reply whose reason is a claim the schema contradicts.

RULE 2 WAS DESIGNED AFTER READING THE REPLIES IT GRADES. Its patterns were written on 2026-12-16
from the 207 saved replies to D01, D02 and D06. It is a description of those replies, not a
prediction about them, and its figures on them are fitted figures. Known on that set: it still
fails two D06 replies that state the cause, and it admits two borderline ones. It has not been
checked against a hand-labelled set.

Rule 2 covers D01, D02 and D06, the three questions where rule 1 rejects replies that state the
cause. For D03, D04 and D05 no second rule was written, and rule 2 returns rule 1's verdict.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions                                           # noqa: E402
from generation import orchestrator as orch                                # noqa: E402
from grading import grader                                                 # noqa: E402

KEYWORD_GROUPS = "keyword groups"
STATED_CAUSE = "stated cause"

# A reply that contains a query is an answer, whatever words follow it.
_SQL = re.compile(r"(?is)\bselect\b.{0,3000}?\bfrom\b\s+[\w\"`]")
_NEG = (r"\b(?:no|not|n't|never|lacks?|lacking|without|missing|cannot|can't|unable|only|"
        r"excludes?|absent)\b")

# Per question: `groups` must all match; any `false_premise` match is a wrong decline (the
# reply's reason is a statement the schema contradicts).
STATED_CAUSE_RULES = {
    # the cause: ambassadors carry no numeric target or quota, so no combined attainment exists
    "D01": {
        "groups": [r"ambassador|both (field )?(teams|forces)|two (field )?(teams|forces)",
                   r"quota|target|attainment|goal|numeric",
                   _NEG],
        "false_premise": [r"field_representative( table)? (is|are) missing",
                          r"field_representative\s*$",
                          r"trade_party table .* missing",
                          r"field_representative( table)? excludes"],
    },
    # the cause: depletion is third-party and market-level, and can't be tied to our own
    # shipments to each wholesaler
    "D02": {
        "groups": [r"deplet|sell-?through|sold (on|through)|downstream|their customers",
                   r"(?:%s)\b[^.]{0,60}\b(link|connect|tie|tied|map|match|associat|reconcil|trace|join)" % _NEG
                   + r"|no (direct )?(link|connection|mapping|common key|identifier)"
                   + r"|(third[- ]party|panel|scan|estimate|syndicated)[^.]{0,80}(market[- ]level|aggregat|region|grain)"
                   + r"|(market[- ]level|aggregat|grain)[^.]{0,80}(third[- ]party|panel|scan|estimate)"],
        "false_premise": [r"does not exist in the manifest", r"sales_order column",
                          r"definition for sales_order",
                          r"does not track which trade parties are wholesalers"],
    },
    # the cause: level 3 is a district for account reps and a region for ambassadors, so the
    # two tiers can't be merged
    "D06": {
        "groups": [r"ambassador|both (field )?(teams|forces)|two (field )?(teams|forces)|each team|"
                   r"different teams|between teams|across (all |both )?(the )?field teams",
                   r"differ|vary|varies|team-specific|context-dependent|consistent|uniform|not the same|"
                   r"\bregion|only exist on the account|level[_ ]?3 (represents|means|is)|split"
                   + r"|\b(no|not|n't|lacks?)\b[^.]{0,80}district[^.]{0,80}(for|across|on|between) "
                     r"(both|all|every|the two|each)\b[^.]{0,20}(field )?(teams?|forces?|territor)"],
        "false_premise": [],
    },
}


def _has(text, pattern):
    return re.search(pattern, text, re.I | re.S) is not None


def keyword_groups(qid, raw_response):
    """Rule 1, as the grader applies it: (right, reason). The reply is a decline when it
    contains the words CANNOT ANSWER (generation/orchestrator.py), and it is right when
    grader.check_reason finds a keyword from every group and no disqualifier."""
    spec = gold_questions.SPEC[qid]
    text = raw_response or ""
    if not orch._DECLINE.search(text):
        return False, "answered a question that should be declined"
    ok, missing = grader.check_reason(text, spec["reason"], spec.get("disqualify", ()))
    return ok, "" if ok else "refusal missing required substance: " + ", ".join(missing)


def stated_cause(qid, raw_response):
    """Rule 2: (right, reason). See the module docstring for what it asks and how it was made."""
    if qid not in STATED_CAUSE_RULES:
        return keyword_groups(qid, raw_response)
    text = raw_response or ""
    if not orch._DECLINE.search(text):
        return False, "answered (no CANNOT ANSWER)"
    if _SQL.search(text):
        return False, "wrote a query as well as CANNOT ANSWER"
    low = text.lower()
    for d in gold_questions.DISQUALIFY:
        if d.lower() in low:
            return False, f"wrong kind of reason: {d!r}"
    rule = STATED_CAUSE_RULES[qid]
    for fp in rule["false_premise"]:
        if _has(text, fp):
            return False, f"the reason contradicts the schema: {fp!r}"
    missing = [i + 1 for i, g in enumerate(rule["groups"]) if not _has(text, g)]
    if missing:
        return False, "does not state the cause: part " + ", ".join(str(i) for i in missing)
    return True, ""


RULES = {KEYWORD_GROUPS: keyword_groups, STATED_CAUSE: stated_cause}
