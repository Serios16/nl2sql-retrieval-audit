# Limitations

The most serious come first. What the full check can and can't recompute is in [reproduce.md](reproduce.md).

## What decides how to read the result

1. **The full schema's score fell between the two runs.** With identical prompts and the same model name, the full schema passed 119 of 245 in the first run and 102 in the second, about four months later. Rerank passed 97 and 99.
    - Both intervals of the difference exclude zero: fixed-question [−28.8, −5.2], clustered [−33.7, −0.3].
    - It is concentrated: 16 questions moved, 11 losing 24 answers between them and 5 gaining 7, a net fall of 17. Four of them (T05, T28, T23, T36) lost 14. It is not one bad run: the five runs scored 21, 20, 23, 19 and 19.
    - The cause is unknown. The second run can't separate a change behind the model's name, a request setting that may have differed, and variation between sessions.
    - So every comparison with the full schema depends on which run it is read from. In the second run, retrieval setups look better against the full schema than in the first mostly for this reason: of the 19 answers by which Rerank closed on the full schema, 17 are the full schema's fall.
2. **The reworded questions.** I reworded 22 of the 49 questions while building the system, after seeing how the full-schema setup answered them. The other 27 never changed after the first full run. They were not set aside in advance, so "held-out", the name used in the script and the report files, overstates it.
    - On the 22 reworded questions the full schema leads Rerank by 14.5 points (44.5% against 30.0%). On the 27 unchanged ones it leads by 4.5 points (51.9% against 47.4%), which is 6 answers out of 135, about one question.
    - So part of the first run's difference may come from the rewording, not from retrieval.
    - In the second run Rerank is ahead on the 27 unchanged questions, 64 answers to 59.
    - In the first run, on the full set of 27, the full schema is ahead of all eight retrieval setups on both databases. Three of the 27 were judged ambiguous by a blind check (T12, T16 and T35). Without them, one retrieval setup (C5a) is ahead on the second database, 61 answers to 60.
    - The list of the 27 is included; the script that derived it from the project's history is not.
3. **The main comparison is within noise.** In the first run the 9-point difference between the full schema and Rerank is below the roughly 20 points the question set can detect, and no interval was computed for it. In the second run the difference is 3 answers of 245: fixed-question interval [−13.5, +7.5], clustered [−30.9, +24.9]. The second run's plan calls the first finding "replicated" when the full schema passes more than Rerank; by that rule it was, on a margin of 3 answers.
4. **Scale.** One synthetic schema, one domain, 49 answerable questions, 5 runs each. The smallest difference I could reliably detect is about 20 points, so most "no difference" results mean "too small to tell", not "no effect". The figure comes from an exact McNemar test at 80% power, which gives 10 to 12 questions of 49. The calculation was done in a working document that is not in this repository; only its result is.
5. **"Needed table" is defined by the reference query.** A question counts as having every needed table when the prompt holds every table its reference query reads. Rerank passed 0 of 55 attempts on the 11 questions without them. A pass also requires naming those tables, so part of that zero follows from the definition. On the other 38 questions Rerank and the full schema have equal totals in the first run, 97 of 190; that is not the same answers question by question. In the second run the totals are 99 and 85. The split was made after the first run's results were seen.
    - A missing table is not always fatal. In the second run 13 of 255 attempts passed with one missing, all on T16 and T04. The missing table was named elsewhere in the prompt, in the schema's list of tables or in another table's join description, and the model guessed column names that happened to exist. No attempt passed when a missing table wasn't named anywhere in the prompt (0 of 90).
    - A table can be named in the prompt without its own description. For 8 of Rerank's 11 incomplete questions every missing table was named that way, and none of those passed.
6. **One retriever.** Its accuracy was measured at two budgets, 6,500 and 13,000 tokens, the second in the second run only. Its coverage, meaning how many questions get every needed table, was measured at six budgets, from 6,500 tokens to no budget, without model calls (`reports/retrieval_recall.md`).
    - Coverage rises from 38 of 49 questions at 6,500 tokens to 44 at 16,000 and 46 with no budget.
    - Accuracy beyond 13,000 tokens was not measured.
    - The fill stops at the first table that doesn't fit. 9 of the 22 tables missed at 6,500 would have fitted in the space left. A fill that skips and continues was not tested.
    - The dense search reads only the first 256 word pieces of each table. A windowed variant was tested and did no better at 6,500 tokens (37 questions against 38).
    - Lexical search alone and dense search alone were run in the second run only, so they can't be compared with the first run's setups.
