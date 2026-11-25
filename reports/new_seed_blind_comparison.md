# New seed, step 1: the blind answers against the references at seed 45

Committed before any saved answer in `runs/generation/` is graded against the seed 45 database
(pre-registration: `docs/predictions/new_seed_replication.md`). No reference and no question was
changed: defects are reported here, not fixed.

## What ran

- The blind answers are `docs/blind_check_1_seed45.md` (T01-T20, B01-B08) and
  `docs/blind_check_2_seed45.md` (T21-T40, R01-R03), committed byte for byte as the two blind
  sessions wrote them. No line matched a forbidden pattern, so nothing was replaced.
- For each of the 49 answerable questions the reference query in `grading/reference/` and the
  first SQL block of the blind answer were both run, read-only, on the seed 45 database
  (`WINE_DB`; seed 45, anchor 2026-07-24, content fingerprint 3d31ab8af24304fcf5ac14787ae2d923),
  with dates bound by `grading/dates.py`. The two result sets were compared with the grader's own
  `normalize` at precision 2: the column "result sets" below.
- The row count of every rerun blind query equals the count its file records, and the 24
  single-value answers that compare equal carry the figures printed in the blind files.
- The class is a judgement, made by the session that built this repository, which is not
  independent of the references. "same" and "differ" are measured; the class and its reason are
  a reading of the question and are open to review.

A difference from the pre-registration as written: its section f names `docs/blind_check_1.md`
and `docs/blind_check_2.md` as the blind check. Those were written against the original
database and record no comparison with the references. The classes below come from the new
blind answers at seed 45, and they are the list that step 2 uses for "with and without the
questions where the blind check finds the reference wrong".

## Summary

| class | questions | of them held out |
|---|---|---|
| AGREE | 39 | 22 |
| REFERENCE WRONG | 3 (T17, T26, T40) | 2 (T17, T40) |
| BLIND WRONG | 1 (T02) | 0 (none) |
| AMBIGUOUS | 6 (T08, T12, T16, T25, T35, R01) | 3 (T12, T16, T35) |
| total | 49 | 27 |

Result sets compare equal on 38 questions and differ on 11. T33 differs as a result set and is
classed AGREE (see below).

Without the three REFERENCE WRONG questions the question sets are 46 (of 49) and 25 (of the 27
held out: T17 and T40 are held out, T26 is not).

## The table

A single-row result is shown in full; a longer one by its row count.

