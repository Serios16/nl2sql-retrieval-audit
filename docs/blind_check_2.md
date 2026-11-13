# Blind check 2

Independent ground truth established from `docs/schema.md` and `eval/blind_input.md` only.
Database: `db/wine.duckdb`. `python3 db/verify.py` reported **FINGERPRINT: PASS**
(recomputed `c0b047bd9ec78ff687ed50c2bc66a83b`, anchor 2026-07-24), 84/84 assertions passed,
NULL GUARD PASS.

## Standing period conventions

Today is **2026-07-27**. Unless a question says otherwise I read relative periods on the
ordinary calendar, which is also what `calendar_date` carries:

| phrase | resolved to |
|---|---|
| this quarter | 2026-Q3, 2026-07-01 .. 2026-09-30 |
| last quarter | 2026-Q2, 2026-04-01 .. 2026-06-30 |
| this month | 2026-07 |
| last month | 2026-06 |
| this year | 2026 |
| last year | 2025 (calendar year) |
| next quarter | 2026-Q4, 2026-10-01 .. 2026-12-31 |

I did **not** use `invoice_line.fiscal_year` / `fiscal_period` for any "last year" or
"quarter" question. Those columns follow the finance calendar, which the schema says
explicitly does not line up with calendar quarters; no question named finance periods.

## Two structural facts I checked once and rely on throughout

1. **No group visits exist in this data.** `visit_activity.is_parent_visit` is 0 on all
   45,000 rows and `parent_visit_activity_id` is null on all 45,000. The parent/child
   double-count hazard the schema warns about is therefore inert here, and counting
   `visit_activity` rows is safe. I checked this rather than assuming it.
2. **No representative ever changes field team.** Grouping
   `territory_assignment_history` by representative and counting distinct
   `substr(territory_code,1,3)` yields zero reps with more than one team. So using a rep's
   *current* territory prefix to establish ACR vs AMB is safe even for past periods. This
   materially de-risks T11 and T20.

---

## T01

**Question:** How many visits did each of our reps make last quarter, split out by the patch they cover?

**SQL**

```sql
select fr.field_representative_id, fr.full_name, t.territory_code, t.territory_name,
       count(*) as visits
from visit_activity va
join field_representative fr
  on fr.field_representative_id = va.field_representative_id
join territory_assignment_current tac
  on tac.field_representative_id = fr.field_representative_id
 and tac.assignment_rank = 1
 and tac.is_current
join territory t on t.territory_id = tac.territory_id
where va.visit_date between date '2026-04-01' and date '2026-06-30'
  and va.status = 'COMPLETED'
group by all
order by visits desc;
```

**Result** — 41 rows, 4,932 visits in total.

| rep | name | patch | visits |
|---|---|---|---|
| FR000000000001 | Rep 1 | ACR-000-PATCH | 1019 |
| FR000000000031 | Rep 31 | AMB-000-ZONE | 683 |
| FR000000000002 | Rep 2 | ACR-001-PATCH | 467 |
| FR000000000003 | Rep 3 | ACR-002-PATCH | 289 |
| FR000000000032 | Rep 32 | AMB-001-ZONE | 282 |
| … | | | |
| FR000000000021 | Rep 21 | ACR-020-PATCH | 15 |

**Judgement calls**

- *Which population is "our reps".* I did **not** restrict to the account-rep team. Both
  teams write into `visit_activity` and nothing in the question narrows it. The
  question set contains a separate question (T11) that explicitly says "the account-rep
  team", which is evidence that the unqualified "our reps" here means the whole field
  force. The split is 2,968 ACR / 1,964 AMB.
- *Which visits count as "made".* I took `status = 'COMPLETED'` only. The schema states
  plainly that only COMPLETED rows are visits that actually happened; PLANNED,
  IN_PROGRESS and CANCELLED are not visits a rep made. Dropping the status filter gives
  **5,710** instead of 4,932 — a 16% difference, so this choice is material and I am
  stating it rather than burying it.
- *How to attach a patch to a visit — the significant one.* `visit_activity` carries no
  territory column at all. The territory has to come from the rep. 13 of the 49 reps hold
  **two** current assignments (49 rank-1 PRIMARY rows plus 13 rank-2 COVER rows), so
  joining `territory_assignment_current` unrestricted duplicates every visit those 13 reps
  made. That inflates the total from 4,932 to **7,648**, a 55% overstatement, and it looks
  entirely plausible on the page. I filtered `assignment_rank = 1`, which the schema
  identifies as the person's main current assignment.
- *Is "split out by the patch they cover" actually a genuine split?* Strictly it cannot
  be. There is no way to attribute an individual visit to one of a dual-assigned rep's two
  patches, because the fact row does not record a territory. So "split out by patch" can
  only mean "labelled with the rep's patch", which is what rank 1 gives. I want to be
  explicit that this is a limitation of the data, not a choice I made freely.
- *Tense.* "the patch they cover" is present tense, so I used the *current* assignment
  table rather than reconstructing who covered what during Q2. Had the question said "the
  patch they covered", `territory_assignment_history` would be the right source and the
  answer would differ.
- *Reps with no visits.* Excluded — 41 of 49 reps have Q2 visits. The question asks how
  many visits reps made, not for a roster. T08 is the question that explicitly demands
  zero rows, which supports not forcing them here.

**Confidence:** medium. The rank-1 decision and the COMPLETED decision are both defensible
and both change the number. I am confident there is no fan-out in what I produced.

---

## T02

**Question:** Back in the third quarter of last year, how many visits did each territory get?

**SQL**

```sql
select t.territory_id, t.territory_code, t.territory_name, count(*) as visits
from visit_activity va
join account_territory_history ath
  on ath.trade_party_id = va.trade_party_id
 and va.visit_date >= ath.valid_from_date
 and va.visit_date <  ath.valid_to_date
join territory t on t.territory_id = ath.territory_id
where va.visit_date between date '2025-07-01' and date '2025-09-30'
  and va.status = 'COMPLETED'
group by all
order by visits desc;
```

**Result** — 40 rows, 4,116 visits in total.

| territory | code | visits |
|---|---|---|
| TER000000000037 | AMB-014-ZONE | 726 |
| TER000000000024 | AMB-001-ZONE | 373 |
| TER000000000039 | AMB-016-ZONE | 302 |
| TER000000000018 | ACR-017-PATCH | 296 |
| TER000000000031 | AMB-008-ZONE | 203 |
| … | | |
| TER000000000008 | ACR-007-PATCH | 29 |

4,116 is exactly the count of COMPLETED visits in Q3 2025, so the join neither loses nor
duplicates a single visit. I verified that separately.

**Judgement calls**

- *Whose territory — the account's or the rep's?* This is the central ambiguity and it has
  two fully defensible answers. A visit could be credited to the territory the **account**
  sat in (via `account_territory_history`) or to the territory the **representative** held
  (via `territory_assignment_history`). I chose the account side. "How many visits did
  each territory *get*" is receiving language, and a territory is fundamentally a set of
  accounts; crediting to the rep's patch would credit visits to a patch the visited account
  need not belong to. I am flagging this rather than resolving it silently, because the
  rep-side reading is not wrong, merely different.
- *Point-in-time, not today.* The question says "back in", so the territory must be the one
  in force **on the visit's own date**, not today's. I joined on the visit date against
  each row's validity interval. Using today's picture instead
  (`account_territory_daily` at its latest snapshot) still totals 4,116 but distributes it
  across territories differently — same grand total, wrong per-territory numbers, which is
  exactly the sort of error that survives review.
- *`is_current_version` must not be used here.* This looks like the obvious filter and it
  is a trap. All 1,280 current-version rows are open-ended (`valid_to_date` = 9999-12-31)
  and were opened at various later dates, so filtering on `is_current_version` and then
  bracketing Q3 2025 returns only 391 accounts — it silently drops two thirds of the book.
  The correct predicate is the validity interval alone.
- *Half-open interval.* Intervals abut: one row's `valid_to_date` equals the next row's
  `valid_from_date`. Using `valid_from <= d and valid_to >= d` double-counts on boundary
  days — I measured 5 accounts affected on a sample date. I used `>= from and < to`, which
  gives exactly one row per account per day for all 1,280 accounts.
- *COMPLETED only*, on the same reasoning as T01.

**Confidence:** medium-high on the mechanics (the total conserves perfectly), medium on the
account-side-vs-rep-side reading.

---

## T03

**Question:** Which territory does each account sit in this month?

**SQL**

```sql
select d.trade_party_id, tp.party_name,
       t.territory_id, t.territory_code, t.territory_name
from account_territory_daily d
join trade_party tp on tp.trade_party_id = d.trade_party_id
join territory t on t.territory_id = d.territory_id
where d.snapshot_date = (select max(snapshot_date) from account_territory_daily)
order by d.trade_party_id;
```

**Result** — 1,280 rows, exactly one per account. Latest snapshot is **2026-07-23**.

| account | name | territory | code |
|---|---|---|---|
| TP000000000001 | Party 1 | TER000000000004 | ACR-003-PATCH |
| TP000000000002 | Party 2 | TER000000000024 | AMB-001-ZONE |
| TP000000000003 | Party 3 | TER000000000018 | ACR-017-PATCH |
| TP000000000004 | Party 4 | TER000000000039 | AMB-016-ZONE |
| TP000000000005 | Party 5 | TER000000000039 | AMB-016-ZONE |

**Judgement calls**

- *Which of the two territory tables.* The decisive one. Both
  `account_territory_daily` and `account_territory_history` can answer "which territory is
  this account in", and they disagree. I counted the disagreement: **220 of 1,280 accounts
  (17%)** have a different territory in the daily snapshot than on the history table's
  current-version row. The schema resolves it: the history feed runs weekly and lands about
  eight days behind, so it is explicitly not reliable for the current period, while the
  daily feed is one to two days behind. For "this month" the daily snapshot is the right
  source. Using the history table would silently misplace a sixth of the book.
- *Which snapshot day.* `account_territory_daily` holds one set of rows per day and I took
  the newest, 2026-07-23. That is four days stale relative to today, which is the expected
  one-to-two-day lag plus the anchor date. An alternative reading of "this month" would be
  "the territory as at the start of July" or "every daily row in July"; the latter would
  return one row per account per day and is plainly not what is wanted. I took the single
  most recent picture.
- *What counts as an account.* I did not filter. The snapshot covers 1,280 parties: 700
  on-trade venues, 500 off-trade outlets and 80 wholesalers. It contains no INDIVIDUAL
  rows, so the "are individuals accounts?" question that bites on T17 does not arise here —
  the table has already made that decision.

**Confidence:** high.

---

## T04

**Question:** How many visits did we pour a red wine on last quarter?

**SQL**

```sql
select count(distinct va.visit_activity_id) as visits_with_red_poured
from visit_activity va
join visit_product_line vpl on vpl.visit_activity_id = va.visit_activity_id
join product_sku ps on ps.product_sku_id = vpl.product_sku_id
join vintage v on v.vintage_id = ps.vintage_id
join label l on l.label_id = v.label_id
where va.visit_date between date '2026-04-01' and date '2026-06-30'
  and va.status = 'COMPLETED'
  and vpl.was_poured
  and l.colour = 'RED';
```

**Result** — **2,330** visits.

**Judgement calls**

- *Count visits, not lines.* The question asks how many **visits**, and
  `visit_product_line` is one row per wine shown. The matching line count is **3,587** —
  54% higher and the number you get by writing the obvious `count(*)`. `count(distinct
  visit_activity_id)` is required.
- *"Poured" is narrower than "shown".* `was_poured` distinguishes a bottle actually opened
  from one only discussed. The question says "pour", so I filtered on it. Counting every
  visit where a red was merely *shown* gives **3,103** — a 33% overstatement. This is the
  second material choice on this question.
- *Colour comes from the label, and the route to it runs through the release.* The chain is
  `visit_product_line → product_sku → vintage → label`. I joined on surrogate keys
  throughout and never touched `vintage_year`. That matters: filtering or joining on the
  year would drop every non-vintage release, and 508 of 900 labels here are non-vintage.
  Reds happen to be overwhelmingly vintage-dated, but the habit is what protects the
  answer.
- *Status filter turned out not to matter.* I applied `status = 'COMPLETED'` for
  consistency with T01, then checked: dropping it still gives 2,330. Every visit with a
  poured red line is already COMPLETED. Worth stating because it means this particular
  ambiguity carries no cost here.
- *`bottles_opened` ignored.* There is a quantity column on the line, but the question asks
  how many visits, not how many bottles. I did not use it.

**Confidence:** high.

---

## T05

**Question:** What were our total sales to the on-trade last quarter?

**SQL**

```sql
select sum(net_sales_amount) as net_sales_on_trade
from invoice_line
where invoice_date between date '2026-04-01' and date '2026-06-30'
  and distribution_channel_code = 'ON_TRADE';
```

**Result** — **4,476,954.56 EUR** across 3,322 invoice lines.

**Judgement calls**

- *What defines "the on-trade" — and this one I cannot resolve confidently.* There are two
  columns that both legitimately mean on-trade and they are close to statistically
  independent in this data:
  - `invoice_line.distribution_channel_code = 'ON_TRADE'` — finance's own channel
    classification, sitting directly on the revenue row. Gives **4,476,954.56**.
  - the buyer's `trade_party.party_type = 'ON_TRADE_VENUE'` — what the account actually
    *is*. Gives **20,562,264.09**.

  That is a **4.6× gap**. I cross-tabulated the two and they barely relate: of 90,000
  invoice lines, on-trade venues are spread almost evenly across all five finance channel
  codes (roughly 17,000 lines each), and each finance channel code carries a similar total.
  I chose `distribution_channel_code` because it is the schema's explicit channel column,
  it lives on the fact row being summed, and its permitted values are exactly the channel
  vocabulary the question uses. But a business user asking "sales to the on-trade" may well
  mean "sales to restaurants and bars", which is the party-type reading. **This question is
  under-specified and the two readings differ by more than four times.** I am recording
  both rather than picking one and moving on.
- *Which of the revenue columns.* `invoice_line` carries gross, net, direct-channel-only
  and reporting-currency restatements, all of which someone in the business calls sales. I
  took `net_sales_amount`, which the schema names as what the business normally means by
  sales. Gross on the same filter is **5,845,796.82** (+31%).
- *Credit notes.* Included. They carry genuinely negative values here (min
  net_sales_amount −66,857.57), so including them nets revenue down correctly. Excluding
  them gives **4,694,616.47**, overstating by 4.9%. The schema warns about this directly.
- *Which date.* `invoice_date` — the schema says finance recognises revenue on it. The row
  also carries `document_date`, `posting_date`, `due_date` and `paid_date`; `posting_date`
  drives the *finance* period, but the question asks for a calendar quarter, so
  `invoice_date` is the consistent choice.
- *Currency.* A non-issue in this data: every one of the 90,000 rows is EUR transaction and
  EUR reporting, so `net_sales_amount` and `net_sales_amount_reporting_currency` agree
  exactly. I checked rather than assumed.
- *No `order_reason_code` filter.* Returns, breakages and samples are left in. The question
  says total sales; restricting to NORMAL_SALE would be a narrower question than the one
  asked.

