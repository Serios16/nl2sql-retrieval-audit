"""
freeze/tools/acceptance.py — re-run the freeze commands and compare with freeze/expected.json.

    python3 freeze/tools/acceptance.py [--scratch DIR]      run everything, then compare
    python3 freeze/tools/acceptance.py --replay DIR [--expected FILE]
                                                            compare a captured run again

Only the first form is acceptance. A REPLAY runs nothing, says REPLAY on the first and last
line of its summary, and never exits 0: it exits 3 when it finds no mismatch and 1 otherwise.

The commands are the rows of freeze/tools/commands.tsv, in file order. A full run:

  1. checks every file listed in freeze/tools/frozen.sha256 against its recorded hash. Those
     are the files treated as frozen input or expected output; the hashes were taken from the
     frozen export, not from a checkout, with one exception: warehouse/reference_build.json
     did not exist in the export. Its pin was taken from the repository on 2026-12-16, in the
     commit that created it, when warehouse/verify.py stopped reading those values from
     warehouse/README.md (db/README.md in the export, pinned until then). It holds the seed,
     the reference anchor and the three fingerprint rows that README held in the export;
  2. reads freeze/expected.json into memory, before anything else runs;
  3. refuses to start unless `git status --porcelain --ignored` prints nothing, so no database,
     cache or earlier output is carried in;
  4. builds the database at the reference anchor;
  5. runs every row, capturing stdout, stderr and the exit code into a scratch folder outside
     the repository. A row that names a file in its `rewrites` column has that file DELETED
     first, so the file existing afterwards means the script wrote it, and it must then have
     its recorded hash;
  6. compares, in five layers:
       a. exit codes          every row against commands[id].exit_code
       b. JSON                `report.py --json` summaries against report_py
       c. parsers             one per named block; a pattern that finds nothing is a mismatch
       d. numeric lines       the digit-bearing stdout lines against
                              commands[id].stdout_numeric_lines
       e. extra assertions    counts recomputed from the database, the logs, docs/schema.md and
                              per-row output; printed literals checked against report.py from
                              the same run; rewritten files against their recorded hashes; a
                              planted one-byte change that `gen_gold_questions --check` must
                              reject
  7. checks the frozen files again, and requires `git status --porcelain` to be empty.

Four lists in this file say what is NOT compared exactly, each entry with its reason: MASKED
(volatile fragments), SET_ORDER (lines whose member order the fixture recorded arbitrarily),
UNPROVEN (keys nothing here checks, or that a producer prints from a literal) and
UNPROVEN_LINES (lines a producer prints from a literal, so that a matching line is evidence of
nothing). EXCLUDED names the freeze commands
that are not in the table.

RENAMES. freeze/tools/renames.tsv lists every path that has moved since the commit RENAME_BASE
(old, new, kind). expected.json and frozen.sha256 keep the old paths for good. Everything this
run produces is translated back, new path to old, before it is compared: captured stdout and
stderr, the command strings of the table, the `rewrites` column, and the bytes of a rewritten
file before it is hashed; and the harness finds a file it opens itself by translating the old
path forward. Before anything runs the map must be one-to-one with no path nested in or
overlapping another, agree with what git tracks at the base and now, leave every GUARDED moved
non-.py file with its blob unchanged, and introduce no new path that already occurs in
expected.json or a pinned file. A moved file is guarded when its old path is pinned in
freeze/tools/frozen.sha256 or its old or new path is named in freeze/tools/commands.tsv; any
other moved non-.py file (a document no command is given and nothing pins) may change content
as it moves or afterwards. Until 2026-12-16 every moved non-.py file was held to its blob. An old path of the map in a captured output, in a file a row wrote or in the
build sidecar is a mismatch, unless STALE_ALLOWED declares that exact line of that command
with its reason. Under those conditions translation is one-to-one on every accepted output,
so two different outputs cannot be made equal by it. PINNED FILES, below, states how a pinned
file is hashed.

DELETIONS. freeze/tools/deletions.tsv lists every file that was tracked at RENAME_BASE and has
been removed since (path, reason), under the path it had last. A file that is gone without a
row there still makes the run refuse to start, as before. A row is refused, before anything
runs, if its file is still tracked; was not tracked at the base; is pinned in
freeze/tools/frozen.sha256; is named in freeze/tools/commands.tsv; or is named in
freeze/expected.json, in either vocabulary: a file a saved value cites as its source, or that a
saved output line names, is one a command read or printed, and it stays. After the run, a
declared file named in a captured output or in a file a row wrote is a mismatch, counted with
the stale old paths. The list cannot show that no command opens the file: the run does, since
every row runs without it and must still give the saved outputs.

DECLARED CHANGES. freeze/tools/declared_changes.tsv lists every line a command prints
differently since a fix (id, old, new, fix, reason): `old` is the whole line as the fixture has
it, or as the command printed it before the fix; `new` is the whole line as the command prints
it now, root removed and trailing whitespace stripped. Wherever a command of that id prints
`new`, the line is translated back to `old` before anything is compared, exactly as a moved
path is, so the comparison is against the fixture with the declared changes applied. A line
of expected.json that is matched through an entry is counted as DECLARED ("changed by a
declared fix"), not as proven. Before anything runs every entry must name a table row, and
`new`, with its paths translated back through the rename map and its module names translated
back through NAME_CHANGES below, must equal `old` apart from runs of spaces (each run counts as
one space). So an entry can move a path or a module name and realign a column; it cannot
change a word, a letter of a hash, a PASS into a FAIL, or a number. The one exception is a
number named in NUMBER_CHANGES below, for the command id and the fix named there together: in
that entry the old literal may become the new one, and nothing else may change. The table
cannot grant that to itself. An entry whose `new` line no
command printed is a mismatch, and so is a command that still prints the `old` line beside it.

Every leaf of expected.json ends in exactly one state: PROVEN (recomputed here and equal),
MASKED, UNPROVEN, DECLARED or MISMATCH. A leaf that no comparison reached and no declaration covers is
UNACCOUNTED, which is a failure. Equality is strict on type: 1 equals neither True nor 1.0.

Line-selection rule for layer d: split stdout into lines; strip trailing whitespace; replace
the repository root by the relative path it prefixes; keep the line only if it contains a
digit; drop it (counting it in dropped_lines) if it still matches a leak pattern of
freeze/tools/check_portable.py. The fixture tested for a digit BEFORE replacing the root. The
two orders select the same lines only when the root itself has no digit, which held where the
fixture was written; replacing first keeps the selection independent of where the repository
is checked out.
"""
import argparse
import difflib
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TABLE = os.path.join(HERE, "commands.tsv")
FROZEN = os.path.join(HERE, "frozen.sha256")
RENAMES = os.path.join(HERE, "renames.tsv")
DELETIONS = os.path.join(HERE, "deletions.tsv")
DECLARED = os.path.join(HERE, "declared_changes.tsv")
# NUMBER_CHANGES: (command id, fix) -> (old literal, new literal). The only numbers a declared
# change may change: in an entry of that id AND that fix, the old literal may become the new
# one. Empty unless a fix was commissioned to change a printed number. Fix 5: the C0 total that
# eval/stage5/summary.py printed as a literal, in the ten commands that print it.
NUMBER_CHANGES = {(f"s2_s5summary_{c}", "fix 5"): ("8,811,550", "8,814,755")
                  for c in ("C1", "C2", "C4", "C4R", "C4_slotC", "C5a", "C5b", "C5b_slotC",
                            "C5n", "C6")}
# NAME_CHANGES: old module name -> new module name. A declared line is compared with its old
# line after these are translated back, where the name stands as a whole token (not inside a
# path, not part of a longer name; a following ".py" or ".attribute" is allowed). The first six
# are the import aliases fix 7 (78afe68) removed. The seventh is the bare file name of the
# rename row eval/audit/regrade.py -> grading/equivalence_regrade.py, which the fix 6 entry of
# s2_46_test_equivalence prints without its folder.
NAME_CHANGES = {"gold_spec": "gold_questions", "harness": "grader", "anchor": "dates",
                "freeze": "freeze_manifest", "report": "pass_rates",
                "gen_gold_questions": "render_gold_questions",
                "regrade": "equivalence_regrade"}
RENAME_BASE = "14ff9dd452962bae9bc0d5fa1ec75fbdc2c061c2"     # the last commit before any rename
EXPECTED = os.path.join(ROOT, "freeze", "expected.json")
REFERENCE_ANCHOR = "2026-07-24"
BUILD_COMMAND = ["python3", "db/generate.py", "--as-of", REFERENCE_ANCHOR]
ENV_OVERRIDES = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
GOLD_CHECK = ["python3", "eval/gen_gold_questions.py", "--check"]
GOLD_FILES = ["docs/gold_questions.md", "eval/blind_input.md"]       # old paths, like every
# path this file names: RMAP.locate() gives where each one is now
GOLD_KEY = "docs/gold_questions.md + eval/blind_input.md (gen_gold_questions --check)"

# A row's command may leave one output file outside the tracked tree that a later comparison
# needs; it is deleted before the row runs and copied into the scratch folder after it.
SIDE_OUTPUT = {"s2_32_regrade_equivalence": "eval/runs/audit_equivalence.json"}
# The 13 run files that existed when the freeze's prior regrade output was written; the
# freeze's s2_33 command restricted to them.
REGRADE_ORIGINAL_13 = {"C0_raw", "C0_raw_v2", "C0_raw_v3", "C0_raw_v4", "C0_slotB_gemini-3.6-flash",
                       "C0_slotC_glm-4.7", "C1_raw", "C2_raw", "C4_raw", "C4R_raw", "C5a_raw",
                       "C5b_raw", "C6_raw"}
HARNESS_CHECK_BLOCKS = 17          # eval/test_harness.py says "all seventeen checks"
HELD_OUT_RANGE_CONFIGS = ["C1", "C2", "C4", "C4R", "C5a", "C5b", "C5n", "C6"]

sys.dont_write_bytecode = True               # the start state must stay free of ignored files
sys.path.insert(0, HERE)
from check_portable import leak_patterns     # noqa: E402  (one definition of a leak)


# ------------------------------------------------------------------ declared lists ------ #

# MASKED: (id pattern, text pattern, reason). Wherever the text pattern matches inside a
# digit-bearing stdout line of a matching id, the match is replaced by <masked> on both
# sides before the lines are compared. The rest of the line still has to match.
MASKED = [
    (r".*precondition|s1_0[23]_negctl_.*", r"(?<=wall clock \(display only\)  )\S+",
     "the precondition prints today's date, for display only"),
    (r"s1_02_negctl_anchor_fallback", r"(?<=anchor\.build_anchor\(\)      )\S+",
     "this control hides the sidecar, so build_anchor() falls back to today's date"),
    (r".*_mtime", r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+ [+-]\d{4}",
     "file modification time; the size and the path on the same line are still compared"),
    (r"s2_03_test_harness", r"(?<=fallback latency )[\d.]+(?=ms)",
     "a duration measured during the run (check [11] of eval/test_harness.py)"),
    (r"s2_31_harness_self", r"(?<=@ )\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d",
     "time of the run, printed by eval/harness.py"),
    (r"s2_31_harness_self", r"(?<=commit )[0-9a-f]{7,40}(\+dirty)?",
     "sha of the commit the harness ran at, together with its +dirty flag: the fixture was "
     "captured while the freeze was writing its own files, so it says +dirty, and acceptance "
     "starts from a clean tree, so the flag cannot match; the cleanliness of the tree is "
     "checked by this script's own `git status` calls"),
    (r"s2_31_harness_self", r"(?<=written: )(?:eval/)?runs/\d{8}T\d{6}(?=_freeze_self\.json)",
     "folder and time-stamped name of the run file: a map row cannot name a file whose name "
     "is a time, so the folder it moved to (eval/runs/ -> runs/) is masked with the name"),
]

# EXCLUDED: every freeze command that is not a row of the table, with the reason.
EXCLUDED = {
    "s2_22_self_consistency_v3": "eval/stage4/self_consistency.py is not in this repository",
    "s2_23_concentration": "eval/stage6/concentration.py is not in this repository",
    "s2_24_imitation_null": "eval/stage6/imitation_null.py is not in this repository",
    "s2_30_cold_review_checks": "eval/stage4/cold_review_checks.py is not in this repository",
    "s2_33_regrade_vs_prior_output":
        "reads a prior output file that exists on no other machine; its figures for this run "
        "are recomputed here from the file s2_32 writes",
    "s5_07_cmp_reportjson_before_after_rebuilds":
        "compares two files under freeze/raw, which is not in this repository; the same "
        "comparison is made here on the two captured outputs",
    "s6_03_negctl_planted_path_copy": "scans a planted copy that existed only in the freeze session's scratch folder",
    "s6_13_negctl_planted_path_copy": "scans a planted copy that existed only in the freeze session's scratch folder",
    "s6_04_reextract": "runs the freeze's extractor, which is not in this repository",
    "s6_14_reextract": "runs the freeze's extractor, which is not in this repository",
    "s6_05_cmp_reextract_identical": "compares against a file in the freeze session's scratch folder",
    "s6_15_cmp_reextract_identical": "compares against a file in the freeze session's scratch folder",
    "s6_06_negctl_extractor_stops_on_unparsed": "runs the freeze's extractor, which is not in this repository",
    "s6_16_negctl_extractor_stops_on_unparsed": "runs the freeze's extractor, which is not in this repository",
}
_ABSENT_SCRIPTS = ["s2_22_self_consistency_v3", "s2_23_concentration", "s2_24_imitation_null",
                   "s2_30_cold_review_checks"]
_ABSENT_PRODUCERS = {"self_consistency_v3": "s2_22", "concentration": "s2_23",
                     "imitation_null": "s2_24", "cold_review_checks": "s2_30"}
_S2_33 = "commands > s2_33_regrade_vs_prior_output > "
_LITERAL = "printed from a literal in the producer's source, so an equal value is evidence of nothing: "
_PRIOR = "describes the freeze machine's prior output file, which is not here"