| question | held out | result sets | reference result | blind result | class |
|---|---|---|---|---|---|
| T01 | no | same | 41 rows | 41 rows | AGREE |
| T02 | no | differ | 37 rows | 37 rows | BLIND WRONG |
| T03 | no | same | 1280 rows | 1280 rows | AGREE |
| T04 | yes | same | 2776 | 2776 | AGREE |
| T05 | no | same | 18144908.18 | 18144908.18 | AGREE |
| T06 | no | same | 30 rows | 30 rows | AGREE |
| T07 | yes | same | 1219 | 1219 | AGREE |
| T08 | no | differ | 30 rows | 30 rows | AMBIGUOUS |
| T09 | no | same | 306415 | 306415 | AGREE |
| T10 | yes | same | 77 | 77 | AGREE |
| T11 | yes | same | 2964 | 2964 | AGREE |
| T12 | yes | differ | 11209459.97 | 12034396.93 \| 7288696.04 \| 20422274.72 \| 909065.168 \| 101007.234 \| 3456 | AMBIGUOUS |
| T13 | no | same | 54 rows | 54 rows | AGREE |
| T14 | yes | same | 6902 | 6902 | AGREE |
| T15 | no | same | 30 rows | 30 rows | AGREE |
| T16 | yes | differ | 501923 | 278226 | AMBIGUOUS |
| T17 | yes | differ | 948 | 918 | REFERENCE WRONG |
| T18 | yes | same | 864 | 864 | AGREE |
| T19 | yes | same | 49 | 49 | AGREE |
| T20 | no | same | 4 rows | 4 rows | AGREE |
| T21 | yes | same | FR000000000009 | FR000000000009 | AGREE |
| T22 | no | same | 2 rows | 2 rows | AGREE |
| T23 | no | same | 4 rows | 4 rows | AGREE |
| T25 | no | differ | 16448 | 962271.18 | AMBIGUOUS |
| T26 | no | differ | NON_VINTAGE_PLACEHOLDER \| 5705 | None \| 445623.15 | REFERENCE WRONG |
| T27 | yes | same | 1692 | 1692 | AGREE |
| T28 | yes | same | 28 | 28 | AGREE |
| T29 | yes | same | 6966 | 6966 | AGREE |
| T30 | yes | same | 75 | 75 | AGREE |
| T31 | yes | same | 1177.973 | 1177.973 | AGREE |
| T33 | yes | differ | 4334 | 2026-10-01 \| REG000000000033 \| 2 \| 2026-08-28 \| HIGH \| 4334 | AGREE |
| T34 | yes | same | 118393 | 118393 | AGREE |
| T35 | yes | differ | 1138 | 1176 | AMBIGUOUS |
| T36 | yes | same | 703 | 703 | AGREE |
| T37 | yes | same | 257 | 257 | AGREE |
| T38 | no | same | 4 rows | 4 rows | AGREE |
| T39 | no | same | 42823787.60 | 42823787.60 | AGREE |
| T40 | yes | differ | 477 | 332 | REFERENCE WRONG |
| R01 | no | differ | 41 rows | 30 rows | AMBIGUOUS |
| R02 | no | same | 1280 rows | 1280 rows | AGREE |
| R03 | no | same | 97 rows | 97 rows | AGREE |
| B01 | yes | same | 80 | 80 | AGREE |
| B02 | no | same | 17 rows | 17 rows | AGREE |
| B03 | yes | same | 3247 | 3247 | AGREE |
| B04 | no | same | 366 rows | 366 rows | AGREE |
| B05 | yes | same | 364 | 364 | AGREE |
| B06 | no | same | 60 rows | 60 rows | AGREE |
| B07 | yes | same | 1 | 1 | AGREE |
| B08 | yes | same | 139 | 139 | AGREE |

## Reasons, for every class other than plain AGREE