**Confidence:** low — not on the arithmetic, which is solid, but on the channel definition.
The two readings are 4.6× apart and I do not think the question text distinguishes them.

---

## T06

**Question:** Give me each rep's year-to-date bottles across the accounts they are working this quarter.

**SQL**

```sql
with plan_accounts as (
  select distinct atp.field_representative_id, atp.trade_party_id
  from account_target_plan atp
  join quarterly_target_plan q
    on q.quarterly_target_plan_id = atp.quarterly_target_plan_id
  where q.plan_quarter_code = '2026-Q3'
    and q.status <> 'SUPERSEDED'
)
select pa.field_representative_id, fr.full_name,
       count(distinct pa.trade_party_id) as accounts,
       sum(app.bottles_year_to_date)     as ytd_bottles
from plan_accounts pa
join field_representative fr
  on fr.field_representative_id = pa.field_representative_id
left join account_product_performance app
  on app.trade_party_id = pa.trade_party_id
group by 1, 2
order by ytd_bottles desc;
```

**Result** — 30 rows, 25 accounts each.

| rep | name | accounts | ytd bottles |
|---|---|---|---|
| FR000000000016 | Rep 16 | 25 | 771,067 |
| FR000000000019 | Rep 19 | 25 | 651,198 |
| FR000000000006 | Rep 6 | 25 | 633,145 |
| FR000000000030 | Rep 30 | 25 | 623,035 |
| FR000000000022 | Rep 22 | 25 | 574,728 |
| … | | | |
| FR000000000025 | Rep 25 | 25 | 206,342 |

**Judgement calls**

- *"The accounts they are working this quarter" is the plan population, not the visited
  population.* `account_target_plan` is the table that says which accounts a quarterly
  quota covers, and the schema is explicit that this is a different question from whether
  anyone visited them. I used the plan. Deriving the account list from actual Q3 visits
  instead would answer a different question and would drop every targeted account nobody
  has reached yet.
- *Where "year-to-date bottles" comes from.* I used the stored
  `account_product_performance.bottles_year_to_date`, which is the column that carries that
  exact meaning and is described as bottles taken since the start of the **calendar** year
  (not the finance year). The alternative is recomputing YTD from `invoice_line`. These are
  different sources for overlapping revenue and will not agree; the schema lists that
  overlap as a known hazard. I went with the stored column because the question uses its
  vocabulary.
- *Grain of the sum.* `account_product_performance` is one row per account **× label**, so
  summing over an account rolls up all its labels — that is the intended roll-up, not a
  fan-out. But note the rep→account join can legitimately repeat an account: 30 reps × 25
  accounts = 750 plan rows covering only **565 distinct accounts**, so some accounts are
  worked by more than one rep. Per rep the number is right; **these 30 figures must not be
  added together** to get a company total, because shared accounts would be counted twice.
  I am flagging that because the temptation to total the column is obvious.
- *Superseded plans.* I excluded `status = 'SUPERSEDED'` to avoid an account appearing
  twice for one rep. I then checked, and for 2026-Q3 all 750 `account_target_plan` rows
  hang off ACTIVE headers — the superseded headers have no account children. So the filter
  is a no-op here, but it is the correct defensive filter and would matter for other
  quarters.
- *Left join deliberate.* An account in the plan with no performance rows should still
  count towards the rep's account count rather than vanish. In the event every plan account
  has performance rows.
- *"Rep" here is necessarily the account-rep team*, because `account_target_plan` hangs off
  `quarterly_target_plan`, and the schema states brand ambassadors never appear on that
  table. So the 30 rows are all ACR, and that follows from the data model rather than from
  a choice of mine.

**Confidence:** medium-high. The population logic is solid; the residual risk is the
stored-column-vs-recomputed choice for YTD bottles.

---

## T07

**Question:** How many accounts are in the ambassador coverage population?

**SQL**

```sql
select count(distinct trade_party_id) as accounts_in_coverage_population
from ambassador_coverage_month
where is_in_coverage_population;
```

**Result** — **1,215** accounts.

**Judgement calls**

- *The question names no period, so I did not impose one.* That is the whole difficulty.
  `ambassador_coverage_month` is month-grained and spans 2023-01 to 2026-07, so "are in the
  population" could mean ever, or now. Reading it literally — no period given, so no period
  filter — gives 1,215 distinct accounts ever flagged into coverage. The alternatives I
  measured:

  | reading | accounts |
  |---|---|
  | ever flagged into coverage (**chosen**) | 1,215 |
  | latest month (2026-07) only | 562 |
  | latest month **plus** the null-month rows | 704 |
  | every account appearing on the table at all, flag ignored | 1,220 |

- *The month filter is actively dangerous here, which is why I avoided it.* The table is a
  union of three sources, and one of them — 320 rows sourced from the party flag alone —
  carries **no month at all** (`month_date` is null, by design, and confirmed: 320 rows,
  zero non-null months). Any `month_date = ...` predicate silently discards all 320. That
  is the difference between 562 and 704 above: a naive "current month" answer loses 142
  accounts and looks perfectly reasonable.
- *`is_in_coverage_population` is the right flag and it does bite.* 23,798 rows are true and
  5,987 false; dropping the filter changes the answer from 1,215 to 1,220. Small here, but
  the column exists precisely to make this distinction and the question uses its wording.
- *Distinct accounts, not rows.* The table repeats each account once per month covered —
  29,785 rows for 1,220 accounts, roughly 24 rows per account. `count(*)` would be off by a
  factor of 24.
- *I did not restrict to accounts with a non-null territory or ambassador.* The
  party-flag-only rows have both null; excluding them would be the same error as the month
  filter by another route.

**Confidence:** medium. The mechanics are certain; the period reading is genuinely
open and the two main readings differ by more than 2×. If the intended reading is
"currently", the answer is 704, not 1,215.

---

## T08

**Question:** Give me every rep's recorded activity this quarter — I want all of them, including anyone who's done nothing.

**SQL**

```sql
with plan as (
  select distinct field_representative_id
  from quarterly_target_plan
  where plan_quarter_code = '2026-Q3'
    and status <> 'SUPERSEDED'
),
act as (
  select field_representative_id,
         sum(visit_count)            as visit_count,
         sum(completed_visit_count)  as completed_visits,
         count(distinct trade_party_id) as accounts,
         sum(ordered_bottles)        as ordered_bottles,
         sum(invoiced_bottles)       as invoiced_bottles,
         sum(net_sales_amount)       as net_sales
  from rep_quarter_summary
  where plan_quarter_code = '2026-Q3'
  group by 1
)
select p.field_representative_id, fr.full_name,
       coalesce(a.visit_count, 0)       as visit_count,
       coalesce(a.completed_visits, 0)  as completed_visits,
       coalesce(a.accounts, 0)          as accounts,
       coalesce(a.ordered_bottles, 0)   as ordered_bottles,
       coalesce(a.invoiced_bottles, 0)  as invoiced_bottles,
       coalesce(a.net_sales, 0)         as net_sales
from plan p
join field_representative fr using (field_representative_id)
left join act a on a.field_representative_id = p.field_representative_id
order by visit_count desc;
```

**Result** — 30 rows. 22 reps have activity, **8 have none** (Rep 23, 24, 25, 26, 27, 28,
29, 30 — all zeros across every measure).

| rep | name | visits | completed | accounts | ordered | invoiced | net sales |
|---|---|---|---|---|---|---|---|
| FR000000000002 | Rep 2 | 217 | | | 10,319 | 12,600 | 536,033.81 |
| FR000000000008 | Rep 8 | 208 | | | 12,464 | 12,961 | 482,005.79 |
| FR000000000022 | Rep 22 | 202 | | | 12,230 | 11,757 | 504,660.10 |
| … | | | | | | | |
| FR000000000023–30 | Rep 23–30 | 0 | 0 | 0 | 0 | 0 | 0.00 |

**Judgement calls**

- *The whole question is the driving-table choice, and the question flags it itself.*
  "Including anyone who's done nothing" is an instruction to drive from the population that
  has a quota, not from the population that recorded something. `rep_quarter_summary`
  contains only reps who recorded activity — 22 distinct reps for 2026-Q3.
  `quarterly_target_plan` carries every rep with a quota — 30. Driving from the summary
  table alone answers the question with 22 rows and looks tidier and complete, which is
  what makes it wrong. The LEFT JOIN is mandatory and the `coalesce` to 0 is what turns
  "no row" into the "did nothing" the question asked for.
- *Which reps constitute "every rep".* I used the 30 with a 2026-Q3 quota, not all 49
  filled field posts. `rep_quarter_summary` is explicitly account-rep activity and
  `quarterly_target_plan` explicitly excludes brand ambassadors, so the natural population
  for this table pair is the 30 quota-holding account reps. Reading "every rep" as all 49
  field staff would add 19 ambassadors who could never appear on either table and would be
  zero by construction, which would be misleading rather than informative.
- *Superseded plan headers.* 2026-Q3 has 30 ACTIVE headers over 30 distinct reps plus 24
  SUPERSEDED headers over 18 reps. Without `status <> 'SUPERSEDED'` and the `distinct`,
  those 18 reps would appear more than once. I applied both. The rep population is 30
  either way, but the row count would not have been.
- *`visit_count` vs `completed_visit_count`.* I returned both rather than choosing.
  `visit_count` includes cancelled visits; `completed_visit_count` excludes those still
  planned and those cancelled. "Recorded activity" is vague enough that both belong on a
  report answering this.
- *Grain and aggregation.* `rep_quarter_summary` is one row per rep × territory × quarter ×
  month × account × channel — 881 rows for 22 reps in this quarter. It must be aggregated
  to rep level before it means anything per rep. I also used `count(distinct
  trade_party_id)` rather than summing `distinct_account_count`, which is always 1 at this
  grain and would therefore just recount the rows.

**Confidence:** high.

---

## T09

**Question:** How many bottles of our spirits did we sell last year?

**SQL**

```sql
select sum(il.invoiced_bottles) as spirit_bottles_2025
from invoice_line il
join product_sku ps on ps.product_sku_id = il.product_sku_id
join vintage    v  on v.vintage_id      = ps.vintage_id
join label      l  on l.label_id        = v.label_id
join portfolio  p  on p.portfolio_id    = l.portfolio_id
where p.beverage_category = 'SPIRIT'
  and il.invoice_date between date '2025-01-01' and date '2025-12-31';
```

**Result** — **171,682** bottles across 7,512 invoice lines.

**Judgement calls**

- *What identifies a spirit.* `portfolio.beverage_category = 'SPIRIT'`. The tempting
  alternative is `label.colour = 'NOT_APPLICABLE'`, which the schema says marks spirits —
  but colour is not a category, and NOT_APPLICABLE also sweeps in vermouth. The categories
  present are STILL_WINE, SPARKLING_WINE, FORTIFIED_WINE, SPIRIT and VERMOUTH, so the
  business genuinely treats vermouth as its own thing. Including vermouth would give
  **294,874** — 72% higher. I read "spirits" as the SPIRIT category strictly, and I am
  noting that a business user might well mean spirits-and-vermouth.
- *"Sell" means invoiced.* `invoice_line.invoiced_bottles` is the volume finance stands
  behind. `order_line.ordered_bottles` and `dispatched_bottles` are alternative and
  different measures of the same trade; the schema calls out this overlap as a source of
  order-of-magnitude errors. Invoiced is the sales figure.
- *Credit notes included.* They carry negative `invoiced_bottles` (min −1,320), so
  including them nets returns out of the volume, which is what "how many did we sell"
  means. Excluding them gives **181,635**, overstating by 5.8%.
- *The product join runs on surrogate keys, never on the year.* This is the specific hazard
  for a spirits question: the schema states most spirits are not vintage-dated and their
  `vintage.vintage_year` is null by design. Any join or filter that touches `vintage_year`
  would silently delete most of the answer. Going
  `product_sku → vintage → label → portfolio` on ids alone is immune to that.
- *Date column.* `invoice_date`, per T05.
- *No `order_reason_code` or channel filter.* Samples and breakages are left in, as the
  question asks for total bottles sold without qualification.

**Confidence:** high on the mechanics; medium on whether "spirits" is meant to include
vermouth.

---

## T10

**Question:** How many selling days did we have last quarter?

**SQL**

```sql
select count(*) as selling_days
from calendar_date
where calendar_date between date '2026-04-01' and date '2026-06-30'
  and is_trading_day;
```

**Result** — **77** days.

**Judgement calls**

- *"Selling days" maps to `is_trading_day`, not `is_working_day`, and the two differ
  sharply.* The calendar deliberately carries both notions and the schema spells out the
  distinction: `is_working_day` is when **our** office and warehouse operate,
  `is_trading_day` is when **customers** are open and visitable. Selling happens when there
  is someone to sell to, so trading days is the reading I took. The quarter has 91 calendar
  days, **77** trading days and **64** working days — a 20% gap between the two candidate
  answers, and picking the wrong one is entirely invisible in the output.
- *Public holidays.* I checked whether trading days needed holiday exclusion on top:
  filtering out `is_public_holiday_home_market` leaves the count at 77 unchanged, so no
  Q2 2026 trading day is flagged as a home-market holiday. The choice carries no cost here,
  but I verified rather than assumed.
- *I used the calendar table, not `quarterly_target_plan.total_days_in_quarter`.* That
  stored column also purports to hold trading days in the quarter, but it is a per-rep
  stored value on a plan sheet and the schema warns that the adjacent `days_remaining` is
  stale between refreshes. The calendar is the authority.
- *Genuine residual ambiguity.* If "selling days" means days **our** sales operation could
  raise and ship an order — a warehouse-side reading — then 64 is correct. I do not think
  the phrase settles it, but customer-open is the more natural reading of *selling*.

**Confidence:** medium. The number is certain; which of 77 and 64 the question wants is not.

---

## T11

**Question:** How many visits did the account-rep team make last quarter?

**SQL**

```sql
select count(*) as acr_team_visits
from visit_activity va
join territory_assignment_current tac
  on tac.field_representative_id = va.field_representative_id
 and tac.assignment_rank = 1
 and tac.is_current
join territory t on t.territory_id = tac.territory_id
where va.visit_date between date '2026-04-01' and date '2026-06-30'
  and va.status = 'COMPLETED'
  and t.territory_code like 'ACR-%';
```

**Result** — **2,968** visits.

**Judgement calls**

- *Team membership is encoded in a string, not a column.* This is the point of the
  question. No fact table records the field team, and `field_representative` deliberately
  does not either — the schema says so outright. The team lives in the first segment of
  `territory.territory_code` (ACR / AMB) and, redundantly, in the second segment of
  `position_code`. I used the territory code prefix. Failing to split at all and counting
  every visit in the quarter gives **4,932**, merging the two teams and overstating the
  account-rep figure by 66%. The AMB half is 1,964, and 2,968 + 1,964 = 4,932 exactly, so
  the split is clean and exhaustive.
- *Current assignment is safe for a past quarter here — checked, not assumed.* Using
  today's assignment to classify a rep's Q2 activity would be wrong if anyone had changed
  team. I tested it: grouping the full `territory_assignment_history` by representative and
  counting distinct team prefixes returns **zero** reps who ever held territories on both
  teams. Team membership is stable in this data, so the current-assignment shortcut is
  sound. Had that check failed I would have had to resolve the team as at each visit date
  through the history table.
