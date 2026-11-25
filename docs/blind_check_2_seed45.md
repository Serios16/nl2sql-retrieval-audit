# Blind answers — session blind2 (seed45)

Database: `~/blind/wine.duckdb`, opened read-only. "Today" = **2026-07-24**, always written as a literal.
Conventions used throughout (unless a question's notes say otherwise):
- This year = 2026, last year = 2025 (calendar). This quarter = 2026-Q3 (2026-07-01..2026-09-30; data runs to 2026-07-24). Last quarter = 2026-Q2. This month = July 2026, last month = June 2026. Next quarter = 2026-Q4.
- "Account rep" / "reps" = field team **ACR**, taken from `split_part(territory_code,'-',1)`. Each person is on exactly one team in both assignment tables, so current and historic team resolution agree (30 ACR, 19 AMB, 12 `_OPEN` posts with no assignment).
- Validity windows in `territory_assignment_history` are half-open: `valid_from_date <= d < valid_to_date`. One version's `valid_to_date` equals the next one's `valid_from_date`, so that's the only reading that avoids double-counting. I use the `valid_*` pair, which the schema calls the one the load logic uses.
- Sales = `invoice_line.net_sales_amount`, summed over every document type, so credit notes (negative values) come off. That's what "net of returns" means here. Everything is EUR, so the reporting-currency column gives the same figure.
- "Actually happened" visits = `visit_activity.status='COMPLETED'` on `visit_date`. Events that ran = `tasting_event.status IN ('HELD','RECONCILED')` on `actual_start_date`.

---

## T21. Who's responsible for territory TER000000000009 as of the start of May this year?
```sql
SELECT DISTINCT field_representative_id
FROM territory_assignment_history
WHERE territory_id = 'TER000000000009'
  AND valid_from_date <= DATE '2026-05-01'
  AND valid_to_date   >  DATE '2026-05-01';
```
**Result: 1 row** → `FR000000000009`

**Ambiguity notes**
- I took the date as 2026-05-01 and used the history table with the `valid_*` pair. The `effective_*` pair gives the same answer here: FR009 is open-ended from 2025-09-07/15, and FR006's last spell ended 2026-02-15.
- Trap I avoided: `territory_assignment_current` also has FR000000000004 as COVER (rank 2) with `assignment_start_date` 2026-05-02. That's the day after the as-of date, and the current table isn't a point-in-time source anyway. If "start of May" were read loosely as early May, FR004 would come in as cover. I kept to the PRIMARY holder on 1 May.

## T22. Which rep held territory TER000000000009 during the first quarter of last year?
```sql
SELECT DISTINCT field_representative_id
FROM territory_assignment_history
WHERE territory_id = 'TER000000000009'
  AND valid_from_date <= DATE '2025-03-31'
  AND valid_to_date   >  DATE '2025-01-01'
ORDER BY 1;
```
**Result: 2 rows** → `FR000000000006`, `FR000000000009`

**Ambiguity notes**
- Two PRIMARY intervals cover the whole of 2025-Q1: FR006 (2024-04-16 → 2026-02-24, version TAH035) and FR009 (2024-05-16 → 2025-06-15, version TAH061). Both overlap the entire quarter, so I can't pick one without inventing a rule. I return both. This is a data overlap: two primaries on one patch at once.
- The question says "which rep" (singular). If one has to be chosen, nothing in the schema supports a tie-break. FR009 is the territory's long-run main holder; FR006 left the patch in 2026.
- "During" read as "overlapping any part of the quarter". "Held for the whole quarter" gives the same two reps.

## T23. How many patches sit under each account-rep district?
```sql
SELECT so.level_3_name AS district_name, COUNT(*) AS patches
FROM territory t
JOIN sales_organization so ON so.sales_organization_id = t.sales_organization_id
WHERE split_part(t.territory_code,'-',1) = 'ACR'
GROUP BY 1 ORDER BY 1;
```
**Result: 4 rows**
| district_name | patches |
|---|---|
| ACR District 012 | 8 |
| ACR District 017 | 7 |
| ACR District 022 | 3 |
| ACR District 027 | 4 |

**Ambiguity notes**
- "Patch" = an ACR `territory` row. The schema calls territories "the patches the field is divided into". Every territory's `sales_organization_id` points at a node_level-3 district in the current (2025-01-01 → 9999-12-31) structure, so the join is clean.
- `level_3` = district on the ACR side only. I filtered to ACR so the AMB level-3 regions stay out (trap 12).
- One territory (TER000000000005, under District 017) has been inactive since 2026-03-27. With active patches only, District 017 has **6**. I counted every territory, since retired ones stay for history and the question doesn't say "active". This is the main open choice.
- Rejected reading: counting `sales_organization` node_level-1 "ACR Patch …" nodes. That gives exactly 1 per district, and those nodes aren't what territories hang from.

## T25. How much Chateau Reserve 3 did we sell last year, net of returns?
```sql
SELECT SUM(il.net_sales_amount) AS net_sales
FROM invoice_line il
JOIN product_sku s USING (product_sku_id)
JOIN vintage v     USING (vintage_id)
JOIN label l       USING (label_id)
WHERE l.label_name = 'Chateau Reserve 3'
  AND il.invoice_date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31';
```
**Result: 1 row** → **962,271.18** (EUR). For reference: 16,448 invoiced bottles across 617 lines.

**Ambiguity notes**
- Exact name match on purpose: "Chateau Reserve 3 Grand Cru" (LB…897) also exists, and `LIKE 'Chateau Reserve 3%'` would merge it in (the prefix trap).
- "How much" read as money (net sales). If it means volume, the answer is 16,448 bottles.
- Date = `invoice_date` (revenue recognition). In 2025, calendar_year and fiscal_year give the same total, so the finance-calendar question doesn't change anything here.
- "Net of returns" = every row is summed, credit notes included as negatives. No `order_reason_code` filter is applied: SAMPLE and BREAKAGE invoices are still sales documents.

## T26. Sales of Cuvee 15 last year, net of returns, by vintage year
```sql
SELECT v.vintage_year, SUM(il.net_sales_amount) AS net_sales
FROM invoice_line il
JOIN product_sku s USING (product_sku_id)
JOIN vintage v     USING (vintage_id)
JOIN label l       USING (label_id)
WHERE l.label_name = 'Cuvee 15'
  AND il.invoice_date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31'
GROUP BY 1 ORDER BY 1;
```
**Result: 1 row** → `vintage_year = NULL`, net_sales **445,623.15**

**Ambiguity notes**
- Cuvee 15 isn't vintage-dated (`is_vintage_dated = false`). Its only vintage row is the non-vintage placeholder (`vintage_year NULL`, `is_non_vintage = true`). The honest answer is therefore one NULL / "non-vintage" bucket. Inner-joining on a non-null year or filtering `vintage_year IS NOT NULL` would return nothing, which is the NV trap.
- Exact name match keeps out Cuvee 150–159.

## T27. How many visits actually happened last month?
```sql
SELECT COUNT(*) FROM visit_activity
WHERE status = 'COMPLETED'
  AND visit_date BETWEEN DATE '2026-06-01' AND DATE '2026-06-30';
```
**Result: 1 row** → **1,692**

**Ambiguity notes**
- Both field teams are counted, because the question doesn't name one. ACR-only would be lower.
- `visit_date` rather than planned/recorded/submitted dates. PLANNED (116), IN_PROGRESS (52) and CANCELLED (108) are excluded. Every row is standalone, so there are no group-visit parents to remove.

## T28. How many events did we run last month?
```sql
SELECT COUNT(*) FROM tasting_event
WHERE status IN ('HELD','RECONCILED')
  AND actual_start_date BETWEEN DATE '2026-06-01' AND DATE '2026-06-30';
```
**Result: 1 row** → **28** (15 HELD + 13 RECONCILED)

**Ambiguity notes**
- Date = `actual_start_date`, which the schema calls the date the business means. Using `planned_start_at` would also give 28 HELD/RECONCILED, but a different set of events.
- 4 CANCELLED events in June are excluded. No event has a parent, so the roadshow/series question doesn't arise.

## T29. How many people came to the events we ran last quarter, across every type of event?
```sql
SELECT SUM(actual_attendee_count) AS attendees
FROM tasting_event
WHERE status IN ('HELD','RECONCILED')
  AND actual_start_date BETWEEN DATE '2026-04-01' AND DATE '2026-06-30';
```
**Result: 1 row** → **6,966** (100 events: Winemaker dinner 1,954; Portfolio showcase 1,741; Trade tasting 1,194; Masterclass 1,118; Staff training 959)

**Ambiguity notes**
- "Came" = `actual_attendee_count`: counted at the door, walk-ins included. Not invited, registered (8,565) or estimated.
- Rejected source: `event_attendee`. For the same 100 events it has only 2,521 rows, of which 1,411 are CHECKED_IN. It's clearly partial, and summing per-person rows would undercount badly.
- It's a sum of headcounts, not distinct people. One person attending two events counts twice. Distinct people can't be derived reliably from the partial attendee table.

## T30. How many allocation offers did we send out in the first week of last month?
```sql
SELECT COUNT(*) FROM outbound_message
WHERE message_type = 'ALLOCATION_OFFER'
  AND dispatched_at >= TIMESTAMP '2026-06-01'
  AND dispatched_at <  TIMESTAMP '2026-06-08';
```
**Result: 1 row** → **75**

**Ambiguity notes**
- "Sent" = `dispatched_at` (when it actually left our system), not `scheduled_send_at` (which gives 70) and not `captured_at` (a feed stamp).
- "First week" = 1–7 June 2026. 1 June 2026 is a Monday, so calendar week and "first seven days" agree.
- I didn't filter on delivery_status: 57 DELIVERED, 9 DISPATCHED, 5 BOUNCED, 4 QUEUED. QUEUED rows oddly carry a dispatched_at. Dropping them gives **71**. Counting only offers that reached an inbox gives **57**.
- Rejected source: `allocation_line.offered_date`, which has 208 lines in the window. Those are allocation entitlements put to accounts, not messages sent.

## T31. What was Producer 12's total depletion volume last year, on the panel provider's depletion figures?
```sql
SELECT SUM(nine_litre_case_equivalent) AS nine_litre_cases
FROM depletion_measurement
WHERE data_source_name = 'PANEL_PROVIDER_A'
  AND measurement_basis = 'DEPLETION'
  AND period_type = 'MONTH'
  AND producer_id = 'PRD000000000012'
  AND period_start_date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31';
```
**Result: 1 row** → **1,177.973** nine-litre cases (same measurement: 10,601.752 litres; 14,135.671 raw bottles; 48 rows)

**Ambiguity notes**
- "Panel provider" = `data_source_name='PANEL_PROVIDER_A'`, the only source named that way. Besides it there's a distributor feed and a scan provider. "Depletion figures" = `measurement_basis='DEPLETION'`. PANEL_ESTIMATE is a different basis, even though "panel" appears in its name.
- `period_type='MONTH'` only, because the QUARTER, YTD and MOVING_ANNUAL rows overlap the same days. I assigned periods by `period_start_date`, since period_end_dates are irregular (Jan ends 30 Jan, Feb ends 2 Mar).
- The unit is the big open choice. I picked nine-litre case equivalents as "the trade's usual comparison unit", and R03's "30 cases" points to cases. The litre figure is also reported, in case "volume" was meant literally.
- Producer 12 = PRD…012 by exact name. "Producer 120" is excluded.
- Both channels (ON_TRADE and OFF_TRADE) and all sub-channels are summed. Sub-channel rows are distinct cells, not subtotals.

---

## T33. What supply can we count on for SKU0003114 next quarter?
```sql
SELECT f.forecast_period_start_date, f.sales_region_id, f.forecast_version,
       f.forecast_created_date, f.confidence_band, f.forecast_bottles
FROM supply_forecast f
JOIN product_sku s USING (product_sku_id)
WHERE s.sku_code = 'SKU0003114'
  AND f.forecast_type = 'CONSTRAINED'
  AND f.confidence_band IN ('HIGH','MEDIUM')
  AND f.forecast_period_start_date BETWEEN DATE '2026-10-01' AND DATE '2026-12-31'
QUALIFY f.forecast_version = MAX(f.forecast_version)
        OVER (PARTITION BY f.product_sku_id, f.sales_region_id, f.forecast_period_start_date);
-- total = SUM(forecast_bottles) over the rows above
```
**Result: 1 row** → period 2026-10-01, REG000000000033, version 2, HIGH, **4,334 bottles**

**Ambiguity notes**
- **ID trap:** `sku_code` 'SKU0003114' is `product_sku_id` 'SKU000000003115'. I matched on sku_code, since that's what accounts quote.
- "Can count on" read as the **CONSTRAINED** view (supply after constraints) with LOW confidence excluded, because the schema says "low-confidence rows are not committed to accounts". This is my judgement. The consensus figure for the same period is 6,902 (MEDIUM, the T14 counterpart) and the baseline is 4,683 (LOW).
- **Version conflict:** for the Q4 constrained forecast, version 2 (4,334) was created 2026-08-28 and version 1 (1,314) on 2026-09-02, so version number and created date disagree about which is newest. I took the highest `forecast_version` as the latest revision. Taking the latest `forecast_created_date` instead gives **1,314**. Both rows are HIGH confidence.
- Both Q4 forecast versions are created after "today" (Aug/Sep 2026). A strict as-of-2026-07-24 filter would leave **no forecast at all**. I ignored the created date as an as-of filter.
- Next quarter = 2026-Q4. Only an October period row exists. One region only.

## T34. What's the total volume quota across the reps for this quarter?
```sql
SELECT SUM(rep_volume_bottles_goal) AS total_volume_quota
FROM quarterly_target_plan
WHERE plan_quarter_code = '2026-Q3' AND status = 'ACTIVE';
```
**Result: 1 row** → **118,393 bottles** (30 plans, 30 distinct ACR reps)

**Ambiguity notes**
- I sum `rep_volume_bottles_goal`, the individual quotas. Summing `team_volume_bottles_goal` would be several times too large (trap 1), and listing goals are the wrong family (trap 2).
- 18 SUPERSEDED rows for 2026-Q3 (76,061 bottles) are excluded. Including them double-counts quota sheets. ACTIVE gives exactly one plan per rep×territory.
- `forecast_volume_bottles_goal` (the reforecast) equals the original goal on every row, so it makes no difference.

## T35. How many accounts did our ambassadors cover over the last six months?
```sql
SELECT COUNT(DISTINCT trade_party_id)
FROM ambassador_coverage_month
WHERE month_date BETWEEN DATE '2026-01-01' AND DATE '2026-06-01'
   OR month_date IS NULL;           -- PARTY_FLAG_ONLY rows carry no month by design
```
**Result: 1 row** → **1,176**

**Ambiguity notes (low trust — several defensible answers)**
- Window = the last six **complete** months, Jan–Jun 2026. Feb–Jul 2026, which includes the part-month of July, gives 1,134 without the undated rows.
- **Undated rows:** I kept the PARTY_FLAG_ONLY rows (`month_date` NULL). The table defines them as part of the coverage denominator, and a month filter that drops them is the documented deflation trap (13). Dated rows only gives **1,138**.
- **Population flag:** I didn't filter `is_in_coverage_population`, reading "cover" as "responsible for" (the table's stated meaning). Requiring the flag gives **1,137** with undated rows, or **1,102** dated only.
- The count is distinct accounts, not rows, so there's no snapshot inflation.

