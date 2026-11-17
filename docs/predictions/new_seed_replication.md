# Pre-registration: do the findings hold on a new database?

Written and committed before any database for this test exists, and before any saved answer
is graded against one. Nothing below may change after the first seed is built. If it has to,
the change is a new commit to this file, made before the step it affects, and the report
says what changed and why.

What is tested: the 19 saved generation logs in `runs/generation/` (3,817 saved answers) are
graded again against a database built from the same generator with a different seed. No
prompt is rebuilt and no model is called. The question is whether the main finding (the
full-schema prompt C0 beats every retrieval configuration) survives a new draw of the data.

The original database, in everything below, is the reference build: seed 20260723 (the
default in `warehouse/build.py`), anchor 2026-07-24, fingerprint f8f97ef80d95314acbe461458bece08c
on aarch64 / ASIMD.

## a. Seeds

The candidate seeds are 1, 2, 3, ..., 50, tried in that order, each built at anchor
2026-07-24 with `python3 warehouse/build.py --as-of 2026-07-24 --seed N`. The first seed that
passes rule b is the new database. No seed after it is built. No seed is skipped, and a seed
that fails is not retried.

If none of the 50 passes, the test stops there. That is a finding in its own right (the gold
questions cannot be asked of a resampled database without changing them) and it is reported
as such; no other seed range is tried under this pre-registration.

Already known before this file was written (D129 of the parked register, 2026-11-15): builds
at seeds 1, 7 and 99 at this anchor fail two checks of `warehouse/verify.py`, F3 and F4. So
seeds 1 and 7 are expected to fail. They stay in the list: the list is not edited in the light
of that.

## b. Seed acceptance

A seed passes only if all three parts below hold. Each part is run against the database of
that seed, with every date taken from that build's anchor sidecar.

1. `python3 warehouse/verify.py` passes every data assertion and the null guard: it prints
   "assertions: 86/86 passed" and "NULL GUARD: PASS", and exits 0. Its fingerprint line is
   the "comparison N/A at this seed" line: no fingerprint is recorded for any seed but the
   reference one, so the fingerprint is not part of the rule. `verify.py` is not changed.

2. The grader's reference gate holds: all 49 reference queries in `grading/reference/` run
   with no error and return at least one row, and not only NULL cells. This is
   `build_reference_cache` in `grading/grader.py`, called as `reports/pass_rates.py` calls it
   (precision 2); it raises SystemExit, naming every offender, when the gate fails.

3. The pin queries P1 to P5 below each return exactly 1.

### The nine pinned questions, and what guards each

The audit named nine questions that ask about one named entity: T13, T14, T21, T22, T25,
T26, T31, T33 and B07 (`ENTITIES` in `core/gold_questions.py`). Part F of `verify.py` has
an assertion for each of them. What each one guards, and what it leaves out:

| question | entity | verify.py guard | what the guard leaves out |
|---|---|---|---|
| T13 | release AR000000000101 | F5: at least 20 shipped allocation lines | that this release is the one the question names ("Release 101"): P1 |
| T14 | SKU SKU000000003115 | F3: at least 2 forecast versions next quarter; F4: all three forecast types next quarter (so CONSENSUS rows exist) | that this SKU is the one the question names (code SKU0003114): P2 |
| T33 | the same SKU | F3, F4 (so CONSTRAINED rows exist) | P2, as for T14 |
| T21 | territory TER000000000009 | F8: at least 2 assignment-history rows | a row valid at 1 May of the anchor year: the gate (part 2) requires T21's reference to return a row, which is exactly that |
| T22 | the same territory | F8 | a row overlapping Q1 of the year before: the gate, as for T21 |
| T25 | label "Chateau Reserve 3" | F9: its "Grand Cru" twin holds 20-60% of its volume over 24 months | that the name is one label, since the reference filters by name: P4 |
| T26 | label LB000000000015 | F1: non-vintage with a NON_VINTAGE_PLACEHOLDER row; F2: at least 100 recent invoice lines | that this label is the one the question names ("Cuvee 15"), and only one label has that name: P3 |
| T31 | producer "Producer 12" | F6: at least 20 monthly depletion rows at PANEL_PROVIDER_A / DEPLETION in the 12 months before the anchor | that the name is one producer, since the reference filters by name: P5 |
| B07 | producer "Producer 12" | F7: at least one portfolio | P5, as for T31 (the gate cannot catch a count of 0, which is not NULL; F7 does) |