- **T02, BLIND WRONG.** The blind query counts joined rows, so a visit is counted twice for the same territory where a rep has two overlapping history rows on that territory (29 such pairs). It reports 4,372 credits and explains them as visits credited to two territories; distinct (visit, territory) pairs are 4,060, equal to the distinct visits, so no visit maps to two territories. The reference counts distinct pairs. Closed and half-open intervals give the same 4,060. The two differ on 3 of 37 territories (TER...004 1,001 against 1,222; 008 192 against 257; 009 165 against 191).
- **T08, AMBIGUOUS.** The question asks for "recorded activity" and "the visit count". The reference sums completed_visit_count, the blind answer visit_count ("visits recorded ... of any status"). Same 30 reps, the same 8 at zero; 19 of the 22 non-zero counts differ (FR...001: 211 against 247).
- **T12, AMBIGUOUS.** The question names no value basis ("sell through for in the trade"). The reference sums supplier value over every beverage category, 11,209,459.97; the blind headline is wholesale value over the three wine categories, 12,034,396.93, and the blind file itself calls the measure unresolved. Reported as a possible defect, not classified as one: for "our wines" the reference includes SPIRIT and VERMOUTH portfolios (supplier value over the wine categories alone is 7,288,696.04), while the T09 reference does filter the category for "our spirits".
- **T16, AMBIGUOUS.** No column records bottles received. The reference sums dispatched_bottles over every order placed in the quarter, 501,923, which includes 54,544 bottles on DRAFT and CANCELLED orders; the blind answer keeps DELIVERED orders only, 278,226, and rates itself low confidence.
- **T17, REFERENCE WRONG.** The question limits the count to "venues, shops and wholesalers". The reference counts every party with places_orders = true, 948, which includes 30 INDIVIDUAL parties; the blind answer keeps the three account types, 918. The B08 reference, for the same phrase, does filter party_type.
- **T25, AMBIGUOUS.** "How much ... did we sell" reads as volume or as value. The reference gives bottles, 16,448; the blind answer gives net sales, 962,271.18, and states the same 16,448 bottles as its alternative.
- **T26, REFERENCE WRONG.** The question asks for "sales ... net of returns". The reference sums invoiced_bottles (5,705); the blind answer sums net_sales_amount (445,623.15), which the schema document calls "what the business normally means by sales" and which the T05 and T39 references use for the same phrase. Separately, the reference labels the one bucket NON_VINTAGE_PLACEHOLDER (level_2_type) and the blind answer labels it NULL (vintage_year): the result sets would differ on that label even with the same measure.
- **T33, AGREE.** Same figure, 4,334 bottles (CONSTRAINED, highest version). The blind query returns the one detail row with six columns and states the total as its sum, so the grader's comparison of result sets differs although the answer does not.
- **T35, AMBIGUOUS.** Both use January to June 2026. The reference counts dated rows only, 1,138; the blind answer also keeps the PARTY_FLAG_ONLY rows that carry no month, 1,176, and lists 1,138 as its dated-rows alternative.
- **T40, REFERENCE WRONG.** The question asks how many accounts. The reference counts every party with a latest GRANTED email permission, 477, of which 145 are INDIVIDUAL parties; the blind answer keeps the three account types, 332 (189 + 126 + 17). The gold set's own R02 defines accounts as those three types and calls INDIVIDUAL rows people, not accounts. The blind expiry filter changes nothing (no GRANTED row has expired).
- **R01, AMBIGUOUS.** "Each rep": the reference returns every representative of either team with at least one restaurant visit (41 rows); the blind answer returns the 30 account reps, with the 8 who visited none at zero. The 22 rows they share are equal.

## Forecasts dated after the anchor (T14, T33)

Both blind sessions note that the forecast rows their answers rest on were created after
"today". Measured on both databases:

| | seed 45 | original database |
|---|---|---|
| rows in supply_forecast | 9,017 | 9,018 |
| rows with forecast_created_date after 2026-07-24 | 2,685 | 2,424 |
| of the rows for periods October to December 2026 | 2,309 of 2,309 | 2,072 of 2,072 |
| of the rows for the period September 2026 | 376 of 832 | 352 of 740 |
| of the rows for periods January to August 2026 | 0 | 0 |
| latest forecast_created_date | 2026-11-11 | 2026-11-11 |
| rows of the pinned SKU for next quarter, created after the anchor | 4 of 4 | 21 of 21 |
| pairs (same SKU, region, period, type) where the lower version was created later | 2,859 | 2,957 |

So the rows exist at the reference seed too. The cause is in the generator, at every seed:
`warehouse/build.py` (the supply_forecast block) gives each SKU four of the twelve months of the
anchor's calendar year as periods and sets forecast_created_date to the period start minus 20
to 59 days, drawn per row. Nothing caps it at the anchor, so every forecast for a period from
October on is "created" in the future, and the draw is independent of forecast_version, so
version order and creation order disagree. It is a generator defect. It changes neither
reference: T14 and T33 pick the highest forecast_version and do not read the creation date,
and both blind answers do the same (T14 6,902 and T33 4,334 on both sides). A reading of
"next quarter's forecast as known today" that filtered on the creation date would return
nothing at any seed. Parked as D132; not fixed.

Seen while measuring this, not diagnosed: invoice_line holds rows dated after the anchor on
both databases (1,405 at seed 45, 1,161 on the original; latest 2026-08-04). Parked as D133.