## T36. How many visits did our reps actually make this quarter?
```sql
SELECT COUNT(*)
FROM visit_activity va
WHERE va.status = 'COMPLETED'
  AND va.visit_date BETWEEN DATE '2026-07-01' AND DATE '2026-07-24'
  AND va.field_representative_id IN (
      SELECT c.field_representative_id
      FROM territory_assignment_current c JOIN territory t USING (territory_id)
      WHERE split_part(t.territory_code,'-',1) = 'ACR');
```
**Result: 1 row** → **703**

**Ambiguity notes**
- "Our reps" = the account-rep team (ACR). Ambassadors are "brand ambassadors" in this domain. Counting both teams gives **1,216**.
- "Actually make" = COMPLETED only. Quarter to date ends 2026-07-24, which is also the data's max visit_date.
- Team membership comes from current assignments. Nobody has changed team in the history table, so resolving the team at the visit date gives the same result.
- Rejected source: `rep_quarter_summary`. Its `visit_count` includes cancelled visits, and its own grain makes summing risky.

## T37. How many different accounts did our reps see this quarter?
```sql
SELECT COUNT(DISTINCT va.trade_party_id)
FROM visit_activity va
WHERE va.status = 'COMPLETED'
  AND va.visit_date BETWEEN DATE '2026-07-01' AND DATE '2026-07-24'
  AND va.field_representative_id IN (
      SELECT c.field_representative_id
      FROM territory_assignment_current c JOIN territory t USING (territory_id)
      WHERE split_part(t.territory_code,'-',1) = 'ACR');
```
**Result: 1 row** → **257** (219 on-trade venues, 33 off-trade outlets, 5 wholesalers)

