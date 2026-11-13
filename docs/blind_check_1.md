# Blind check — independent SQL for eight gold questions

Written from `docs/schema.md` and `docs/gold_questions.md` only, with no reference to any
existing answer key. Nothing under `eval/reference/` was opened, listed or read. Every query
below was executed against `db/wine.duckdb` (DuckDB 1.5.5, read-only) and the results are
the actual output.

**Reference date used throughout: 2026-07-25.** So "last year" = calendar 2025, "the third
quarter of last year" = 2025-07-01 … 2025-09-30.

**Entity pins.** Four of these questions name an entity anaphorically ("that scarce Burgundy
release", "that non-vintage fizz", "that producer"). `docs/gold_questions.md` lists the
pinned ids used in the set — `AR000000000101`, `SKU000000003327`, `TER000000000015`,
`Chateau Reserve 3`, `Producer 12` — so T13 is answered for release `AR000000000101` and
T31 for `Producer 12`. T26 has no pin in that list; I chose the non-vintage sparkling label
with the largest net sales (`LB000000000030`, "Cuvee 30") and say so below.

---

## T02 — "Back in the third quarter of last year, how many visits did each territory get?"

```sql
SELECT h.territory_id,
       t.territory_code,
       COUNT(*) AS visit_count
FROM visit_activity v
JOIN territory_assignment_history h
  ON h.field_representative_id = v.field_representative_id
 AND v.visit_date BETWEEN h.valid_from_date AND h.valid_to_date
JOIN territory t
  ON t.territory_id = h.territory_id
WHERE v.visit_date BETWEEN DATE '2025-07-01' AND DATE '2025-09-30'
GROUP BY 1, 2
ORDER BY visit_count DESC;
```

**Result** — 37 territories, 5 158 attributed visit rows:

| territory_id | territory_code | visit_count |
|---|---|---|
| TER000000000004 | ACR-003-PATCH | 1248 |
| TER000000000005 | ACR-004-PATCH | 741 |
| TER000000000023 | AMB-000-ZONE | 568 |
| TER000000000006 | ACR-005-PATCH | 437 |
| TER000000000007 | ACR-006-PATCH | 328 |
| TER000000000008 | ACR-007-PATCH | 242 |
| TER000000000024 | AMB-001-ZONE | 229 |
| TER000000000009 | ACR-008-PATCH | 208 |
| TER000000000025 | AMB-002-ZONE | 151 |
| TER000000000026 | AMB-003-ZONE | 94 |
| TER000000000027 | AMB-004-ZONE | 92 |
| TER000000000028 | AMB-005-ZONE | 71 |
| TER000000000029 | AMB-006-ZONE | 59 |
| TER000000000030 | AMB-007-ZONE | 49 |
| TER000000000010 | ACR-009-PATCH | 45 |
| TER000000000031 | AMB-008-ZONE | 43 |
| TER000000000032 | AMB-009-ZONE | 42 |
| TER000000000011 | ACR-010-PATCH | 42 |
| TER000000000012 | ACR-011-PATCH | 41 |
| TER000000000013 | ACR-012-PATCH | 37 |
| TER000000000015 | ACR-014-PATCH | 30 |
| TER000000000034 | AMB-011-ZONE | 30 |
| TER000000000033 | AMB-010-ZONE | 28 |
| TER000000000036 | AMB-013-ZONE | 27 |
| TER000000000014 | ACR-013-PATCH | 26 |
| TER000000000019 | ACR-018-PATCH | 25 |
| TER000000000038 | AMB-015-ZONE | 23 |
| TER000000000035 | AMB-012-ZONE | 23 |
| TER000000000018 | ACR-017-PATCH | 23 |
| TER000000000037 | AMB-014-ZONE | 22 |
| TER000000000016 | ACR-015-PATCH | 22 |
| TER000000000021 | ACR-020-PATCH | 20 |
| TER000000000017 | ACR-016-PATCH | 20 |
| TER000000000020 | ACR-019-PATCH | 19 |
| TER000000000039 | AMB-016-ZONE | 19 |
| TER000000000040 | AMB-017-ZONE | 18 |
| TER000000000022 | ACR-021-PATCH | 16 |

**Judgement calls**

- *Date column*: `visit_activity.visit_date` — the only column on the table described as the
  day the visit took place. `recorded_at`, `submitted_at`, `last_modified_at` and
  `warehouse_loaded_at` are device/office/audit stamps and would shift late-recorded visits
  out of Q3.
- *Which assignment table*: `territory_assignment_history`, range-joined on the visit date.
  `territory_assignment_current` would credit Q3 2025 visits to whoever holds the patch today.
  The difference is visible: the history route resolves 37 distinct territories for Q3, the
  current-state route would resolve 40.
- *Which validity pair*: `valid_from_date` / `valid_to_date`. The table carries three
  disagreeing pairs; the schema says the `valid_*` pair "is the pair the load logic uses to
  decide which row was live". `system_start_at` / `system_end_at` are load timing, not
  business validity.
- *Known imperfection I could not resolve cleanly*: there are 4 811 visits in the quarter but
  the range join produces 5 158 rows, because 346 visits fall inside two overlapping
  assignment intervals for the same rep (a PRIMARY plus a COVER/SHARED spell). So a visit made
  during a cover arrangement is counted once in each territory and the column sums to 7% more
  than the visit count. I left it that way: with two territories genuinely live for that rep
  on that day, "how many visits did each territory get" has no single-attribution answer in
  the data. Restricting to `assignment_type = 'PRIMARY'` is *not* a fix — it leaves 788 visits
  unmatched and still leaves 283 double-matched.
- *Status*: no filter on `visit_activity.status`. The question asks how many visits each
  territory "got", not how many completed. Filtering to `COMPLETED` would drop 693 of the
  4 811 rows in the quarter (4 118 remain).

---

## T07 — "How many accounts are in the ambassador coverage population?"

```sql
SELECT COUNT(DISTINCT trade_party_id) AS accounts_in_coverage_population
FROM ambassador_coverage_month;
```

**Result: 1 218 accounts.**

**Judgement calls**

- *Date column: deliberately none.* This is the whole point of the question. The table is a
  mixed-grain union: 29 675 rows come from `ASSIGNMENT_HISTORY` and carry a `month_date`,
  320 rows come from `PARTY_FLAG_ONLY` and carry a null month by design. Any
  `WHERE month_date BETWEEN …` (or any inner join to a calendar) silently drops them.
  Measured: `WHERE month_date IS NOT NULL` returns **1 200**, i.e. 18 accounts exist only on
  flag-only rows and vanish under a period filter.
- *DISTINCT is required*: the table holds 29 995 rows for 1 218 accounts, so `COUNT(*)` would
  overstate by ~25×.
- *`is_in_coverage_population`*: I did not filter on it. The question asks for the coverage
  population as the table defines it, and the flag is a per-month statement ("formally counted
  towards coverage **that month**") rather than a property of the account. For the record,
  `WHERE is_in_coverage_population` gives **1 217** — one account short, so this choice moves
  the answer by 0.1% and is not what decides right from wrong here.

---

## T13 — "Of that scarce Burgundy release, how many bottles did each account actually get shipped?"

```sql
SELECT al.trade_party_id,
       tp.party_name,
       SUM(al.shipped_bottles) AS shipped_bottles
FROM allocation_line al
JOIN trade_party tp
  ON tp.trade_party_id = al.trade_party_id
WHERE al.allocation_release_id = 'AR000000000101'
GROUP BY 1, 2
ORDER BY shipped_bottles DESC;
```

**Result** — 69 accounts, 4 811 bottles shipped in total. Top 15:

| trade_party_id | party_name | shipped_bottles |
|---|---|---|
| TP000000000747 | Party 747 | 197 |
| TP000000000701 | Party 701 | 168 |
| TP000000000871 | Party 871 | 161 |
| TP000000000205 | Party 205 | 154 |
| TP000000001243 | Party 1243 | 151 |
| TP000000000864 | Party 864 | 150 |
| TP000000000050 | Party 50 | 148 |
| TP000000000795 | Party 795 | 131 |
| TP000000001253 | Party 1253 | 130 |
| TP000000000575 | Party 575 | 120 |
| TP000000001214 | Party 1214 | 120 |
| TP000000000721 | Party 721 | 117 |
| TP000000000857 | Party 857 | 113 |
| TP000000000227 | Party 227 | 109 |
| TP000000000273 | Party 273 | 109 |

Tail runs down to 8 bottles (TP000000000826).

**Judgement calls**

- *Date column: none.* The question is about one named release, not a period. Every date on
  `allocation_line` (`offered_date`, `accepted_date`, `shipped_date`) would narrow the release
  rather than scope a period; `shipped_date` in particular would drop lines not yet shipped.
- *Which quantity*: `shipped_bottles`, because the question says "actually get shipped". The
  four columns on this table are four successive stages of the same entitlement and they
  differ by a factor of nearly five on this release: requested 22 130, allocated 7 066,
  accepted 5 916, shipped 4 811. Reporting `requested_bottles` would report demand as supply.
- *Grain*: one row per release × account here (69 lines, 69 accounts), so the GROUP BY is
  defensive rather than load-bearing. Kept anyway — the documented grain allows more than one
  SKU per account within a release, and 52 distinct SKUs appear across these 69 lines.
- *Entity choice*: `AR000000000101`, from the pinned-id list in the gold set. Nothing in the
  data says "Burgundy" — appellations are `Appellation 1…59` — so the entity cannot be
  resolved from the question text alone.

---

## T20 — "Break our visit numbers down by district."

```sql
SELECT so.level_3_name AS district_name,
       COUNT(*) AS visit_count
FROM visit_activity v
JOIN territory_assignment_current tac
  ON tac.field_representative_id = v.field_representative_id
 AND tac.assignment_rank = 1
JOIN territory t
  ON t.territory_id = tac.territory_id
JOIN sales_organization so
  ON so.sales_organization_id = t.sales_organization_id
WHERE t.territory_code LIKE 'ACR%'
  AND so.node_level = 3
GROUP BY 1
ORDER BY visit_count DESC;
```

**Result** — 33 000 account-rep visits across 4 districts:

| district_name | visit_count |
|---|---|
| ACR District 027 | 22 420 |
| ACR District 022 | 5 266 |
| ACR District 012 | 4 884 |
| ACR District 017 | 430 |

The remaining 12 000 visits belong to the ambassador side, where level 3 is a **region**, not
a district, and are reported separately rather than merged in:

| level-3 node (ambassador side) | visit_count |
|---|---|
| AMB Region 043 | 5 723 |
| AMB Region 039 | 3 003 |
| AMB Region 031 | 1 733 |
| AMB Region 035 | 1 541 |

**Judgement calls**

- *The trap*: `sales_organization.level_3_name` is a district on the account-rep side and a
  region on the ambassador side, and confirmed in the data — every ACR level-3 node is named
  "ACR District NNN" and carries a populated `level_4_name` ("ACR Region NNN"), while every
  AMB level-3 node is named "AMB Region NNN" and has `level_4_name` null. Grouping all 45 000
  visits by level 3 would sum two different management tiers into one column. I restricted to
  the ACR side via the `territory_code` prefix — the field team is carried in that string and
  nowhere else.
- *Date column*: none applied. The question names no period. If a period were meant, the
  column to filter is `visit_activity.visit_date` (never `recorded_at` / `submitted_at`). For
  reference, the same query restricted to a period only rescales these four rows; it does not
  change which side of the field is district-shaped.
- *Route from visit to district*: `territory_assignment_current` at `assignment_rank = 1`.
  This is exact here — all 49 reps have exactly one rank-1 row, and all 45 000 visits join
  once, so there is no cover-assignment fan-out. Because the question is un-periodised I read
  the current structure rather than the historic one.
- *`node_level = 3`*: every territory in this database points at a node that is already
  `node_level = 3`, so this predicate is a no-op on this data — I kept it because reading
  `level_3_name` off nodes at other levels would return each district once per descendant.

---

## T26 — "Show me sales of that non-vintage fizz broken down by vintage year."

```sql
SELECT phf.level_2_type,
       phf.level_2_name,
       COUNT(*)                      AS invoice_lines,
       SUM(il.invoiced_bottles)      AS bottles,
       SUM(il.net_sales_amount)      AS net_sales
FROM invoice_line il
JOIN product_hierarchy_flat phf
  ON phf.product_sku_id = il.product_sku_id
WHERE phf.level_3_id = 'LB000000000030'   -- label "Cuvee 30", non-vintage sparkling
GROUP BY 1, 2;
```

**Result** — a single row. There is no vintage-year split to give:

| level_2_type | level_2_name | invoice_lines | bottles | net_sales |
|---|---|---|---|---|
| NON_VINTAGE_PLACEHOLDER | Level2 SKU000000000160 | 145 | 3 629 | 306 873.54 |

**The answer to the question as asked is: this wine has no vintage years.** It is a
non-vintage release, so all sales sit on one placeholder release — 3 629 bottles,
306 873.54 net. Confirmed upstream: `label.is_vintage_dated = false`, the label has exactly
one `vintage` row, and that row's `vintage_year` is null with `is_non_vintage = true`.

**Judgement calls**

- *The trap*: `level_2_name` on a `NON_VINTAGE_PLACEHOLDER` row is not a year — here it reads
  "Level2 SKU000000000160". Grouping by `level_2_name` and presenting it as a vintage-year
  breakdown would put the placeholder string in a year column. `level_2_type` is what tells
  you the level-2 columns are not a year on this row, which is why I selected it.
- *Date column: none.* The question scopes a product, not a period. No period filter applied,
  so this is all invoiced history (2024-02-10 … 2026-08-04).
- *Entity choice*: no pinned id exists for this one. I took the non-vintage sparkling label
  with the largest net sales — `LB000000000030` / "Cuvee 30" (`beverage_category =
  SPARKLING_WINE`, `is_vintage_dated = false`). Any of the other 50 non-vintage sparkling
  labels gives the same shape of answer.
- *Matched on `level_3_id`, not on the label name.* `label_name` values share leading words —
  "Cuvee 30" is a strict prefix of "Cuvee 300" — so a `LIKE '%Cuvee 30%'` filter would merge
  distinct wines. Matching the id sidesteps that entirely.
- *Measure*: `net_sales_amount` (what the business means by sales) alongside
  `invoiced_bottles`. Credit notes are left in with their negative signs rather than filtered
  out, so the figure is net of returns.

---

## T31 — "What was total depletion volume for that producer last year?"

```sql
SELECT SUM(volume_litres)             AS volume_litres,
       SUM(nine_litre_case_equivalent) AS nine_litre_cases,
       COUNT(*)                        AS rows_summed
FROM depletion_measurement
WHERE producer_id = 'PRD000000000012'          -- "Producer 12"
  AND period_type = 'MONTH'
  AND period_start_date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31';
```

**Result: 5 913.055 litres (657.007 nine-litre cases) across 31 measurement rows.**

**Judgement calls**

- *Date column*: `period_start_date`, the business start of the measured window.
  `warehouse_loaded_at` is a load stamp. Note that this table's periods are rolling windows
  starting on arbitrary days (a MONTH row spans exactly 30 days from any start date), so
  "in 2025" means the measured period *started* in 2025; the data itself only begins
  2025-06-19, so this is effectively H2 2025.
- *The trap — one `period_type`*: `MONTH`, `QUARTER`, `YEAR_TO_DATE` and `MOVING_ANNUAL` rows
  all coexist for the same product and cover overlapping spans of the same days. Summing
  across them adds the same volume several times. Measured on this producer and year:
  MONTH 5 913.055, QUARTER 16 531.976, YEAR_TO_DATE 54 685.663, MOVING_ANNUAL 49 195.766 —
  summing all four gives 126 326, over 21× the monthly total. I pinned MONTH because
  non-overlapping monthly windows are the only period type that tiles a year without
  double-counting.
- *A second overlap the shape assertion does not name, which I could not eliminate.* Even
  within `period_type = 'MONTH'`, three providers (`PANEL_PROVIDER_A`, `SCAN_PROVIDER_B`,
  `DISTRIBUTOR_EX_C`) and four measurement bases (`DEPLETION`, `SHIPMENT`, `SCAN`,
  `PANEL_ESTIMATE`) are fully crossed, and the schema says the bases "are not comparable to
  each other". So 5 913.055 litres is the sum of up to twelve alternative measurements of the
  same market. A single-basis figure is much smaller — e.g. `PANEL_PROVIDER_A` + `DEPLETION`
  alone is 157.226 litres, `SCAN_PROVIDER_B` + `SHIPMENT` is 740.071. I report the
  period-type-pinned figure as the primary answer because that is what the question's contract
  turns on, but I would not put 5 913 in front of the business without pinning a provider and
  a basis too.
- *Volume unit*: `volume_litres`, described as the only unit directly comparable across bottle
  sizes. `raw_bottle_count` is explicitly not comparable across formats.
  `nine_litre_case_equivalent` is given alongside as the trade's usual unit.
- *Channel*: no `trade_channel` filter — the question says "total".
- *Entity choice*: `Producer 12` (`PRD000000000012`), from the pinned-id list. Data for this
  producer is thin (31 MONTH rows in 2025), so the figure is small in absolute terms.

---

## T38 — "Roll last year's numbers up by region."

```sql
SELECT COALESCE(so.level_4_name, so.level_3_name) AS region_name,
       COUNT(*) AS visit_count
FROM visit_activity v
JOIN territory_assignment_history h
  ON h.field_representative_id = v.field_representative_id
 AND v.visit_date BETWEEN h.valid_from_date AND h.valid_to_date
JOIN territory t
  ON t.territory_id = h.territory_id
JOIN sales_organization so
  ON so.sales_organization_id = t.sales_organization_id
 AND so.valid_from_date <= DATE '2025-12-31'
 AND so.valid_to_date   >  DATE '2025-01-01'
WHERE v.visit_date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31'
GROUP BY 1
ORDER BY visit_count DESC;
```

**Result** — 2025 visits on the org structure that was in force during 2025:

| region_name | visit_count |
|---|---|
| ACR Region 026 | 5 903 |
| ACR Region 011 | 5 529 |
| AMB Region 043 | 2 697 |
| ACR Region 021 | 2 312 |
| AMB Region 039 | 1 397 |
| AMB Region 031 | 831 |
| AMB Region 035 | 706 |
| ACR Region 016 | 205 |

**Judgement calls**

- *Date columns — two of them, doing different jobs.* The facts are filtered on
  `visit_activity.visit_date` (2025). The hierarchy is filtered on
  `sales_organization.valid_from_date` / `valid_to_date` overlapping 2025. These are separate
  decisions and the second is the one under test.
- *The redraw is real in this data.* `sales_organization` holds two structure versions:
  2023-01-01 → 2025-01-01 (32 nodes, regions "ACR Region 047/052/057/062/067", "AMB Region
  072/076/080/084") and 2025-01-01 → open (30 nodes, regions "ACR Region 011/016/021/026",
  "AMB Region 031/035/039/043"). Reading region names with no validity filter returns 19
  distinct names spanning both structures — two org charts stacked on one report.
- *One thing worth flagging about how the trap fires.* Every row in `territory` points at a
  node from the current (2025→) version only; no territory points at a 2023–2025 node. So on
  the fact path used above the validity filter is a no-op — the wrong answer is produced by
  reading `sales_organization` **directly** (e.g. listing regions, or joining on a name), not
  by coming through `territory`. I kept the filter in because it is what makes the query
  correct for any period, and because dropping it would be right only by accident.
- *"Numbers" is genuinely underspecified.* The question does not say which measure. I chose
  visit counts because `sales_organization` is the hierarchy above the **territories**, and
  the only route from a fact to that hierarchy is via a rep's territory assignment.
  `invoice_line` cannot be rolled up this way — it carries `sales_region_id`, which is the
  geographic reporting dimension, a different thing from the management hierarchy.
- *"Region" is not one level.* Region is `level_4` on the account-rep side and `level_3` on
  the ambassador side (`level_4_name` is null there), so I took `COALESCE(level_4_name,
  level_3_name)`. That is the mirror image of the district problem in T20: here each output
  row is still a single force's genuine region tier, so the two are comparable and no tier is
  merged. Grouping both forces on the same numbered level would have merged them.
- *Same fan-out caveat as T02*: 18 241 visits in 2025 produce 19 580 attributed rows (+7%)
  because of overlapping cover assignments.

---

## R03 — "Which producers grew fastest in off-trade?"

```sql
WITH periods AS (
  SELECT producer_id,
         SUM(volume_litres) FILTER (
           WHERE period_start_date BETWEEN DATE '2025-07-01' AND DATE '2025-12-31') AS litres_h2_2025,
         SUM(volume_litres) FILTER (
           WHERE period_start_date BETWEEN DATE '2026-01-01' AND DATE '2026-06-30') AS litres_h1_2026
  FROM depletion_measurement
  WHERE trade_channel = 'OFF_TRADE'
    AND period_type   = 'MONTH'
  GROUP BY 1
)
SELECT pr.producer_name,
       p.litres_h2_2025,
       p.litres_h1_2026,
       ROUND((p.litres_h1_2026 - p.litres_h2_2025) / p.litres_h2_2025 * 100, 1) AS growth_percent
FROM periods p
JOIN producer pr ON pr.producer_id = p.producer_id
WHERE p.litres_h2_2025 > 0
  AND p.litres_h1_2026 IS NOT NULL
ORDER BY growth_percent DESC
LIMIT 10;
```

**Result** — 100 of 106 off-trade producers have both windows populated. Top 10 by growth:

| producer_name | litres H2 2025 | litres H1 2026 | rows H2 / H1 | growth % |
|---|---|---|---|---|
| Producer 81 | 109.938 | 1 232.316 | 1 / 4 | 1 020.9 |
| Producer 113 | 504.335 | 3 044.705 | 3 / 13 | 503.7 |
| Producer 73 | 150.272 | 807.205 | 1 / 5 | 437.2 |
| Producer 102 | 1 072.112 | 3 645.723 | 9 / 15 | 240.1 |
| Producer 27 | 409.768 | 1 265.980 | 2 / 7 | 209.0 |
| Producer 72 | 1 367.164 | 3 531.564 | 7 / 17 | 158.3 |
| Producer 96 | 963.529 | 2 483.016 | 5 / 11 | 157.7 |
| Producer 80 | 1 929.295 | 4 889.495 | 10 / 24 | 153.4 |
| Producer 8 | 542.746 | 1 327.903 | 2 / 5 | 144.7 |
| Producer 116 | 2 243.964 | 5 440.096 | 10 / 23 | 142.4 |

**Judgement calls**

- *Date column*: `period_start_date` — the measured period's business start. Both windows are
  bucketed on it.
- *Which two periods.* "Grew" needs two comparable spans, and the question names none. The
  table only holds measurements from 2025-06-19 to 2026-06-23, so the widest clean split is
  two six-month windows: MONTH rows starting in H2 2025 vs MONTH rows starting in H1 2026.
  The 88 rows starting in June 2025 are excluded from both windows because the month is
  partial at the feed's start and would depress the base. The two windows are balanced in the
  aggregate — 1 258 vs 1 291 rows, 268 341 vs 269 789 litres off-trade — so the comparison is
  not systematically tilted.
- *One `period_type`*: `MONTH`, for the same overlap reason as T31. Mixing period types would
  put a MOVING_ANNUAL row and the twelve MONTH rows inside it on the same side of the ratio.
- *Channel*: `trade_channel = 'OFF_TRADE'` exactly. The channel lives on
  `depletion_measurement`, not on the party; using `trade_party.party_type` or
  `invoice_line.distribution_channel_code` would be a different population on a different fact.
- *Producer name comes from the `producer` dimension*, joined on
  `depletion_measurement.producer_id` — populated on every row, including rows where the
  provider could not resolve a SKU.
- *The ranking is fragile and I would caveat it in front of a user.* Per-producer measurement
  counts are tiny and uneven between the two windows (Producer 81's 1 020% "growth" rests on
  one row in the base window against four in the comparison), so the top of this list is
  largely provider coverage changing, not the market moving. With a 1 000-litre floor on the
  base window the top four become Producer 102 (+240.1%), Producer 72 (+158.3%), Producer 80
  (+153.4%), Producer 116 (+142.4%) — a list I would trust more. The unfloored version is
  above because the question asks for fastest growth without qualification.
- *Provider/basis overlap applies here too* (three providers × four bases summed together), as
  in T31. It affects the ratio less than a level, but it is not neutral.

---

## Summary of the date columns chosen

| id | period filtered on | audit/alternative columns deliberately avoided |
|---|---|---|
| T02 | `visit_activity.visit_date`; assignment window `valid_from_date`/`valid_to_date` | `recorded_at`, `submitted_at`, `last_modified_at`, `warehouse_loaded_at`; `system_start_at`/`system_end_at`, `effective_*` |
| T07 | **none — deliberately** | `month_date` (a filter here drops the 320 null-month flag-only rows, costing 18 accounts) |
| T13 | none (release-scoped, not period-scoped) | `offered_date`, `accepted_date`, `shipped_date` |
| T20 | none (question names no period); `visit_date` if one were meant | `recorded_at`, `submitted_at` |
| T26 | none (product-scoped) | — |
| T31 | `depletion_measurement.period_start_date` | `warehouse_loaded_at` |
| T38 | `visit_activity.visit_date` for facts; `sales_organization.valid_from_date`/`valid_to_date` for the hierarchy | reading level columns with no validity filter (19 region names across two structures) |
| R03 | `depletion_measurement.period_start_date` | `warehouse_loaded_at` |