Every pin has a guard. The guards check the property the question's data needs; none of
them checks that the identifier in the reference query is the entity the question's words
name, or that a name the reference filters on belongs to one entity. P1 to P5 add those,
as queries, without changing `verify.py`. Each must return exactly 1:

    P1 (T13)       SELECT count(*) FROM allocation_release
                   WHERE allocation_release_id = 'AR000000000101' AND release_name = 'Release 101'
    P2 (T14, T33)  SELECT count(*) FROM product_sku
                   WHERE product_sku_id = 'SKU000000003115' AND sku_code = 'SKU0003114'
    P3 (T26)       SELECT count(*) FROM label WHERE label_name = 'Cuvee 15'
                   AND label_id = 'LB000000000015'
                   AND (SELECT count(*) FROM label WHERE label_name = 'Cuvee 15') = 1
    P4 (T25)       SELECT count(*) FROM label WHERE label_name = 'Chateau Reserve 3'
    P5 (T31, B07)  SELECT count(*) FROM producer WHERE producer_name = 'Producer 12'

The trap-firing check (`grading/check_traps_fire.py`) is run on each built seed and its
result is reported. It is not part of the rule: a seed does not fail because a trap does
not fire.

## c. What runs

On the accepted database only, and at the same anchor, 2026-07-24:

- all 19 logs in `runs/generation/` are graded again by the existing producers:
  `reports/pass_rates.py` for the pass rate of each log, the two summaries
  (`reports/by_reference_completeness.py` and `reports/paired_comparison.py`), and the
  held-out split, `reports/held_out_split.py`, on the fixed 27-question list in
  `reports/held_out_list.json`;
- no prompt is rebuilt, no retrieval manifest is rebuilt, no model is called;
  `generation/orchestrator.py` is not run;
- the grading runs in a copy of the repository, so no tracked file of the repository changes.

Known before this file was written: two of the producers refuse to grade a log whose
recorded fingerprint differs from the built database's (`check_fingerprint` in
`reports/pass_rates.py`, also called by `reports/held_out_split.py`). `pass_rates.py` has
`--allow-mismatch` for this; the held-out split lets only the C0 v1 log through. The two
summaries have no such guard. At a new seed every log differs, by design. How the grading
step lets the held-out split through is decided and committed before that step, as its own
change, and reported; it may change nothing in how a record is graded.

Recorded after seed selection and before any grading (commit 822fb18): the change made for
this step.

- The database. `grading/dates.py` resolves the database and its build sidecar once. With
  the environment variable `WINE_DB` unset they are `warehouse/wine.duckdb` and
  `warehouse/build_meta.json`, the same strings as before. With `WINE_DB=PATH` they are the
  file at PATH and, beside it, PATH with `.duckdb` replaced by `.build_meta.json`; if either
  is missing the import stops, so the anchor cannot fall back to the wall clock.
  `grading/grader.py`, `generation/orchestrator.py` and `reports/pass_rates.py` take their
  paths from it. The grading step sets `WINE_DB` to the accepted database (seed 45) for
  every producer of the new run, and leaves it unset for the run on the original database.
- The held-out split. `reports/held_out_split.py --allow-mismatch` lets every log past the
  fingerprint guard; each such row carries `"hybrid": true`, as C0 v1 already did. Without
  the flag nothing changes. At seed 45 it is run with the flag; on the original database
  without it. `reports/pass_rates.py` is run with its existing `--allow-mismatch` at seed 45.
- The evidence that grading is unchanged: a full acceptance run at 822fb18 on the default
  database gave the ledger of the run before it (9,153 proven, 15 masked, 1,120 unproven,
  24 declared, 0 mismatch, 0 unaccounted; 100 extra assertions passed), and the planted
  tests of `freeze/tools/planted_tests.sh` gave 88 lines, 0 UNEXPECTED.
- The seed search is reproducible from the repository: `freeze/tools/seed_search.py`
  (commit e5cd330) builds seeds 1 to 50 in order in a scratch clone, applies rule b as
  section b states it, and stops at the first pass. Run from scratch at e5cd330 it gave
  seeds 1 to 44 FAIL and seed 45 PASS, content fingerprint
  3d31ab8af24304fcf5ac14787ae2d923.