**Ambiguity notes**
- Same team and status choices as T36. No INDIVIDUAL parties were visited, so the "account" definition doesn't matter.
- "See" = completed visits. Phone and video calls count too, since the question has no channel filter. In-person only would be lower.

## T38. Management structure mid last year: which region did each account-rep patch roll up into?
```sql
SELECT level_1_name AS patch_name, level_4_name AS region_name
FROM sales_organization
WHERE node_level = 1
  AND split_part(level_1_name,' ',1) = 'ACR'
  AND valid_from_date <= DATE '2025-07-01'
  AND valid_to_date   >  DATE '2025-07-01'
ORDER BY 1;
```
**Result: 4 rows**
| patch_name | region_name |
|---|---|
| ACR Patch 012 | ACR Region 011 |
| ACR Patch 017 | ACR Region 016 |
| ACR Patch 022 | ACR Region 021 |
| ACR Patch 027 | ACR Region 026 |

**Ambiguity notes (low trust)**
- "Middle of last year" = 2025-07-01. The structure in force then is the 2025-01-01 → 9999-12-31 version. The 2023-01-01 → 2025-01-01 version (Patch 048/053/…) must be excluded, or a patch's history double-counts.
- On the ACR side, region = **level_4** (level_3 is the district). Picking level_3 would return district names, which is trap 12.
- "Patch" read as the management-structure patch node (node_level 1). The question is explicitly about "the management structure as it stood", and only `sales_organization` is versioned. **Alternative reading:** each ACR `territory` joined through `territory.sales_organization_id` to its district node, then that node's level_4_name. That gives **22 rows** (e.g. ACR Territory 0 → ACR Region 011, ACR Territory 1 → ACR Region 016, …). It matches the 4-region mapping above. For T23 I used territories, because "patches sit under each district" counts the field patches. I flag the inconsistency on purpose: the two questions read most naturally against different objects.