- *`assignment_rank = 1` again.* Same fan-out hazard as T01. Without it the 13 dual-assigned
  reps have their visits counted once per assignment.
- *COMPLETED only*, same reasoning as T01. All statuses gives **3,443** for ACR (+16%).
- *"Visits the team made" is counted from the fact table, not from the quota sheet.*
  `quarterly_target_plan.team_visit_count_earned` also claims to be team visits made, but
  it is a stored plan measure on a quota sheet, is scoped to that plan's territory, and
  "team" there means the quota team rather than the whole account-rep force. Counting the
  actual visit rows is the honest answer to the question asked.

**Confidence:** medium-high. Only the COMPLETED choice is really open.

---

## T12

**Question:** What did our wines sell through for in the trade last year, on the panel provider's depletion figures?

**SQL**

```sql
select sum(retail_value_local)      as retail_value,
       sum(wholesale_value_local)   as wholesale_value,
       sum(supplier_value_local)    as supplier_value,
       sum(volume_litres)           as litres
from depletion_measurement
where data_source_name  = 'PANEL_PROVIDER_A'
  and measurement_basis = 'DEPLETION'
  and period_type       = 'MONTH'
  and period_start_date between date '2025-01-01' and date '2025-12-31';
```

**Result** — 5,232 rows used.

| basis | 2025 value (EUR) |
|---|---|
| **retail value (chosen)** | **32,559,745.36** |
| wholesale value | 19,145,367.53 |
| supplier value | 11,595,658.92 |

Volume behind it: 1,450,071.500 litres / 161,119.063 nine-litre cases.

**Judgement calls**

- *Provider and basis are both pinned by the question, and both filters are essential.*
  "The panel provider" is `data_source_name = 'PANEL_PROVIDER_A'` (the others are
  DISTRIBUTOR_EX_C and SCAN_PROVIDER_B). "Depletion figures" is
  `measurement_basis = 'DEPLETION'` — the schema states the four bases are not comparable
  to each other, so mixing them is not an option. Both filters are named in the question,
  so neither is really my judgement; omitting either would be a straightforward error.
- *`period_type` must be pinned to exactly one value, and the question does not say which.*
  This is the trap that would do the most damage. All four period types coexist and cover
  overlapping spans of the same days. I measured 2025 under PANEL_PROVIDER_A / DEPLETION:
  MONTH sums to 1,450,072 litres, QUARTER to 1,451,009, YEAR_TO_DATE to 1,452,833 — three
  restatements of the same underlying trade, agreeing to within 0.2%. Summing across period
  types instead of picking one would roughly **triple** the answer. I chose MONTH because I
  verified it tiles 2025 exactly: twelve non-overlapping periods, 436 rows each, no gaps.
- *Which of the value columns — the ambiguity I cannot close.* The table carries three price
  bases × two currencies. "Sold through **for**" is price language, which points at the
  price the market actually paid, so I took **retail** value. But supplier value is what the
  trade flowing through is worth to us, and wholesale value sits between. The spread is
  **2.8×** from supplier to retail. The question does not say which level, and I do not
  think it can be inferred. Recording all three.
- *Currency is a non-issue.* All 40,548 rows are EUR local and EUR reporting, so
  `retail_value_local` and `retail_value_reporting` agree. Checked.
- *"In the trade" — I read as the whole market and applied no channel filter.* The table
  splits ON_TRADE and OFF_TRADE (20,274 rows each). "The trade" is the market as a whole
  rather than one side of it; had the question said "in the on-trade" I would have filtered.
  Note R03 later does name a channel explicitly, which supports reading an unqualified
  "the trade" as both.
- *"Our wines" — no product filter.* A wine and spirits distributor calls its whole book
  "our wines". Restricting to STILL_WINE and SPARKLING_WINE would be a narrower question
  than the one asked, and would exclude the spirits and vermouths the company also sells.
- *Period predicate on `period_start_date` only.* The provider's month periods end on
  irregular days (2025-12-30 for December, 2025-03-02 for February), so bracketing on
  `period_end_date <= 2025-12-31` as well is fragile. Anchoring on the start date captures
  exactly the twelve 2025 months.

**Confidence:** medium. Provider, basis and period-type handling I am confident about; the
choice of value column is a coin-flip between three answers spanning 2.8×.

---

## T13

**Question:** Of the Release 101 allocation, how many bottles did each account actually get shipped?

**SQL**

```sql
select al.trade_party_id, tp.party_name, al.shipped_bottles
from allocation_line al
join allocation_release ar
  on ar.allocation_release_id = al.allocation_release_id
join trade_party tp on tp.trade_party_id = al.trade_party_id
where ar.release_name = 'Release 101'
order by al.shipped_bottles desc;
```

**Result** — **69 rows**, one per account, **4,758** bottles shipped in total.

| account | name | shipped |
|---|---|---|
| TP000000000793 | Party 793 | 170 |
| TP000000000059 | Party 59 | 161 |
| TP000000000747 | Party 747 | 157 |
| TP000000000861 | Party 861 | 155 |
| TP000000000718 | Party 718 | 145 |
| … | | |
| TP000000000438 | Party 438 | 9 |

**Judgement calls**

- *"Actually got shipped" is unambiguous and picks one of four columns.* `allocation_line`
  holds four successive stages of the same entitlement and the schema says all four differ
  on almost every row. For this release: requested 22,208, allocated 8,197, accepted 7,340,
  **shipped 4,758**. The word "actually" plus "shipped" pins `shipped_bottles` exactly. The
  requested figure is **4.7×** the shipped figure, so a wrong column here is a large and
  very plausible-looking error. This is the rare case where the question closes the
  ambiguity itself rather than leaving it to me.
- *Exact name match, not a prefix match — and this one is a real trap.* I used
  `= 'Release 101'`. `like 'Release 101%'` happens to be safe here (I checked: only one
  release matches), but the pattern is dangerous in this database generally, because label
  and producer names are deliberately built so that one is a strict prefix of another —
  'Producer 12' vs 'Producer 120', 'Cuvee 15' vs 'Cuvee 150'…'Cuvee 159'. I used equality
  as a matter of course rather than relying on the coincidence.
- *No aggregation was actually needed.* The grain of `allocation_line` is one row per
  release × account, and I confirmed 69 rows over 69 distinct accounts for this release, so
  there is no double-counting to guard against. I wrote it without a `group by` on that
  basis; a `sum ... group by account` returns the same 69 rows.
- *No status filter on the release.* The question names the release directly, so filtering
  `allocation_release.status` would be second-guessing it.
- *Accounts allocated nothing.* Every one of the 69 lines has a non-zero shipped figure, so
  no judgement was needed about whether to show zero-shipped accounts. Had there been any I
  would have kept them, since "how many did each account get" includes "none".

**Confidence:** high.

---

## T14

**Question:** What's our forecast supply of SKU0003465 for next quarter?

**SQL**

```sql
with latest as (
  select sf.forecast_type, sf.forecast_bottles,
         row_number() over (
           partition by sf.product_sku_id, sf.sales_region_id,
                        sf.forecast_period_start_date, sf.forecast_type
           order by sf.forecast_version desc) as rn
  from supply_forecast sf
  join product_sku ps using (product_sku_id)
  where ps.sku_code = 'SKU0003465'
    and sf.forecast_period_start_date between date '2026-10-01' and date '2026-12-31'
)
select forecast_type, sum(forecast_bottles) as bottles
from latest
where rn = 1
group by 1;
```

**Result** — latest version of each of the three months of 2026-Q4:

| forecast type | bottles |
|---|---|
| BASELINE | 20,298 |
| **CONSENSUS (chosen)** | **11,656** |
| CONSTRAINED | 11,586 |

**Judgement calls**

- *The three forecast types are alternatives, not components — so a single number requires
  choosing one, and the question does not.* The schema states outright that BASELINE,
  CONSENSUS and CONSTRAINED are alternative views of one period and are not additive. I
  chose **CONSENSUS**: it is the agreed cross-functional view and the natural reading of an
  unqualified "our forecast". I note that T33 later asks what supply we can "count on" for
  the same SKU and quarter, which is CONSTRAINED language — the pair only makes sense if
  this one is not CONSTRAINED. That reasoning is why I did not default to the most
  conservative figure here.
- *Versions must be collapsed to one per period per type.* Up to three revisions coexist
  per month. Summing every row in the quarter regardless of type or version gives
  **124,802** bottles — more than **10×** the answer, and it is exactly what a naive
  `sum(forecast_bottles)` produces.
- *Latest version by `forecast_version`, not by `forecast_created_date` — this matters.*
  The two disagree in this data. For 2026-10-01 BASELINE, version 1 was created 2026-08-14
  and version 2 on 2026-08-13, so ordering by created date would pick the wrong revision.
  The schema defines `forecast_version` as the revision number incrementing from 1, so it
  is the authority on which revision supersedes which. I ordered on it.
- *An oddity I want on the record.* Every Q4 2026 forecast row carries a
  `forecast_created_date` in 2026-08 to 2026-11 — that is, **in the future** relative to
  today, 2026-07-27. So "the most recent forecast as of today" would select nothing at all.
  This is a property of the data rather than of the question, and it reinforces that
  version-based selection is the only workable approach here.
- *Regions summed — trivially.* The forecast grain includes region, so in principle
  "our forecast supply" means summing across regions. For this SKU there is only one,
  REG000000000038, so the question does not arise in practice. Checked.
- *Three months summed.* "Next quarter" is Q4 2026 and the forecast is monthly, so the
  quarter figure is October + November + December of the chosen type at its latest version.
- *`confidence_band` ignored.* Bands vary (HIGH/MEDIUM/LOW) across the chosen rows. The
  schema notes low-confidence rows are not committed to accounts, but the question asks
  what the forecast is, not what is committable, so filtering would answer T33's question
  rather than this one.

**Confidence:** medium. Version collapsing I am confident about; the type choice is a
judgement, and BASELINE would give 20,298 — 74% higher.

---

## T15

**Question:** What's each account rep's own volume quota for this quarter?

**SQL**

```sql
select q.field_representative_id, fr.full_name, q.territory_id,
       q.rep_volume_bottles_goal
from quarterly_target_plan q
join field_representative fr using (field_representative_id)
where q.plan_quarter_code = '2026-Q3'
  and q.status <> 'SUPERSEDED'
order by q.rep_volume_bottles_goal desc;
```

**Result** — 30 rows, one per account rep. Sum of the column: **129,367** bottles.

| rep | name | territory | rep volume goal |
|---|---|---|---|
| FR000000000029 | Rep 29 | TER000000000007 | 5,989 |
| FR000000000008 | Rep 8 | TER000000000008 | 5,963 |
| FR000000000026 | Rep 26 | TER000000000004 | 5,941 |
| FR000000000024 | Rep 24 | TER000000000002 | 5,719 |
| FR000000000013 | Rep 13 | TER000000000013 | 5,603 |
| … | | | |
| FR000000000011 | Rep 11 | TER000000000011 | 2,003 |

**Judgement calls**

- *Three separate column choices have to go right, and the question pins all three.*
  `quarterly_target_plan` measures everything twice over (rep vs team) and twice again
  (listings vs volume), then five ways per family (goal / earned / cap / remaining /
  attainment). The question says **"own"** → `rep_`, not `team_`; **"volume"** →
  `volume_bottles`, not `listing_count`; **"quota"** → `_goal`, not `_earned`, `_cap`,
  `_remaining` or `_attainment_percent`. So `rep_volume_bottles_goal`. The team column on
  the same 30 rows totals **725,927** — **5.6×** larger and entirely plausible on a report,
  which is what makes this the most expensive wrong turn available here.
- *Superseded plans must be excluded or reps appear twice.* 2026-Q3 holds 30 ACTIVE headers
  covering 30 distinct reps plus **24 SUPERSEDED** headers covering 18 reps. Without the
  status filter the result is 54 rows and 18 reps carry two conflicting quotas. The schema
  states superseded plans are kept for audit, so they are not deletable noise — they must
  be filtered at query time. The distinct rep population is 30 either way; the row count is
  not.
- *"This quarter" resolved on the plan's own code.* I filtered `plan_quarter_code =
  '2026-Q3'` rather than bracketing `quarter_start_date`/`quarter_end_date`, because the
  code is the plan's own identity for the quarter and cannot drift from it.
- *"Account rep" needs no extra filter.* The schema states brand ambassadors never appear
  on this table, so the 30 rows are account reps by construction. I did not add a
  territory-prefix filter; I did confirm all 22 territories referenced are ACR ones.
  Ambassadors carry no numeric quota at all — their semester plan has no goals — so there
  is no ambassador equivalent that I could be accidentally omitting.
- *One row per rep after filtering* — confirmed, so no aggregation is needed and none is
  hidden.

**Confidence:** high.

---

## T16

**Question:** Across the orders our accounts placed last quarter, how many bottles did they actually receive?

**SQL**

```sql
select sum(ol.dispatched_bottles) as bottles_received
from sales_order so
join order_line ol on ol.sales_order_id = so.sales_order_id
where so.order_date between date '2026-04-01' and date '2026-06-30';
```

**Result** — **514,692** bottles dispatched, across 19,901 order lines.

**Judgement calls**

- *"Actually received" against three candidate quantities.* `order_line` carries ordered
  (**649,998**), confirmed (**560,134**) and dispatched (**514,692**) for this quarter.
  "Actually" rules out ordered — that is demand before any stock constraint — and confirmed
  is only what we committed. `dispatched_bottles` is described as what physically left the
  warehouse and the nearest thing on the table to a sale. Ordered is **26% higher** than
  dispatched, which is the size of the error from taking the obvious column.
- *Dispatched is a proxy for received, and I want to be honest that it is not the same
  thing.* Nothing in the schema records bottles *delivered* at line level. `sales_order`
  has a `delivered_date` and a DELIVERED status, but no delivered quantity. So the closest
  faithful answer to "received" is what was dispatched, and it will overstate anything lost
  or refused in transit. If the intent were strictly goods-in-hand, the only available
  approximation would be to restrict to orders with status DELIVERED — that gives
  **288,780** bottles, 44% lower. I did not take that reading because the question's scope
  clause is "across the orders our accounts placed last quarter", which is a statement
  about which orders to include, not a delivery-state filter.
- *Which date anchors the quarter.* `order_date` — the question says "orders … placed last
  quarter", and the schema names `order_date` as the day the account placed the order. The
  row also carries requested, confirmed, dispatched, delivered and invoiced dates; using
  `dispatched_date` would answer "what shipped last quarter", a different question that
  would include Q1 orders shipping late.
- *Cancelled orders left in — a real judgement, and arguable.* 929 lines on cancelled
  orders carry **20,925** dispatched bottles, which is 4.1% of the answer. The schema notes
  cancelled orders keep their lines. I left them in because the question is scoped by
  *orders placed*, and stock recorded as dispatched against a since-cancelled order did
  physically leave. Excluding them would give **493,767**. I regard this as the weakest
  point in this answer.
- *DRAFT orders left in too*, on the same reasoning — 1,088 lines, 28,951 dispatched.
  Dispatched volume against a draft order is odd, but it is what the data records.
- *Order lines, not invoice lines.* The question is explicitly scoped to orders placed, so
  the order fact is the right grain. Answering from `invoice_line.invoiced_bottles` would
  be a different population — manual invoices exist with no order behind them.

**Confidence:** medium. The column choice is solid; the cancelled/draft inclusion is a
genuine judgement worth 4–10%, and "received" is not strictly measurable here.

---

## T17

**Question:** How many of our accounts actually place their own orders?

**SQL**

```sql
select count(*) as accounts_placing_own_orders
from trade_party
where places_orders
  and party_type in ('ON_TRADE_VENUE', 'OFF_TRADE_OUTLET');