7. **The schema text has errors, and some reference queries were wrong.** The schema document contradicts the data in 34 places, listed in `warehouse/documentation_errors.md`. They were not planted, and they are left as they are: the model reads the same flawed text a person would.
    - Seven questions have a reference answer that depends on one of the false sentences: B03, B04, T04, T22, T28, T38 and T40. On those, the reference follows the text, so its result is not the one the data supports.
    - Three reference queries were wrong and have corrected versions in `grading/reference_corrected/`. Results are reported under both keys (`reports/corrected_grading.md`). The corrections were made after the first run's answers were seen.
    - T26 can't be passed under the corrected key either: 47 saved answers of the first run return the right figure and fail on a column the reference also returns.
    - For three questions, T04, T40 and B04, the right answer can't be fully decided from the text. They are reported, not excluded.
    - The three wrong queries: T17 and T40 count private individuals as accounts, and T26 sums bottles where the question asks for sales.
    - For four questions (R03, T12, T31 and T40), the reference query filters on a value the schema text never lists, so the text alone can't lead to the right answer.
    - The blind checks read the same schema text, so they can't catch an error that comes from the text itself.
    - With T21 in the next item, 13 of the 49 questions are affected: T04, T12, T17, T21, T22, T26, T28, T31, T38, T40, B03, B04 and R03.
    - Five more were judged ambiguous by a blind check: T08, T16, T25, T35 and R01 (`reports/new_seed_blind_comparison.md`; T12 was judged so too). They are not counted in the 13: for each, the check found a second reading of the question, not an error in the reference query.
8. **The question set has one author.** The same person designed the schema, the traps and the questions. In 17 of the 38 trap questions, the question itself contains the word that decides the answer. T21 asks who is responsible for a territory without saying how to name the person: the reference query returns the id, and an answer that gives the name is graded wrong.
9. **The second run is small.** Five runs of five setups on one day, 16 December 2026, from one plan.
    - It can't detect a difference between two setups smaller than about 10 answers under the fixed-question interval, which counts run-to-run noise only; about 25 to 30 when the questions are treated as a sample.
    - Its verdicts are read under the original answer key, as the plan fixed. Under the corrected key two verdicts change: the prediction for Rerank at 13,000 fails and the one for dense search holds.
    - The prediction rule, that a setup passes 51.1% of the attempts where it has every needed table and none elsewhere, failed for dense search, and its second half was contradicted in all three new setups.
    - On the questions where they have every needed table, three retrieval setups passed 14 to 16 more answers than the full schema that day. This holds only under the fixed-question interval, in each setup three questions account for 13 of those answers, and it disappears against the first run's full-schema score. It says nothing about prompt length.
    - Repair added 5 answers on the full schema, more than the ceiling of 4 predicted from the first run, because 10 first answers failed to execute this time.
10. **One main model.** The setups were compared with `gemini-3.5-flash-lite`. `gemini-3.6-flash` ran the full schema once. GLM-4.7 ran the full schema, Rerank and Rerank + examples once each. One run has about ±14 points of noise, so what they show is an indication only. Temperature was not set for any model, so the provider's default applied. Providers update and re-route their models: re-grading the saved answers is exact, but asking the models again won't give the same answers.

## Grading

11. **Declines are graded by keywords.** Three of the six decline questions are almost never graded correct in the ten setups of the first run: D01 and D02 on no run, and D06 on 4 of 50. The second run gives the same picture: D01 and D02 on no run, D06 on 1 of 25. One other full-schema log, made with a rewritten decline rule in the prompt (`runs/generation/C0_raw_v4.jsonl`), is the exception: D02 is graded correct in 3 of its 5 runs and D06 in 4.
    - On D01 the model does decline, saying that one of the two groups has no quotas, but it doesn't say the two can't be compared, which is the wording the grader looks for.
    - On D02 the model answers with SQL instead of declining when it has the full schema (C0) or the top 5 tables (C1). In the other setups it declines, with a reason that misses one of the grader's keyword groups.
    - D06 has no such account. Its replies were read to write the second rule below; why they miss the original rule's keywords has not been written up.
    - A second, fairer rule is reported beside the original. It was written after reading the replies, and it is loose: it accepts some declines whose stated reason is false.
    - Decline results are not part of any pass rate.
12. **How answers are compared.** The grader compares result sets, and the comparison has known gaps.
    - 31 of the 49 reference queries return a single value, so for those questions a pass shows only that one number agreed.
    - Row order isn't compared, so a question that asks for a ranking (R03) passes with the right rows in any order.
    - Numbers are rounded to two decimals before they are compared, which is loose for small ratios and strict for large totals.
    - Column names and column order are ignored.
    - The shape check looks for table and column names anywhere in the query, and doesn't check which table a column belongs to.
    - The shape check doesn't evaluate dates, so a query that reads the right columns for the wrong period passes when the data happens to agree.
    - A date returned as text doesn't equal the same date returned as a date, so that answer is graded wrong.
    - The safety gate rejects a query whose top level is INTERSECT or EXCEPT. None of the 3,817 saved answers was rejected for it.
    - A right result from the wrong tables or columns (PASS_WRONG_SHAPE) is not a pass. It happened 8 to 23 times per setup in the first run and 10 to 29 in the second, out of 245 attempts.