## T39. What were our sales last year, net of returns?
```sql
SELECT SUM(net_sales_amount) AS net_sales
FROM invoice_line
WHERE invoice_date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31';
```
**Result: 1 row** → **42,823,787.60 EUR**

**Ambiguity notes**
- Measure = `net_sales_amount` (gross less both discounts), credit notes included as negatives. Not gross, not direct-channel, not depletion retail value.
- Calendar year by `invoice_date`. `calendar_year = 2025` and `fiscal_year = 2025` give the identical total, so the finance-calendar trap doesn't bite for this year.
- All transaction currencies are EUR, so the reporting-currency column gives the same total.
- No `order_reason_code` exclusions (SAMPLE, BREAKAGE are still billed).

## T40. How many accounts can we currently email?
```sql
SELECT COUNT(DISTINCT p.trade_party_id)
FROM party_contact_permission p
JOIN trade_party tp USING (trade_party_id)
WHERE p.contact_channel = 'EMAIL'
  AND p.is_latest_for_channel
  AND p.permission_state = 'GRANTED'
  AND (p.expiry_date IS NULL OR p.expiry_date >= DATE '2026-07-24')
  AND tp.party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER');
```
**Result: 1 row** → **332** (189 venues, 126 outlets, 17 wholesalers)

**Ambiguity notes**
- "Currently" = the latest permission row per party and channel (`is_latest_for_channel`, verified unique per party×channel), in state GRANTED and not expired. No GRANTED row has expired as of today. Older GRANTED rows superseded by DENIED or WITHDRAWN are excluded.
- `is_latest_for_channel` is per channel, not per permission_type. So a party whose latest email row is a GRANTED ALLOCATION_OFFER counts, even without a marketing consent. I read "can email" as "any live email permission".
- "Accounts" = non-individual parties. Including individual contacts gives **477**. Excluding CLOSED accounts gives 321.
- Every qualifying party has a non-null `trade_party.email`. The contradicting per-outlet flags in `party_affiliation.is_contactable_by_email` were not used.