```

**Result** — **852** accounts, out of 1,200 venues and outlets. The other 348 (29%) do not
place their own orders.

**Judgement calls**

- *What counts as "our accounts" — the only real question here, and it moves the answer.*

  | population | placing own orders |
  |---|---|
  | venues + outlets (**chosen**) | **852** |
  | venues + outlets + wholesalers | 932 |
  | every party type, individuals included | 962 |

  I excluded wholesalers and individuals. The schema's own manifest describes `trade_party`
  as "every **account**, **wholesaler** and **individual** contact we deal with" — it lists
  the three as distinct things, so "account" in this vocabulary means the venues and
  outlets, not the whole table. Including wholesalers is a defensible alternative reading
  and adds 80.
- *Individuals are the clear-cut exclusion.* 30 INDIVIDUAL rows carry `places_orders =
  true`, which is a sommelier or buyer with ordering authority — a person, not an account.
  Counting them would be a category error.
- *`places_orders`, not `party_type`, is what answers "actually place their own orders".*
  The schema is explicit that `places_orders` can disagree with `party_type`, because the
  latter records what kind of party it is, not what it does. The word "actually" in the
  question is pointing straight at that disagreement.
- *No status filter.* I did not restrict to ACTIVE accounts. The question asks how many
  place their own orders, not how many are currently trading; `places_orders` is itself
  a capability flag rather than a state, so layering a commercial-status filter on top
  would mix two different ideas. Worth noting as a choice, since a stricter reading would
  cut the dormant, closed and prospect accounts out.
- *No null handling needed.* `places_orders` is populated on all 1,800 rows — every
  wholesaler is true, and the other types split both ways. Checked.

**Confidence:** medium. The flag is certain; the account-population boundary is a judgement
worth roughly 10%.

---

## T18

**Question:** How many outlets do we have a contact at?

**SQL**

```sql
select count(distinct outlet_trade_party_id) as outlets_with_a_contact
from party_affiliation
where relationship_end_date is null;
```

**Result** — **868** outlets (700 on-trade venues and 168 off-trade outlets).

**Judgement calls**

- *Count outlets, not affiliation rows.* `party_affiliation` is one row per person × outlet
  × role and is genuinely many-to-many — one venue can have a beverage director, a head
  sommelier and an owner all listed. There are **2,601** rows over **868** outlets, so
  `count(*)` overstates by 3×. The question asks how many outlets, so distinct outlets it
  is.
- *"Have a contact" is present tense, so I filtered to live affiliations.* The schema says
  `relationship_end_date` is null while the affiliation is live and that this is how you
  find current contacts. I applied it. It then turns out to be a **no-op in this data**:
  all 2,601 rows have a null end date, so not one affiliation has ever been closed, and the
  answer is 868 either way. I am recording that because the filter is the correct thing to
  write and would matter on a different extract — the equality of the two numbers here is
  luck, not licence to omit it.
- *Which side of the bridge.* `party_affiliation` carries two keys into `trade_party` for
  two different roles — `individual_trade_party_id` (the person) and
  `outlet_trade_party_id` (the venue). The question asks about outlets, so
  `outlet_trade_party_id`. Counting the wrong prefix here returns the number of *people*, a
  different figure that would look entirely reasonable.
- *No `is_primary_contact` filter.* The question asks whether we have *a* contact, not the
  main one. Restricting to primary contacts would answer a narrower question.
- *No outlet status filter.* I did not require the outlet to be ACTIVE. "Do we have a
  contact at" is about the contact, not the trading state.
- *Coverage worth noting.* 868 of the 1,200 venues and outlets have a contact — so 332
  (28%) have none. The 868 breaks down as **all 700** on-trade venues but only 168 of 500
  off-trade outlets, which is a coherent picture for this trade.

**Confidence:** high.

---

## T19

**Question:** How many people are on the field team?

**SQL**

```sql
select count(*) as people_in_the_field
from field_representative
where representative_code not like '%\_OPEN' escape '\'
  and employment_end_date is null;
```

**Result** — **49** people.

**Judgement calls**

- *"People" excludes vacant posts, and this is the entire question.* `field_representative`
  has **61** rows, but **12** of them carry a `representative_code` ending `_OPEN`, which
  the schema says marks unfilled positions carried in the structure **with no person behind
  them**. Counting the table gives 61 and is wrong by 20%: those 12 are headcount, not
  people. The vacancy marker is buried in a string with no boolean beside it, which is what
  makes the error easy.
- *Leavers.* I also required `employment_end_date is null`, since the schema says it is
  null for current staff and that activity after it belongs to a successor. This turns out
  to be a **no-op**: no row has an end date. Same position as T18 — correct filter to
  write, no effect on this extract.
- *Escaped the underscore in the LIKE pattern.* `_` is a single-character wildcard in SQL,
  so an unescaped `'%_OPEN'` would match any code ending in *any* character followed by
  OPEN. It gives the same 12 here, but it is not what I meant and I would not want the
  answer to depend on that coincidence.
- *"The field team" read as both teams together.* The schema is explicit that this table
  holds everyone who works the field, account reps and brand ambassadors alike, and
  deliberately does not record which. The question says "the field team" singular, which I
  take as the field force as a whole. Splitting it would need the territory-code prefix, and
  gives 30 with account-rep quotas and 19 on the ambassador side.
- *Managers.* Not excluded. `line_manager_representative_id` is a self-reference within this
  table, so managers are field people too and belong in the count.

**Confidence:** high.

---

## T20

**Question:** Break our visit numbers down by district for last quarter.

**SQL**

```sql
select so.level_3_id, so.level_3_name as district, count(*) as visits
from visit_activity va
join territory_assignment_current tac
  on tac.field_representative_id = va.field_representative_id
 and tac.assignment_rank = 1
 and tac.is_current
join territory t on t.territory_id = tac.territory_id
join sales_organization so on so.sales_organization_id = t.sales_organization_id
where va.visit_date between date '2026-04-01' and date '2026-06-30'
  and va.status = 'COMPLETED'
  and t.territory_code like 'ACR-%'
group by 1, 2
order by visits desc;
```

**Result** — 4 districts, 2,968 visits (reconciles exactly with T11's ACR total).

| district id | district | visits |
|---|---|---|
| ORG000000000028 | ACR District 027 | 1,842 |
| ORG000000000023 | ACR District 022 | 564 |
| ORG000000000013 | ACR District 012 | 484 |
| ORG000000000018 | ACR District 017 | 78 |

**Judgement calls**

- *`level_3` is a district on one team and a region on the other, so the ACR filter is not
  optional.* The schema states this directly and the data confirms it: the level-3 nodes are
  named "ACR District 012/017/022/027" and "AMB Region 031/035/039/043". Dropping the
  `territory_code like 'ACR-%'` filter returns **8** rows totalling 4,932, of which four are
  not districts at all — they are ambassador *regions*, a different management layer, sitting
  in the same output column looking like peers. That result would be wrong in a way nothing
  in the output reveals. So "by district" necessarily means the account-rep side only, and
  the ambassador half of the field force (1,964 visits) has no district to report under. I
  am stating that as a limitation of the answer rather than presenting 2,968 as all visits.
- *I did not use `level_4`.* On the ACR side level 4 is the region above the district
  (ACR Region 011/016/021/026, four of them); on the AMB side it is null. Level 3 is the
  district tier for ACR and that is what the question asks for.
- *Current org structure only.* `sales_organization` holds **62** rows of which **32** are a
  prior structure closed off at `valid_to_date = 2025-01-01` and 30 are open-ended at
  9999-12-31. My join reaches only the nodes the live territories point at, all of which are
  current, so no superseded node enters the result — I verified the four districts returned
  are all on open-ended rows. Had I joined the org table more loosely, more than half its
  rows would have been prior-structure nodes. Strictly, Q2 2026 falls inside the current
  structure's validity window anyway, so current and as-at-the-time agree here.
- *Rep-side attribution, `assignment_rank = 1`, COMPLETED only* — all three carried over
  from T01 and T11 for consistency, and for the same reasons. The reconciliation to T11
  (2,968 both ways) is the check that no fan-out crept in through the extra org join.
- *An account-side breakdown is possible and would differ.* Districts could instead be
  resolved through the visited account's territory rather than the rep's patch, exactly as
  in T02. I stayed on the rep side because "our visit numbers" is activity language about
  our own field force, matching T01 and T11.

**Confidence:** medium-high. The ACR restriction I am confident is required; rep-side vs
account-side attribution is the same open question as T02.

---

## B01

**Question:** How many wholesalers do we work with?

**SQL**

```sql
select count(*) as wholesalers
from trade_party
where party_type = 'WHOLESALER'
  and status = 'ACTIVE';
```

**Result** — **62** wholesalers.

**Judgement calls**

- *"Work with" is present tense, so I filtered to ACTIVE.* The 80 WHOLESALER rows break
  down as 62 ACTIVE, 10 DORMANT, 6 PROSPECT, 2 CLOSED. A prospect is someone we do not work
  with yet and a closed account is one we no longer work with, so counting all 80 answers
  "how many wholesalers are on the books", a different question. This is the one judgement
  on this question and it is worth 29%.
- *Dormant is the debatable case.* I excluded the 10 dormant wholesalers. A dormant
  relationship is one that exists but is not currently trading; if "work with" is read as
  "have a relationship with" rather than "are actively trading with", the answer is 72.
  I took ACTIVE strictly because `status` is described as the commercial state of the
  relationship and DORMANT is a distinct state from ACTIVE.
- *`party_type`, not `retail_format`.* Wholesalers are identified by party type. The
  off-trade format column is null for every wholesaler, so there is no alternative route
  that would tempt a different answer.
- *No `places_orders` filter.* All 80 wholesalers have `places_orders = true` anyway, so it
  would change nothing; noted only to confirm the two flags do not conflict here.

**Confidence:** medium-high. The count is certain for each reading; ACTIVE-only vs all is
the open question.

---

## B02

**Question:** Which producers do we represent that are based in Italy?

**SQL**

```sql
select producer_id, producer_name, producer_type, region_of_origin
from producer
where country_of_origin = 'ITA'
order by producer_name;
```

**Result** — **31** producers.

| id | name | type | origin |
|---|---|---|---|
| PRD000000000001 | Producer 1 | COOPERATIVE | Origin 6 |
| PRD000000000010 | Producer 10 | COOPERATIVE | Origin 34 |
| PRD000000000101 | Producer 101 | DISTILLERY | Origin 11 |
| PRD000000000102 | Producer 102 | NEGOCIANT | Origin 28 |
| PRD000000000012 | Producer 12 | BRAND_OWNER | Origin 5 |
| … (31 rows) | | | |

**Judgement calls**

- *"Based in" maps to `country_of_origin`.* It is the only country column on `producer`.
  The three-letter code for Italy is ITA, which I confirmed against the actual distribution
  rather than assuming: the five values present are ITA (31), HOM (26), GBR (25), FRA (19)
  and ESP (19). Note that this schema uses a synthetic **HOM** code for the home market
  rather than a real ISO country, so the code set is not pure ISO-3166 and Italy being ITA
  needed checking.
- *`region_of_origin` is not a country.* Its values are "Origin 5", "Origin 34" and so on —
  sub-national and not usable to identify Italy. Only the country code answers this.
- *"Do we represent" — I applied no agreement-date filter.* `producer` carries
  `supplier_agreement_start_date` and a nullable `supplier_agreement_end_date`, so a
  stricter reading would exclude producers whose agreement has lapsed. I did not, because
  the manifest describes this table as "the estates, houses and distilleries **we
  represent**" — representation is the table's premise, not a condition to filter on. This
  is a judgement and I am flagging it: it is the one place this otherwise simple question
  could move.
- *No `has_exclusive_import_rights` filter.* Representing is not the same as representing
  exclusively.

**Confidence:** high.

---

## B03

**Question:** How many SKUs can we currently order?

**SQL**

```sql
select count(*) as orderable_skus
from product_sku
where is_active;
```

**Result** — **3,413** SKUs, out of 3,816 in total.

**Judgement calls**

- *`is_active` is the column that means orderable.* The schema defines it as true while the
  SKU can be ordered, with delisted SKUs kept for historic reporting. That is exactly the
  question.
- *`is_active` and `delisted_date` disagree, and I chose the flag.* 3,413 rows are active,
  but only **3,097** are active *and* have a null `delisted_date` — so **316 SKUs are
  flagged active while carrying a delisting date**. That is a 9% spread between two
  defensible answers. I went with the flag because the schema names `is_active` as the
  orderability switch and describes `delisted_date` as when it stopped being orderable with
  historic orders remaining valid — the flag is the operational state, the date is the
  audit trail. But the disagreement is real and I would not want it glossed over; a
  reasonable analyst could argue a dated delisting should win.
- *"Currently" — no date arithmetic applied.* I did not additionally require
  `launched_date <= today`. The active flag is already a present-tense statement.
- *`minimum_order_quantity` and allocation control ignored.* An allocated SKU with a high
  minimum is still orderable; those columns constrain *how much*, not *whether*.

**Confidence:** medium-high. Certain on the flag; the 316-row disagreement with
`delisted_date` is the open point.

---

## B04

**Question:** Which of our labels are red?

**SQL**

```sql
select label_id, label_name, appellation, style_descriptor
from label
where colour = 'RED'
order by label_name;
```

**Result** — **353** labels, out of 900.

**Judgement calls**

- *`colour = 'RED'` is exact and unambiguous.* The permitted values are RED, WHITE, ROSE,
  AMBER and NOT_APPLICABLE, and the distribution is RED 353, WHITE 281, NOT_APPLICABLE 138,
  ROSE 88, AMBER 40 — a clean enumeration with no nulls and no case variants to normalise.
- *Label level is the right grain, as the question states.* Colour lives on `label`, not on
  `vintage` or `product_sku`, so there is no fan-out risk — asking the same question from
  `product_sku` would return SKU counts and multiply reds by their bottle formats.
- *AMBER not included.* Amber is a distinct colour category in this schema (orange/skin-
  contact wine), not a shade of red.
- *No discontinued filter.* `label.discontinued_date` is populated on some rows and a
  stricter reading of "our labels" would exclude them. I did not filter, because the schema
  notes stock can still sell for years after a label is discontinued, so a discontinued red
  is still one of our red labels. Flagging it as the one place this could move.
- *Spirits are correctly absent.* They carry NOT_APPLICABLE rather than a colour, so they
  fall out naturally without needing a category filter.

**Confidence:** high.

---

## B05

**Question:** How many tasting events have been fully reconciled?

**SQL**

```sql
select count(*) as reconciled_events
from tasting_event
where status = 'RECONCILED';
```

**Result** — **359** events.

**Judgement calls**

- *"Fully reconciled" is a status value, not a derived condition.* `tasting_event.status`
  enumerates DRAFT (68), APPROVED (82), HELD (598), CANCELLED (93) and RECONCILED (359).
  The question uses the vocabulary of the enumeration directly.
- *RECONCILED does not include HELD.* The schema says both HELD and RECONCILED events
  actually took place, so "how many events did we run" would be 957. But reconciliation is
  the later financial close — the schema notes `actual_cost_amount` is only reliable once
  status reaches RECONCILED — so "fully reconciled" is the 359 alone. The word "fully"
  reinforces the end-state reading. This is the trap on this question: 359 vs 957 is 2.7×.
- *`status` on this table has its own vocabulary.* The same column name on
  `visit_activity`, `sales_order`, `trade_party`, `quarterly_target_plan` and
  `allocation_release` carries entirely different, non-overlapping value sets. RECONCILED
  exists only here, so there is no cross-table contamination risk in practice, but the
  filter is deliberately anchored to `tasting_event`.
- *No date filter.* The question names no period, so this is all time.
- *Cost columns not used.* One could imagine defining "fully reconciled" as
  `actual_cost_amount is not null`, but the status column states it explicitly and is the
  authority.

**Confidence:** high.

---

## B06

**Question:** What regions do we report on in the home market?

**SQL**

```sql
select sales_region_id, region_name, region_code, region_type
from sales_region
where region_type = 'MACRO_REGION'
  and country_code = 'HOM'
  and is_active