# UNPROVEN: (path pattern, reason). `*` matches one key; a pattern covers everything below it;
# the first matching entry wins. A key that a parser reads from a literal in the producer's
# source is listed here unless an extra assertion recounts it; where its line bears a digit the
# line is still compared in layer d, so a change to the literal is still a mismatch.
UNPROVEN = [
    ("format", "label of the fixture format; nothing computes it"),
    ("about", "prose description of the fixture"),
    ("measured_commit", "a commit of the frozen repository, whose history is not here"),
    ("environment > note", "prose written by the extractor"),
    ("headline > C0_all_49 > computed", "label written by the extractor"),
    ("headline > C0_all_49 > producer", "label written by the extractor"),
    ("headline > C0_all_49 > also_printed_as_a_literal_by", "label written by the extractor"),
    ("headline > C5b_minus_C4_on_38 > see", "label written by the extractor"),
    ("headline > held_out_27 > producer",
     "the fixture records that no producer existed at the freeze; one was added after it"),
    ("headline > held_out_27 > see", "a pointer to not_measured > held_out_27"),
    ("not_measured > held_out_27 > source", "names the document the figures were quoted from"),
    ("not_measured > held_out_27 > definition_rule", "prose statement of the rule"),
    ("not_measured > held_out_27 > definition_list_as_authored",
     "the list was only ever compared with post_freeze/heldout.json, a tracked copy of it; the "
     "figures that list produces are rebuilt under not_measured > held_out_27 > quoted"),
    ("not_measured > held_out_27 > producer",
     "the fixture records that no producer existed at the freeze; one was added after it"),
    ("not_measured > held_out_27 > why", "prose written by the extractor"),
    ("not_measured > C0R_minus_C0 > quoted > clustered_ci",
     "quoted by the freeze because no producer exists; nothing recomputes it"),
    ("not_measured > C0R_minus_C0 > quoted > fixed_question_ci",
     "quoted by the freeze because no producer exists; nothing recomputes it"),
    ("not_measured > C0R_minus_C0 > source", "names the document the figures were quoted from"),
    ("not_measured > C0R_minus_C0 > producer", "the fixture records that no producer exists"),
    ("not_measured > C0R_minus_C0 > why", "prose written by the extractor"),
    ("not_measured > C4_vs_C0_paired_ci_on_38", "quoted by the freeze because no producer exists; nothing recomputes it"),
    ("not_measured > schema_tokens_31755", "quoted by the freeze because no producer exists; nothing recomputes it"),
    ("not_measured > reasoning_trace_split", "quoted by the freeze because no producer exists; nothing recomputes it"),
    ("not_measured > C0_prompt_tokens_total_8811550", "quoted by the freeze because no producer exists; nothing recomputes it"),
    ("stage5_summary > * > c0_baseline_line_as_printed > source", "label written by the extractor"),
    ("commands > s1_02_negctl_anchor_fallback > command", "the fixture withholds this command string"),
    ("commands > s4_00_negctl_numstat_detects_change > command", "the fixture withholds this command string"),
    ("commands > s5_07_cmp_reportjson_before_after_rebuilds > command",
     "the command names two files under freeze/raw, which is not in this repository"),
    (_S2_33 + "command", "the fixture withholds this command string"),
    (_S2_33 + "exit_code", "the command cannot run here; only its figures for this run are recomputed"),
    (_S2_33 + "dropped_lines", "the command cannot run here; only its figures for this run are recomputed"),
    (_S2_33 + "stdout_numeric_lines > 0", _PRIOR),
    ("producers > regrade_vs_prior_output > prior_output_2026_08_22", _PRIOR),
    ("producers > regrade_vs_prior_output > moved_rows_identical", _PRIOR),
    ("commands > * > command_redacted", "describes a withheld command string"),
    ("commands > * > command_see", "describes a withheld command string"),
    ("commands > * > role", "label written by the extractor"),
    ("dropped_lines_total",
     "a sum over every freeze command; the part for the commands that cannot run here could "
     "only be copied from the fixture itself. The per-command dropped_lines keys are recounted"),
    ("ci_checks > test_harness > summary", _LITERAL + "the closing line of eval/test_harness.py"),
    ("ci_checks > test_harness > checks > * > title",
     _LITERAL + "a check heading in eval/test_harness.py"),
    ("tests > s2_42_test_freeze_reproducible > checks > 4",
     _LITERAL + "the SKIPPED line eval/stage5/test_freeze_reproducible.py prints without --rerank-family"),
    ("tests > s2_42_test_freeze_reproducible > skipped_lines",
     _LITERAL + "the SKIPPED line eval/stage5/test_freeze_reproducible.py prints without --rerank-family"),
    ("tests > s2_40_test_stage4 > skipped_lines",
     _LITERAL + "the SKIPPED line eval/stage4/test_stage4.py prints without --counterfactual"),
    ("ci_checks > verify > assertions > * > op", _LITERAL + "the ASSERTIONS table of db/verify.py"),
    ("ci_checks > verify > assertions > * > threshold",
     _LITERAL + "the ASSERTIONS table of db/verify.py"),
    ("ci_checks > verify > assertions > * > description",
     _LITERAL + "the ASSERTIONS table of db/verify.py"),
    ("ci_checks > trap_firing > traps > * > trap",
     _LITERAL + "the PREDICTIONS table of db/trap_firing_check.py"),
    ("ci_checks > trap_firing > traps > * > predicted",
     _LITERAL + "the PREDICTIONS table of db/trap_firing_check.py"),
    ("ci_checks > trap_firing > traps > * > expected_band",
     _LITERAL + "the PREDICTIONS table of db/trap_firing_check.py"),
    ("stage6_summary > * > falsifier > null",
     _LITERAL + "the constant NULL_ANY_OF_ELEVEN of eval/stage6/summary.py"),
    ("producers > prices > quoted", _LITERAL + "the constant QUOTED_ON of eval/prices.py"),
    ("producers > c4_measure > ceiling", _LITERAL + "the constant CEILING of eval/stage5/c4_measure.py"),
    ("producers > c4_measure > unreachable_pairs",
     _LITERAL + "the text '3 pairs unreachable' in eval/stage5/c4_measure.py"),
    ("counterfactual > second_anchor",
     _LITERAL + "the constant COUNTERFACTUAL_ANCHOR of eval/stage4/orchestrator.py"),
    ("counterfactual > excluded_non_portable",
     _LITERAL + "the keys of KNOWN_NON_PORTABLE in eval/test_anchor_portability.py"),
] + [("commands > " + k, "absent command: " + EXCLUDED[k]) for k in _ABSENT_SCRIPTS] + [
    ("producers > " + k, "absent producer: its command " + v + " cannot run here")
    for k, v in _ABSENT_PRODUCERS.items()]

# UNPROVEN_LINES: (id pattern, line pattern, reason). A digit-bearing line that the producer
# prints from a literal in its own source, so that the line matching the fixture is evidence of
# nothing. The line is still compared, and a difference is still a mismatch, but an equal line
# is counted as UNPROVEN, not PROVEN. Where a named value is parsed from such a line it is
# either recounted by an extra assertion or listed under UNPROVEN.
_HEADING = "a heading printed from a literal; any number in it is a label"
UNPROVEN_LINES = [
    (r"s2_03_test_harness", r"38/38 wrong queries caught by result",
     "printed from a literal in eval/test_harness.py"),
    (r"s2_03_test_harness", r"8 spellings bound, 3 literal/comment cases untouched",
     "the counts 8 and 3 are literals in eval/test_harness.py"),
    (r"s2_42_test_freeze_reproducible", r"\[4\] SKIPPED  rerank family \(pass --rerank-family; ~46 min\)",
     "printed from a literal; the duration is a documented estimate"),
    (r"s2_02_schema_matches_docs", r"^  40 tables, 784 columns, 103 joins",
     "printed from a literal in db/test_schema_matches_docs.py; the three counts are recounted "
     "by extra assertions"),
    (r"s2_0[45]_trap_firing.*", r"also within the predicted magnitude band \(\d+ carry none\)",
     "27 and 11 are literals in db/trap_firing_check.py; both are recounted from the rows by "
     "extra assertions"),
    (r"s2_s5summary_.*", r"^    C0 baseline      \[22, 23, 24, 25, 25\]  mean 23\.80 = 48\.6%$",
     "printed from a literal in eval/stage5/summary.py; its figures are checked against report.py "
     "of the same run by an extra assertion"),
    (r"s2_s6summary_.*", r"^  FALSIFIER — any of the ELEVEN at majority-pass \(null [\d.]+\)$",
     "printed from a literal and the constant NULL_ANY_OF_ELEVEN in eval/stage6/summary.py"),
    (r"s2_21_prices", r"^prices quoted \d{4}-\d\d-\d\d — ",
     "printed from the constants QUOTED_ON and SOURCE in eval/prices.py"),
    (r"s5_04_report_counterfactual_C0_raw_v3", r"^  COUNTERFACTUAL — second anchor \S+$",
     "printed from the constant COUNTERFACTUAL_ANCHOR in eval/stage4/orchestrator.py"),
    (r"s2_03_test_harness|s2_4\d_test_.*", r"^\[\d+b?\] .*:$", _HEADING),
    (r"s2_20_c4_measure", r"^  THE 30 C1-MISSED PAIRS", _HEADING),
    (r"s2_20_c4_measure|s4_02_c3_dryrun|s4_03_c3_redesign|s4_04_c4_gonogo",
     r"^C[34] .*(no API call|No API call|\(\$0\))", _HEADING),
    (r"s4_02_c3_dryrun", r"^  \[\d\] [A-Z]", _HEADING),
    (r"s4_02_c3_dryrun", r"^  CONFUSION MATRIX on the 6 DECLINE questions", _HEADING),
    (r"s4_02_c3_dryrun", r"exercised on 3 tables$|^  across 6 questions, so report", _HEADING),
    (r"s4_03_c3_redesign", r"^  PRE-REGISTERED CRITERION: run iff >= 3 newly", _HEADING),
    (r"s4_03_c3_redesign", r"^  PER QUESTION — the 16 that were incomplete at C1", _HEADING),
    (r"s4_05_belief_audit", r"^BELIEF AUDIT — evidence extract, 5 configs x 5 runs", _HEADING),
]


# SET_ORDER: (id pattern, kind, line pattern, reason). Lines on which the fixture recorded the
# members of a Python set in the order the set iterated in when the freeze ran, an order that
# differs between processes. The producers print these lines sorted now, so their output is the
# same in every process; the fixture's order stays arbitrary, and the lines are compared
# without regard to member order. Only the named lines of the named ids are affected; every
# other line of those ids is exact.
#   adjacent_lines  a run of two or more adjacent lines matching the pattern is compared as an
#                   unordered group
#   set_literal     on a line matching the pattern, each printed {...} literal is compared as a
#                   set of its members
SET_ORDER = [
    (r"s2_20_c4_measure", "adjacent_lines", r"^\s+B07 -> \S+\s+\S+$",
     "the two B07 rows under DEGRADED SEVEN: the producer now prints them sorted by table "
     "name, but the fixture recorded the order a set happened to iterate in at the freeze, "
     "so the two lines are still compared as an unordered pair"),
    (r"s4_02_c3_dryrun", "adjacent_lines", r"^\s+B07 -> \S+\s+\S+$",
     "the two B07 rows under DEGRADED SEVEN: the producer now prints them sorted by table "
     "name, but the fixture recorded the order a set happened to iterate in at the freeze, "
     "so the two lines are still compared as an unordered pair"),
    (r"s4_03_c3_redesign", "adjacent_lines", r"^\s+B07 -> \S+\s+\S+$",
     "the two B07 rows under DEGRADED SEVEN: the producer now prints them sorted by table "
     "name, but the fixture recorded the order a set happened to iterate in at the freeze, "
     "so the two lines are still compared as an unordered pair"),
    (r"s2_41_test_stage5", "set_literal",
     r"^\s+(T02 == exactly its two real tables|T01 has 2 tables \(alias not counted\))\s",
     "the test now prints the members sorted, but the fixture recorded str() of a set, in the "
     "order it happened to iterate in at the freeze, so the members are still compared as a set"),
]


# STALE_ALLOWED: (command id, exact line, reason). A line of a command's output that names the
# old path of a moved file because the command prints it from frozen data (a pinned Markdown,
# JSON or log file, which the renames leave untouched). The line is the whole line as printed,
# root removed and trailing whitespace stripped; no patterns. An entry that matches no line of
# its command is a mismatch.
STALE_ALLOWED = [
    ("s6_01_check_portable_selftest", "  benign  eval/runs/stage4/C0_raw.jsonl      passes",
     "a sample string of check_portable's self-test, not a path it opens"),
    ("s6_11_check_portable_selftest", "  benign  eval/runs/stage4/C0_raw.jsonl      passes",
     "a sample string of check_portable's self-test, not a path it opens"),
    # two lines of the file pf_01 writes (reports/held_out_split.json)
    ("pf_01_grade_heldout", ' "what": "Each committed log graded on the held-out and edited lists of '
     'post_freeze/heldout.json, through orchestrator.grade_run",',
     "written into the result file from a string literal in reports/held_out_split.py; strings in "
     "code bodies are not edited by the renames (fixes step)"),
    ("pf_01_grade_heldout", ' "list": "post_freeze/heldout.json",',
     "written into the result file from a string literal in reports/held_out_split.py; strings in "
     "code bodies are not edited by the renames (fixes step)"),
]


# ------------------------------------------------------------------ renames ------------- #

