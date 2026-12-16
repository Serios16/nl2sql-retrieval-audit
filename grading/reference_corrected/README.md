# Corrected reference queries

Three reference queries were found wrong by a blind check, on both databases: T17, T26 and
T40. The originals in `grading/reference/` are pinned and stay as they are: every published
figure was graded against them. This folder holds a corrected query for each of the three,
with the smallest change that fixes the fault. `reports/corrected_grading.py` grades the
saved answers against both and reports the two side by side.

Like the originals, these are ground truth. They are never indexed and never reused as
examples.

Values below were measured on the reference database (anchor 2026-07-24).

## What changed

| Question | Change | Original result | Corrected result |
|---|---|---|---|
| T17 | counts only the three account types (`party_type` filter) | 969 | 939 |
| T26 | sums `net_sales_amount` in place of `invoiced_bottles` | NON_VINTAGE_PLACEHOLDER, 4,291 | NON_VINTAGE_PLACEHOLDER, 114,323.83 |
| T40 | counts only the three account types (`party_type` filter) | 486 | 353 |

- **T17** asks about "our accounts — venues, shops and wholesalers". The original counts every
  party with `places_orders = true`, which includes 30 private individuals. The reference of
  B08 filters `party_type` for the same phrase.
- **T26** asks for "sales … net of returns". The original sums bottles. T05 and T39 sum
  `net_sales_amount` for the same phrase, and the schema text calls that column what the
  business normally means by sales.
- **T40** asks how many accounts can be emailed. The original counts 133 private individuals
  among its 486.

## What I would also change, and didn't

Nothing in this list is applied. Each item would move a graded answer, so each needs its own
decision.

- **T26, the label column.** The corrected query still returns `level_2_type`, whose value
  here is `NON_VINTAGE_PLACEHOLDER`. That is not a vintage year. An answer that groups by
  `vintage.vintage_year` returns an empty year beside the same 114,323.83 and is still graded
  wrong, because the grader compares that column too. The form I would use returns the
  vintage year (empty for this label) and the net sales. It needs the question's contract
  changed as well: the required column `level_2_type` and the required table
  `product_hierarchy_flat` would no longer be required.
- **T26, the join.** `product_hierarchy_flat` holds two rows for 100 products. The query
  doesn't double any row only because none of the products of this label is among them.
- **T40, the latest row.** The query trusts `is_latest_for_channel`. That flag disagrees with
  `captured_date`: taking each account's latest email row by date gives 331 accounts, not 353.
  The schema text doesn't say which is meant, so the reference can't settle it alone.
- **T40, the values.** The query filters on `GRANTED` and `EMAIL`, two values the schema text
  never lists for this table.
- **T17 and T40, the contract.** Neither question's contract requires `party_type`, so an
  answer can still return the right number without naming it.