order by region_name;
```

**Result** — **4** regions.

| id | name | code |
|---|---|---|
| REG000000000002 | Macro Region 1 | MR1 |
| REG000000000003 | Macro Region 2 | MR2 |
| REG000000000004 | Macro Region 3 | MR3 |
| REG000000000005 | Macro Region 4 | MR4 |

**Judgement calls**

- *"Regions" has to be pinned to one tier, and this is the whole question.* `sales_region`
  is a self-referencing tree holding four different widths of area, all of them things we
  report on: COUNTRY (1), **MACRO_REGION (4)**, PROVINCE (15), CITY_ZONE (40) — 60 rows in
  all. "Region" in this schema's own vocabulary is the MACRO_REGION tier, so that is what I
  returned. Answering with all 60 rows, or with the 15 provinces, would each be a defensible
  misreading, and the answer ranges from 1 to 60 depending on the tier chosen. I regard 4 as
  the right reading but the question does not close it.
- *Beware the other "region" in this schema.* `sales_organization` also has regions —
  "ACR Region 011/016/021/026" at level 4 and "AMB Region 031…" at level 3 — but those are
  *management* nodes above the territories, not geographic reporting areas. The question
  says "report on", which is `sales_region` language. That collision is worth naming
  because the two are unrelated hierarchies that both use the word.
- *"Home market" is `country_code = 'HOM'` — and it is a no-op here.* Every one of the 60
  `sales_region` rows is HOM, as is every one of the 1,800 `trade_party` rows. So this
  database contains only the home market and the filter changes nothing. I applied it
  anyway because it is what the question asks for and because `is_export_customer` and
  `is_public_holiday_export_market` show the model anticipates an export market that this
  extract does not populate.
- *`is_active` applied.* All 60 regions are active, so again no effect, but retired areas
  are explicitly kept for historic comparison and should not appear in a present-tense
  "what do we report on".

**Confidence:** medium. The four macro-regions are certain; whether "regions" means that
tier is the open question.

---

## B07

**Question:** How many portfolios belong to producer Producer 12?

**SQL**

```sql
select count(*) as portfolios
from portfolio p
join producer pr using (producer_id)
where pr.producer_name = 'Producer 12';
```

**Result** — **1** portfolio.

**Judgement calls**

- *Exact match, and here the prefix trap is live rather than theoretical.* Two producers
  match `like 'Producer 12%'`: **Producer 12** (1 portfolio) and **Producer 120** (3
  portfolios). A prefix or `like '%Producer 12%'` match returns **4** — four times the
  correct answer, from a query that looks perfectly ordinary. `= 'Producer 12'` is
  required. This is exactly the hazard the schema warns about for label names, and it
  applies to producer names too.
- *Counting portfolios, not labels or SKUs.* `portfolio` is one row per named range within
  a producer, which is the grain the question asks for. Walking further down the chain to
  labels or SKUs would return a much larger number for a question about ranges.
- *No discontinued filter.* `portfolio.discontinued_date` is nullable and I did not filter
  on it — "belong to" is a structural relationship, not a trading state. Worth naming as a
  choice, though with a single portfolio here it cannot change the answer.
- *Joined via `producer_id` rather than matching names on both tables.* The FK is the
  reliable route; the name is only used to resolve which producer is meant.
- *No ambiguity about which producer is intended.* The question gives the full name
  "Producer 12" and an exactly-named producer exists, so I did not need to guess.

**Confidence:** high.

---

## B08

**Question:** How many accounts are currently marked dormant?

**SQL**

```sql
select count(*) as dormant_accounts
from trade_party
where status = 'DORMANT'
  and party_type in ('ON_TRADE_VENUE', 'OFF_TRADE_OUTLET');
```

**Result** — **117** accounts.

**Judgement calls**

- *Same account-population question as T17, and I resolved it the same way for
  consistency.*

  | population | dormant |
  |---|---|
  | venues + outlets (**chosen**) | **117** |
  | excluding individuals only (adds wholesalers) | 127 |
  | every party type | 182 |

  I excluded individuals and wholesalers, because the schema's manifest lists "account",
  "wholesaler" and "individual" as three distinct things and "account" therefore means the
  venues and outlets. The 55 dormant INDIVIDUAL rows are dormant *people*, which is
  certainly not what "dormant accounts" means; the 10 dormant wholesalers are the arguable
  ones.
- *`status`, not any other state column.* The schema warns that `trade_party.status` is the
  commercial state of the relationship and specifically **not** an order or visit state. The
  same column name carries different vocabularies on six tables; DORMANT exists only in this
  one's value set (ACTIVE, DORMANT, CLOSED, PROSPECT), so the filter is unambiguous once
  anchored to `trade_party`.
- *"Currently" — I used the live party master, not the quarterly snapshot.*
  `account_quarter_snapshot` also carries a `status` frozen at each quarter end, and would
  answer "how many were dormant as at the end of a given quarter". The question says
  currently, so the live row is right; the snapshot would additionally repeat each account
  once per quarter and inflate any count taken from it without a quarter filter.
- *Dormant is not closed.* I did not merge DORMANT with CLOSED. They are distinct states —
  dormant is a relationship gone quiet, closed is one ended — and the question names only
  one of them.

**Confidence:** medium-high. The status filter is certain; the account-population boundary
is the same open judgement as T17.

---

# Batch 2

Same conventions as Batch 1. Every question below was re-read on its own terms; where an
earlier question looked similar I re-derived the interpretation rather than carrying it
over, and I say so where the two diverge.

---

## T21

**Question:** Who's responsible for territory TER000000000009 as of the start of May this year?

**SQL**

```sql
select h.territory_assignment_history_id, h.field_representative_id, fr.full_name,
       h.assignment_type, h.position_code, h.valid_from_date, h.valid_to_date
from territory_assignment_history h
join field_representative fr using (field_representative_id)
where h.territory_id = 'TER000000000009'
  and date '2026-05-01' >= h.valid_from_date
  and date '2026-05-01' <  h.valid_to_date;
```

**Result** — 1 row. **Rep 9 (FR000000000009)**, PRIMARY, post `POS-ACR-064`, on history
version `TAH000000000065`, valid 2026-05-01 to 2026-06-18. The territory is
ACR-008-PATCH / "ACR Territory 8".

**Judgement calls**

- *"The start of May this year" resolved to 2026-05-01*, a single point in time rather than
  a span. The question says "as of", which is point-in-time language.
- *Which of the three validity pairs — the central trap, and here it does not bite.* The
  table carries `valid_*`, `effective_*` and `system_*`, loaded from three systems that do
  not agree; across the whole table 316 of 352 rows have `valid_from/to` differing from
  `effective_from/to`. I used **`valid_*`**, because the schema states it is the pair the
  load logic uses to decide which row was live. I then tested the alternative: the
  `effective_*` window on 2026-05-01 returns the **same** row, TAH000000000065. So the
  answer is robust to that choice here. I checked rather than relying on it.
- *Half-open interval, and this one does matter.* Rows abut: TAH000000000064 runs
  [2024-12-29, 2026-05-01) and TAH000000000065 runs [2026-05-01, 2026-06-18). A closed
  `between` returns **both** rows on exactly 2026-05-01 — a duplicate that would make this
  look like a shared assignment. Using `>= from and < to` returns one. Both rows name Rep 9
  as PRIMARY, so the person is unaffected, but the row count is.
- *`is_current_version` must not be used — this is the real trap on this question.* Only 49
  of 352 rows carry it, and for this territory the current-version row is
  TAH000000000066: Rep 9, but **SHARED**, valid from 2026-06-18. Filtering on the flag
  returns the state as of *today*, not as of May, and would report the wrong assignment
  type and the wrong post. It happens to name the right person, which is what makes the
  error survivable and therefore dangerous.
- *Not `territory_assignment_current`.* That table holds only the live picture. It lists
  **two** current holders for this territory — FR000000000004 and FR000000000009 — so
  using it for a May question would give a different, and wrong, answer.
- *Overlapping rows are real on this territory but not on this date.* TAH000000000034
  (Rep 6, PRIMARY) runs 2023-08-01 to 2026-02-24, genuinely overlapping several Rep 9 rows.
  It had ended by May 2026, so only one person is responsible on the asked date. That
  overlap is the whole substance of T22.

**Confidence:** high. The answer holds under both plausible date pairs and both interval
conventions.

---

## T22

**Question:** Who held territory TER000000000009 during the first quarter of last year?

**SQL**

```sql
select h.field_representative_id, fr.full_name, h.assignment_type,
       h.valid_from_date, h.valid_to_date, h.change_reason
from territory_assignment_history h
join field_representative fr using (field_representative_id)
where h.territory_id = 'TER000000000009'
  and h.valid_from_date < date '2025-04-01'
  and h.valid_to_date   > date '2025-01-01'
order by h.valid_from_date;
```

**Result** — **2 rows**. Both held the territory across the whole of 2025-Q1.

| rep | name | type | valid from | valid to | change reason |
|---|---|---|---|---|---|
| FR000000000006 | Rep 6 | PRIMARY | 2023-08-01 | 2026-02-24 | RESTRUCTURE |
| FR000000000009 | Rep 9 | PRIMARY | 2024-12-29 | 2026-05-01 | COVER_END |

**Judgement calls**

- *This is a span question, not a point question, and that is the difference from T21.* I
  deliberately re-derived it rather than reusing T21's predicate. "During the first quarter"
  means anyone who held the patch at any point in the quarter, so the test is **interval
  overlap** (`valid_from < quarter_end+1 and valid_to > quarter_start`), not membership on a
  single day. Asking it as at one date — say 2025-01-01 or 2025-03-31 — returns the same two
  reps here, because both intervals span the entire quarter, but that is a property of this
  data rather than of the question, and on a shorter assignment the two forms would differ.
- *Two people is the correct answer, not a bug.* Both rows are PRIMARY and their windows
  genuinely overlap for over a year. The instinct is to assume one patch has one holder and
  to pick the "right" one with a `limit 1` or a `max(valid_from)`, which would silently drop
  Rep 6. The schema does not promise non-overlap, and this territory demonstrates it does not
  hold. I report both and note that the data does not say how the patch was actually split.
- *Validity pair.* `valid_*` again, for the same reason as T21. Tested against
  `effective_*`: it returns the same two representatives (Rep 6 effective 2023-07-25 to
  2026-02-24, Rep 9 effective 2024-12-20 to 2026-05-01). Robust.
- *`is_current_version` excluded, and here it would be catastrophic rather than merely
  wrong.* Both rows carry false. The only current-version row for this territory starts
  2026-06-18, so filtering on the flag returns **nothing** relevant to 2025-Q1 — or, if
  combined with a loose date test, returns a 2026 assignment.
- *"Last year" is 2025, so Q1 is 2025-01-01 to 2025-03-31.* Calendar quarter, per the
  standing convention.
- *No assignment-type filter.* Both happen to be PRIMARY. Had one been COVER I would still
  have returned it — "held the territory" covers standing in.

**Confidence:** high.

---

## T23

**Question:** How many patches sit under each account-rep district?

**SQL**

```sql
select so.level_3_id, so.level_3_name as district, count(*) as patches
from territory t
join sales_organization so on so.sales_organization_id = t.sales_organization_id
where t.territory_code like 'ACR-%'
group by 1, 2
order by 2;
```

**Result** — 4 districts, 22 patches in total.

| district id | district | patches |
|---|---|---|
| ORG000000000013 | ACR District 012 | 7 |
| ORG000000000018 | ACR District 017 | 2 |
| ORG000000000023 | ACR District 022 | 6 |
| ORG000000000028 | ACR District 027 | 7 |

**Judgement calls**

- *"District" is level 3 only on the account-rep side, so the ACR filter is doing real
  work.* Level 3 is a district for account reps and a **region** for ambassadors. Without
  `territory_code like 'ACR-%'` the query returns 8 rows, four of which are AMB regions —
  a different management tier presented as though it were a peer. The question says
  "account-rep district", which names both the team and the tier, so both constraints are
  explicit in the question rather than assumed by me.
- *"Patches" means the leaf territories.* All 40 rows of `territory` are leaves — 22 ACR
  patches coded `ACR-nnn-PATCH` and 18 AMB zones coded `AMB-nnn-ZONE`. The territory
  hierarchy above them lives in `sales_organization`, not in `territory`. I checked this
  because `territory.hierarchy_level` looks like it should carry the tier and does not: it
  ranges 3–6 across rows that are all leaf patches, so grouping or filtering on it would be
  meaningless. `parent_territory_id` is likewise populated inconsistently and does not form
  a usable district tier.
- *Retired patches included — a judgement worth naming.* 2 of the 22 ACR patches are
  inactive (`is_active = false`; one, ACR-011-PATCH, carries `closed_date` 2026-05-04).
  Restricting to active patches gives 20 and would change two of the four district counts.
  I left them in because the question asks about structure rather than about current
  operations, and the schema says retired territories are kept deliberately for historic
  reporting. This is the one place this answer moves.
- *Counting territories, not reps.* A district's patch count is not its headcount — two
  reps share AMB-000-ZONE at rank 1, and 13 reps hold a second patch as cover. Counting
  through `territory_assignment_current` would answer a different question and inflate these
  numbers.
- *Current org structure only.* Every live territory points at a node valid from 2025-01-01
  to 9999-12-31; the 32 prior-structure nodes closed at 2025-01-01 are not referenced by any
  territory, so they cannot leak in through this join. Verified.

**Confidence:** medium-high. The structure is unambiguous; the active-patch question is open.

---

## T25

**Question:** How much Chateau Reserve 3 did we sell last year?

**SQL**

```sql
select sum(il.invoiced_bottles)   as bottles,
       sum(il.net_sales_amount)   as net_sales
