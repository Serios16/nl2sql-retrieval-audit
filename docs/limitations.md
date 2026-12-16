# Limitations, and what is and isn't proven

## What the full check proves

`freeze/tools/acceptance.py` re-runs every script that produced a result, from a fresh copy of the repository, and compares the output with the 10,312 values saved in `freeze/expected.json`.

| Column | Values | Meaning |
|---|---|---|
| proven | 9,153 | recomputed and equal |
| masked | 15 | dates, timings and similar values that can never match |
| unproven | 1,120 | can't be recomputed here (see below) |
| declared | 24 | text corrected after the results were saved; each change is listed in `freeze/tools/declared_changes.tsv` |
| **mismatch** | **0** | |

**What "unproven" covers:**
- **About 430 values** come from four analysis scripts that are not in this repository:
  - a withdrawn explanation of why examples hurt;
  - the test that refuted it;
  - a self-consistency count with a known miscount;
  - an old review script that no longer matches the code.
- **Labels and descriptive text** that aren't results.
- **Lines printed from fixed text.** Matching them only proves the script reached that line, so they aren't counted as evidence.
- **A handful of details about the original machine,** such as its commit id or a prior output file.

## Fixed after the results were saved

Each fix had its own full check run. No result changed. The only changed figure is a printed token total.
1. Exact meaning search instead of an approximate index that sometimes dropped a chunk.
2. The data seed became a setting; the default build is unchanged.
3. `make clean` no longer deletes the saved model answers.
4. Four scripts print in a stable order.
5. A hard-coded C0 prompt-token total (8,811,550) replaced by the value computed from the log (8,814,755).
6. Messages that named the wrong file corrected.
7. Internal names updated to match the file names.
8. Constants moved out of test files into the modules that use them.
9. The test that guards the answer key now points at the folder that holds it.

## Limits of the experiment

1. **Scale.** One synthetic schema, one domain, 49 answerable questions, 5 runs each. The smallest difference I could reliably detect is about 20 points, so most "no difference" results mean "too small to tell", not "no effect".
2. **One main model.** The setups were compared with `gemini-3.5-flash-lite`. Two other models ran on the full schema and a few setups only, one run each, so about ±14 points of noise. Providers update and re-route their models. The saved answers are the evidence: re-grading them is exact, but asking the models again won't give the same answers.
3. **The schema text has known errors.** A check of 122 claims in the schema text found 19 contradicted by the data, and a later check found 11 more false column descriptions. For three questions, T04, T40 and B04, the right answer can't be fully decided from the text. They are reported, not excluded. A second blind check found three reference answers wrong on both databases: T17 and T40 count private individuals as accounts, and T26 sums bottles where the question asks for sales. The headline figures include them, and the ranking holds without them. For four more questions (R03, T12, T31 and T40), the reference filters on a value the schema text never lists, so the text alone can't lead to the right answer.
4. **The question set has one author.** The same person designed the schema, the traps and the questions. In 17 of the 38 trap questions, the question itself contains the word that decides the answer. T21 asks who is responsible for a territory without saying how to name the person: the reference returns the id, and an answer that gives the name is graded wrong.
5. **Checks that can't fail.** A few checks in the test suite pass by construction, for example the superset check in `grading/equivalence_regrade.py` and an "every example executes" test that executes nothing. The trap check in `grading/check_traps_fire.py` tests a predicted size for 27 of the 38 traps; for the other 11 it only tests that the wrong query's result differs from the right one.
6. **Declines are graded by keywords.** Two of the six decline questions, D01 and D02, are graded wrong in every run of every saved log but one: in `C0_raw_v4.jsonl`, a full-schema log made with a rewritten `decline` rule in the prompt, D02 passes in 3 of its 5 runs (D01 in none). On D01 the model does decline, saying that one of the two groups has no quotas, but it doesn't say the two can't be compared, which is the wording the grader looks for. On D02 the model answers with SQL instead of declining when it has the full schema (C0) or the top 5 tables (C1); in the other setups it declines, with a reason that misses one of the grader's keyword groups. The prompt and the grader ask for different things: the prompt asks for the words CANNOT ANSWER and one sentence naming the table or column that is missing, and the grader's keywords ask why the question can't be answered. Neither was changed. A second rule that accepts either form is reported beside the original in `reports/corrected_grading.md`. It was written after reading the saved replies, so its figures describe those replies and don't test them.
7. **The default interval is too narrow.** In the examples comparison, 23 of the 38 questions contribute nothing to its width. That's why both intervals are shown.
8. **The six-months-later check is blind on 30 of the 49 questions.** 28 have the same right answer at both dates, and 2 depend on the build date by design.
9. **Top-10 Narrow (C2) has a rule that never fires.** Its key-column rule looks for a value the column inventory never uses. C2 is reported exactly as it ran.
10. **Platform.** The full check, meaning byte-identical outputs, has been verified on ARM Linux (aarch64) only, with Python 3.10.12 and the pinned versions. The data fingerprint is also recorded for x86-64 with AVX2 or AVX-512. The code loads the current revision of each of the two retrieval models, not a fixed one; the revisions the results were produced with are recorded in `freeze/expected.json`.
11. **The held-out set.** The 27 held-out questions are the ones whose wording never changed after the first full run. The list is included; the script that derived it from the project's history is not. The full schema's lead on this set is thin: 6 answers out of 135 over the best retrieval setup, about one question. Without the three held-out questions judged ambiguous, one retrieval setup is ahead on the second database, 61 answers to 60.
12. **Not covered by design.**
    - Dialect translation: generation and execution both use DuckDB.
    - Routing questions to different pipelines.
    - Feedback from real users.