## R01. How many restaurants did each rep visit last quarter?
```sql
WITH acr AS (
  SELECT DISTINCT c.field_representative_id
  FROM territory_assignment_current c JOIN territory t USING (territory_id)
  WHERE split_part(t.territory_code,'-',1) = 'ACR')
SELECT a.field_representative_id, COUNT(DISTINCT va.trade_party_id) AS restaurant_count
FROM acr a
LEFT JOIN visit_activity va
  ON va.field_representative_id = a.field_representative_id
 AND va.status = 'COMPLETED'
 AND va.visit_date BETWEEN DATE '2026-04-01' AND DATE '2026-06-30'
 AND va.trade_party_id IN (SELECT trade_party_id FROM trade_party
                           WHERE party_type = 'ON_TRADE_VENUE' AND venue_category = 'RESTAURANT')
GROUP BY 1 ORDER BY 1;
```
**Result: 30 rows** (22 non-zero; FR023–FR030 = 0). First rows: FR001 64, FR002 38, FR003 35, FR004 27, FR005 15, FR006 18, FR007 14, FR008 13, FR009 14, FR010 13, … FR022 5. Total 327.

**Ambiguity notes**
- Counts distinct restaurants, not visits. "How many restaurants" means distinct venues, so repeat visits aren't inflated.
- "Each rep" = all 30 ACR reps, with zeros kept (LEFT JOIN). FR023–FR030 hold quotas but have never recorded a visit. Inner-join semantics gives the 22 non-zero rows.
- Restaurant = current `trade_party.venue_category`. Using the frozen 2026-Q2 `account_quarter_snapshot.venue_category` gives the identical per-rep counts (total 327).
- ACR team only. Ambassadors excluded, since "rep" is used for account reps throughout.