class RenameMap:
    """The rows of freeze/tools/renames.tsv: (old path, new path, kind).

    kind  file       a tracked file that moved
          generated  an untracked path that commands print or write (the database, a missing
                     file named in an error). Both sides must look like paths, and the old
                     one must occur verbatim in a file tracked at RENAME_BASE (the fixture
                     is one of them)

    There is no row for a folder: a folder moves through the rows of its files. No path of
    the map may be nested in another or overlap it. A path is replaced only where it stands
    as a whole token: not preceded by a word character, ".", "/" or "-", and not followed by
    one that would continue the name. Longer paths are tried first.
    """
    KINDS = ("file", "generated")
    PATH_SHAPE = re.compile(r"[\w.-]+(/[\w.-]+)+")

    def __init__(self, rows):
        self.rows = rows
        self.new_of = {o: n for o, n, _ in rows}
        self.old_of = {n: o for o, n, _ in rows}
        self._news, self._olds = self._pattern(self.old_of), self._pattern(self.new_of)

    @staticmethod
    def _pattern(table):
        if not table:
            return None
        alts = [re.escape(k) + r"(?![\w/-]|\.\w)" for k in sorted(table, key=len, reverse=True)]
        return re.compile(r"(?<![\w./-])(" + "|".join(alts) + ")")

    @classmethod
    def load(cls, path=None):
        rows = []
        with open(path or RENAMES, encoding="utf-8") as fh:
            header = fh.readline().rstrip("\n").split("\t")
            if header != ["old", "new", "kind"]:
                raise ValueError(f"unexpected header {header}")
            for line in fh:
                if line.strip():
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) != 3:
                        raise ValueError(f"not three columns: {line.rstrip()!r}")
                    rows.append(tuple(parts))
        return cls(rows)

    def structure_problems(self):
        """Start check 1, the part that needs no repository: the map is one-to-one."""
        out = []
        olds, news = [o for o, _, _ in self.rows], [n for _, n, _ in self.rows]
        out += [f"old path listed twice: {o}" for o in sorted({o for o in olds if olds.count(o) > 1})]
        out += [f"new path listed twice: {n}" for n in sorted({n for n in news if news.count(n) > 1})]
        out += [f"path is both an old and a new path: {x}" for x in sorted(set(olds) & set(news))]
        for o, n, kind in self.rows:
            if kind not in self.KINDS:
                out.append(f"unknown kind {kind!r}: {o}")
            for x in (o, n):
                if not self.PATH_SHAPE.fullmatch(x) or ".." in x.split("/"):
                    out.append(f"does not look like a path (relative, with a folder, made of "
                               f"letters, digits, '_', '.', '-' and '/'): {x!r} in {o!r} -> {n!r}")
        paths = sorted(set(olds) | set(news))
        for a in paths:                       # nested in, or overlapping, another path of the map
            for b in paths:
                if a != b and (b.startswith(a + "/") or b.endswith("/" + a) or b.startswith(a + ".")):
                    out.append(f"path nested in or overlapping another: {a!r} and {b!r}")
        return out

    def guarded(self, frozen, table_text):
        """The old paths of the moved files whose content is held to the base: pinned in
        `frozen`, or named in the command table in either vocabulary. A name counts where it
        stands as a whole token, as in to_old(), except that it may follow a "/" (the table
        writes "$0"/configs/...): this can only guard more files, never fewer."""
        names = {}
        for o, n, kind in self.rows:
            if kind == "file":
                names[o] = names[n] = o
        named = set()
        if names:
            alts = [re.escape(k) + r"(?![\w/-]|\.\w)" for k in sorted(names, key=len, reverse=True)]
            pat = re.compile(r"(?<![\w.-])(" + "|".join(alts) + ")")
            named = {names[m[1]] for m in pat.finditer(table_text)}
        return named | {o for o, _, kind in self.rows if kind == "file" and o in frozen}

    def repo_problems(self, rewritten, deleted, guarded):
        """Start checks 1 and 4 against git: every old file path was tracked at RENAME_BASE and
        is not tracked now; every new one is tracked now; nothing tracked at the base has gone
        without a row; a generated path is tracked on neither side and its old path occurs
        verbatim in a file tracked at the base; and a moved file that is not a .py file has
        the blob it had at the base when its old path is in `guarded` (see guarded()), unless a
        row rewrites it (see PINNED FILES). `deleted` holds the paths of
        freeze/tools/deletions.tsv: such a file may be gone, and nothing else may."""
        base, now = git_tree(RENAME_BASE), git_tree("HEAD")
        deleted = set(deleted)
        gone = {self.old_of.get(p, p) for p in deleted}          # their paths at the base
        out = [f"tracked at the base, gone now, and not in the map: {p}"
               for p in sorted(set(base) - set(now) - set(self.new_of) - gone)]
        for o, n, kind in self.rows:
            if kind == "file":
                if o not in base:
                    out.append(f"old path was not tracked at the base: {o}")
                if o in now:
                    out.append(f"old path is still tracked: {o}")
                if n not in now:
                    if n not in deleted:
                        out.append(f"new path is not tracked: {n}")
                elif o in base and not n.endswith(".py") and o not in rewritten \
                        and o in guarded and base[o] != now[n]:
                    out.append(f"moved file changed content (not a pure move): {o} -> {n}")
            elif kind == "generated":
                out += [f"{kind} path is tracked: {x}" for x in (o, n) if x in base or x in now]
                if git("grep", "-q", "-F", "-e", o, RENAME_BASE, "--").returncode != 0:
                    out.append(f"generated path does not occur in any file tracked at the base: {o}")
        return out

    def fresh_problems(self, named_texts):
        """Start check 2: no new path occurs in a text that is in the old vocabulary."""
        out = []
        if self._news:
            for name, text in named_texts:
                hit = self._news.search(text)
                if hit:
                    out.append(f"new path {hit[1]} already occurs in {name}")
        return out

    def to_old(self, text):
        """(text with every new path replaced by its old path, number of replacements)."""
        return self._news.subn(lambda m: self.old_of[m[1]], text) if self._news else (text, 0)

    def locate(self, old_rel):
        """Where a path of the old vocabulary is now."""
        return self._olds.sub(lambda m: self.new_of[m[1]], old_rel) if self._olds else old_rel

    def old_name(self, new_rel):
        return self.to_old(new_rel)[0]

    def stale(self, text):
        """The old paths of the map that occur in a text."""
        return [m[1] for m in self._olds.finditer(text)] if self._olds else []


RMAP = RenameMap([])                # replaced in main() by the tracked map, once it has passed


def git_tree(rev):
    """path -> blob, for every file tracked at a revision."""
    r = git("ls-tree", "-r", rev)
    if r.returncode != 0:
        raise ValueError(f"git ls-tree {rev} failed: {r.stderr.strip()}")
    return {ln.split("\t", 1)[1]: ln.split()[2] for ln in r.stdout.splitlines()}


class Deletions:
    """The rows of freeze/tools/deletions.tsv: (path, reason). See DELETIONS in the module
    docstring. A path is the one the file had last, so the new path of a moved file."""

    def __init__(self, rows):
        self.rows = rows
        self.paths = [p for p, _ in rows]

    @classmethod
    def load(cls, path=None):
        rows = []
        with open(path or DELETIONS, encoding="utf-8") as fh:
            header = fh.readline().rstrip("\n").split("\t")
            if header != ["path", "reason"]:
                raise ValueError(f"unexpected header {header}")
            for line in fh:
                if line.strip():
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) != 2:
                        raise ValueError(f"not two columns: {line.rstrip()!r}")
                    rows.append(tuple(parts))
        return cls(rows)

    def _names(self, rmap):
        """Every declared path with the path it had at the base: name -> declared path."""
        names = {}
        for p in self.paths:
            names[p] = p
            names[rmap.old_of.get(p, p)] = p
        return names

    def named(self, rmap, text):
        """The declared files a text names, in either vocabulary, as whole tokens."""
        pat = RenameMap._pattern(self._names(rmap))
        return sorted({m[1] for m in pat.finditer(text)}) if pat else []

    def start_problems(self, rmap, frozen, table_text):
        """What can be checked before the fixture is read: the list is well formed, and no row
        names a file that is still tracked, was never at the base, is pinned, or is named in
        the command table."""
        out = [f"path listed twice: {p}" for p in sorted({p for p in self.paths
                                                          if self.paths.count(p) > 1})]
        for p, reason in self.rows:
            if not RenameMap.PATH_SHAPE.fullmatch(p) or ".." in p.split("/"):
                out.append(f"does not look like a path: {p!r}")
            if not reason.strip():
                out.append(f"no reason given: {p}")
            if p in rmap.new_of:
                out.append(f"is the old path of a moved file; name the path it had last: {p}")
        if out or not self.rows:
            return out
        base, now = git_tree(RENAME_BASE), git_tree("HEAD")
        for p in self.paths:
            old = rmap.old_of.get(p, p)
            if p in now:
                out.append(f"declared as deleted but still tracked: {p}")
            if old not in base:
                out.append(f"was not tracked at the base: {p}")
            if old in frozen or p in frozen:
                out.append(f"is pinned in freeze/tools/frozen.sha256 and cannot be deleted: {p}")
        out += [f"is named in freeze/tools/commands.tsv and cannot be deleted: {n}"
                for n in self.named(rmap, table_text)]
        return out

    def fixture_problems(self, rmap, fixture_text):
        """A declared file that the fixture names: a saved value cites it or a saved output
        line prints its name, so a command read or printed it."""
        return [f"is named in freeze/expected.json and cannot be deleted: {n}"
                for n in self.named(rmap, fixture_text)]


DELETED = Deletions([])             # replaced in main() by the tracked list, once it has passed


class DeclaredChanges:
    """The rows of freeze/tools/declared_changes.tsv: (id, old, new, fix, reason)."""
    HEADER = ["id", "old", "new", "fix", "reason"]

    def __init__(self, rows):
        self.rows = rows
        self.by_id = {}
        for n, (rid, old, new, _, _) in enumerate(rows):
            self.by_id.setdefault(rid, {}).setdefault(new, (n, old))
        self.run_lines = [0] * len(rows)          # lines of this run translated back
        self.fixture_lines = [0] * len(rows)      # lines of expected.json matched through it
        self.old_still_printed = [0] * len(rows)

    @classmethod
    def load(cls, path=None):
        rows = []
        with open(path or DECLARED, encoding="utf-8") as fh:
            header = fh.readline().rstrip("\n").split("\t")
            if header != cls.HEADER:
                raise ValueError(f"unexpected header {header}")
            for line in fh:
                if line.strip():
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) != 5:
                        raise ValueError(f"not five columns: {line.rstrip()!r}")
                    rows.append(tuple(parts))
        return cls(rows)

    SPACES = re.compile(r" +")
    _NAMES_BACK = re.compile(r"(?<![\w./-])(" + "|".join(
        re.escape(n) for n in sorted(NAME_CHANGES.values(), key=len, reverse=True)) + r")(?![\w/-])")
    _OLD_NAME = {n: o for o, n in NAME_CHANGES.items()}

    @classmethod
    def as_old(cls, rmap, new):
        """`new` with its paths and module names translated back, each run of spaces one space."""
        text = cls._NAMES_BACK.sub(lambda m: cls._OLD_NAME[m[1]], rmap.to_old(new)[0])
        return cls.SPACES.sub(" ", text)

    def problems(self, table_ids, rmap, allowed=None):
        """Start check: every entry names a table row, changes its line, is listed once, and
        differs from its old line only by paths, module names and runs of spaces (see
        NUMBER_CHANGES for the one exception)."""
        allowed = NUMBER_CHANGES if allowed is None else allowed
        out, seen = [], set()
        for rid, old, new, fix, reason in self.rows:
            where = f"{rid}  {old!r} -> {new!r}"
            if rid not in table_ids:
                out.append(f"no table row has this id: {where}")
            if not fix.strip() or not reason.strip():
                out.append(f"an entry needs its fix and its reason: {where}")
            if old != old.rstrip() or new != new.rstrip() or not new.strip():
                out.append(f"a line is given without trailing whitespace, and is not empty: {where}")
            if old == new:
                out.append(f"old and new are the same line: {where}")
            if (rid, new) in seen:
                out.append(f"new line listed twice for one id: {where}")
            seen.add((rid, new))
            was = old
            if (rid, fix) in allowed:
                was = old.replace(*allowed[(rid, fix)])
            if self.SPACES.sub(" ", was) != self.as_old(rmap, new):
                out.append(f"changes more than a path, a module name or a run of spaces, which a "
                           f"declared change may not do: {where}")
        return out

    def back(self, rid, text):
        """A command's output with every declared new line replaced by its old line."""
        table = self.by_id.get(rid)
        if not table:
            return text
        lines = text.split("\n")
        for i, line in enumerate(lines):
            hit = table.get(line.rstrip())
            if hit:
                lines[i] = hit[1]
        return "\n".join(lines)

    def entry(self, rid, line):
        """(index, old line) if `line`, as printed, is the new line of an entry of this id."""
        return self.by_id.get(rid, {}).get(line)

    def reason(self, n):
        return f"changed by a declared fix ({self.rows[n][3]}): {self.rows[n][4]}"


DMAP = DeclaredChanges([])          # replaced in main() by the tracked list, once it has passed

# PINNED FILES. freeze/tools/frozen.sha256 pins every file by its old path and by the bytes it
# had in the frozen export. A pinned file is compared with its pin on RAW BYTES, with one
# exception: a file that a table row rewrites (its `rewrites` column; REWRITTEN holds their
# old paths) is hashed IN THE OLD VOCABULARY, that is after every new path in it has been
# translated back, because its writer puts the paths it read into it and those paths move.
# This one function is used for the check before the run, the check after it, and the check
# of what each row wrote. For the same reason a rewritten file is exempt from the two start
# checks that assume old bytes: its blob may differ from the base, and it may contain new paths.
REWRITTEN = set()                   # filled in main() from the table


def pinned_digest(old_rel, path):
    """(sha256 to compare with the pin of old_rel, number of paths translated back)."""
    with open(path, "rb") as fh:
        data = fh.read()
    if old_rel in REWRITTEN:
        try:
            text, k = RMAP.to_old(data.decode("utf-8"))
            return hashlib.sha256(text.encode("utf-8")).hexdigest(), k
        except UnicodeDecodeError:
            pass
    return hashlib.sha256(data).hexdigest(), 0


# ------------------------------------------------------------------ small helpers ------- #

class ParseError(Exception):
    pass


def need(pattern, text, flags=re.M):
    m = re.search(pattern, text, flags)
    if not m:
        raise ParseError(f"pattern not found: {pattern!r}")
    return m


def num(s):
    s = s.strip().rstrip("%").replace(",", "")
    if s.startswith("$"):
        s = s[1:]
    for conv in (int, float):
        try:
            return conv(s)
        except ValueError:
            pass
    return s


def ilist(s):
    return [num(x) for x in s.strip().strip("[]").split(",") if x.strip()]


def qlist(s):
    s = s.strip()
    return [] if s in ("none", "—", "[]") else re.findall(r"'([^']+)'", s)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def decode_command(cell):
    """A command cell back to argv: undo the \\n, \\t and \\\\ escapes, then shell-split."""
    out, i = [], 0
    while i < len(cell):
        if cell[i] == "\\" and i + 1 < len(cell) and cell[i + 1] in "nt\\":
            out.append({"n": "\n", "t": "\t", "\\": "\\"}[cell[i + 1]])
            i += 2
        else:
            out.append(cell[i])
            i += 1
    return shlex.split("".join(out))


