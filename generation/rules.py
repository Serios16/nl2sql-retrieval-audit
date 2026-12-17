"""
generation/rules.py — the prompt rule registry.

A rule is data, not code: a stable id, the literal text that goes into the prompt, an
ordering position and an on/off state per configuration. Adding, removing, reordering or
disabling a rule is an edit to this table. Nothing in generation/prompt.py branches on a
rule id, and no rule text lives anywhere but here.

Positions are spaced by 100 so a rule can be inserted between two others without renumbering
the rest — a renumber would change every prompt hash and invalidate every stored record.

Rules carry facts and instructions for the model. They are NOT indexed content: warehouse/schema.md
states facts about the data and never states rules, which is the project's standing separation.
"""

# `schema` is a rule like any other. That is deliberate: it is what lets a later
# configuration replace the full corpus with retrieved fragments by toggling data rather than
# by changing the builder. Its body is the sentinel below, substituted at render time; the
# corpus text is not duplicated here.
CORPUS_SENTINEL = "{{SCHEMA}}"
QUESTION_SENTINEL = "{{QUESTION}}"
# C5 only. Worked examples, fixed for every question, rendered before the schema so
# the model reads the technique before the tables it applies to.
EXEMPLAR_SENTINEL = "{{EXEMPLARS}}"

RULES = [
    {
        "id": "role",
        "position": 100,
        "body": (
            "You are a SQL analyst for a wine and spirits distributor. Answer the question "
            "by writing one SQL query against the schema below."
        ),
    },
    {
        "id": "dialect",
        "position": 200,
        "body": "Write DuckDB SQL. Use DuckDB syntax and functions only.",
    },
    {
        "id": "read_only",
        "position": 300,
        "body": (
            "Return exactly one statement, and it must be a single read-only SELECT (a "
            "leading WITH is allowed). Do not write INSERT, UPDATE, DELETE, CREATE, DROP, "
            "ATTACH, COPY, INSTALL, LOAD or PRAGMA. Do not end with a semicolon followed by "
            "another statement."
        ),
    },
    {
        "id": "date_convention",
        "position": 400,
        "body": (
            "Do not write literal dates. Express every period relative to CURRENT_DATE - for "
            "example last quarter is date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH "
            "up to date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY. The database is not "
            "anchored to today's real date, so a literal date will return the wrong rows."
        ),
    },
    {
        # Written from grading/grader.py normalize(), not from assumption: column names and row
        # order are discarded by the comparison, cell COUNT is not, and a number rendered as
        # text sorts into a different type bucket and cannot match.
        #
        # The earlier wording said "no extra label, id, or descriptive column", which told the
        # model to DROP the identifier columns the questions ask for. Models obeyed it and were
        # failed for obeying: 12 records over B02/B04/B06 returned the right entities without
        # their id. Which columns identify a row is now stated by each question, so this rule
        # says only how to render them.
        "id": "output_contract",
        "position": 500,
        "body": (
            "Return the columns the question asks for, and no others - no extra descriptive "
            "column it did not ask for, and no total row. When the answer is a single value, "
            "return that value alone, with no label column beside it. Return numbers as "
            "numbers, not as formatted text: no thousands separators, no currency symbol, no "
            "percent sign. Column names and row order are ignored, so name them however you "
            "like. Return the SQL only, with no explanation."
        ),
    },
    {
        # The gold set contains questions the schema cannot answer. Without this rule the
        # model has no sanctioned way to say so, and every decline would be an invention.
        #
        # KNOWN DEFECTIVE, AND DELIBERATELY LEFT AS IS. check_reason grades a refusal on two
        # to four keyword groups, every one of which must match, and they ask WHY the
        # question cannot be answered. A refusal obeying this rule exactly scores
        # DECLINE_INCORRECT on all six DECLINE questions — measured, 3 of 3 groups missing on
        # D01, 4 of 4 on D06.
        #
        # The obvious fix was tried and is worse. Requiring the model to state why the
        # tables that ARE present cannot answer taught it to find such a reason everywhere:
        # 52% of answerable questions refused, headline 48.6% -> 29.4%. That run is kept as
        # runs/generation/C0_raw_v4.jsonl. This wording is byte-identical to the one that
        # produced C0_raw_v3.jsonl, which is the published baseline.
        #
        # There is a SECOND conflict here, and it is rule-versus-RULE rather than
        # rule-versus-grader: output_contract ends "Return the SQL only, with no
        # explanation", and this rule requires prose. Neither states that it overrides the
        # other. D01 is the only DECLINE question scoring 0/5 under BOTH wordings, and its
        # keyword groups match [False, True, True] on all ten runs — substantively right on
        # ambassadors and quotas, missing group 1 (common measure) every time.
        #
        # The one-sentence cap is NOT the cause, though it looks like it. v4 removed the cap
        # and D01's refusals ran to 4-5 sentences; group 1 still missed 5 of 5. The model
        # argues from ABSENCE — "ambassadors have no quota tables" — where check_reason
        # demands INCOMPARABILITY — "the two forces have no common measure". Those are
        # different arguments, and no sentence budget turns one into the other.
        #
        # Fixing it properly means designing the keyword groups and this rule together
        # rather than one against the other. Not done. See
        # docs/limitations.md, "Declines are graded by keywords".
        "id": "decline",
        "position": 600,
        "body": (
            "If the schema genuinely cannot answer the question, do not write a query that "
            "approximates it. Reply with the words CANNOT ANSWER followed by one sentence "
            "naming the specific table or column that is missing."
        ),
    },
    {
        # C5 only: absent from C0-C4, so their rules_hash is unchanged. C5's rules_hash
        # therefore DIFFERS from C0's by design — an added rule is the intervention.
        "id": "exemplars",
        "position": 850,
        "body": EXEMPLAR_SENTINEL,
    },
    {
        "id": "schema",
        "position": 900,
        "body": "Schema:\n\n" + CORPUS_SENTINEL,
    },
    {
        "id": "question",
        "position": 1000,
        "body": "Question: " + QUESTION_SENTINEL,
    },
]