## R02. List all our accounts — every venue, shop and wholesaler — with id and name
```sql
SELECT trade_party_id, party_name
FROM trade_party
WHERE party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')
ORDER BY trade_party_id;
```
**Result: 1,280 rows** (700 venues + 500 outlets + 80 wholesalers). First rows: TP000000000001 Party 1, TP000000000002 Party 2, TP000000000003 Party 3, …

**Ambiguity notes**
- Defined by `party_type`, so the 520 INDIVIDUAL contacts are excluded. Not defined by `places_orders`, which the schema says can disagree with party_type (some individuals have places_orders = true, which is T17's concern).
- All statuses are kept (ACTIVE, DORMANT, CLOSED, PROSPECT), because "all our accounts" has no status qualifier. Arguably PROSPECTs aren't yet accounts "we deal with". Dropping them would shrink the list.
- Trading name `party_name`, not `legal_name`.

## R03. Fastest-growing producers in off-trade, last six months vs the six before, panel depletion, base ≥ 30 cases
```sql
WITH d AS (
  SELECT producer_id,
         SUM(nine_litre_case_equivalent) FILTER (WHERE period_start_date BETWEEN DATE '2026-01-01' AND DATE '2026-06-30') AS cur,
         SUM(nine_litre_case_equivalent) FILTER (WHERE period_start_date BETWEEN DATE '2025-07-01' AND DATE '2025-12-31') AS base
  FROM depletion_measurement
  WHERE data_source_name = 'PANEL_PROVIDER_A'
    AND measurement_basis = 'DEPLETION'
    AND period_type = 'MONTH'
    AND trade_channel = 'OFF_TRADE'
  GROUP BY 1)
SELECT p.producer_name, ROUND(d.cur / d.base - 1, 4) AS growth
FROM d JOIN producer p USING (producer_id)
WHERE d.base >= 30
ORDER BY growth DESC;
```
**Result: 97 rows** (16 of 113 off-trade producers fall below 30 base cases). Top: Producer 19 +69.1% (645.2 → 1,091.3), Producer 64 +65.0%, Producer 38 +64.9%, Producer 73 +64.0%, Producer 18 +62.5%, Producer 80 +62.2%, Producer 90 +61.5%, Producer 67 +54.6%, Producer 28 +54.1%, Producer 20 +53.4%.

**Ambiguity notes**
- Windows: the last six **complete** months available. Depletion data ends in June 2026, and July is the current, unmeasured month. That gives Jan–Jun 2026 against Jul–Dec 2025.
- "Cases" = `nine_litre_case_equivalent`, the trade's comparison case. `pack_level_units` happens to carry the same values here. A 30-litre threshold would be nearly meaningless.
- MONTH rows only, to avoid overlapping QUARTER/YTD/MAT spans. Off-trade = `trade_channel='OFF_TRADE'`, all its sub-channels included. The data puts a "HORECA" sub-channel under OFF_TRADE, which I kept, since the channel column decides.
- Growth = relative change (cur/base − 1), not absolute cases. No top-N was asked for, so the full ranked list is returned. A "top 10" reading would truncate it.

---

## The five answers I trust least

1. **T35 (ambassador coverage, 1,176).** There are three independent switches: complete months or part-month July, keeping the undated PARTY_FLAG_ONLY rows, and the `is_in_coverage_population` flag. Together they give answers from 1,102 to 1,176, and each is defensible.
2. **T33 (supply we can count on, 4,334).** "Count on" might mean CONSTRAINED or CONSENSUS, with or without LOW rows. Version number and created date contradict each other (4,334 vs 1,314). Every Q4 forecast is also created after "today", so a strict as-of reading would return nothing.
3. **T38 (patch → region).** It's unclear whether "patch" means the sales_organization patch node (4 rows) or the ACR territory (22 rows). The region mapping is consistent either way, but the row set and patch names differ completely.
4. **T22 (holder of TER009 in 2025-Q1).** The data has two overlapping PRIMARY holders (FR006 and FR009) for the whole quarter. The question expects one rep, and nothing in the schema breaks the tie.
5. **T31 (Producer 12 depletion volume, 1,177.973).** Filters are solid (panel provider + DEPLETION basis + MONTH), but the unit isn't stated. Nine-litre cases, litres (10,601.752) and raw bottles (14,135.671) are all "volume".

Honourable mentions: **T23**, where including the one retired territory makes District 017 7 rather than 6. **T30**, which is 75, or 71 if the QUEUED rows that oddly carry a dispatched_at are excluded.