13. **One withdrawn explanation.** Worked examples most likely lowered accuracy. The explanation I tested, that the model copies the examples' shape, failed its own control, and I withdrew it. The cause is still open.
14. **The pitfalls register.** Removing it (C0R) scored 51.8% against C0's 48.6%. The difference is 3.2 points, far below the roughly 20 points the 49 questions can detect. Treat it as a direction, not a finding.
15. **Replication on a second database.** It uses the same generator with a different seed, so it isn't independent data.
    - Seed 45 was the first of 50 candidates to pass the acceptance rule. The 44 before it failed; running `freeze/tools/seed_search.py` rebuilds each seed and prints the checks it failed. In 42 of the 44, the reference queries of T14 and T33, the two questions that ask for the forecast of one named product, returned only empty values.
    - The saved answers were re-graded, not regenerated.
    - One deviation from the written plan: it named an earlier blind check, and the fresh one was used.
    - See `reports/new_seed_result.md`.
16. **AI-written code.** I designed the experiment and the checks. The code was written by AI coding sessions, then verified by separate read-only sessions and a re-run by a separate user. That lowers the risk of an undetected mistake; it doesn't remove it.
17. **Dates after "today" in the data.** The generator creates some forecast and invoice rows dated after the database's own "today": about 2,400 forecast rows and 1,200 invoice lines in the original database. No reference query reads those dates, and no headline grade depends on them.
18. **Pinned files keep old names.** Seven documents and the saved-results file are pinned by hash, so they can't be edited. They keep some file names from before the reorganisation, and a few mention internal working documents that aren't in this repository.
19. **How answers are compared.** The grader compares result sets, and the comparison has known gaps.
    - 31 of the 49 reference queries return a single value, so for those questions a pass shows only that one number agreed.
    - Row order isn't compared, so a question that asks for a ranking (R03) passes with the right rows in any order.
    - Numbers are rounded to two decimals before they are compared, which is loose for small ratios and strict for large totals.
    - Column names and column order are ignored.
    - The shape check looks for table and column names anywhere in the query, and doesn't check which table a column belongs to.
    - The shape check doesn't evaluate dates, so a query that reads the right columns for the wrong period passes when the data happens to agree.
    - A date returned as text doesn't equal the same date returned as a date, so that answer is graded wrong.
    - The safety gate rejects a query whose top level is INTERSECT or EXCEPT. None of the 3,817 saved answers was rejected for it.

The figures in items 1, 3 and 4 (the 20-point detectable difference, the 122 claims and the 19 contradicted, the 11 further descriptions, and 17 of 38) come from working documents that were removed from this repository. Their source is in the repository's history, before commit `061107b`.