# Configurations name which rules are on. C0 is the no-retrieval baseline: every rule on,
# with the full schema as the corpus. A later configuration turns `schema` off and supplies
# retrieved fragments instead; that is not built here.
CONFIGS = {
    "C0": {rule["id"] for rule in RULES} - {"exemplars"},
    # C1/C2 enable the SAME eight rules. The schema rule stays on and its sentinel is filled
    # with retrieved fragments instead of the whole corpus, supplied by the caller. Keeping
    # the rule set identical is what makes "everything except the corpus is the same as C0"
    # a checkable fact rather than a claim: rules_hash is equal across C0, C1 and C2.
    "C1": {rule["id"] for rule in RULES} - {"exemplars"},
    "C2": {rule["id"] for rule in RULES} - {"exemplars"},
    "C4": {rule["id"] for rule in RULES} - {"exemplars"},
    "C4R": {rule["id"] for rule in RULES} - {"exemplars"},
    "C5a": {rule["id"] for rule in RULES},
    "C5b": {rule["id"] for rule in RULES},
    "C6": {rule["id"] for rule in RULES} - {"exemplars"},
    # C0R is the baseline WITHOUT the ambiguity register: identical rule set to C0, so
    # rules_hash matches, and the only difference is the corpus string the caller supplies
    # (warehouse/schema.md truncated at line 1396, which drops the register and nothing else).
    "C0R": {rule["id"] for rule in RULES} - {"exemplars"},
    # C5n is the neutral-text control for C5b: the SAME rule set, so rules_hash is identical
    # and the only variable in the experiment is the string the caller passes as the block.
    "C5n": {rule["id"] for rule in RULES},
    # The second run's new setups (docs/predictions/second_run.md): the same eight rules as
    # C0, so rules_hash is equal and only the schema text in the prompt differs.
    "C7": {rule["id"] for rule in RULES} - {"exemplars"},
    "C8": {rule["id"] for rule in RULES} - {"exemplars"},
    "C9": {rule["id"] for rule in RULES} - {"exemplars"},
}


def rules_for(config_id):
    """Enabled rules for a configuration, in render order.

    Sorted by (position, id) rather than by position alone: two rules sharing a position
    would otherwise render in whatever order this list happens to be written in, which makes
    the prompt depend on source-file layout instead of on data.
    """
    if config_id not in CONFIGS:
        raise KeyError(f"unknown config {config_id!r}; known: {sorted(CONFIGS)}")
    enabled = CONFIGS[config_id]
    return sorted((r for r in RULES if r["id"] in enabled),
                  key=lambda r: (r["position"], r["id"]))