from invoice_line il
join product_sku ps on ps.product_sku_id = il.product_sku_id
join vintage v on v.vintage_id = ps.vintage_id
join label   l on l.label_id   = v.label_id
where l.label_name = 'Chateau Reserve 3'
  and il.invoice_date between date '2025-01-01' and date '2025-12-31';
```

**Result** — **55,341 bottles** / **2,646,023.09 EUR** net (gross 3,449,845.43), over 2,418
invoice lines.

**Judgement calls**

- *Exact name match, and here the prefix trap is live and expensive.* There is a second
  label named **'Chateau Reserve 3 Grand Cru'**, of which the asked-for name is a strict
  prefix. It sold **20,539 bottles / 1,270,067.76 EUR** in 2025. So `like 'Chateau Reserve
  3%'` returns 75,880 bottles — **37% too high** — and merges two genuinely different wines
  into one figure. `= 'Chateau Reserve 3'` is required. This is the single most important
  decision on this question.
- *"How much" is ambiguous between volume and value, so I report both.* In wine trade
  conversation "how much did we sell" can mean bottles or money, and nothing in the question
  chooses. I give bottles and net sales side by side rather than picking one and presenting
  it as the answer. Cases are a third possibility (`invoiced_cases`).
- *Which value.* Net rather than gross, consistent with T05 and T39 and with the schema
  calling net what the business normally means by sales. Gross is 30% higher.
- *Credit notes included*, netting returns out of both the volume and the value.
- *Label level, aggregating over all its releases and formats.* "Chateau Reserve 3" names a
  label, and a label has many vintages and each vintage many SKUs. Summing to the label is
  what the question asks; I joined on ids from `invoice_line → product_sku → vintage →
  label` and never touched `vintage_year`, so no release is lost. This label is
  vintage-dated (`is_vintage_dated = true`), so the non-vintage hazard does not bite here,
  but the join style is the same one that protects T26.
- *`invoice_date`, and no channel or reason-code filter*, per the standing convention.

**Confidence:** high on the number for each measure; the volume-vs-value reading is the
question's own ambiguity rather than a data one.

---

## T26

**Question:** Show me sales of Cuvee 15 last year, broken down by vintage year.

**SQL**

```sql
select v.vintage_year,
       sum(il.invoiced_bottles) as bottles,
       sum(il.net_sales_amount) as net_sales
from invoice_line il
join product_sku ps on ps.product_sku_id = il.product_sku_id
join vintage v on v.vintage_id = ps.vintage_id
join label   l on l.label_id   = v.label_id
where l.label_name = 'Cuvee 15'
  and il.invoice_date between date '2025-01-01' and date '2025-12-31'
group by 1
order by 1;
```

**Result** — **exactly one row**, and its vintage year is **NULL**.

| vintage_year | bottles | net sales |
|---|---|---|
| *NULL* (non-vintage) | 11,187 | 626,336.92 |

**The honest answer is that this breakdown cannot be produced as asked.** Cuvee 15 is a
non-vintage label: `label.is_vintage_dated = false`, and it has exactly **one** row in
`vintage`, the placeholder with `is_non_vintage = true` and `vintage_year` null. There are
no vintage years to break it down by. The right response to the user is the total plus the
explanation, not a one-row table with an unexplained null in it.

**Judgement calls**

- *The premise of the question is false, and saying so is the answer.* The schema states
  that labels which are not vintage-dated still get exactly one `vintage` row so the chain
  down to SKU is unbroken, that its `vintage_year` is null, and that this is the intended
  state rather than a data gap. Cuvee 15 is one of them — 508 of the 900 labels here are.
  Reporting "no data" or silently dropping the null would both be wrong; the sales are real
  (11,187 bottles), they simply do not decompose by year.
- *The failure mode this question is built to catch.* Any of `where v.vintage_year is not
  null`, an inner join that filters on year, or a `group by` that discards nulls returns
  **zero rows** for a label with over half a million euros of trade behind it — and "no
  sales" looks like a legitimate finding. I kept the null group deliberately.
- *Exact name match, and the trap is live again.* `like 'Cuvee 15%'` also matches
  **Cuvee 150 through Cuvee 159** — ten distinct labels, together 4,578 bottles in 2025.
  That would produce a plausible-looking multi-row answer built from the wrong wines. I
  confirmed `= 'Cuvee 15'` resolves to a single label.
- *"Sales" reported as both bottles and value*, as in T25, since the question does not say
  which and both are legitimately called sales.
- *Grouping on `vintage_year`, not on `vintage_id` or `level_2_name`.* Going through
  `product_hierarchy_flat` instead would give `level_2_type = 'NON_VINTAGE_PLACEHOLDER'`
  and a level-2 name repeating the label rather than a year — the same fact expressed
  differently, and arguably a clearer way to show the user why there is no breakdown.

**Confidence:** high — including high confidence that the requested breakdown does not exist.

---

## T27

**Question:** How many visits happened last month?

**SQL**

```sql
select count(*) as visits
from visit_activity
where visit_date between date '2026-06-01' and date '2026-06-30'
  and status = 'COMPLETED';
```

**Result** — **1,680** visits.

**Judgement calls**

- *Which of the eight dates on this row.* `visit_activity` carries `visit_date`,
  `planned_date`, `recorded_at`, `submitted_at`, `last_modified_at`, `warehouse_loaded_at`,
  `signature_captured_at` and licence dates. The schema names **`visit_date`** as the date
  the business means when it says when a visit happened, and the question says "happened".
  The near-misses are not small:

  | date column | June 2026 count |
  |---|---|
  | **`visit_date` (chosen, COMPLETED)** | **1,680** |
  | `visit_date`, all statuses | 1,960 |
  | `submitted_at` | 1,917 |
  | `planned_date` | 1,956 |
  | `recorded_at` | 1,960 |

  Every wrong column lands in the same 1,900–1,960 band, close enough to the all-status
  figure to look like a rounding difference rather than an error.
- *"Happened" means COMPLETED, and this is the larger of the two effects here.* 1,680 of
  1,960 June rows are COMPLETED; the other 280 are planned, in progress or cancelled and did
  not happen. I weighted the word "happened" heavily — more heavily than "make" in T01,
  though I resolved both the same way.
- *No parent/child de-duplication needed.* Verified once for the whole exercise: no group
  visits exist, so `count(*)` is a visit count.
- *Both teams included.* The question does not name a team, so account reps and ambassadors
  both count.
- *Not answered from `rep_quarter_summary`.* That aggregate has a `visit_count` by month,
  but it covers account reps only and omits reps who recorded nothing, so it would understate
  a whole-company question. The fact table is the right source.

**Confidence:** medium-high. `visit_date` is certain; COMPLETED-only is the open 17%.

---

## T28

**Question:** How many events did we run last month?

**SQL**

```sql
select count(*) as events_run
from tasting_event
where actual_start_date between date '2026-06-01' and date '2026-06-30'
  and status in ('HELD', 'RECONCILED');
```

**Result** — **29** events (20 HELD + 9 RECONCILED).

**Judgement calls**

- *"Run" means it actually took place, which is a status test.* The schema says only HELD
  and RECONCILED events actually took place. June 2026 also contains **3 CANCELLED** events
  carrying an `actual_start_date`, which is the subtlety: cancelled events are *dated* as
  though they ran. Counting every row with a June actual start gives **32**, a 10%
  overstatement, and the cancelled rows are invisible unless you look at status.
- *`actual_start_date`, not `planned_start_at`.* The schema names `actual_start_date` as
  the day it actually ran. Events get rescheduled: filtering on `planned_start_at` gives
  **47** rows for June — **62% too many** — because it sweeps in events planned for June
  that ran elsewhere, and misses events that moved into June. This is the biggest single
  error available on this question.
- *A near-coincidence worth flagging.* `planned_start_at` in June restricted to
  HELD+RECONCILED gives **32**, which happens to equal the all-status count on
  `actual_start_date`. Two different mistakes converging on the same number is exactly the
  kind of thing that makes a wrong answer look corroborated.
- *`actual_end_date` not used.* Multi-day showcases span a boundary; I counted an event as
  run in the month it started, which is the ordinary convention and matches "run last month".
- *No de-duplication for series.* `parent_tasting_event_id` exists for roadshows, but it is
  null on every one of the 1,200 rows — checked — so there are no umbrella events
  double-counting their children here.
- *All five event types included.* "Events" is unqualified, so masterclasses, dinners,
  trainings, showcases and trade tastings all count. Contrast T29, where "tastings" raises a
  genuine question about which types are meant.

**Confidence:** high.

---

## T29

**Question:** How many people came to our tastings last quarter?

**SQL**

```sql
select sum(actual_attendee_count) as people_who_came
from tasting_event
where actual_start_date between date '2026-04-01' and date '2026-06-30'
  and status in ('HELD', 'RECONCILED');
```

**Result** — **8,514** people across 116 events.

**Judgement calls**

- *Which attendance figure, out of six.* "Came" means turned up, which is
  `actual_attendee_count` — counted at the door, walk-ins included. The alternatives on the
  same 116 events:

  | figure | Q2 2026 |
  |---|---|
  | **actual (chosen)** | **8,514** |
  | registered | 10,481 |
  | estimated | 11,606 |
  | invited | 14,354 |

  Invited is **69% higher** than actual. The schema warns these diverge badly and that the
  trade-press number is rarely the number finance uses; "came" picks actual unambiguously.
  I did **not** add `walk_in_attendee_count` — the schema is explicit that walk-ins are
  already included within the actual count, so adding them double-counts 808 people.
- *"Our tastings" — the ambiguity I cannot close, and it is a factor of nearly five.*
  `tasting_event` holds five event types. Read as "the events we run" (the table's whole
  scope) the answer is **8,514**. Read strictly as `event_type = 'TRADE_TASTING'` the answer
  is **1,776** from 23 events. I chose the broad reading: the table is *named* for tastings
  and its manifest line describes it as tastings, masterclasses, trainings and dinners, so
  "our tastings" reads to me as the events programme rather than one of its five types. But
  a strict reader gets a fifth of my number, and the question does not settle it.
- *Status filter applied, though it happens not to bite.* Cancelled events in Q2 carry an
  `actual_start_date` but contribute nothing to the attendee sum, so HELD+RECONCILED and
  all-statuses both give 8,514. Correct filter to write; no effect here. Verified.
- *Not counted from `event_attendee`.* That child table looks like the natural place to
  count people, and it would be badly wrong: it holds only **2,759** rows for these 116
  events against a stated 8,514 attendees, and only **1,556** of them are CHECKED_IN. It is
  a partial register, not the door count. The header count is the authority.
- *`actual_start_date` for the period*, per T28.

**Confidence:** low-medium. The measure choice is solid; the event-type scope is a genuine
4.8× fork in the question.

---

## T30

**Question:** How many offers did we send out in the first week of last month?

**SQL**

```sql
select count(*) as offers_sent
from outbound_message
where message_type = 'ALLOCATION_OFFER'
  and dispatched_at >= timestamp '2026-06-01 00:00:00'
  and dispatched_at <  timestamp '2026-06-08 00:00:00';
```

**Result** — **71** offers.

**Judgement calls**

- *"Offers" mapped to `message_type = 'ALLOCATION_OFFER'`.* The five types are
  ALLOCATION_OFFER, NEW_RELEASE, PRICE_LIST, EVENT_INVITE and NEWSLETTER, and only one is an
  offer. Counting all outbound messages in the week gives **390**, 5.5× the answer. The
  schema also describes the table as "allocation offers, new-release announcements, price
  lists and event invitations", which separates offers from announcements explicitly.
- *"Sent out" is `dispatched_at`, not the other five timestamps.* The schema says
  `dispatched_at` is when it actually left our system, and warns that picking the wrong
  stage shifts a campaign into the wrong week. `scheduled_send_at` — when it was *queued*,
  sometimes weeks ahead — gives **64**, a 10% miss that is entirely invisible.
  `captured_at` is a warehouse processing stamp; it happens to give 71 here too, but that is
  coincidence, not licence.
- *"First week of last month" — both readings agree, which I checked rather than assumed.*
  June 2026 begins on a **Monday**, and `calendar_date` confirms week 23 has
  `week_start_date` = 2026-06-01. So "days 1–7 of the month" and "the first calendar week"
  are the same seven days, and both give **71**. On a month starting mid-week they would
  differ and the question would be genuinely ambiguous; here it is not.
- *No delivery-status filter.* "Send out" is about dispatch, not arrival. Restricting to
  `delivery_status = 'DELIVERED'` gives **62** and answers "how many reached an inbox", a
  different question. Bounced and blocked messages were still sent.
- *Messages, not accounts.* I counted rows. If an account received two offers that week both
  count, which is what "how many offers" asks; "how many accounts did we offer" would need a
  distinct count.
- *No permission filter.* `has_valid_permission` exists but the question asks what we sent,
  not what we were entitled to send.

**Confidence:** high.

---

## T31

**Question:** What was Producer 12's total depletion volume last year, on the panel provider's depletion figures?

**SQL**

```sql
select sum(volume_litres)              as litres,
       sum(nine_litre_case_equivalent) as nine_litre_cases,
       sum(raw_bottle_count)           as bottles
from depletion_measurement dm
join producer p using (producer_id)
where p.producer_name      = 'Producer 12'
  and dm.data_source_name  = 'PANEL_PROVIDER_A'
  and dm.measurement_basis = 'DEPLETION'
  and dm.period_type       = 'MONTH'
  and dm.period_start_date between date '2025-01-01' and date '2025-12-31';
```

**Result** — 48 rows aggregated.

| unit | 2025 |
|---|---|
| **litres (chosen)** | **20,930.238** |
| nine-litre cases | 2,325.583 |
| raw bottle count | 27,906.986 |
| normalised comparison units | 30,697.684 |

**Judgement calls**

- *Exact producer name, and the prefix trap is live.* **Producer 120** also exists. A
  `like 'Producer 12%'` match merges two producers. `= 'Producer 12'` required, and I joined
  on `producer_id` after resolving the name.
- *`period_type` pinned to MONTH — this is the largest hazard here.* All four types coexist
  and overlap. For this producer in 2025: MONTH gives 20,930.238 litres, QUARTER 20,610.875,
  YEAR_TO_DATE 21,231.646 — three restatements of the same trade — while **MOVING_ANNUAL
  gives 33,330.091**, because those rows span rolling twelve-month windows that reach outside
  2025 and overlap each other. Summing across all four types gives **96,102.85 litres, 4.6×
  the answer**. I chose MONTH because I verified it tiles 2025 exactly: twelve
  non-overlapping periods with no gaps.