def load_table(path=TABLE):
    rows = []
    with open(path, encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        if header != ["id", "proves", "rewrites", "source", "command"]:
            raise SystemExit(f"acceptance: unexpected header in {path}: {header}")
        for line in fh:
            if not line.strip():
                continue
            rid, proves, rewrites, source, command = line.rstrip("\n").split("\t", 4)
            if source not in ("manifest", "adapted", "post_freeze"):
                raise SystemExit(f"acceptance: {rid}: unknown source {source!r}")
            claims = []
            for item in ([] if proves == "-" else proves.split("; ")):
                m = re.fullmatch(r"(\w+)(?:\[(.+)\])?", item)
                if not m:
                    raise SystemExit(f"acceptance: {rid}: cannot read proves entry {item!r}")
                claims.append((m[1], m[2]))
            argv = decode_command(command)
            if source == "adapted":           # the one placeholder an adapted row may carry
                argv = [a.replace("{ROOT}", ROOT) for a in argv]
            rewrites = None if rewrites == "-" else rewrites
            rows.append({"id": rid, "claims": claims, "source": source, "command": command,
                         "rewrites": rewrites, "argv": argv,
                         "pin": rewrites and RMAP.old_name(rewrites)})
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise SystemExit("acceptance: duplicate id in the command table")
    return rows


def load_frozen(path=FROZEN):
    """path -> sha256, from the tracked list of frozen files."""
    frozen = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                digest, rel = line.rstrip("\n").split("  ", 1)
                frozen[rel] = digest
    if not frozen:
        raise SystemExit(f"acceptance: {path} lists no file")
    return frozen


def verify_frozen(frozen, skip=()):
    """One line per frozen file that is missing or does not have its recorded hash."""
    problems = []
    for rel, digest in frozen.items():
        path = os.path.join(ROOT, RMAP.locate(rel))
        if rel in skip:
            continue
        if not os.path.exists(path):
            problems.append(f"{rel}: missing")
        elif pinned_digest(rel, path)[0] != digest:
            problems.append(f"{rel}: sha256 differs from freeze/tools/frozen.sha256")
    return problems


def flatten(node, path=()):
    """Every leaf below node as (path, value). An empty dict or list is a leaf."""
    if isinstance(node, dict) and node:
        for k, v in node.items():
            yield from flatten(v, path + (k,))
    elif isinstance(node, list) and node:
        for i, v in enumerate(node):
            yield from flatten(v, path + (i,))
    else:
        yield path, node


def show(path):
    return " > ".join(str(p) for p in path)


def same(a, b):
    """Equal, and of the same type all the way down: 1 is neither True nor 1.0."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


# ------------------------------------------------------------------ parsers ------------- #
# Each returns the structure the matching block of expected.json has. They read what a
# producer printed; they compute nothing.

def p_environment(t):
    return {"python": need(r"^python (\S+)", t)[1],
            "packages": dict(re.findall(r"^package (\S+) (\S+)$", t, re.M)),
            "architecture": need(r"^architecture (\S+)", t)[1],
            "numpy_dispatch": need(r"^numpy_dispatch (\S+)", t)[1],
            "hf_model_revisions": dict(re.findall(r"^hf_model (\S+) (\S+)$", t, re.M)),
            "env": dict(re.findall(r"^env (\S+) (\S+)$", t, re.M))}


def p_precondition(t):
    m = need(r"db/README\.md row\s+\((\S+), (\S+)\) -> ([0-9a-f]{32}), reference anchor (\S+)", t)
    return {"sidecar_present": "build_meta.json            present" in t,
            "sidecar_anchor_date": need(r"sidecar anchor_date\s+(\S+)", t)[1],
            "sidecar_content_fingerprint": need(r"sidecar content_fingerprint (\S+)", t)[1],
            "recomputed_fingerprint": need(r"recomputed fingerprint\s+([0-9a-f]{32})", t)[1],
            "readme_row": {"architecture": m[1], "numpy_dispatch": m[2], "fingerprint": m[3],
                           "reference_anchor": m[4]},
            "build_anchor": need(r"anchor\.build_anchor\(\)\s+(\S+)", t)[1],
            "checks": {c: v == "PASS" for v, c in re.findall(r"\[(PASS|FAIL)\] (.+)", t)},
            "verdict": need(r"PRECONDITION (HOLDS|FAILS)", t)[1]}


def verify_rows(t):
    return re.findall(r"^(\w+)\s+(>=|<=|==|>|<)\s+(\S+)\s+(\S+)\s+(PASS|FAIL)\s+(.*)$", t, re.M)


def p_verify(t):
    rows = verify_rows(t)
    a = need(r"assertions: (\d+)/(\d+) passed", t)
    fp = need(r"FINGERPRINT: (\w+) \((\S+)/(\S+): recomputed ([0-9a-f]{32})", t)
    return {"assertions_passed": int(a[1]), "assertions_total": int(a[2]),
            "assertions": {r[0]: {"op": r[1], "threshold": num(r[2]), "actual": num(r[3]),
                                  "result": r[4], "description": r[5].strip()} for r in rows},
            "null_guard": need(r"NULL GUARD: (\w+)", t)[1],
            "fingerprint": {"result": fp[1], "architecture": fp[2], "numpy_dispatch": fp[3],
                            "recomputed": fp[4]}}


def p_schema(t):
    m = need(r"(\d+) tables, (\d+) columns, (\d+) joins", t)
    return {"verdict": need(r"SCHEMA MATCH: (\w+)", t)[1],
            "tables": int(m[1]), "columns": int(m[2]), "joins": int(m[3])}


def p_harness(t):
    checks = {}
    for m in re.finditer(r"^\[(\d+)\] (.*?):\n(.*?)(?=^\[\d+\] |^={10,})", t, re.M | re.S):
        checks[m[1]] = {"title": m[2].strip(), "ok_markers": m[3].count("=> OK"),
                        "other_verdict_markers": len(re.findall(r"=> (?!OK)\S+", m[3]))}
    v = need(r"HARNESS VALIDATION: (\w+) — (.*)", t)
    return {"verdict": v[1], "summary": v[2].strip(), "checks": checks}


def p_trap(t):
    rows = {}
    for line in t.splitlines():
        f = line.split()
        if len(f) >= 8 and re.fullmatch(r"[TRB]\d+", f[0]) and f[1].isdigit():
            rows[f[0]] = {"trap": int(f[1]), "wrong": num(f[2]), "right": num(f[3]),
                          "ratio": num(f[4]), "predicted": f[5], "expected_band": f[6],
                          "verdict": f[7], "detail": " ".join(f[8:])}
    m = need(r"All (\d+) traps fire in the predicted direction; (\d+) also within the predicted "
             r"magnitude band \((\d+) carry none\)", t)
    return {"fire_in_direction": int(m[1]), "within_band": int(m[2]), "no_band": int(m[3]),
            "traps": rows}


def p_stage5(t):
    h = need(r"STAGE 5 — (\S+) generation, (\d+) records, (\d+) runs", t)
    acc = need(r"ACCURACY over 49:\s+\[(.*)\]\s+mean ([\d.]+) = ([\d.]+)%", t)
    c0 = need(r"C0 baseline\s+\[(.*)\]\s+mean ([\d.]+) = ([\d.]+)%", t)
    con = need(r"ACCURACY over the contested 16: mean ([\d.]+) = ([\d.]+)%\s+"
               r"\(C0 majority-pass on the 16: (\d+)/16\)", t)
    cond = {}
    for m in re.finditer(r"refs (complete|incomplete)\s+n=\s*(\d+)\s+\S+ mean\s+([\d.]+)/(\d+) =\s+"
                         r"([\d.]+)%\s+C0 same set ([\d.]+) avg pass/5 \(([\d.]+)%\)", t):
        cond[m[1]] = {"n": int(m[2]), "mean_pass": num(m[3]), "rate_pct": num(m[5]),
                      "c0_same_set_avg_pass_of_5": num(m[6]), "c0_same_set_pct": num(m[7])}
    c1 = need(r"clause 1 — >=3 of the 18 at majority-pass: (\d+) -> (.*?)\s+(DISPROVED|not fired)", t)
    c2 = need(r"clause 2 — any of the 13 zero-pass at majority: (.*?)\s+(DISPROVED|not fired)", t)
    fr = need(r"FALSE REFUSALS: (\d+) of (\d+)", t)
    frq = re.search(r"^\s+questions: (\[.*\])", t, re.M)
    mn = need(r"manifest sha \[(.*)\]\s+k=(\S+)\s+budget=(\d+)", t)
    return {
        "config": h[1], "records": int(h[2]), "runs": int(h[3]),
        "order_hash_matches_baseline": need(r"== baseline \w+: (True|False)", t)[1] == "True",
        "manifest_sha": qlist(mn[1]), "k": num(mn[2]), "budget": int(mn[3]),
        "context_gemini_est": dict(zip(("median", "max"), map(int, need(
            r"context gemini-est: median (\d+)\s+max (\d+)", t).groups()))),
        "prompt_tokens": dict(zip(("median", "total"), map(num, need(
            r"prompt_tokens actual: median (\d+)\s+total ([\d,]+)", t).groups()))),
        "per_run_pass": ilist(acc[1]), "mean_pass": num(acc[2]), "rate_pct": num(acc[3]),
        "c0_baseline_line_as_printed": {"per_run_pass": ilist(c0[1]), "mean_pass": num(c0[2]),
                                        "rate_pct": num(c0[3])},
        "delta_points_vs_literal_48_6": num(need(r"delta\s+([+-][\d.]+) points", t)[1]),
        "contested16": {"mean_pass": num(con[1]), "rate_pct": num(con[2]),
                        "c0_majority_pass": int(con[3])},
        "conditioned": cond,
        "passed_despite_incomplete": qlist(need(r"PASSED DESPITE incomplete references: (.*)", t)[1]),
        "falsifier": {"clause1_count": int(c1[1]), "clause1_questions": qlist(c1[2]),
                      "clause1": c1[3], "clause2_questions": qlist(c2[1]), "clause2": c2[2]},
        "the13": {q: int(n) for q, n in re.findall(r"(\w+) (\d)/5", need(r"the 13:\s+(.*)", t)[1])},
        "borderline5": {q: {"passes": int(n), "c0": int(c)} for q, n, c in re.findall(
            r"(\w+) (\d)/5 \(C0 (\d)/5\)", need(r"borderline 5: (.*)", t)[1])},
        "false_refusals": int(fr[1]), "false_refusals_of": int(fr[2]),
        "false_refusal_questions": qlist(frq[1]) if frq else [],
        "register_retrieved": int(need(r"REGISTER retrieved: (\d+)/49", t)[1]),
        "gained_vs_c0": qlist(need(r"gained: (.*)", t)[1]),
        "lost_vs_c0": qlist(need(r"lost:\s+(.*)", t)[1]),
        "lost_refs_complete": dict(re.findall(r"^\s+(\w+): refs_complete=(\w+)", t, re.M)),
    }


def p_stage6(t):
    h = need(r"STAGE 6 — (\S+) against (\S+)", t)
    fal = need(r"FALSIFIER — any of the ELEVEN at majority-pass \(null ([\d.]+)\)\n\s+(.*?)\s+->\s+"
               r"(DISPROVED|not fired)\n\s+(.*)", t)
    cond = {m[1]: {"n": int(m[2]), "passes": int(m[3]), "records": int(m[4]), "rate_pct": num(m[5])}
            for m in re.finditer(r"^\s+(complete|incomplete)\s+n=\s*(\d+)\s+\S+ (\d+)/(\d+) = "
                                 r"([\d.]+)%", t, re.M)}
    cl = need(r"vs (\S+) on (\S+)'s (\d+) complete: ([+-]?\d+) records, TARGET=CLUSTERED 95% CI "
              r"\[([+-]?\d+), ([+-]?\d+)\]", t)
    r = {"config": h[1], "base": h[2],
         "falsifier": {"null": num(fal[1]), "fired": qlist(fal[2]), "verdict": fal[3],
                       "eleven": {q: int(n) for q, n in re.findall(r"(\w+) (\d)/5", fal[4])}},
         "shape_artifacts": {q: {"passes": int(a), "base": int(b)} for q, a, b in re.findall(
             r"^\s+(T18|T37) (\d)/5\s+\(\S+ (\d)/5\)", t, re.M)},
         "conditioned": cond,
         "vs_base_on_config_complete": {"n": int(cl[3]), "delta_records": int(cl[4]),
                                        "clustered_ci": [int(cl[5]), int(cl[6])]},
         "false_refusals": int(need(r"FALSE REFUSALS (\d+) of", t)[1]),
         "register_retrieved": int(need(r"REGISTER retrieved (\d+)/49", t)[1])}
    fq = re.search(r"TARGET=FIXED-QUESTION 95% CI \[([+-]?[\d.]+), ([+-]?[\d.]+)\] over (.*?)\s+<- "
                   r"(spans zero|EXCLUDES zero)", t)
    if fq:
        vs = need(r"sum_i Var_run\(X_i\)\+Var_run\(Y_i\) = ([\d.]+), half-width ([\d.]+)", t)
        dg = need(r"(\d+)/(\d+) questions degenerate under BOTH", t)
        r["fixed_question"] = {"ci": [num(fq[1]), num(fq[2])], "population": fq[3], "verdict": fq[4],
                               "var_sum": num(vs[1]), "half_width": num(vs[2]),
                               "degenerate_both": int(dg[1]), "n": int(dg[2])}
    sd = re.search(r"symmetric difference \[(.*?)\]", t)
    if sd:
        r["complete_sets_symmetric_difference"] = qlist(sd[1])
    cm = re.search(r"COMMON SET n=(\d+) .*?: ([+-]?\d+), CI \[([+-]?\d+), ([+-]?\d+)\]", t)
    if cm:
        r["common_set"] = {"n": int(cm[1]), "delta_records": int(cm[2]),
                           "clustered_ci": [int(cm[3]), int(cm[4])]}
    return r


def p_prices(t):
    rows = re.findall(r"^\s+(\S+\.jsonl)\s+(\S+)\s+\$([\d.]+)$", t, re.M)
    if not rows:
        raise ParseError("prices rows not found")
    return {"quoted": need(r"prices quoted (\S+)", t)[1],
            "cost_usd": {f[:-6]: {"model": m, "usd": num(c)} for f, m, c in rows}}


def p_values(t):
    m = need(r"rule selects (\d+) columns across (\d+) tables; threshold stable across \[(.*)\]", t)
    return {"columns": int(m[1]), "tables": int(m[2]), "stable_thresholds": ilist(m[3])}


def p_neutral(t):
    m = need(r"(\d+) blocks, (\d+) chars", t)
    return {"blocks": int(m[1]), "chars": int(m[2])}


def p_chunks(t):
    m = need(r"chunks: (\d+)\s+cl100k total: ([\d,]+)", t)
    rows = re.findall(r"^  (\S+)\s+(\d+)\s+~\s*(\d+)$", t, re.M)
    return {"chunks": int(m[1]), "cl100k_total": num(m[2]),
            "per_chunk": {c: {"cl100k": int(a), "gemini_est": int(b)} for c, a, b in rows}}


def p_fkgraph(t):
    m = need(r"edges (\d+)\s+\(self-loops (\d+)\)\s+tables in graph (\d+)", t)
    return {"edges": int(m[1]), "self_loops": int(m[2]), "tables": int(m[3]),
            "degree": {a: int(b) for a, b in re.findall(r"^  (\w+)\s+degree (\d+)", t, re.M)}}


def p_c4_measure(t):
    c = need(r"COMPLETENESS: C1 (\d+)/49\s+->\s+C4 (\d+)/49\s+\(ceiling (\d+), (\d+) pairs", t)
    eb = need(r"entered budget: (\d+) of (\d+)", t)
    cx = need(r"context: median (\d+) tok\s+max (\d+)\s+chunks median (\d+)\s+register (\d+)/49", t)
    d7 = need(r"DEGRADED SEVEN: (\d+)/7 -> (\d+)/7 pairs .*?95% CI \[([\d.]+), ([\d.]+)\]", t)
    return {"completeness_c1": int(c[1]), "completeness_c4": int(c[2]), "ceiling": int(c[3]),
            "unreachable_pairs": int(c[4]),
            "gained": qlist(need(r"gained\s+\d+\s+(\[.*\])", t)[1]),
            "criterion_verdict": need(r"measured (\d+)/49\s+->\s+(\w+)", t)[2],
            "c1_missed_pairs_entered_budget": int(eb[1]), "c1_missed_pairs": int(eb[2]),
            "context_median": int(cx[1]), "context_max": int(cx[2]),
            "chunks_median": int(cx[3]), "register_retrieved": int(cx[4]),
            "degraded_seven": {"c1": int(d7[1]), "c4": int(d7[2]),
                               "wilson_ci": [num(d7[3]), num(d7[4])]}}


def p_harness_self(t):
    return {"outcomes": {k: int(v) for k, v in re.findall(
                r"^\s+(PASS|PASS_WRONG_SHAPE|FAIL_WRONG_RESULT|FAIL_ERROR|NO_ANSWER|"
                r"DECLINE_CORRECT|DECLINE_INCORRECT)\s+(\d+)$", t, re.M)},
            "answerable": need(r"ANSWERABLE\s+(\d+/\d+) PASS", t)[1],
            "decline": need(r"DECLINE\s+(\d+/\d+) correct", t)[1]}


def p_regrade(t):
    h = need(r"re-grading (\d+) records across (\d+) committed run files", t)
    moved = [{"log": a, "from": b, "to": c, "n": int(d)} for a, b, c, d in re.findall(
        r"^   (\S+)\s+(FAIL_\w+|PASS\w*|DECLINE_\w+)\s+->\s+(\S+)\s+(\d+)$", t, re.M)]
    newly = dict(re.findall(r"^   (\S+)\s+(\d+)/5(?:  <- majority of 5)?$",
                            need(r"NEWLY PASSING.*?\n(.*?)\n\n", t, re.S)[1], re.M))
    ri = need(r"right instant : (\d+)\s+wrong instant : (\d+)", t)
    right = {a: int(b) for a, b in re.findall(r"^   (\S+)\s+(\d+)/5 on the right instant", t, re.M)}
    return {"records": int(h[1]), "files": int(h[2]),
            "moved_total": int(need(r"records whose outcome changed under E1: (\d+)", t)[1]),
            "moved": moved, "newly_passing": {k: int(v) for k, v in newly.items()},
            "branch": need(r"BRANCH as adjudicated by E1 as committed: (FIRES|DOES NOT FIRE)", t)[1],
            "right_instant": int(ri[1]), "wrong_instant": int(ri[2]),
            "right_instant_per_log": right,
            "superset_ok": "[SUPERSET] ok" in t, "reach_ok": "[REACH]    ok" in t}


def p_test(t):
    verdict = None
    for pat in (r"(STAGE \d VALIDATION: \w+)", r"(ALL CHECKS PASS)", r"^(\d+/\d+ passed)",
                r"(HARNESS VALIDATION: \w+)", r"(SOME CHECKS FAILED.*)", r"(\d+ FAIL.*)"):
        m = re.search(pat, t, re.M)
        if m:
            verdict = m[1]
            break
    if verdict is None:
        raise ParseError("no test verdict line")
    ids = re.findall(r"^\s*\[([\w:.]+)\]\s+(PASS|FAIL|SKIPPED)\b", t, re.M)
    ids += [(i, v) for v, i in re.findall(r"^\s*\[(PASS|FAIL|SKIPPED)\]\s+(T\d+)\b", t, re.M)]
    return {"verdict": verdict, "checks": dict(ids),
            "ok_lines": len(re.findall(r"\sOK(\s|$)", t)),
            "fail_lines": len(re.findall(r"\bFAIL\b", t)),
            "skipped_lines": len(re.findall(r"\bSKIPPED\b", t))}


def p_anchor_portability(t):
    anchors = {}
    for m in re.finditer(r"=== rebuilding at --as-of (\S+) ===\n(.*?)(?==== )", t, re.S):
        p = need(r"(\d+) period expressions, (\d+) references, (\d+) window probes\s+=> (.*)", m[2])
        anchors[m[1]] = {"period_expressions": int(p[1]), "references": int(p[2]),
                         "window_probes": int(p[3]), "result": p[4].strip(),
                         "known_non_portable": re.findall(r"KNOWN NON-PORTABLE \(parked\): (\S+?):",
                                                          m[2])}
    if not anchors:
        raise ParseError("no portability anchors parsed")
    return {"anchors": anchors,
            "restored_fingerprint": need(r"rebuilt, fingerprint ([0-9a-f]{32})", t)[1],
            "verdict": need(r"ANCHOR PORTABILITY: (\w+)", t)[1]}


def p_counterfactual(t, exit_code):
    c = {"exit_code": exit_code}
    if exit_code == 0:
        c.update({
            "per_run_pass": ilist(need(r"PASS per run over 49 answerable\s+\[(.*)\]", t)[1]),
            "second_anchor": need(r"COUNTERFACTUAL — second anchor (\S+)", t)[1],
            "discriminating": int(need(r"discriminating questions\s+(\d+) of 49", t)[1]),
            "excluded_non_portable": qlist(need(r"minus non-portable (\[.*?\])", t)[1]),
            "subset": int(need(r"minus non-portable \[.*?\]\s+(\d+)", t)[1]),
            "primary_passes_on_subset": int(need(r"primary passes on that subset\s+(\d+)", t)[1]),
            "held_at_both_anchors": int(need(r"still passing at both anchors\s+(\d+)", t)[1]),
            "broke": (need(r"BROKE: (.*)", t)[1] if "BROKE:" in t else []),
            "blind_on": int(need(r"the check is blind on (\d+) questions", t)[1]),
        })
    return c


CI_PARSERS = {"verify": p_verify, "schema_matches_docs": p_schema, "test_harness": p_harness,
              "trap_firing": p_trap}
PRODUCER_PARSERS = {"c4_measure": p_c4_measure, "prices": p_prices, "values": p_values,
                    "neutral": p_neutral, "chunks": p_chunks, "fkgraph": p_fkgraph,
                    "harness_self": p_harness_self, "regrade_equivalence": p_regrade}


# ------------------------------------------------------------------ the ledger ---------- #

MISSING = object()


class Ledger:
    """One state per leaf of expected.json, plus every mismatch and every assertion."""

    def __init__(self, expected, unproven=UNPROVEN, masked=MASKED, lines=UNPROVEN_LINES,
                 set_order=SET_ORDER):
        self.expected = expected
        self.leaves = dict(flatten(expected))
        self.state = {}                       # path -> (state, reason)
        self.mismatches = []
        self.assertions = []                  # (name, ok, detail)
        self.unproven = [(tuple(p.split(" > ")), why) for p, why in unproven]
        self.unproven_used = [0] * len(self.unproven)
        self.masked = masked
        self.masked_used = [0] * len(masked)
        self.unproven_lines = lines
        self.unproven_lines_used = [0] * len(lines)
        self.set_order = set_order
        self.set_order_used = [0] * len(set_order)
        self.lines_expected = self.lines_actual = 0

    # -- state --
    def mark(self, path, state, reason=None):
        if path in self.leaves:
            if state != "mismatch" and self.state.get(path, ("",))[0] == "mismatch":
                return
            self.state[path] = (state, reason)

    def fail(self, where, what):
        self.mismatches.append(f"{where}: {what}")

    def check(self, name, ok, detail):
        self.assertions.append((name, bool(ok), detail))
        if not ok:
            self.fail("assertion " + name, detail)
        return bool(ok)

    def unproven_rule(self, path):
        for n, (rule, why) in enumerate(self.unproven):
            if len(path) >= len(rule) and all(r == "*" or r == str(p) for r, p in zip(rule, path)):
                self.unproven_used[n] += 1
                return why
        return None

    # -- deep comparison of one block --
    def compare(self, path, exp, act):
        why = self.unproven_rule(path)
        if why is not None:
            if exp is not MISSING:
                for p, _ in flatten(exp, path):
                    self.mark(p, "unproven", why)
            return
        if exp is MISSING:
            self.fail(show(path), f"extra key: this run produced {json.dumps(act)[:200]} "
                                  "and expected.json has no such key")
            return
        if act is MISSING:
            self.fail(show(path), "missing key: expected.json has it and this run did not produce it")
            self._missing(path, exp)
            return
        if isinstance(exp, dict) and isinstance(act, dict):
            for k in exp:
                self.compare(path + (k,), exp[k], act.get(k, MISSING))
            extra = [k for k in act if k not in exp]
            for k in extra:
                self.compare(path + (k,), MISSING, act[k])
            if not exp:
                self.mark(path, "mismatch" if extra else "proven")
            return
        if isinstance(exp, list) and isinstance(act, list):
            for i in range(max(len(exp), len(act))):
                self.compare(path + (i,), exp[i] if i < len(exp) else MISSING,
                             act[i] if i < len(act) else MISSING)
            if not exp:
                self.mark(path, "mismatch" if act else "proven")
            return
        if same(exp, act):
            self.mark(path, "proven")
        else:
            self.fail(show(path), f"expected {json.dumps(exp)[:300]}, got {json.dumps(act)[:300]}")
            for p, _ in flatten(exp, path):
                self.mark(p, "mismatch")

    def _missing(self, path, exp):
        for p, _ in flatten(exp, path):
            why = self.unproven_rule(p)
            self.mark(p, "unproven" if why else "mismatch", why)

    # -- layer d --
    def mask(self, rid, line, count=False):
        """The line with every declared volatile fragment replaced, and the reason for the
        first replacement (None if nothing was replaced)."""
        hit = None
        for n, (idp, textp, why) in enumerate(self.masked):
            if re.fullmatch(idp, rid):
                line, k = re.subn(textp, "<masked>", line)
                if k:
                    hit = hit or why
                    if count:
                        self.masked_used[n] += 1
        return line, hit

    def literal_line(self, rid, line):
        """The reason a line is printed from a literal, or None."""
        for n, (idp, linep, why) in enumerate(self.unproven_lines):
            if re.fullmatch(idp, rid) and re.search(linep, line):
                self.unproven_lines_used[n] += 1
                return why
        return None

    def canonical(self, rid, lines, count=False):
        """The lines with the declared SET_ORDER lines put in one canonical order."""
        lines = list(lines)
        for n, (idp, kind, linep, _) in enumerate(self.set_order):
            if not re.fullmatch(idp, rid):
                continue
            if kind == "set_literal":
                for i, ln in enumerate(lines):
                    if re.search(linep, ln):
                        lines[i] = re.sub(r"\{([^{}]*)\}", lambda m: "{" + ", ".join(
                            sorted(x.strip() for x in m[1].split(","))) + "}", ln)
                        self.set_order_used[n] += count
            elif kind == "adjacent_lines":
                i = 0
                while i < len(lines):
                    j = i
                    while j < len(lines) and re.search(linep, lines[j]):
                        j += 1
                    if j - i >= 2:
                        lines[i:j] = sorted(lines[i:j])
                        self.set_order_used[n] += count * (j - i)
                    i = max(j, i + 1)
            else:
                raise SystemExit(f"acceptance: unknown SET_ORDER kind {kind!r}")
        return lines

    def compare_lines(self, rid, exp_lines, act_lines, declared=None):
        """`declared`: old line -> entry index, for the lines of this run that a declared
        change translated back."""
        declared = declared or {}
        base = ("commands", rid, "stdout_numeric_lines")
        self.lines_expected += len(exp_lines)
        self.lines_actual += len(act_lines)
        if not exp_lines:
            self.mark(base, "proven" if not act_lines else "mismatch")
        exp_lines = self.canonical(rid, exp_lines, count=True)
        act_lines = self.canonical(rid, act_lines)
        em = [self.mask(rid, ln, count=True) for ln in exp_lines]
        am = [self.mask(rid, ln)[0] for ln in act_lines]
        literal = [self.literal_line(rid, ln) for ln in exp_lines]
        sm = difflib.SequenceMatcher(None, [e[0] for e in em], am, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for i in range(i1, i2):
                    n = declared.get(act_lines[j1 + i - i1])
                    if n is not None:
                        DMAP.fixture_lines[n] += 1
                        self.mark(base + (i,), "declared", DMAP.reason(n))
                    elif literal[i]:
                        self.mark(base + (i,), "unproven", literal[i])
                    else:
                        self.mark(base + (i,), "masked" if em[i][1] else "proven", em[i][1])
                continue
            for i in range(i1, i2):
                self.mark(base + (i,), "mismatch")
            for k in range(max(i2 - i1, j2 - j1)):
                e = exp_lines[i1 + k] if i1 + k < i2 else None
                a = act_lines[j1 + k] if j1 + k < j2 else None
                if a is None:
                    self.fail(f"{show(base)} > {i1 + k}", f"line missing from this run: {e!r}")
                elif e is None:
                    self.fail(f"{show(base)} (after expected line {i1})",
                              f"extra line in this run: {a!r}")
                else:
                    self.fail(f"{show(base)} > {i1 + k}", f"expected {e!r}, got {a!r}")

    # -- completeness --
    def close(self):
        """Give every leaf nothing reached its declared state, or call it unaccounted."""
        unaccounted = []
        for path in self.leaves:
            if path in self.state:
                continue
            why = self.unproven_rule(path)
            if why is not None:
                self.state[path] = ("unproven", why)
            else:
                self.state[path] = ("unaccounted", None)
                unaccounted.append(path)
        for path in unaccounted:
            self.fail(show(path), "unaccounted key: nothing compared it and no declared list covers it")
        for n, (rule, why) in enumerate(self.unproven):
            if not self.unproven_used[n]:
                self.fail("UNPROVEN entry " + " > ".join(rule), "declared but matches no key")
        for (idp, linep, why), n in zip(self.unproven_lines, self.unproven_lines_used):
            if not n:
                self.fail(f"UNPROVEN_LINES entry {idp}  {linep}", "declared but matches no line")
        return unaccounted


# ------------------------------------------------------------------ run phase ----------- #

def git(*args):
    return subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT,
                          capture_output=True, text=True)


def porcelain(*extra):
    r = git("status", "--porcelain", *extra)
    if r.returncode != 0:
        raise SystemExit(f"acceptance: git status failed: {r.stderr.strip()}")
    return r.stdout


def head_sha():
    r = git("rev-parse", "HEAD")
    if r.returncode != 0:
        raise SystemExit(f"acceptance: git rev-parse failed: {r.stderr.strip()}")
    return r.stdout.strip()


def captured_files(scratch):
    """Every captured output in the scratch folder: name -> sha256."""
    return {name: sha256(os.path.join(scratch, name)) for name in sorted(os.listdir(scratch))
            if name.endswith((".stdout", ".stderr", ".side", ".written"))}


def run_one(argv, rid, scratch, env, cwd=ROOT):
    t0 = time.monotonic()
    with open(os.path.join(scratch, rid + ".stdout"), "wb") as fo, \
            open(os.path.join(scratch, rid + ".stderr"), "wb") as fe:
        try:
            rc = subprocess.run(argv, cwd=cwd, env=env, stdout=fo, stderr=fe).returncode
        except OSError as e:
            fe.write(f"acceptance: could not start {argv[0]}: {e}\n".encode())
            rc = 127
    return {"exit": rc, "seconds": round(time.monotonic() - t0, 1)}


def database_counts():
    try:
        import duckdb
        con = duckdb.connect(os.path.join(ROOT, RMAP.locate("db/wine.duckdb")), read_only=True)
        try:
            q = "SELECT count(*) FROM information_schema.{} WHERE table_schema='main'"
            return {"tables": con.execute(q.format("tables")).fetchone()[0],
                    "columns": con.execute(q.format("columns")).fetchone()[0]}
        finally:
            con.close()
    except Exception as e:                                   # recorded, then fails an assertion
        return {"error": f"{type(e).__name__}: {e}"}


def gold_planted_check(scratch, env, frozen):
    """`gen_gold_questions --check` on a scratch copy of the tracked files (the run logs left
    out): untouched it must pass, and with one byte changed in either generated file it must
    fail."""
    copy = os.path.join(scratch, "gold_copy")
    logs = {RMAP.locate(rel) for rel in frozen if rel.startswith("eval/runs/")}
    gold_check = [RMAP.locate(a) for a in GOLD_CHECK]
    for rel in git("ls-files", "-z").stdout.split("\0"):
        if not rel or rel in logs:
            continue
        os.makedirs(os.path.dirname(os.path.join(copy, rel)), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel), os.path.join(copy, rel))
    result = {"control_exit": run_one(gold_check, "gold_copy_control", scratch, env, cwd=copy)["exit"],
              "planted": {}}
    for rel in GOLD_FILES:
        path = os.path.join(copy, RMAP.locate(rel))
        original = open(path, "rb").read()
        with open(path, "wb") as fh:
            fh.write(bytes([original[0] ^ 1]) + original[1:])
        rid = "gold_copy_planted_" + os.path.basename(rel)
        result["planted"][rel] = run_one(gold_check, rid, scratch, env, cwd=copy)["exit"]
        with open(path, "wb") as fh:
            fh.write(original)
    return result


def run_all(rows, scratch, frozen):
    env = dict(os.environ, **ENV_OVERRIDES)
    record = {"root": ROOT, "head": head_sha(), "python3": shutil.which("python3"),
              "rows": {}, "rewrites": {}}
    print(f"scratch folder: {scratch}", flush=True)
    print(f"python3 on PATH: {record['python3']}", flush=True)
    record["build"] = run_one([RMAP.locate(a) for a in BUILD_COMMAND], "build", scratch, env)
    print(f"build at {REFERENCE_ANCHOR}: exit {record['build']['exit']}, "
          f"{record['build']['seconds']}s", flush=True)
    record["database"] = database_counts()
    for n, row in enumerate(rows, 1):
        rid, target = row["id"], row["rewrites"]
        if target:
            path = os.path.join(ROOT, target)
            rw = {"before": sha256(path) if os.path.exists(path) else None}
            if os.path.exists(path):
                os.remove(path)
            rw["deleted"] = not os.path.exists(path)
            record["rewrites"][rid] = rw
        side = SIDE_OUTPUT.get(rid) and RMAP.locate(SIDE_OUTPUT[rid])
        if side and os.path.exists(os.path.join(ROOT, side)):
            os.remove(os.path.join(ROOT, side))
        record["rows"][rid] = run_one(row["argv"], rid, scratch, env)
        if target:
            rw["after"], rw["translated"] = (pinned_digest(row["pin"], path)
                                             if os.path.exists(path) else (None, 0))
            if os.path.exists(path):         # kept so that the stale-path check can read it
                shutil.copyfile(path, os.path.join(scratch, rid + ".written"))
        if side and os.path.exists(os.path.join(ROOT, side)):
            shutil.copyfile(os.path.join(ROOT, side), os.path.join(scratch, rid + ".side"))
        r = record["rows"][rid]
        print(f"[{n:3}/{len(rows)}] {rid}: exit {r['exit']}, {r['seconds']}s", flush=True)
    sidecar = os.path.join(ROOT, RMAP.locate("db/build_meta.json"))
    if os.path.exists(sidecar):
        shutil.copyfile(sidecar, os.path.join(scratch, "build_sidecar.written"))
    record["gold"] = gold_planted_check(scratch, env, frozen)
    record["porcelain_after"] = porcelain()
    record["frozen_after"] = verify_frozen(frozen)
    record["outputs"] = captured_files(scratch)
    with open(os.path.join(scratch, "record.json"), "w") as fh:
        json.dump(record, fh, indent=1)
    return record


# ------------------------------------------------------------------ compare phase ------- #

class Capture:
    def __init__(self, scratch, record, frozen, replay_problems=()):
        self.scratch, self.record = scratch, record
        self.frozen, self.replay_problems = frozen, list(replay_problems)
        self.root = record["root"]
        self.leaks = leak_patterns()
        self.lines_translated = 0
        self.commands_translated = set()

    def cleaned(self, rid, stream="stdout"):
        """A captured stream as text, the repository root removed; paths as the run printed them."""
        with open(os.path.join(self.scratch, f"{rid}.{stream}"), "rb") as fh:
            return self.clean(fh.read().decode("utf-8", errors="replace"))

    def text(self, rid, stream="stdout"):
        """A captured stream as the comparisons read it: root removed, declared changes
        translated back, paths in the old vocabulary."""
        t = self.cleaned(rid, stream)
        if stream in ("stdout", "stderr"):
            t = DMAP.back(rid, t)
        return RMAP.to_old(t)[0]

    def command(self, row):
        """A table row's command string in the old vocabulary."""
        old, k = RMAP.to_old(row["command"])
        if k:
            self.commands_translated.add(row["id"])
        return old

    def raw(self, rid, stream="stdout"):
        with open(os.path.join(self.scratch, f"{rid}.{stream}"), "rb") as fh:
            return fh.read()

    def exit(self, rid):
        return self.record["rows"][rid]["exit"]

    def clean(self, s):
        return s.replace(self.root + "/", "").replace(self.root, ".")

    def leaky(self, s):
        return any(p.search(s) for p in self.leaks)

    def numeric_lines(self, rid):
        """(kept lines, dropped count, {kept line: entry index} for the lines a declared
        change translated back)."""
        keep, dropped, declared = [], 0, {}
        for line in self.cleaned(rid).splitlines():
            hit = DMAP.entry(rid, line.rstrip())
            if hit:
                line = hit[1]
            line, k = RMAP.to_old(line.rstrip())      # before the digit test: a digit in a new
            if not re.search(r"\d", line):            # path must not change which lines count
                continue
            if self.leaky(line):
                dropped += 1
                continue
            self.lines_translated += bool(k)
            keep.append(line)
            if hit:
                declared[line] = hit[0]
        return keep, dropped, declared


def log_lines(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return sum(1 for ln in fh if ln.strip())


def arg_after(argv, flag):
    return argv[argv.index(flag) + 1] if flag in argv else None


def compare_all(expected, rows, cap, ledger):
    rec = cap.record
    by_id = {r["id"]: r for r in rows}
    actual = {}                               # (section, key) -> tree, for the extra assertions

    def block(section, key, build):
        """Compare one named block; a parser that cannot read its input is a mismatch."""
        path = (section,) if key is None else (section, key)
        exp = expected.get(section, MISSING)
        if key is not None and exp is not MISSING:
            exp = exp.get(key, MISSING)
        try:
            tree = build()
        except (ParseError, ValueError, KeyError, IndexError) as e:
            ledger.fail(show(path), f"parser failed: {type(e).__name__}: {e}")
            if exp is not MISSING:
                ledger._missing(path, exp)
            return
        actual[(section, key)] = tree
        ledger.compare(path, exp, tree)

    # a + d: exit codes and numeric lines, per command
    ledger.check("database build exits 0", rec["build"]["exit"] == 0,
                 f"exit {rec['build']['exit']}")
    for row in rows:
        rid = row["id"]
        exp = expected["commands"].get(rid)
        if ("commands", rid) not in row["claims"]:
            ledger.check(f"{rid} exits 0", cap.exit(rid) == 0, f"exit {cap.exit(rid)}")
            continue
        if exp is None:
            ledger.fail(f"commands > {rid}", "extra key: the table has this id and expected.json does not")
            continue
        base = ("commands", rid)
        ledger.compare(base + ("exit_code",), exp["exit_code"], cap.exit(rid))
        lines, dropped, declared = cap.numeric_lines(rid)
        ledger.compare_lines(rid, exp["stdout_numeric_lines"], lines, declared)
        ledger.compare(base + ("dropped_lines",), exp["dropped_lines"], dropped)
        if exp.get("command") is not None and row["source"] == "manifest":
            ledger.compare(base + ("command",), exp["command"], cap.command(row))
        if "stderr_tail" in exp or cap.exit(rid) != 0:
            tail = [cap.clean(x) for x in cap.text(rid, "stderr").strip().splitlines()[-3:]]
            ledger.compare(base + ("stderr_tail",), exp.get("stderr_tail", MISSING),
                           [x for x in tail if not cap.leaky(x)])
        for k in exp:
            if k not in ("exit_code", "stdout_numeric_lines", "dropped_lines", "stderr_tail") \
                    and base + (k,) not in ledger.state:
                ledger.compare(base + (k,), exp[k], MISSING)

    # b + c: named blocks, driven by the table's `proves` column
    artifact_rows = {}
    for row in rows:
        rid = row["id"]
        for section, key in row["claims"]:
            if section == "commands":
                continue
            if section == "environment":
                block(section, None, lambda: p_environment(cap.text(rid)))
            elif section == "precondition":
                block(section, key, lambda: p_precondition(cap.text(rid)))
            elif section == "ci_checks":
                block(section, key, lambda: CI_PARSERS[key](cap.text(rid)))
            elif section == "producers":
                block(section, key, lambda: PRODUCER_PARSERS[key](cap.text(rid)))
            elif section == "report_py":
                def build():
                    if cap.exit(rid) == 0:
                        return {"command": cap.command(row), "exit_code": 0,
                                "summary": json.loads(cap.text(rid))["summary"]}
                    return {"command": cap.command(row), "exit_code": cap.exit(rid),
                            "refusal": [cap.clean(x) for x in
                                        cap.text(rid, "stderr").strip().splitlines()[:3]]}
                block(section, key, build)
            elif section == "stage5_summary":
                block(section, key, lambda: p_stage5(cap.text(rid)))
            elif section == "stage6_summary":
                def build():
                    if cap.exit(rid) == 0:
                        return p_stage6(cap.text(rid))
                    return {"exit_code": cap.exit(rid),
                            "error": cap.clean(cap.text(rid, "stderr").strip().splitlines()[-1])}
                block(section, key, build)
            elif section == "tests":
                block(section, key, lambda: dict(p_test(cap.text(rid)), exit_code=cap.exit(rid)))
            elif section == "anchor_portability":
                block(section, None, lambda: p_anchor_portability(cap.text(rid)))
            elif section == "counterfactual":
                block(section, None, lambda: p_counterfactual(cap.text(rid), cap.exit(rid)))
            elif section == "artifacts":
                artifact_rows.setdefault(key, []).append(row)
            elif section == "headline":
                pass                          # built below, from the blocks parsed above
            else:
                ledger.fail(f"table row {rid}", f"no comparison is defined for section {section!r}")

    for key, claimants in artifact_rows.items():
        def build():
            if key == GOLD_KEY:
                (r,) = claimants
                return {"script_exit_code": cap.exit(r["id"]), "reproduced": cap.exit(r["id"]) == 0}
            (script,) = [r for r in claimants if r["pin"] == key]
            (numstat,) = [r for r in claimants if r["rewrites"] is None]
            ns = [ln.split("\t") for ln in cap.text(numstat["id"]).splitlines() if ln.strip()]
            return {"script_exit_code": cap.exit(script["id"]), "reproduced": not ns,
                    "numstat": [{"added": num(a), "deleted": num(d), "path": p} for a, d, p in ns]}
        block("artifacts", key, build)

    def headline_c0():
        s = actual[("report_py", "C0_raw_v3")]["summary"]
        return {k: s[k] for k in ("per_run_pass", "mean_pass", "mean_rate")}

    def headline_c5b():
        s6 = actual[("stage6_summary", "C5b_vs_C4")]
        return {"C4_complete": actual[("stage5_summary", "C4")]["conditioned"]["complete"],
                "C5b_complete": s6["conditioned"]["complete"],
                "delta_records": s6["vs_base_on_config_complete"]["delta_records"],
                "clustered_ci": s6["vs_base_on_config_complete"]["clustered_ci"],
                "fixed_question": s6["fixed_question"]}

    for row in rows:
        for section, key in row["claims"]:
            if section == "headline":
                block(section, key, {"C0_all_49": headline_c0, "C5b_minus_C4_on_38": headline_c5b}[key])

    derived_blocks(expected, cap, ledger, block, actual)
    extra_assertions(expected, rows, by_id, cap, ledger, actual)
    return actual


def held_out_rows(t):
    """(config, list) -> (passes, denominator, rate as printed) from grade_heldout's table."""
    return {(c.strip(), k): (int(p), int(d), r) for c, k, p, d, r in re.findall(
        r"^(C\S+(?: v\d)?)\s+(held_out|edited|all_answerable)\s+(\d+)\s+\d+\s+(\d+)\s+([\d.]+)%",
        t, re.M)}


def derived_blocks(expected, cap, ledger, block, actual):
    """Keys of the fixture that no table row prints as such, rebuilt from what this run did
    produce."""
    # the freeze's cmp of report.py --json before and after the rebuilds (s5_07)
    a, b = "s2_reportjson_C0_raw_v3", "s5_06_reportjson_C0_raw_v3_after_restore"
    try:
        identical = cap.raw(a) == cap.raw(b) and len(cap.raw(a)) > 0
        detail = f"{len(cap.raw(a))} bytes before, {len(cap.raw(b))} after"
    except OSError as e:
        identical, detail = False, f"could not be read: {e}"
    ledger.check("report.py --json on C0_raw_v3 is byte-identical after the rebuilds",
                 identical, detail)
    s5_07 = ("commands", "s5_07_cmp_reportjson_before_after_rebuilds")
    want = expected["commands"].get(s5_07[1], {})
    # what `cmp` returns and prints for two files: 0 and nothing if identical, else 1 and a line
    ledger.compare(s5_07 + ("exit_code",), want.get("exit_code", MISSING), 0 if identical else 1)
    ledger.compare(s5_07 + ("stdout_numeric_lines",), want.get("stdout_numeric_lines", MISSING),
                   [] if identical else ["the two outputs differ"])
    ledger.compare(s5_07 + ("dropped_lines",), want.get("dropped_lines", MISSING), 0)

    # the freeze's s2_33 figures for the current regrade output, from the file s2_32 wrote
    def regrade_side():
        d = json.loads(cap.text("s2_32_regrade_equivalence", "side"))
        mv = d["moved"]
        to_pass = [m for m in mv if m[4] == "PASS"]
        sub = [m for m in mv if m[0] in REGRADE_ORIGINAL_13]
        sub_pass = [m for m in sub if m[4] == "PASS"]
        this = {"records": d["records"], "moved": len(mv), "to_pass": len(to_pass),
                "to_pass_wrong_shape": len(mv) - len(to_pass),
                "pass_on_wrong_instant": sum(not m[5] for m in to_pass)}
        sub13 = {"moved": len(sub), "to_pass": len(sub_pass),
                 "pass_on_wrong_instant": sum(not m[5] for m in sub_pass)}
        lines = [f"s2_32 output: records {this['records']} moved {this['moved']} to PASS "
                 f"{this['to_pass']} to PASS_WRONG_SHAPE {this['to_pass_wrong_shape']} PASS on "
                 f"wrong instant {this['pass_on_wrong_instant']} qids {sorted({m[2] for m in mv})}",
                 f"s2_32 restricted to the 13 files that existed on 2026-08-22: moved "
                 f"{sub13['moved']} to PASS {sub13['to_pass']} PASS on wrong instant "
                 f"{sub13['pass_on_wrong_instant']}"]
        return this, sub13, lines
    try:
        this, sub13, lines = regrade_side()
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        ledger.fail("regrade side output", f"could not be read: {type(e).__name__}: {e}")
        this = sub13 = MISSING
        lines = [MISSING, MISSING]
    rv = expected["producers"].get("regrade_vs_prior_output", {})
    base = ("producers", "regrade_vs_prior_output")
    ledger.compare(base + ("this_run",), rv.get("this_run", MISSING), this)
    ledger.compare(base + ("this_run_restricted_to_13_original_logs",),
                   rv.get("this_run_restricted_to_13_original_logs", MISSING), sub13)
    s2_33 = expected["commands"].get("s2_33_regrade_vs_prior_output", {}).get("stdout_numeric_lines", [])
    for i in (1, 2):
        ledger.compare(("commands", "s2_33_regrade_vs_prior_output", "stdout_numeric_lines", i),
                       s2_33[i] if i < len(s2_33) else MISSING, lines[i - 1])

    # C0R - C0 in records, which the freeze could only quote: the difference between the passes
    # report.py --json counted over C0R_raw and over C0_raw_v3 in this run (docs/estimator_target.md
    # names those two logs for the row)
    dr = ("not_measured", "C0R_minus_C0", "quoted", "delta_records")
    try:
        delta = (sum(actual[("report_py", "C0R_raw")]["summary"]["per_run_pass"])
                 - sum(actual[("report_py", "C0_raw_v3")]["summary"]["per_run_pass"]))
        built = f"{delta:+d}"
    except (KeyError, TypeError) as e:
        ledger.fail(show(dr), f"could not be rebuilt: {type(e).__name__}: {e}")
        built = MISSING
    ledger.compare(dr, expected.get("not_measured", {}).get("C0R_minus_C0", {}).get("quoted", {})
                   .get("delta_records", MISSING), built)

    # the held-out figures the freeze could only quote, from post_freeze/grade_heldout.py
    def quoted():
        t = cap.text("pf_01_grade_heldout")
        rows = held_out_rows(t)
        n = need(r"^lists: held_out (\d+), edited (\d+), all_answerable (\d+)", t)
        v3 = {k: rows[("C0 v3", k)] for k in ("held_out", "edited", "all_answerable")}
        v1 = {k: rows[("C0 v1", k)] for k in ("held_out", "edited", "all_answerable")}
        rates = [float(rows[(c, "held_out")][2]) for c in HELD_OUT_RANGE_CONFIGS]
        rise = {k: v3[k][0] - v1[k][0] for k in v3}
        return {
            "C0_v3_on_27": f"{v3['held_out'][0]}/{v3['held_out'][1]} = {v3['held_out'][2]}%",
            "C0_v3_on_22": f"{v3['edited'][0]}/{v3['edited'][1]} = {v3['edited'][2]}%",
            "every_retrieval_and_exemplar_config_on_27": f"{min(rates):.1f}%-{max(rates):.1f}%",
            "v1_to_v3_rise": f"{rise['all_answerable']:+d} records, {rise['edited']:+d} on the "
                             f"{n[2]}, {rise['held_out']:+d} on the {n[1]} "
                             f"({100 * rise['edited'] / rise['all_answerable']:.0f}%)"}
    ho = ("not_measured", "held_out_27")
    want = expected.get("not_measured", {}).get("held_out_27", {})
    try:
        built = quoted()
    except (ParseError, OSError, KeyError, ValueError, ZeroDivisionError) as e:
        ledger.fail(show(ho + ("quoted",)), f"could not be rebuilt: {type(e).__name__}: {e}")
        built = MISSING
    ledger.compare(ho + ("quoted",), want.get("quoted", MISSING), built)


def extra_assertions(expected, rows, by_id, cap, ledger, actual):
    """Layer e. Each compares something recomputed here with a value of expected.json that was
    in memory before anything ran, or with another output of the same run."""
    rec = cap.record

    def guarded(name, fn):
        try:
            fn()
        except Exception as e:
            ledger.check(name, False, f"could not be evaluated: {type(e).__name__}: {e}")

    def eq(name, got, want):
        ledger.check(name, same(want, got), f"recomputed {got!r}, expected {want!r}")

    # integrity of the frozen files and, on a replay, of the capture
    ledger.check("frozen files still have their recorded hashes after the run",
                 rec.get("frozen_after") == [], "; ".join(rec.get("frozen_after") or ["not recorded"]))
    for problem in cap.replay_problems:
        ledger.check("replay integrity", False, problem)

    # an old path of the rename map in what this run printed: a reference the renames missed
    # (in a command's output, in a file a row wrote, or in the build sidecar), unless
    # STALE_ALLOWED declares that exact line of that command. A file of
    # freeze/tools/deletions.tsv named there is counted the same way: a command printed it.
    stale, allowed_used = [], [0] * len(STALE_ALLOWED)
    for row in rows:
        for stream in ("stdout", "stderr"):
            for line in cap.cleaned(row["id"], stream).splitlines():
                hits = RMAP.stale(line) + DELETED.named(RMAP, line)
                if not hits:
                    continue
                known = [n for n, (rid, text, _) in enumerate(STALE_ALLOWED)
                         if rid == row["id"] and text == line.rstrip()]
                for n in known:
                    allowed_used[n] += 1
                if not known:
                    stale.append(f"{row['id']}.{stream} names {sorted(set(hits))[:3]}")
    for name in sorted(os.listdir(cap.scratch)):
        if name.endswith(".written"):
            with open(os.path.join(cap.scratch, name), "rb") as fh:
                text = cap.clean(fh.read().decode("utf-8", errors="replace"))
            for line in text.splitlines():        # a written file's lines go by its row's id
                hits = RMAP.stale(line) + DELETED.named(RMAP, line)
                if not hits:
                    continue
                known = [n for n, (rid, wanted, _) in enumerate(STALE_ALLOWED)
                         if rid + ".written" == name and wanted == line.rstrip()]
                for n in known:
                    allowed_used[n] += 1
                if not known:
                    stale.append(f"{name} names {sorted(set(hits))[:3]}")
    cap.stale, cap.stale_allowed = len(stale), allowed_used
    ledger.check("no captured output, written file or sidecar names the old path of a moved file",
                 not stale, "; ".join(stale[:6]) or "none")
    for (rid, text, _), n in zip(STALE_ALLOWED, allowed_used):
        if not n:
            ledger.fail(f"STALE_ALLOWED entry {rid}  {text!r}", "declared but matches no line")

    # every declared change: its new line was printed by its command, and its old line no more
    for row in rows:
        table = DMAP.by_id.get(row["id"], {})
        olds = {old: n for n, old in table.values()}
        for stream in ("stdout", "stderr"):
            if not table:
                break
            for line in cap.cleaned(row["id"], stream).splitlines():
                hit = table.get(line.rstrip())
                if hit:
                    DMAP.run_lines[hit[0]] += 1
                if line.rstrip() in olds:
                    DMAP.old_still_printed[olds[line.rstrip()]] += 1
    for n, (rid, old, new, fix, _) in enumerate(DMAP.rows):
        if not DMAP.run_lines[n]:
            ledger.fail(f"declared change {rid}  {new!r} ({fix})",
                        "declared but matches nothing: the command did not print this line")
        if DMAP.old_still_printed[n]:
            ledger.fail(f"declared change {rid}  {old!r} ({fix})",
                        "the command still prints the old line of this entry")

    # rows that prove no key of the fixture: their own output must say they passed
    for row in rows:
        want = {"s6_01_check_portable_selftest": "SELF-TEST PASS",
                "s6_11_check_portable_selftest": "SELF-TEST PASS",
                "s6_02_check_portable_expected": "PORTABLE YES (0 hit(s))",
                "s6_12_check_portable_expected": "PORTABLE YES (0 hit(s))"}.get(row["id"])
        if want:
            last = (cap.text(row["id"]).strip().splitlines() or [""])[-1]
            ledger.check(f"{row['id']} ends with {want!r}", last == want, f"last line {last!r}")

    # counts from the database
    def db_counts():
        want = expected["ci_checks"]["schema_matches_docs"]
        eq("database table count (information_schema)", rec["database"].get("tables", rec["database"]),
           want["tables"])
        eq("database column count (information_schema)", rec["database"].get("columns", rec["database"]),
           want["columns"])
    guarded("database counts", db_counts)

    # counts from per-row output
    def verify_counts():
        want = expected["ci_checks"]["verify"]
        rows_ = verify_rows(cap.text("s2_01_verify"))
        eq("verify: assertion rows printed", len(rows_), want["assertions_total"])
        eq("verify: assertion rows marked PASS", sum(r[4] == "PASS" for r in rows_),
           want["assertions_passed"])
    guarded("verify row counts", verify_counts)

    def trap_counts():
        want = expected["ci_checks"]["trap_firing"]
        traps = p_trap(cap.text("s2_04_trap_firing"))["traps"].values()
        banded = [r for r in traps if r["predicted"] in ("INFLATE", "DEFLATE")]
        eq("trap_firing: trap rows printed", len(traps), want["fire_in_direction"])
        eq("trap_firing: rows with a magnitude band (INFLATE or DEFLATE) whose verdict is match",
           sum(r["verdict"] == "match" for r in banded), want["within_band"])
        eq("trap_firing: rows with no magnitude band (DIFFER or FEWER_ROWS)",
           len(traps) - len(banded), want["no_band"])
    guarded("trap row counts", trap_counts)

    def join_count():
        with open(os.path.join(ROOT, RMAP.locate("docs/schema.md")), encoding="utf-8") as fh:
            joins = sum(1 for ln in fh if re.match(r"^- \w+\.\w+ -> \w+\.\w+", ln))
        eq("schema: join lines in docs/schema.md", joins,
           expected["ci_checks"]["schema_matches_docs"]["joins"])
    guarded("join count", join_count)

    def check_blocks():
        got = p_harness(cap.text("s2_03_test_harness"))
        eq("test_harness: numbered check blocks printed", len(got["checks"]), HARNESS_CHECK_BLOCKS)
        eq("test_harness: check blocks with no verdict other than OK",
           sum(c["other_verdict_markers"] == 0 for c in got["checks"].values()), HARNESS_CHECK_BLOCKS)
        ledger.check("test_harness: the verdict line names seventeen checks",
                     "seventeen" in got["summary"], repr(got["summary"]))
    guarded("test_harness check blocks", check_blocks)

    def chunk_counts():
        want = expected["producers"]["chunks"]
        got = p_chunks(cap.text("s2_27_chunks"))["per_chunk"]
        eq("chunks: chunk rows printed", len(got), want["chunks"])
        eq("chunks: sum of per-chunk cl100k", sum(v["cl100k"] for v in got.values()),
           want["cl100k_total"])
    guarded("chunk counts", chunk_counts)

    def harness_self_counts():
        want = expected["producers"]["harness_self"]
        got = p_harness_self(cap.text("s2_31_harness_self"))["outcomes"]
        eq("harness --self: PASS rows over answerable", f"{got['PASS']}/"
           f"{sum(v for k, v in got.items() if not k.startswith('DECLINE'))}", want["answerable"])
    guarded("harness --self counts", harness_self_counts)

    def fixed_question_counts():
        want = expected["tests"]["s2_45_test_fixed_question"]["verdict"]
        checks = p_test(cap.text("s2_45_test_fixed_question"))["checks"]
        eq("test_fixed_question: PASS rows over rows",
           f"{sum(v == 'PASS' for v in checks.values())}/{len(checks)} passed", want)
    guarded("test_fixed_question counts", fixed_question_counts)

    # counts from the committed logs
    def log_counts():
        for row in rows:
            for section, key in row["claims"]:
                if section == "report_py" and "summary" in expected["report_py"].get(key, {}):
                    eq(f"report_py {key}: records in the log file",
                       log_lines(arg_after(row["argv"], "--log")),
                       expected["report_py"][key]["summary"]["n_records"])
                if section == "stage5_summary" and key in expected["stage5_summary"]:
                    eq(f"stage5_summary {key}: records in the log file", log_lines(row["argv"][2]),
                       expected["stage5_summary"][key]["records"])
        want = expected["producers"]["regrade_equivalence"]
        logs = sorted(glob.glob(os.path.join(ROOT, os.path.dirname(
            RMAP.locate("eval/runs/stage4/C0_raw_v3.jsonl")), "*.jsonl")))
        eq("regrade: run files in eval/runs/stage4", len(logs), want["files"])
        eq("regrade: records over those files",
           sum(log_lines(os.path.relpath(p, ROOT)) for p in logs), want["records"])
        got = p_regrade(cap.text("s2_32_regrade_equivalence"))
        eq("regrade: sum of the moved rows", sum(m["n"] for m in got["moved"]), want["moved_total"])
    guarded("log counts", log_counts)

    # literals printed by the two summary scripts, against report.py from the same run
    def literals():
        rp = lambda k: actual[("report_py", k)]["summary"]
        v3 = rp("C0_raw_v3")
        for row in rows:
            for section, key in row["claims"]:
                if section == "stage5_summary":
                    t = cap.text(row["id"])
                    c0 = need(r"C0 baseline\s+\[(.*)\]\s+mean ([\d.]+) = ([\d.]+)%", t)
                    eq(f"stage5 {key}: 'C0 baseline' literal vs report.py C0_raw_v3",
                       [ilist(c0[1]), num(c0[2]), num(c0[3])],
                       [v3["per_run_pass"], v3["mean_pass"], round(100 * v3["mean_rate"], 1)])
                    fr = need(r"\(C0 v3 baseline (\d+) of (\d+); v4 worst case (\d+)\)", t)
                    eq(f"stage5 {key}: false-refusal literals vs report.py C0_raw_v3 and C0_raw_v4",
                       [int(x) for x in fr.groups()],
                       [v3["false_refusals"], v3["false_refusals_total"],
                        rp("C0_raw_v4")["false_refusals"]])
                if section == "stage6_summary" and cap.exit(row["id"]) == 0:
                    m = need(r"\(C0 (\d+) / C1 (\d+) / C2 (\d+) / C4 (\d+) / C4R (\d+)\)",
                             cap.text(row["id"]))
                    eq(f"stage6 {key}: false-refusal literals vs report.py",
                       [int(x) for x in m.groups()],
                       [rp(k)["false_refusals"] for k in
                        ("C0_raw_v3", "C1_raw", "C2_raw", "C4_raw", "C4R_raw")])
    guarded("summary literals", literals)

    # every file a row must rewrite: deleted, written again, and equal to its recorded hash
    for row in rows:
        if not row["rewrites"]:
            continue
        rw = rec["rewrites"].get(row["id"], {})
        name = f"{row['id']} rewrote {row['rewrites']}"
        pinned = cap.frozen.get(row["pin"])
        if pinned is None:
            ledger.check(name, False, "the file is not listed in freeze/tools/frozen.sha256")
        elif not rw.get("deleted"):
            ledger.check(name, False, "the file could not be deleted before the run")
        elif not rw.get("after"):
            ledger.check(name, False, "deleted before the run and NOT written by it")
        else:
            ledger.check(name, rw["after"] == pinned,
                         f"sha256 recorded {pinned[:16]}, after the run {rw['after'][:16]}")

    # gen_gold_questions --check must reject a one-byte change
    gold = rec.get("gold", {})
    ledger.check("gen_gold_questions --check passes on an untouched scratch copy",
                 gold.get("control_exit") == 0, f"exit {gold.get('control_exit')}")
    for rel in GOLD_FILES:
        rc = gold.get("planted", {}).get(rel)
        ledger.check(f"gen_gold_questions --check fails on a one-byte change to {rel}",
                     rc not in (0, None), f"exit {rc}")

    ledger.check("git status --porcelain is empty after the run", rec["porcelain_after"] == "",
                 repr(rec["porcelain_after"][:400]))


# ------------------------------------------------------------------ summary ------------- #

def summarise(ledger, rows, record, replay, cap):
    ran = {r["id"] for r in rows}
    stray = sorted(k for k in ledger.expected.get("commands", {}) if k not in ran and k not in EXCLUDED)
    ledger.check("every command of the fixture is a table row or is declared in EXCLUDED",
                 not stray, f"neither: {stray}")
    both = sorted(ran & set(EXCLUDED))
    ledger.check("no table row is also declared in EXCLUDED", not both, f"both: {both}")
    ledger.close()
    counts = {}
    for state, _ in ledger.state.values():
        counts[state] = counts.get(state, 0) + 1
    print()
    print("=" * 78)
    print("REPLAY SUMMARY — a captured run compared again; nothing was run; this is NOT acceptance"
          if replay else "ACCEPTANCE SUMMARY")
    print("=" * 78)
    print(f"HEAD of the run: {record.get('head', 'not recorded')}")
    print(f"rows in the table: {len(rows)}    rows run: {len(record['rows'])}    "
          f"seconds in commands: {sum(r['seconds'] for r in record['rows'].values()):.0f}")
    print(f"expected.json keys (leaves): {len(ledger.leaves)}")
    for state in ("proven", "masked", "unproven", "declared", "mismatch", "unaccounted"):
        print(f"  {state:12} {counts.get(state, 0)}"
              + ("    (changed by a declared fix)" if state == "declared" else ""))
    ok = sum(1 for _, good, _ in ledger.assertions if good)
    print(f"extra assertions: {ok} passed, {len(ledger.assertions) - ok} failed")
    print(f"numeric lines compared: {ledger.lines_expected} in expected.json against "
          f"{ledger.lines_actual} from this run, over "
          f"{sum(1 for r in rows if ('commands', r['id']) in r['claims'])} commands")
    print(f"renames: {len(RMAP.rows)} rows in freeze/tools/renames.tsv; translated back to old "
          f"paths: {cap.lines_translated} numeric lines, {len(cap.commands_translated)} command "
          f"strings, {sum(1 for r in record['rewrites'].values() if r.get('translated'))} rewritten "
          f"files; outputs or written files naming a stale old path: "
          f"{getattr(cap, 'stale', 'not checked')}")
    print(f"deletions: {len(DELETED.rows)} rows in freeze/tools/deletions.tsv"
          + "".join(f"\n    {p}  —  {why}" for p, why in DELETED.rows))
    print()
    print("BY TOP-LEVEL GROUP of expected.json (keys), with the reason for each masked or "
          "unproven count:")
    groups = {}
    for path, (state, why) in ledger.state.items():
        g = groups.setdefault(path[0], {"n": {}, "why": {}})
        g["n"][state] = g["n"].get(state, 0) + 1
        if state in ("masked", "unproven", "declared"):
            g["why"][(state, why)] = g["why"].get((state, why), 0) + 1
    print(f"  {'group':20} {'keys':>6} {'proven':>7} {'masked':>7} {'unproven':>9} "
          f"{'declared':>9} {'mismatch':>9} {'unaccounted':>12}")
    for name in ledger.expected:
        g = groups.get(name, {"n": {}, "why": {}})
        n = g["n"]
        print(f"  {name:20} {sum(n.values()):6} {n.get('proven', 0):7} {n.get('masked', 0):7} "
              f"{n.get('unproven', 0):9} {n.get('declared', 0):9} {n.get('mismatch', 0):9} "
              f"{n.get('unaccounted', 0):12}")
        for (state, why), k in sorted(g["why"].items(), key=lambda x: (x[0][0], -x[1])):
            print(f"      {state:8} {k:4}  {why}")
    print()
    print("MASKED, by entry (lines of expected.json it touched):")
    for (idp, textp, why), n in zip(ledger.masked, ledger.masked_used):
        print(f"  {n:4}  {idp}  —  {why}")
    print("UNPROVEN, by reason (keys):")
    reasons = {}
    for state, why in ledger.state.values():
        if state == "unproven":
            reasons[why] = reasons.get(why, 0) + 1
    for why, n in sorted(reasons.items(), key=lambda x: -x[1]):
        print(f"  {n:4}  {why}")
    print("SET_ORDER, by entry (lines of expected.json compared without regard to member order):")
    for (idp, kind, linep, why), n in zip(ledger.set_order, ledger.set_order_used):
        print(f"  {n:4}  {idp}  {kind}  —  {why}")
    print("UNPROVEN_LINES, by entry (lines of expected.json counted as unproven):")
    for (idp, linep, why), n in zip(ledger.unproven_lines, ledger.unproven_lines_used):
        print(f"  {n:4}  {idp}  {linep}  —  {why}")
    print("STALE_ALLOWED, by entry (lines of this run that name an old path from frozen data):")
    for (rid, text, why), n in zip(STALE_ALLOWED, getattr(cap, "stale_allowed", [])):
        print(f"  {n:4}  {rid}  {text!r}  —  {why}")
    print("DECLARED CHANGES, by entry of freeze/tools/declared_changes.tsv (lines of "
          "expected.json matched through it / lines of this run translated back):")
    for (rid, old, new, fix, why), k, r in zip(DMAP.rows, DMAP.fixture_lines, DMAP.run_lines):
        print(f"  {k:4} / {r:<4}  {rid}  ({fix})  {old!r} -> {new!r}  —  {why}")
    print("EXCLUDED freeze commands (not in the table):")
    for rid, why in EXCLUDED.items():
        print(f"        {rid}  —  {why}")
    print()
    print(f"MISMATCHES: {len(ledger.mismatches)}")
    for m in ledger.mismatches:
        print(f"  - {m}")
    print()
    passed = not ledger.mismatches
    result = "no mismatch" if passed else f"{len(ledger.mismatches)} mismatch(es)"
    if replay:
        print(f"REPLAY RESULT: {result}. A replay is not acceptance and never exits 0.")
        return 3 if passed else 1
    print("RESULT: " + result)
    return 0 if passed else 1


def replay_problems(scratch, record):
    """Why a captured run cannot be trusted as the run its record describes."""
    problems = []
    if record.get("head") != head_sha():
        problems.append(f"the capture was made at HEAD {record.get('head', 'not recorded')}, "
                        f"and the repository is now at {head_sha()}")
    recorded = record.get("outputs")
    if not isinstance(recorded, dict):
        return problems + ["the record carries no hashes of the captured outputs"]
    present = captured_files(scratch)
    for name, digest in recorded.items():
        if name not in present:
            problems.append(f"captured output {name} is missing")
        elif present[name] != digest:
            problems.append(f"captured output {name} does not have its recorded sha256")
    problems += [f"output {name} is not in the record" for name in present if name not in recorded]
    return problems


def main(argv):
    ap = argparse.ArgumentParser(
        allow_abbrev=False,
        description="Re-run the freeze commands and compare the results with "
                    "freeze/expected.json. Exit 0: a full run with no mismatch. Exit 1: "
                    "mismatches. Exit 2: refused to start. Exit 3: a replay with no mismatch.")
    ap.add_argument("--scratch", metavar="DIR",
                    help="empty folder outside the repository for the captured outputs "
                         "(default: a new temporary folder)")
    ap.add_argument("--replay", metavar="DIR",
                    help="compare the captured run in DIR again; runs nothing; never exits 0")
    ap.add_argument("--expected", metavar="FILE",
                    help="with --replay only: compare against FILE in place of freeze/expected.json")
    args = ap.parse_args(argv)
    if args.expected and not args.replay:
        ap.error("--expected is allowed only together with --replay")
    if args.replay and args.scratch:
        ap.error("--scratch has no meaning together with --replay")

    global RMAP, DMAP, DELETED
    frozen = load_frozen()
    try:
        dels = Deletions.load()
    except (OSError, ValueError) as e:
        print("acceptance: refusing to start, freeze/tools/deletions.tsv does not hold:\n  "
              f"{type(e).__name__}: {e}", file=sys.stderr)
        return 2
    try:
        rmap = RenameMap.load()
        problems = rmap.structure_problems()
        if not problems:
            RMAP = rmap                           # load_table() needs it for the pinned names
            rows = load_table()
            REWRITTEN.update(row["pin"] for row in rows if row["rewrites"])
            with open(TABLE, encoding="utf-8") as fh:
                guarded = rmap.guarded(frozen, fh.read())
            problems = rmap.repo_problems(REWRITTEN, dels.paths, guarded)
    except (OSError, ValueError) as e:
        problems = [f"{type(e).__name__}: {e}"]
    if not problems and rmap.rows:              # nothing new may already be an old-vocabulary word
        texts = []
        for rel in frozen:
            path = os.path.join(ROOT, rmap.locate(rel))
            if rel not in REWRITTEN and os.path.exists(path):
                with open(path, "rb") as fh:
                    texts.append((rel, fh.read().decode("utf-8", errors="replace")))
        problems = rmap.fresh_problems(texts)
    if problems:
        print("acceptance: refusing to start, freeze/tools/renames.tsv does not hold:\n  "
              + "\n  ".join(problems[:20]), file=sys.stderr)
        return 2
    try:
        with open(TABLE, encoding="utf-8") as fh:
            problems = dels.start_problems(rmap, frozen, fh.read())
    except (OSError, ValueError) as e:
        problems = [f"{type(e).__name__}: {e}"]
    if problems:
        print("acceptance: refusing to start, freeze/tools/deletions.tsv does not hold:\n  "
              + "\n  ".join(problems[:20]), file=sys.stderr)
        return 2
    DELETED = dels
    try:
        dmap = DeclaredChanges.load()
        problems = dmap.problems({row["id"] for row in rows}, rmap)
    except (OSError, ValueError) as e:
        problems = [f"{type(e).__name__}: {e}"]
    if problems:
        print("acceptance: refusing to start, freeze/tools/declared_changes.tsv does not hold:\n  "
              + "\n  ".join(problems[:20]), file=sys.stderr)
        return 2
    DMAP = dmap
    problems = verify_frozen(frozen, skip=("freeze/expected.json",) if args.expected else ())
    if problems:
        print("acceptance: refusing to start, frozen files do not have their recorded hashes:\n  "
              + "\n  ".join(problems), file=sys.stderr)
        return 2
    with open(args.expected or EXPECTED, "rb") as fh:
        raw = fh.read()                            # in memory before anything below runs
    if not args.expected and hashlib.sha256(raw).hexdigest() != frozen.get("freeze/expected.json"):
        print("acceptance: refusing to start, freeze/expected.json is not the recorded file",
              file=sys.stderr)
        return 2
    problems = dels.fixture_problems(rmap, raw.decode("utf-8"))
    if problems:
        print("acceptance: refusing to start, freeze/tools/deletions.tsv does not hold:\n  "
              + "\n  ".join(problems[:20]), file=sys.stderr)
        return 2
    expected = json.loads(raw.decode("utf-8"))
    for row in rows:
        if row["rewrites"] and row["pin"] not in frozen:
            print(f"acceptance: refusing to start, {row['id']} rewrites {row['rewrites']}, which "
                  "is not listed in freeze/tools/frozen.sha256", file=sys.stderr)
            return 2

    if args.replay:
        scratch = os.path.abspath(args.replay)
        with open(os.path.join(scratch, "record.json")) as fh:
            record = json.load(fh)
        problems = replay_problems(scratch, record)
    else:
        dirty = porcelain("--ignored")
        if dirty:
            print("acceptance: refusing to start, `git status --porcelain --ignored` is not "
                  "empty (run `git clean -fdX` to remove ignored files):\n" + dirty, file=sys.stderr)
            return 2
        scratch = os.path.realpath(args.scratch or tempfile.mkdtemp(prefix="acceptance-"))
        if (scratch + os.sep).startswith(os.path.realpath(ROOT) + os.sep):
            print("acceptance: the scratch folder must be outside the repository", file=sys.stderr)
            return 2
        os.makedirs(scratch, exist_ok=True)
        if os.listdir(scratch):
            print("acceptance: the scratch folder must be empty", file=sys.stderr)
            return 2
        record = run_all(rows, scratch, frozen)
        problems = []
    ledger = Ledger(expected)
    cap = Capture(scratch, record, frozen, problems)
    compare_all(expected, rows, cap, ledger)
    return summarise(ledger, rows, record, bool(args.replay), cap)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