The same producers, run the same way against the original database, give the original
verdicts that verdict B compares with.

## d. Verdict A: does the main finding replicate?

"Replicated" if the C0 log `C0_raw_v3` has a strictly higher mean pass rate than each of
C1, C2, C4, C4R, C5a, C5b, C5n and C6 (logs `<config>_raw`), both

- on all 49 answerable questions (the mean over the log's runs of the questions passed, as
  `reports/pass_rates.py` prints it), and
- on the 27 held-out questions (passes over questions times runs, as
  `reports/held_out_split.py` prints it).

That is 16 comparisons. Equal is not higher. If any comparison fails, the verdict is "not
replicated", and the report names each comparison that failed, with both numbers.

## e. Verdict B: which verdicts changed, and why

For every log, every record whose verdict on the new database differs from its verdict on
the original database is counted, per log, and each such flip is put in one class:

1. the data changed the reference result: the new data separates (or no longer separates)
   a candidate and a reference that compute different things;
2. a grading artifact: the outcome is decided by how the grader compares, not by what the
   query computes (float tolerance at precision 2, row order, ties at a cut-off,
   empty-result or NULL handling, date handling);
3. a reference defect found by the blind check: the blind check records that the reference
   query reads the question wrongly;
4. other: none of the above, or not decidable from the two result sets.

A flip is put in the first of 3, 2, 1 that applies, and in 4 if none does. Each flip is
classified from the candidate's and the reference's result sets on both databases, and the
table of flips with their classes is committed with the result.

If any flip is in class 2 or class 4, verdict A is reported as provisional until each such
flip is resolved.

## f. Flags

- C6's prompts contain values read from the original database. C6 stays in verdict A, and
  every C6 figure is flagged: its answers may lean on values that are not in the new data.
- The slot B and slot C model logs (`C0_slotB_*`, `C0_slotC_*`, `C4_slotC_glm-4.7`,
  `C5b_slotC_glm-4.7`) are graded and reported. They are not part of verdict A. Nor are the
  other C0 logs (`C0_raw`, `C0_raw_v2`, `C0_raw_v4`, `C0R_raw`), which are reported too.
- The blind check is the independent ground truth recorded in `docs/blind_check_1.md` and
  `docs/blind_check_2.md`. Questions where it finds the reference wrong are listed, and
  verdict A is shown twice: on the question sets as defined above, and with those questions
  removed from both the 49 and the 27.
- `C0_raw` (C0 v1) was generated against an earlier build (fingerprint 28da1563...), so its
  "original" verdicts are already graded against a database other than the one its answers
  came from. It is reported, flagged, and is not part of either verdict.

## g. What would make me doubt the result

- The seed rule selects. Seeds are kept only when the pinned entities happen to have the
  properties the gold questions need, and three seeds are already known to fail on one of
  them. The accepted database is therefore resampled everywhere except where the questions
  look, where it is chosen to resemble the original. If the first passing seed comes late in
  the list, that filter is strong, and agreement on the pinned questions says little.
- A new seed resamples the same generator: the same tables, the same distributions, the
  same planted traps, the same schema document. "Replicated" would mean the ranking
  survives a new draw of the data, not that it holds on data designed by someone else.
- The answers were written for the original data. A candidate that hard-codes a value it
  saw (C6 above all, but any literal identifier or date) can fail for that reason alone, and
  that failure would count against retrieval configurations more than against C0 if they
  differ in how often they do it.
- A small lead. If C0 leads a configuration by less than one question on average, a handful
  of flips decides the comparison, and "strictly higher" carries no margin and no test of
  chance. I would not call a lead of that size a replication even if the rule does.
- Twenty-seven questions are few. A held-out comparison can turn on one or two questions.
- Passing the reference gate means the references return something, not that they are
  right. A reference that is wrong on the new data, and that the blind check did not cover,
  would move both verdicts without being seen.
- Two producers have to be let past the fingerprint guard (section c). If that change also
  changes how anything is graded, every number after it is in doubt.
- Many flips in class 2 or 4 would mean the grading, not the data, decides the result, and
  then neither verdict means much until they are explained.