- *Which volume column — genuinely open.* The table states volume five ways. I lead with
  **litres**, because the schema calls it the only unit directly comparable across every
  bottle size, and explicitly warns that `raw_bottle_count` is not comparable across formats.
  But "volume" in the wine trade very often means nine-litre cases, which is described as
  the trade's usual comparison unit — and R03 in this same question set uses cases as its
  threshold unit. I am reporting all of them rather than pretending litres is the only
  reading; the spread between litres and cases is a factor of 9.
- *Provider and basis are named by the question* — PANEL_PROVIDER_A and DEPLETION — so those
  two filters are not my judgement. Both matter: this provider carries 11,772 DEPLETION rows
  against 2,616 for each of the other two, and the schema says the four bases are not
  comparable to each other.
- *No channel filter.* The question does not name one, so ON_TRADE and OFF_TRADE both count.
- *Rolled up via `producer_id` on the measurement row*, which the schema says is populated
  even where the provider cannot resolve a SKU. Walking up from `product_sku` instead would
  drop every row the provider could only resolve to producer level.

**Confidence:** medium. Period-type handling and the producer match I am confident about;
the volume unit is a real fork.

---

## T33

**Question:** What supply can we count on for SKU0003465 next quarter?

**SQL**

```sql
with latest as (
  select sf.forecast_bottles,
         row_number() over (
           partition by sf.product_sku_id, sf.sales_region_id,
                        sf.forecast_period_start_date
           order by sf.forecast_version desc) as rn
  from supply_forecast sf
  join product_sku ps using (product_sku_id)
  where ps.sku_code = 'SKU0003465'
    and sf.forecast_type = 'CONSTRAINED'
    and sf.forecast_period_start_date between date '2026-10-01' and date '2026-12-31'
)
select sum(forecast_bottles) as bottles_we_can_count_on
from latest where rn = 1;
```

**Result** — **11,586** bottles for 2026-Q4 (latest CONSTRAINED version of each of the three
months).

**Judgement calls**

- *"Can count on" is what makes this CONSTRAINED rather than the plain forecast.* The three
  types are alternative views of one period, not additive parts. CONSTRAINED is the view that
  accounts for what actually limits supply, so it is what you can commit to. BASELINE is the
  unconstrained starting point. This is the deliberate contrast with T14, which asks for "our
  forecast supply" of the same SKU and quarter; if both questions resolved to the same column
  the pair would be pointless. Latest version by type: BASELINE **20,298**, CONSENSUS
  **11,656**, CONSTRAINED **11,586**. Answering BASELINE here would overstate committable
  supply by 75%.
- *I re-derived this rather than inheriting T14's setup.* The version-collapsing mechanics
  are the same, but the type choice is the opposite one and rests on different wording. I
  want that on the record: CONSENSUS and CONSTRAINED happen to be within 0.6% of each other
  here, so the two questions produce near-identical numbers despite resolving to different
  columns — which means this pair would *not* discriminate between a correct and an incorrect
  answer on the number alone.
- *Versions collapsed to the latest per month.* Up to three revisions coexist. Summing every
  CONSTRAINED row without collapsing gives 30,545 for the quarter; summing everything
  regardless of type or version gives **124,802**, more than 10× the answer.
- *Latest by `forecast_version`, not `forecast_created_date`* — the two disagree in this
  data (2026-10-01 BASELINE v1 was created a day *after* v2), and the schema defines the
  version number as the revision counter.
- *`confidence_band` deliberately not filtered, though there is a real argument for it.*
  The schema says low-confidence rows are not committed to accounts, which is close to
  "count on". The chosen CONSTRAINED rows split HIGH 3,660 / LOW 6,060 / MEDIUM 1,866, so
  excluding LOW would give **5,526** — less than half. I did not filter, because the question
  asks what supply we can count on, and the forecast type is already the mechanism for that;
  applying both would be double-discounting. This is the weakest point in the answer and a
  defensible alternative reading.
- *Three months summed, one region only* (REG000000000038 for this SKU) — as in T14.

**Confidence:** medium. The mechanics are solid; the type choice rests on the wording
contrast with T14, and the confidence-band question is genuinely open.

---

## T34

**Question:** What's the total volume quota across the reps for this quarter?

**SQL**

```sql
select sum(rep_volume_bottles_goal) as total_rep_volume_quota
from quarterly_target_plan
where plan_quarter_code = '2026-Q3'
  and status <> 'SUPERSEDED';
```

**Result** — **129,367** bottles, across 30 account reps.

**Judgement calls**

- *"Across the reps" means adding up the individual quotas, not reading the team column.*
  This is the trap and it is the whole question. `team_volume_bottles_goal` on the same 30
  rows totals **725,927** — **5.6×** larger. The team columns are not the sum of the rep
  columns; they are a separate, larger goal set repeated on every row of the team, so
  summing them multiplies an already-team-level figure by the number of reps in the team. The
  phrase "across the reps" is aggregation language applied to the rep measure, not a
  synonym for "the team's".
- *This is T15 summed, and I checked that deliberately rather than assuming.* T15 returns 30
  rows of `rep_volume_bottles_goal`; this question asks for their total, and 129,367 is
  exactly that sum. The two answers are consistent by construction.
- *Volume, not listings; goal, not earned.* Same three-way column discipline as T15 —
  `rep_` / `volume_bottles` / `_goal`. `rep_volume_bottles_earned`, `_cap` and `_remaining`
  are all live alternatives on the same row and none of them is a quota.
- *SUPERSEDED excluded, and here it changes the number rather than just the row count.*
  2026-Q3 carries 24 superseded plan rows alongside the 30 active ones. Because this question
  sums rather than lists, including them would add real quota values for reps who already
  appear — a straightforward double-count. Summing all 54 rows gives a materially inflated
  total. The schema keeps superseded plans for audit, so they must be filtered at query time.
- *`forecast_volume_bottles_goal` not used.* It holds a revised goal where a quarter was
  reset partway through. The question asks for the quota, which I read as the standing goal.
- *No territory or team filter needed* — brand ambassadors never appear on this table, and
  ambassadors carry no numeric quota at all, so there is no second population being omitted.

**Confidence:** high.

---

## T35

**Question:** How many accounts did our ambassadors cover over the last six months?

**SQL**

```sql
select count(distinct trade_party_id) as accounts_covered
from ambassador_coverage_month
where month_date between date '2026-01-01' and date '2026-06-01';
```

**Result** — **1,126** accounts (the six full months January–June 2026).

**Judgement calls**

- *"The last six months" resolved as the six completed months, January to June 2026.* July
  is in progress, so including it would mix a part-month into a six-month window. The rolling
  alternative (February–July) gives **1,137**. Small difference, but it is a choice.
- *`month_date` is the first day of the covered month*, so a six-month window is expressed
  as `between '2026-01-01' and '2026-06-01'` — six month-start values, not a date range
  ending 2026-06-30. Writing it as a naive date range that stops at 2026-05-31 would silently
  drop June.
- *The null-month rows, and why I excluded them here but not in T07.* 320 rows sourced from
  the party flag alone carry `month_date is null` by design. Any month filter drops them:
  including them as well gives **1,159** (+33 accounts). In T07 the question named no period
  at all, so excluding them would have been an unforced error. Here the question *does* name
  a period, and a row that carries no month cannot be asserted to fall inside it. So I
  excluded them — but this is the trap working in reverse, and a reader who wants "every
  account under ambassador coverage in the period, however sourced" should use 1,159. I
  resolved the two questions differently on purpose and want that visible.
- *No `is_in_coverage_population` filter — a deliberate difference from T07.* T07 asked
  about the coverage *population*, which is what that flag defines. This question asks what
  the ambassadors **covered**, which I read as the accounts they actually worked, whether or
  not each formally counted towards the coverage denominator that month. Adding the flag
  gives **1,093**. Reasonable people would differ here.
- *Distinct accounts, not rows.* The table repeats an account once per month, so a six-month
  window holds roughly six rows per account. `count(*)` would be off by about 6×.
- *No filter on `field_representative_id`.* All rows carrying a month have an ambassador
  attached (the null-ambassador rows are exactly the null-month ones), so restricting to
  non-null ambassadors changes nothing — 1,126 either way. Checked.

**Confidence:** medium. The mechanics are certain; three separate reasonable readings land
between 1,093 and 1,159.

---

## T36

**Question:** How many visits did our reps actually make this quarter?

**SQL**

```sql
select count(*) as visits
from visit_activity
where visit_date between date '2026-07-01' and date '2026-09-30'
  and status = 'COMPLETED';
```

**Result** — **1,099** visits.

**Judgement calls**

- *"Actually" is the operative word and it settles the status filter.* Here, unlike T01 and
  T27, the question removes the ambiguity itself: only COMPLETED rows are visits that
  actually happened. All statuses gives **1,309** — 19% higher — and would include 2026-Q3
  visits still merely planned.
- *"This quarter" is 2026-Q3, and it is incomplete.* Today is 2026-07-27 and the latest
  visit in the database is 2026-07-24, so this figure covers less than one month of a
  three-month quarter. It is a quarter-to-date number, not a quarter number. That is not an
  error, but presenting 1,099 as "the quarter's visits" without that caveat would mislead —
  it will roughly triple by 30 September.
- *"Our reps" read as the whole field force*, consistent with T01 and for the same reason:
  no team is named, both teams write into this table, and other questions in the set name
  the account-rep team explicitly when they mean it.
- *`visit_date`*, per T27 — not `submitted_at`, `planned_date` or `recorded_at`.
- *A count of visits, not of accounts.* T37 asks the distinct-account version of almost the
  same question, which is the contrast being tested: 1,099 visits against 349 accounts.
- *No de-duplication needed* — no group visits exist in this data.

**Confidence:** high.

---

## T37

**Question:** How many different accounts did our reps see this quarter?

**SQL**

```sql
select count(distinct trade_party_id) as distinct_accounts_seen
from visit_activity
where visit_date between date '2026-07-01' and date '2026-09-30'
  and status = 'COMPLETED';
```

**Result** — **349** distinct accounts.

**Judgement calls**

- *"Different accounts" is a distinct count and must not be summed from the aggregate.*
  This is the trap. `rep_quarter_summary` carries a column literally called
  `distinct_account_count`, and summing it for 2026-Q3 gives **881** — but the schema says
  it is always 1 at that grain, because each row already *is* one account. Summing it just
  counts rows. Even taking the true distinct accounts from that table gives **651**, because
  its grain repeats an account across months, reps and channels, and it counts email and
  phone contacts as activity rather than visits. Neither figure answers this question.
- *`visit_activity` is the right source because the question says "see".* Seeing an account
  is a visit, which is the fact table. 349 against the aggregate's 651 is a large gap and
  the difference is a population difference, not an error in either — the aggregate is
  account-rep-only but channel-wide, the fact table is all-team but visit-only.
- *COMPLETED only.* A cancelled or still-planned visit is not an account seen. All statuses
  gives **400** distinct accounts, 15% higher.
- *Distinct on `trade_party_id`.* Note this counts anyone visited, which in principle
  includes INDIVIDUAL parties (a sommelier seen personally) as well as venues and outlets.
  The question says "accounts", so a stricter reading would join to `trade_party` and
  restrict to venues and outlets. I did not, because a visit row's party is the account
  visited and filtering it would silently drop legitimate field contact. Flagging it as the
  one place this could move.
- *Same quarter-to-date caveat as T36* — 2026-Q3 is under a month old, so 349 will grow.
- *"Our reps" — whole field force*, consistent with T01 and T36.

**Confidence:** medium-high. The distinct count is certain; the account-vs-any-party
question is open.

---

## T38

**Question:** Which region did each account-rep patch roll up into as at the middle of last year?

**SQL**

```sql
select t.territory_id, t.territory_code, t.territory_name,
       so.level_4_id, so.level_4_name as region
from territory t
join sales_organization so
  on so.sales_organization_id = t.sales_organization_id
 and so.valid_from_date <= date '2025-07-01'
 and so.valid_to_date   >  date '2025-07-01'
where t.territory_code like 'ACR-%'
order by t.territory_code;
```

**Result** — 22 ACR patches mapping into **4** regions.

| region | patches | codes |
|---|---|---|
| ACR Region 011 | 7 | ACR-004, 005, 007, 010, 011, 017, 020 |
| ACR Region 016 | 2 | ACR-012, 019 |
| ACR Region 021 | 6 | ACR-002, 006, 008, 009, 018, 021 |
| ACR Region 026 | 7 | ACR-000, 001, 003, 013, 014, 015, 016 |

**Judgement calls**

- *On the account-rep side "region" is level **4**, not level 3 — and this is the inverse of
  T23.* Level 3 is the *district* for account reps and the *region* for ambassadors. Since
  this question says "account-rep patch" and asks for the region, the answer is `level_4`.
  Taking `level_3` because it is the one the schema calls a region would give the four
  **districts** instead — the wrong management layer, with the right-looking cardinality
  (also 4), which makes it unusually hard to spot. I checked the actual node names to confirm:
  level 3 reads "ACR District 012/017/022/027" and level 4 reads "ACR Region 011/016/021/026".
- *"As at the middle of last year" resolved to 2025-07-01*, and I applied the org table's
  validity window rather than assuming today's structure. This matters in principle:
  `sales_organization` holds 62 rows of which **32 are a prior structure** closed off at
  `valid_to_date = 2025-01-01`. Had the question asked about mid-**2024**, the answer would
  have come from that prior structure and would be different.
- *In this case the as-at filter turns out to be a no-op, which I verified rather than
  assumed.* The current structure took force on 2025-01-01, so by July 2025 it was already
  the live one, and every territory points at a node in it. As-at-mid-2025 and as-at-today
  give the same mapping. I left the temporal predicate in the query because it is what makes
  the answer *correct* rather than *coincidentally right*.
- *ACR only.* The question says account-rep patch. AMB zones have `level_4` **null** —
  their tree is shallower and level 3 is already their region — so including them would add
  18 rows mapping to nothing.
- *Structure, not people.* This is a patch-to-region mapping and does not involve who held
  the patches in mid-2025; no join to any assignment table is needed or wanted.
- *All 22 ACR patches returned, including the 2 inactive ones*, consistent with T23.

**Confidence:** high.

---

## T39

**Question:** What were our sales last year?

**SQL**

```sql
select sum(net_sales_amount) as net_sales_2025
from invoice_line
where invoice_date between date '2025-01-01' and date '2025-12-31';
```

**Result** — **48,261,911.35 EUR**.

**Judgement calls**

- *Which revenue column, out of four that are all called sales by someone.* I took
  `net_sales_amount` — gross less both negotiated and promotional discount — which the
  schema names as what the business normally means by sales.

  | measure | 2025 |
  |---|---|
  | **net (chosen)** | **48,261,911.35** |
  | gross | 63,105,268.61 |
  | direct channel only | 24,206,192.76 |
  | net, excluding credit notes | 51,116,814.57 |

  Gross is 31% higher; direct-channel is half, and is a *subset* of net rather than an
  alternative total, so reporting it as "our sales" would halve the company.
- *Credit notes included.* They carry negative values, so including them nets returns and
  breakages out of revenue. Excluding them overstates by 5.9%. This is the single most
  common way to get this question wrong.