13. **The fixed-question interval is too narrow.** Two intervals are reported. The fixed-question interval asks how much of a difference could be run-to-run noise on these 49 questions. The clustered interval treats the questions as a sample. In the examples comparison, 23 of the 38 questions contribute nothing to the width of the first. That's why both are shown.
14. **Checks that can't fail.** A few checks in the test suite pass by construction, for example the superset check in `grading/equivalence_regrade.py` and an "every example executes" test that executes nothing. They are listed here and not yet removed. The trap check in `grading/check_traps_fire.py` tests a predicted size for 27 of the 38 traps; for the others it only tests that the wrong query's result differs from the right one.
15. **The six-months-later check is blind on 30 of the 49 questions.** 28 have the same right answer at both dates, and 2 depend on the build date by design.

## Single setups and findings

16. **Few-shot examples.** They didn't help and may have lowered accuracy. With the same tables in the prompt they scored below Rerank alone, and 9 answers of 190 below the same-size filler, a difference too small to call. The explanation I tested, that the model copies the examples' shape, failed its own control, and I withdrew it. The cause is still open.
17. **The ambiguity register.** Removing it (C0R) scored 51.8% against C0's 48.6%. The difference is 3.2 points, far below the roughly 20 points the 49 questions can detect. Treat it as a direction, not a finding.
18. **Top-10 Narrow (C2) has a rule that never fires.** Its rule for keeping key columns looks for a value the column inventory never uses. C2 is reported exactly as it ran.
19. **The second database.** It uses the same generator with a different seed, so it isn't independent data. Retrieval reads only the schema document, which is the same for both, so each setup retrieved exactly the same tables. The test shows that the grades don't depend on one particular set of rows; it says nothing new about retrieval.
    - The candidate seeds were 1 to 50, tried in order, and the rule for accepting one was committed first (`docs/predictions/new_seed_replication.md`). Seed 45 was the first to pass. The original database uses seed 20260723.
    - In 42 of the 44 seeds that failed, the reference queries of T14 and T33, the two questions that ask for the forecast of one named product, returned only empty values. `freeze/tools/seed_search.py` rebuilds each seed and prints the checks it failed.
    - The saved answers were re-graded, not regenerated. Only 40 of the 3,817 saved answers changed verdict, all on three questions; 26 of the 40 are on one question (T22), and in 24 of those the answers differ only by repeated rows.
    - The 3,817 are every graded answer in the repository: 3,575 from the main model, including earlier versions of the full-schema run, and 242 from the two other models.
    - One deviation from the written plan: it named an earlier blind check, and the fresh one was used.

## Reproducibility and scope

20. **Platform.** The full check, meaning byte-identical outputs, has been verified on ARM Linux (aarch64) only, with Python 3.10.12 and the pinned versions. It has not been tried on Apple Silicon or x86. The database build and its 86 checks also run on x86-64. The code loads the current revision of each of the two retrieval models, not a fixed one; the revisions the results were produced with are recorded in `freeze/expected.json`.
21. **Not everything can be recomputed.** 1,120 of the 10,312 saved values of the first run can't be recomputed from this repository, about 430 of them because four analysis scripts were not published. The retrieval coverage report, the corrected grading and the second run's reports are not part of the full check; each has its own test, and each can be regenerated from the saved answers. See [reproduce.md](reproduce.md).
22. **AI-written code.** I designed the experiment and the checks. The code was written by AI coding sessions, then verified by separate read-only sessions and a re-run by a separate system user. That lowers the risk of an undetected mistake; it doesn't remove it.
23. **Not covered by design.**
    - A schema too large for the model's context, where retrieval is unavoidable. This one fits.
    - Dialect translation: generation and execution both use DuckDB.
    - Routing questions to different pipelines.
    - Feedback from real users.
24. **Dates after "today" in the data.** The generator creates some forecast and invoice rows dated after the database's own "today": about 2,400 forecast rows and 1,200 invoice lines in the original database. No reference query reads those dates, and no headline grade depends on them.
25. **Frozen files keep old names.** The inputs that results depend on are frozen by hash and can't be edited. They keep some file names from before the reorganisation, and a few mention internal working documents that aren't in this repository.

The figure of 17 of 38 in the item on the question set's author comes from a working document that was removed from this repository. Its source is in the repository's history, before commit `061107b`.