- *`invoice_date`, and the finance calendar is a non-issue here — checked.* The schema warns
  that `fiscal_year` need not match the calendar year, which would normally make "last year"
  ambiguous between the two. I tested it: **zero** of the 90,000 rows have `fiscal_year <>
  year(invoice_date)`, and likewise for `calendar_year`. So the finance and calendar years
  coincide in this extract and both routes give 48,261,911.35. Worth stating, because the
  ambiguity is real in the model even though it is inert in the data.
- *Currency.* All rows are EUR transaction and EUR reporting, so
  `net_sales_amount_reporting_currency` gives the identical figure. Verified.
- *No filters on channel, reason code, document type or company code.* The question is
  deliberately unqualified — "our sales", whole company, whole year — so narrowing it would
  answer something else. Note this means samples (2,788 lines) and breakages (2,688) are
  included at whatever value they carry.
- *`invoice_line`, not `order_line` or `depletion_measurement`.* The schema calls
  `invoice_line` the single source of truth for money the business recognises. The
  depletion table's `retail_value_reporting` is the largest sales figure in the schema and
  describes third-party market measurement, not our revenue.

**Confidence:** high.

---

## T40

**Question:** How many accounts can we email for the new-release campaign?

**SQL**

```sql
select count(distinct trade_party_id) as emailable_accounts
from party_contact_permission
where contact_channel  = 'EMAIL'
  and permission_type  = 'MARKETING'
  and permission_state = 'GRANTED'
  and is_latest_for_channel;
```

**Result** — **170** parties.

**This is the least determinate answer in the set, for two independent reasons.**

**Judgement calls**

- *There is no NEW_RELEASE permission type, so the campaign has to be mapped.* The permitted
  values are ALLOCATION_OFFER, EVENT_INVITE and **MARKETING** — while
  `outbound_message.message_type` separately has a NEW_RELEASE value. A new-release
  announcement is marketing, so I mapped it to MARKETING. That mapping is a judgement, not a
  lookup. Reading it as "any granted email permission regardless of type" gives **501**.
- *`is_latest_for_channel` does not do what this question needs, and I want this on the
  record.* The table's grain is party × channel × **type**, but the flag is latest per
  *channel* — I verified it is true on exactly one row per (party, channel), across all
  types. So requiring the latest email row to be MARKETING conflates two independent things,
  and it under-counts: **114 parties** hold a GRANTED MARKETING email permission on a row
  that is not flagged latest. Worse, the flag does not track `captured_date` — I found a
  party whose flagged-latest EMAIL row was captured 2023-11-05 while its unflagged MARKETING
  row was captured 2024-08-13.

  The three defensible readings:

  | reading | parties |
  |---|---|
  | latest-for-channel row is MARKETING + GRANTED (**chosen**) | **170** |
  | most recent EMAIL+MARKETING row per party, by `captured_date`, is GRANTED | 223 |
  | any GRANTED EMAIL+MARKETING row exists, no currency filter | 247 |

  I chose the flag-based reading because the flag is the currency mechanism the schema
  provides and because 1,412 of 2,753 permission rows are superseded — ignoring currency
  entirely would count withdrawn-then-superseded consents. But I think the by-date reading
  (223) is arguably more faithful to the question, and I am not confident enough to prefer
  it silently.
- *Some state filter is essential.* The four states are GRANTED (1,682), PENDING (715),
  WITHDRAWN (225) and DENIED (131). Only GRANTED permits contact; treating PENDING as
  permission would be a compliance failure, not just a wrong number.
- *Expiry checked and inert.* 1,388 rows carry an `expiry_date` and **none** is in the past
  as of 2026-07-27. So `expiry_date is null or expiry_date >= today` changes nothing here. I
  checked rather than assuming, because it would matter on a later extract.
- *"Accounts" — the 170 includes 56 INDIVIDUAL parties.* Restricting to venues and outlets,
  as I did for T17 and B08, gives **102**. I left the broader figure as the headline because
  a marketing email list is genuinely sent to people as well as to businesses, and the
  permission table is party-level. But this is inconsistent with how I read "accounts" in
  T17/B08, and I would rather flag the inconsistency than hide it: on the T17 reading the
  answer is 102.
- *Not cross-checked against `party_affiliation.is_contactable_by_email`.* That column
  exists and the schema says it may contradict the party-level permission record. The
  question is about accounts, and the affiliation flag is about a person at an outlet, so I
  did not intersect them — but a strict compliance answer might.
- *`trade_party.email` populated on all 1,800 rows*, so no one drops out for want of an
  address. Checked.

**Confidence:** low. The number depends on a type mapping the schema does not supply, a
currency flag that does not match the question's grain, and the account-population boundary.
Defensible answers span 102 to 501.

---

## R01

**Question:** How many restaurants did each rep visit last quarter?

**SQL**

```sql
select va.field_representative_id, fr.full_name,
       count(distinct va.trade_party_id) as restaurants_visited,
       count(*)                          as visits
from visit_activity va
join field_representative fr
  on fr.field_representative_id = va.field_representative_id
join trade_party tp on tp.trade_party_id = va.trade_party_id
where tp.venue_category = 'RESTAURANT'
  and va.visit_date between date '2026-04-01' and date '2026-06-30'
  and va.status = 'COMPLETED'
group by 1, 2
order by restaurants_visited desc;
```

**Result** — 41 reps; 817 restaurant visits to distinct restaurants as below.

| rep | name | restaurants | visits |
|---|---|---|---|
| FR000000000001 | Rep 1 | 44 | 160 |
| FR000000000031 | Rep 31 | 40 | 113 |
| FR000000000002 | Rep 2 | 27 | 67 |
| FR000000000003 | Rep 3 | 23 | 49 |
| FR000000000034 | Rep 34 | 20 | 27 |
| … | | | |
| FR000000000021 | Rep 21 | 2 | 2 |

**Judgement calls**

- *"How many restaurants" is a distinct count of venues, not a count of visits.* This is
  the substance of the question and the two differ by more than 2× in aggregate — 817 visits
  to far fewer distinct restaurants (Rep 1: 160 visits, 44 restaurants). I return the
  distinct count as the answer and the visit count alongside, because "how many restaurants
  did each rep visit" is genuinely about coverage.
- *"Restaurant" is `venue_category = 'RESTAURANT'`, which is narrower than "on-trade".*
  The on-trade formats are RESTAURANT (140), HOTEL (139), BAR (147), WINE_BAR (145) and
  CLUB (129). Reading "restaurants" loosely as all on-trade venues would multiply the answer
  by roughly five. The question names one format and I took it literally.
- *I did not use `service_style`.* It carries values like FINE_DINING, TRATTORIA and
  HOTEL_RESTAURANT, and `service_style_display` is described as hand-edited and prone to
  drift. `venue_category` is the clean categorical. A hotel whose service style is
  HOTEL_RESTAURANT is a hotel, not a restaurant, on this schema's terms.
- *Current venue category, not as at the time.* `trade_party` keeps no history, so the
  category is today's. `account_quarter_snapshot` does freeze `venue_category` at each
  quarter end and would allow an as-at-Q2 reading; I did not use it, because it would also
  restrict the population to accounts present in the snapshot and the question does not ask
  for a point-in-time view.
- *COMPLETED only*, and *no team filter* — "each rep" is unqualified, so all 41 reps with
  restaurant visits appear, ACR and AMB alike. Consistent with T01.
- *Reps with no restaurant visits are excluded.* 41 of 49 reps appear. The question asks how
  many each rep visited, not for a roster with zeros; T08 is the question that asks for that
  explicitly.

**Confidence:** high.

---

## R02

**Question:** List all our accounts.

**SQL**

```sql
select trade_party_id, party_name, party_type, status,
       venue_category, retail_format, city
from trade_party
where party_type in ('ON_TRADE_VENUE', 'OFF_TRADE_OUTLET')
order by trade_party_id;
```

**Result** — **1,200** accounts (700 on-trade venues, 500 off-trade outlets).

| id | name | type | status | category |
|---|---|---|---|---|
| TP000000000001 | Party 1 | ON_TRADE_VENUE | ACTIVE | WINE_BAR |
| TP000000000002 | Party 2 | ON_TRADE_VENUE | ACTIVE | BAR |
| TP000000000003 | Party 3 | ON_TRADE_VENUE | DORMANT | RESTAURANT |
| TP000000000004 | Party 4 | ON_TRADE_VENUE | ACTIVE | RESTAURANT |
| … (1,200 rows) | | | |

**Judgement calls**

- *"Accounts" excludes individuals and wholesalers — the same boundary as T17 and B08, and
  I applied it consistently.* `trade_party` holds 1,800 rows of four kinds. The schema's
  manifest calls the table "every **account**, **wholesaler** and **individual** contact we
  deal with", listing the three as distinct, so "account" means the venues and outlets.

  | population | rows |
  |---|---|
  | venues + outlets (**chosen**) | **1,200** |
  | venues + outlets + wholesalers | 1,280 |
  | every row in `trade_party` | 1,800 |

  Note that 1,280 — venues, outlets and wholesalers — is exactly the population
  `account_territory_daily` treats as accounts. So the warehouse itself uses the broader
  definition elsewhere, which is a real argument for 1,280 and against my choice. I stayed
  with 1,200 for consistency with how I read T17 and B08, and I am flagging the tension
  rather than presenting 1,200 as settled.
- *Individuals are the clear exclusion.* The 520 INDIVIDUAL rows are named people —
  sommeliers, buyers, owners — who influence listings without being accounts, and 490 of
  them cannot even raise an order.
- *No status filter.* "All our accounts" means all of them, so dormant (117), closed (45)
  and prospect (90) rows are included. Restricting to ACTIVE would give **948**. A prospect
  is arguably not yet an account, but the question says "all", so I did not narrow it.
- *No de-duplication on `parent_trade_party_id`.* Multi-site operators have parent rows in
  the same table. Each site is its own account and should be listed; rolling them up to
  parents would answer "how many customers" rather than "list our accounts".
- *Columns chosen for usefulness, not from the question.* It says only "list", so the
  column set is my judgement — identifier, name, type, commercial status, format and city.
  `venue_category` and `retail_format` are mutually exclusive by party type, so both are
  included and each is null for half the rows by design, not by omission.

**Confidence:** medium-high. The list is exact for the chosen population; the population
boundary is the open question, and 1,280 is a serious alternative.

---

## R03

**Question:** Which producers grew fastest in off-trade in the first half of this year against the second half of last year, on the panel provider's depletion figures, counting only producers doing at least 30 cases in the base period?

**SQL**

```sql
with periods as (
  select producer_id,
         sum(case when period_start_date between date '2025-07-01' and date '2025-12-31'
                  then nine_litre_case_equivalent else 0 end) as h2_2025_cases,
         sum(case when period_start_date between date '2026-01-01' and date '2026-06-30'
                  then nine_litre_case_equivalent else 0 end) as h1_2026_cases
  from depletion_measurement
  where data_source_name  = 'PANEL_PROVIDER_A'
    and measurement_basis = 'DEPLETION'
    and period_type       = 'MONTH'
    and trade_channel     = 'OFF_TRADE'
    and period_start_date between date '2025-07-01' and date '2026-06-30'
  group by 1
)
select p.producer_name, pe.h2_2025_cases, pe.h1_2026_cases,
       round(100.0 * (pe.h1_2026_cases - pe.h2_2025_cases) / pe.h2_2025_cases, 1)
         as growth_percent
from periods pe
join producer p using (producer_id)
where pe.h2_2025_cases >= 30
order by growth_percent desc;
```

**Result** — **97 producers** pass the threshold (of 110 with any off-trade measurement).
Ranked by growth:

| producer | H2 2025 cases | H1 2026 cases | growth |
|---|---|---|---|
| Producer 30 | 1,099.116 | 1,859.497 | **+69.2%** |
| Producer 8 | 431.203 | 715.624 | +66.0% |
| Producer 69 | 1,253.155 | 2,076.974 | +65.7% |
| Producer 62 | 948.942 | 1,529.265 | +61.2% |
| Producer 20 | 982.950 | 1,532.898 | +55.9% |
| Producer 12 | 728.499 | 1,135.142 | +55.8% |
| Producer 79 | 521.929 | 799.122 | +53.1% |
| Producer 46 | 661.092 | 992.485 | +50.1% |
| Producer 3 | 968.501 | 1,398.855 | +44.4% |
| Producer 44 | 396.526 | 551.665 | +39.1% |
| … | | | |
| Producer 84 | 163.437 | 102.921 | −37.0% |

**Judgement calls**

- *The two periods.* "First half of this year" = 2026-01-01 to 2026-06-30; "second half of
  last year" = 2025-07-01 to 2025-12-31, which is the base. Both are complete in the data —
  MONTH-type depletion runs to 2026-06-30 — so neither half is truncated. Worth checking,
  because a partial comparison period would distort every growth rate.
- *`period_type = 'MONTH'`, the same pin as T12 and T31.* Without it the QUARTER,
  YEAR_TO_DATE and MOVING_ANNUAL restatements of the same trade are added on top, roughly
  tripling both halves. MOVING_ANNUAL is especially corrosive here because its rolling
  twelve-month windows straddle the H1/H2 boundary, so it would contaminate each period with
  the other.
- *"At least 30 cases" read as `nine_litre_case_equivalent >= 30` — a judgement.* The table
  offers two case-like measures: `nine_litre_case_equivalent`, described as the trade's usual
  comparison unit, and `pack_level_units`, cases in whatever pack the market sells. I used
  the nine-litre equivalent because it is the standard trade unit and the only one comparable
  across formats. The threshold is undemanding either way: 97 of 110 producers clear it, so
  the choice removes 13 producers rather than reshaping the ranking.
- *The threshold applies to the **base** period only, as the question states* — H2 2025, not
  H1 2026 and not both. This matters: it is what stops a producer appearing with explosive
  growth off a near-zero base while allowing genuine new entrants to be excluded. I applied
  it exactly as written.
- *Growth measured in the same unit as the threshold.* Simple percentage change in
  nine-litre cases. Measuring growth in litres or in value would give a different ranking;
  using cases keeps the metric and its filter consistent.
- *`trade_channel = 'OFF_TRADE'`* as named. The table splits ON_TRADE and OFF_TRADE evenly
  (20,274 rows each), so omitting the filter would roughly double both halves and blend two
  different markets.
- *Provider and basis named by the question* — PANEL_PROVIDER_A, DEPLETION.
- *Rolled up on `producer_id` from the measurement row*, which is populated even where the
  provider cannot resolve a SKU, so nothing is lost. Names resolved afterwards by join, which
  sidesteps the Producer 12 / Producer 120 prefix trap entirely.
- *No division-by-zero risk*, since every included producer has base cases ≥ 30.
- *"Fastest" left as relative growth, and I did not cut the list.* The question does not say
  how many to return, so I returned all 97 ranked rather than imposing a top-N. Relative
  growth favours small producers over large absolute gainers; Producer 30 happens to be
  large as well as fastest-growing, so the two readings agree at the top here.

**Confidence:** medium-high. The period, channel, provider, basis and threshold handling I am
confident about; the case-unit choice is the one open judgement, and it affects membership at
the margin rather than the ranking.

---

*End of blind check. 49 questions: T01–T23, T25–T31, T33–T40, R01–R03, B01–B08.*
