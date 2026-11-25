# blind1 — blind seed answers (seed45)

Session blind1: T01–T20, B01–B08. Database ~/blind/wine.duckdb opened read-only. Files read: ~/blind/schema.md and ~/blind/gold_questions_blind.md only (build_meta.json was not opened; the date 2026-07-24 was taken from the task brief).

**Date conventions** (today = 2026-07-24, written as literals): this quarter = 2026-Q3 (2026-07-01..2026-09-30); last quarter = 2026-Q2 (2026-04-01..2026-06-30); last year = 2025; this month = July 2026; next quarter = 2026-Q4 (2026-10-01..2026-12-31). Calendar quarters, not fiscal periods.

**Global conventions**: 'completed visit' = visit_activity.status='COMPLETED', dated by visit_date. Sales = invoice_line.net_sales_amount (all rows EUR, so it equals the reporting-currency column), dated by invoice_date; 'net of returns' = credit notes included (they carry negative values). 'Accounts' = party_type in ON_TRADE_VENUE, OFF_TRADE_OUTLET, WHOLESALER (individuals excluded). Field team = representative_code without the _OPEN suffix. Team is taken from the territory_code prefix (ACR/AMB). Assignment-history intervals are treated as half-open [valid_from_date, valid_to_date), because each valid_to_date equals the next row's valid_from_date.

## T01

```sql
select v.field_representative_id, a.territory_id, count(*) as visit_count from visit_activity v join territory_assignment_current a on a.field_representative_id=v.field_representative_id and a.assignment_rank=1 where v.status='COMPLETED' and v.visit_date between date '2026-04-01' and date '2026-06-30' group by all order by 1,2
```

**Result**: 41 row(s). Columns: field_representative_id, territory_id, visit_count

```
FR000000000001 | TER000000000001 | 981
FR000000000002 | TER000000000002 | 494
FR000000000003 | TER000000000003 | 310
FR000000000004 | TER000000000004 | 212
FR000000000005 | TER000000000005 | 128
FR000000000006 | TER000000000006 | 128
FR000000000007 | TER000000000007 | 99
FR000000000008 | TER000000000008 | 99
FR000000000009 | TER000000000009 | 63
FR000000000010 | TER000000000010 | 52
... (31 more rows)
```

**Ambiguity notes**: 'Our reps' is read as all field representatives (both teams), because field_representative covers both teams and the question names no team. 'The patch they cover' is the rep's current patch: territory_assignment_current with assignment_rank=1, as the schema instructs (not assignment_start_date or is_current). T02 and T20 explicitly say 'at the time', so T01's wording points to the current assignment. Every rep has exactly one rank-1 row, so there is no fan-out. Total 4,957 completed visits. Alternative: account reps only (ACR prefix) gives 2,964, the same as T11. Cover (rank 2) patches are excluded.

## T02

```sql
select h.territory_id, count(*) as visit_count from visit_activity v join territory_assignment_history h on h.field_representative_id=v.field_representative_id and v.visit_date>=h.valid_from_date and v.visit_date<h.valid_to_date where v.status='COMPLETED' and v.visit_date between date '2025-07-01' and date '2025-09-30' group by 1 order by 1
```

**Result**: 37 row(s). Columns: territory_id, visit_count

```
TER000000000004 | 1222
TER000000000005 | 485
TER000000000006 | 346
TER000000000007 | 278
TER000000000008 | 257
TER000000000009 | 191
TER000000000010 | 33
TER000000000011 | 43
TER000000000012 | 31
TER000000000013 | 33
... (27 more rows)
```

**Ambiguity notes**: Q3 of last year = 2025-07-01..2025-09-30. 'Patch the rep held at the time' = territory_assignment_history joined on visit_date in [valid_from_date, valid_to_date). The schema calls that the pair the load logic uses; the effective_* and system_* pairs were not used. Overlapping intervals (a rep with a PRIMARY patch plus a COVER/SHARED patch on the same day) mean some visits are credited to two territories: 4,060 distinct visits become 4,372 territory-visit credits. I kept that, because the question asks per territory. A one-territory-per-visit rule would need a tie-break that the schema does not define. Includes both teams' territories. A closed-interval join (between) would give 4,401.

## T03

```sql
select trade_party_id as account_id, territory_id from account_territory_daily where snapshot_date=(select max(snapshot_date) from account_territory_daily) order by 1
```

**Result**: 1280 row(s). Columns: account_id, territory_id

```
TP000000000001 | TER000000000037
TP000000000002 | TER000000000010
TP000000000003 | TER000000000030
TP000000000004 | TER000000000024
TP000000000005 | TER000000000025
TP000000000006 | TER000000000038
TP000000000007 | TER000000000015
TP000000000008 | TER000000000029
TP000000000009 | TER000000000006
TP000000000010 | TER000000000020
... (1270 more rows)
```

**Ambiguity notes**: 'This month' = July 2026. The schema says account_territory_history lands about 8 days late and the current month is unreliable there, so I used account_territory_daily at its latest snapshot (2026-07-23, the only snapshot). One row per account, 1,280 accounts. COVER/SHARED rows were not filtered, because each account has one row anyway.

## T04

```sql
select count(distinct v.visit_activity_id) from visit_activity v join visit_product_line pl using(visit_activity_id) join product_sku s using(product_sku_id) join vintage vi using(vintage_id) join label l using(label_id) where v.status='COMPLETED' and pl.was_poured and l.colour='RED' and v.visit_date between date '2026-04-01' and date '2026-06-30'
```

**Result**: 1 row(s). Columns: count(DISTINCT v.visit_activity_id)

```
2776
```

**Ambiguity notes**: 'Poured' = visit_product_line.was_poured = true. 'Red wine' = label.colour='RED' (SKU→vintage→label). Counted DISTINCT visits to avoid line fan-out. Completed visits, last quarter by visit_date. I did not restrict to wine categories: a label with colour RED under a SPIRIT/VERMOUTH portfolio still counts, because colour is the attribute that says red (in this data colour is not consistent with beverage_category). Without the was_poured filter (shown or discussed) the count is 3,620.

## T05

```sql
select sum(i.net_sales_amount) from invoice_line i join trade_party t on t.trade_party_id=i.sold_to_trade_party_id where t.party_type='ON_TRADE_VENUE' and i.invoice_date between date '2026-04-01' and date '2026-06-30'
```

**Result**: 1 row(s). Columns: sum(i.net_sales_amount)

```
18144908.18
```

**Ambiguity notes**: 'On-trade venues' read as the buying party's party_type='ON_TRADE_VENUE' (sold_to_trade_party_id, the party sales reporting is cut by). The alternative is finance's distribution_channel_code='ON_TRADE', which gives 3,721,783.53. That code is unrelated to party_type in this data, but the question says 'venues'. Measure: net_sales_amount (what the business means by sales), with credit notes included so returns are netted. Dated by invoice_date (revenue recognition). posting_date and fiscal periods were not used.

## T06

```sql
with p as (select quarterly_target_plan_id, field_representative_id from quarterly_target_plan where plan_quarter_code='2026-Q3' and status='ACTIVE'), acc as (select distinct p.field_representative_id, a.trade_party_id from p join account_target_plan a using(quarterly_target_plan_id)) select acc.field_representative_id, sum(app.bottles_year_to_date) as bottles from acc join account_product_performance app using(trade_party_id) group by 1 order by 1
```

**Result**: 30 row(s). Columns: field_representative_id, bottles

```
FR000000000001 | 4370
FR000000000002 | 17924
FR000000000003 | 12871
FR000000000004 | 9400
FR000000000005 | 14499
FR000000000006 | 12988
FR000000000007 | 3561
FR000000000008 | 6567
FR000000000009 | 1940
FR000000000010 | 2728
... (20 more rows)
```

**Ambiguity notes**: 'Accounts they are working this quarter' = accounts on the rep's 2026-Q3 quota (account_target_plan under quarterly_target_plan with status='ACTIVE'; SUPERSEDED versions excluded). 'Year-to-date bottles' = account_product_performance.bottles_year_to_date (calendar YTD) summed over all labels at those accounts. Alternatives I rejected: rep_volume_bottles_earned on the plan (quarter-to-date, not YTD), and invoice_line YTD summed per account. Accounts are deduplicated per rep.

## T07

```sql
select count(distinct trade_party_id) from ambassador_coverage_month where is_in_coverage_population
```

**Result**: 1 row(s). Columns: count(DISTINCT trade_party_id)

```
1219
```

**Ambiguity notes**: From ambassador_coverage_month, is_in_coverage_population = true, no month filter, so the PARTY_FLAG_ONLY rows with a null month are kept. That is the mixed-grain trap: a month filter would drop them. Distinct accounts = 1,219. Alternatives: account_territory_history.was_in_coverage_population gives 1,230; excluding party-flag rows gives 1,200. No party_type filter.

## T08

```sql
with reps as (select distinct field_representative_id from quarterly_target_plan where plan_quarter_code='2026-Q3' and status='ACTIVE'), act as (select field_representative_id, sum(visit_count) vc from rep_quarter_summary where plan_quarter_code='2026-Q3' group by 1) select r.field_representative_id, coalesce(a.vc,0) as visit_count from reps r left join act a using(field_representative_id) order by 1
```

**Result**: 30 row(s). Columns: field_representative_id, visit_count

```
FR000000000001 | 247
FR000000000002 | 134
FR000000000003 | 86
FR000000000004 | 45
FR000000000005 | 35
FR000000000006 | 26
FR000000000007 | 26
FR000000000008 | 25
FR000000000009 | 33
FR000000000010 | 18
... (20 more rows)
```

**Ambiguity notes**: 'Every rep… including anyone who's done nothing' means starting from the plan population: reps with an ACTIVE 2026-Q3 quarterly_target_plan (30 account reps), left joined to rep_quarter_summary, which only holds reps who recorded something. Eight reps come out with 0. 'Recorded activity' = rep_quarter_summary.visit_count (any status, as recorded). The alternative completed_visit_count was not used, because the question says recorded rather than completed. Ambassadors are excluded, since they have no quota and are not in the summary. Q3 is partial (to 2026-07-24).

## T09

```sql
select sum(i.invoiced_bottles) from invoice_line i join product_sku s using(product_sku_id) join vintage vi using(vintage_id) join label l using(label_id) join portfolio p using(portfolio_id) where p.beverage_category='SPIRIT' and i.invoice_date between date '2025-01-01' and date '2025-12-31'
```

**Result**: 1 row(s). Columns: sum(i.invoiced_bottles)

```
306415
```

**Ambiguity notes**: 'Spirits' = portfolio.beverage_category='SPIRIT' via SKU→vintage→label→portfolio (the label's current portfolio). Bottles = invoice_line.invoiced_bottles summed with credit notes included (they are negative, so returns net off). Last year by invoice_date in 2025. Alternatives: label.colour='NOT_APPLICABLE' (described as 'for spirits', but not consistent with the category here) gives 62,556; a date-valid product_hierarchy_flat join gives 280,912; gross invoices only give 319,980.

## T10

```sql
select count(*) from calendar_date where is_trading_day and calendar_date between date '2026-04-01' and date '2026-06-30'
```

**Result**: 1 row(s). Columns: count_star()

```
77
```

**Ambiguity notes**: 'Selling days' = calendar_date.is_trading_day (days customers are open and visitable), not is_working_day (our own office/warehouse, 64 days). Q2 2026 calendar quarter.

## T11

```sql
select count(*) from visit_activity v where v.status='COMPLETED' and v.visit_date between date '2026-04-01' and date '2026-06-30' and exists (select 1 from territory_assignment_history h join territory t using(territory_id) where h.field_representative_id=v.field_representative_id and v.visit_date>=h.valid_from_date and v.visit_date<h.valid_to_date and split_part(t.territory_code,'-',1)='ACR')
```

**Result**: 1 row(s). Columns: count_star()

```
2964
```

**Ambiguity notes**: The team comes from the territory the rep held at visit time (history join, ACR prefix on territory_code). The current-assignment rank-1 route gives the same 2,964, and no rep has ever switched team in the history. Completed, last quarter by visit_date. The visit table has no team column.

## T12

```sql
select sum(d.wholesale_value_reporting) wholesale_value, sum(d.supplier_value_reporting) supplier_value, sum(d.retail_value_reporting) retail_value, sum(d.volume_litres) litres, sum(d.nine_litre_case_equivalent) cases9l, count(*) n from depletion_measurement d join portfolio p on p.portfolio_id=d.portfolio_id where d.data_source_name='PANEL_PROVIDER_A' and d.period_type='MONTH' and d.measurement_basis='DEPLETION' and d.period_start_date between date '2025-01-01' and date '2025-12-31' and p.beverage_category in ('STILL_WINE','SPARKLING_WINE','FORTIFIED_WINE')
```

**Result**: 1 row(s). Columns: wholesale_value, supplier_value, retail_value, litres, cases9l, n

```
12034396.93 | 7288696.04 | 20422274.72 | 909065.168 | 101007.234 | 3456
```

**Ambiguity notes**: I take 'Panel provider' to be data_source_name='PANEL_PROVIDER_A', 'monthly' to be period_type='MONTH' (so the overlapping QUARTER/YTD/MAT rows are not double-counted) and 'depletion figures' to be measurement_basis='DEPLETION'. Months starting in 2025. 'Our wines' = beverage_category in STILL_WINE, SPARKLING_WINE, FORTIFIED_WINE, via the depletion row's own portfolio_id. SPIRIT and VERMOUTH are excluded; including vermouth gives wholesale 15,304,437.92 and litres 1,155,447.07. The measure is the most ambiguous part. 'Sell through FOR' reads as a money value, and 'in the trade' suggests the wholesale price basis, so my headline answer is wholesale_value_reporting = 12,034,396.93 (local and reporting are the same in EUR). Supplier value 7,288,696.04, retail value 20,422,274.72, litres 909,065.168 and 9L cases 101,007.234 are given for comparison.

## T13

```sql
select trade_party_id as account_id, sum(shipped_bottles) as bottles_shipped from allocation_line where allocation_release_id=(select allocation_release_id from allocation_release where release_name='Release 101') group by 1 order by 1
```

**Result**: 54 row(s). Columns: account_id, bottles_shipped

```
TP000000000003 | 141
TP000000000019 | 62
TP000000000041 | 16
TP000000000063 | 116
TP000000000064 | 113
TP000000000094 | 93
TP000000000099 | 81
TP000000000156 | 23
TP000000000162 | 8
TP000000000171 | 57
... (44 more rows)
```

**Ambiguity notes**: Release 101 = allocation_release.release_name='Release 101' (AR000000000101). 'Actually got shipped' = allocation_line.shipped_bottles, not requested, allocated or accepted. Data conflict: 21 of the 54 lines have shipped_bottles > 0 but a null shipped_date ('null until it does'). I kept all 54 lines (total 3,890). Restricting to lines with a shipped_date leaves 33 accounts and 2,287 bottles. That strict reading is defensible too.

## T14

```sql
with f as (select f.*, row_number() over (partition by sales_region_id, forecast_period_start_date order by forecast_version desc) rn from supply_forecast f join product_sku s using(product_sku_id) where s.sku_code='SKU0003114' and f.forecast_type='CONSENSUS' and f.forecast_period_start_date between date '2026-10-01' and date '2026-12-31') select sum(forecast_bottles) from f where rn=1
```

**Result**: 1 row(s). Columns: sum(forecast_bottles)

```
6902
```

**Ambiguity notes**: supply_forecast periods are monthly, so next quarter = periods starting 2026-10-01..2026-12-01. forecast_type='CONSENSUS'. The latest revision is taken as the highest forecast_version per region and period (version numbers do not follow forecast_created_date order). Summed across regions; only one row exists (REG000000000033, October, v1 = 6,902). Caveat: that row's forecast_created_date is 2026-09-11, after 'today'. If you insist on forecasts known as of 2026-07-24, the answer is nothing or null. I did not apply that filter.

## T15

```sql
select field_representative_id, sum(rep_volume_bottles_goal) as quota from quarterly_target_plan where plan_quarter_code='2026-Q3' and status='ACTIVE' group by 1 order by 1
```

**Result**: 30 row(s). Columns: field_representative_id, quota

```
FR000000000001 | 3938
FR000000000002 | 4957
FR000000000003 | 5923
FR000000000004 | 4930
FR000000000005 | 3552
FR000000000006 | 3042
FR000000000007 | 3956
FR000000000008 | 3434
FR000000000009 | 2304
FR000000000010 | 4719
... (20 more rows)
```

**Ambiguity notes**: quarterly_target_plan for 2026-Q3 with status='ACTIVE' (SUPERSEDED versions excluded, which would otherwise double-count 14 reps). 'Own volume quota' = rep_volume_bottles_goal, not team_* and not listing_*. Goal rather than cap, and not the forecast (reforecast) goal; in Q3 the forecast goal equals the goal anyway. Summed per rep, one territory each.

## T16

```sql
select sum(l.dispatched_bottles) from sales_order o join order_line l using(sales_order_id) where o.order_date between date '2026-04-01' and date '2026-06-30' and o.status='DELIVERED'
```

**Result**: 1 row(s). Columns: sum(l.dispatched_bottles)

```
278226
```

**Ambiguity notes**: Orders placed last quarter by order_date. 'Actually receive' = bottles on orders that reached DELIVERED (the account signed for them; delivered_date is populated only on these), measured as order_line.dispatched_bottles rather than ordered or confirmed. Alternatives: dispatched bottles on all order statuses = 501,923 (the data has dispatched quantities even on DRAFT/CANCELLED orders), or invoiced bottles. Low confidence.

## T17

```sql
select count(*) from trade_party where party_type in ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER') and places_orders
```

**Result**: 1 row(s). Columns: count_star()

```
918
```

**Ambiguity notes**: Accounts = the three account party types. 'Place their own orders' = places_orders = true, which the schema says can disagree with party_type. All statuses counted, including closed and prospect. Individuals with places_orders = true (30) are excluded because the question limits it to venues, shops and wholesalers.

## T18

```sql
select count(distinct a.outlet_trade_party_id) from party_affiliation a join trade_party t on t.trade_party_id=a.outlet_trade_party_id where a.relationship_end_date is null and t.party_type<>'INDIVIDUAL'
```

**Result**: 1 row(s). Columns: count(DISTINCT a.outlet_trade_party_id)

```
864
```

**Ambiguity notes**: 'Have a contact at' = an outlet with a live party_affiliation (relationship_end_date null), distinct outlet_trade_party_id, non-individual outlets. 864; all affiliations are live, so the end-date filter changes nothing. I did not use party_contact_permission, which is about permission to contact, not having a contact person.

## T19

```sql
select count(*) from field_representative where representative_code not like '%\_OPEN' escape '\' and employment_end_date is null
```

**Result**: 1 row(s). Columns: count_star()

```
49
```

**Ambiguity notes**: 'People on the field team' = field_representative rows that are not vacant posts (representative_code without the _OPEN suffix; 12 vacant) and are still employed (employment_end_date null; all are). Both teams counted: 49. Everyone counted appears in territory_assignment_current.

## T20

```sql
select so.level_3_name as district_name, count(*) as visit_count from visit_activity v join territory_assignment_history h on h.field_representative_id=v.field_representative_id and v.visit_date>=h.valid_from_date and v.visit_date<h.valid_to_date join territory t on t.territory_id=h.territory_id join sales_organization so on so.sales_organization_id=t.sales_organization_id where v.status='COMPLETED' and v.visit_date between date '2026-04-01' and date '2026-06-30' and t.territory_code like 'ACR-%' group by 1 order by 1
```

**Result**: 4 row(s). Columns: district_name, visit_count

```
ACR District 012 | 1390
ACR District 017 | 1006
ACR District 022 | 461
ACR District 027 | 107
```

**Ambiguity notes**: 'Patch the rep held' = territory at visit time via territory_assignment_history (half-open valid_* pair). Districts exist only on the account-rep side (level 3 = district for ACR, region for AMB), so I restricted to ACR territories. District = sales_organization.level_3_name of the territory's sales_organization_id. Those nodes are themselves district-level (node_level 3) and valid from 2025-01-01, so no date join to the org was needed. The total of 2,964 matches T11, so there is no fan-out on the ACR side.

## B01

```sql
select count(*) from trade_party where party_type='WHOLESALER'
```

**Result**: 1 row(s). Columns: count_star()

```
80
```

**Ambiguity notes**: Every party with party_type='WHOLESALER', all statuses (65 active, 4 dormant, 7 prospect, 4 closed). If 'on our books' excludes closed or prospect, the answer is 69 or 73.

## B02

```sql
select producer_id, producer_name from producer where country_of_origin='ITA' order by 1
```

**Result**: 17 row(s). Columns: producer_id, producer_name

```
PRD000000000013 | Producer 13
PRD000000000020 | Producer 20
PRD000000000031 | Producer 31
PRD000000000032 | Producer 32
PRD000000000033 | Producer 33
PRD000000000037 | Producer 37
PRD000000000043 | Producer 43
PRD000000000044 | Producer 44
PRD000000000051 | Producer 51
PRD000000000059 | Producer 59
... (7 more rows)
```

**Ambiguity notes**: I take 'based in Italy' to be producer.country_of_origin='ITA' (3-letter codes). region_of_origin was not needed.

## B03

```sql
select count(*) from product_sku where is_active
```

**Result**: 1 row(s). Columns: count_star()

```
3247
```

**Ambiguity notes**: 'Currently order' = product_sku.is_active = true. The same 3,247 results if I also require delisted_date null and launched_date <= today. Allocation-controlled SKUs are not excluded.

## B04

```sql
select label_id, label_name from label where colour='RED' order by 1
```

**Result**: 366 row(s). Columns: label_id, label_name

```
LB000000000001 | Chateau Reserve 0
LB000000000002 | Chateau Reserve 1
LB000000000003 | Chateau Reserve 2
LB000000000006 | Chateau Reserve 5
LB000000000008 | Chateau Reserve 7
LB000000000011 | Chateau Reserve 10
LB000000000014 | Chateau Reserve 13
LB000000000015 | Cuvee 15
LB000000000016 | Cuvee 16
LB000000000017 | Cuvee 17
... (356 more rows)
```

**Ambiguity notes**: label.colour='RED'. No category restriction, so labels under spirit or vermouth portfolios with colour RED are included, because the colour column is the definition.

## B05

```sql
select count(*) from tasting_event where status='RECONCILED'
```

**Result**: 1 row(s). Columns: count_star()

```
364
```

**Ambiguity notes**: tasting_event.status='RECONCILED'.

## B06

```sql
select sales_region_id as region_id, region_name from sales_region where country_code='HOM' order by 1
```

**Result**: 60 row(s). Columns: region_id, region_name

```
REG000000000001 | Home Market
REG000000000002 | Macro Region 1
REG000000000003 | Macro Region 2
REG000000000004 | Macro Region 3
REG000000000005 | Macro Region 4
REG000000000006 | Province 1
REG000000000007 | Province 2
REG000000000008 | Province 3
REG000000000009 | Province 4
REG000000000010 | Province 5
... (50 more rows)
```

**Ambiguity notes**: Home market = country_code 'HOM' (the parties' home country code; every region is HOM). 'Every tier' = all region_type values (COUNTRY, MACRO_REGION, PROVINCE, CITY_ZONE). All rows are active, so no is_active filter was needed.

## B07

```sql
select count(*) from portfolio p join producer pr using(producer_id) where pr.producer_name='Producer 12'
```

**Result**: 1 row(s). Columns: count_star()

```
1
```

**Ambiguity notes**: producer_name='Producer 12' matched exactly (not LIKE, which would also match Producer 120). One portfolio.

## B08

```sql
select count(*) from trade_party where party_type in ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER') and status='DORMANT'
```

**Result**: 1 row(s). Columns: count_star()

```
139
```

**Ambiguity notes**: The three account party types with status='DORMANT' (the current flag on the party master). Individuals excluded (53 dormant individuals).

## Five answers I trust least

1. **T12 (panel depletion "sell through for")**: the measure is unresolved. "For" suggests a money value, but there are three value bases (supplier, wholesale, retail) and several volume units. I chose wholesale value as the trade-level value, and supplier or retail would be just as easy to argue. The scope of "our wines" is also unsettled: vermouth is excluded, but it is wine-based.
2. **T16 (bottles actually received)**: no column records received quantity. I used dispatched_bottles on DELIVERED orders. Dispatched quantities also exist on draft and cancelled orders, so an all-orders dispatched sum (501,923) or an invoiced-bottles reading could be the intended one.
3. **T02 (territory visits, Q3 2025)**: assignment-history intervals overlap, with PRIMARY plus COVER/SHARED on the same day, so 312 visits are credited to two territories (4,372 credits for 4,060 visits). Whether the gold dedupes, and which validity pair or interval closure it uses, changes the per-territory numbers.
4. **T13 (Release 101 shipped)**: 21 of the 54 lines have shipped_bottles but a null shipped_date. Including them (3,890 bottles, 54 accounts) or excluding them (2,287 bottles, 33 accounts) are both defensible.
5. **T01 (visits by current patch)**: the scope of "our reps" is uncertain. I included both teams (41 rows, 4,957 visits); account reps only would give 2,964. The reading of "the patch they cover" as the rank-1 current assignment, rather than the patch at visit time, is also a judgement call.

Honourable mentions: T05 (party_type vs finance distribution_channel_code for "on-trade": 18.14M vs 3.72M), T14 (the only Q4 consensus row was created after "today"), T06 (YTD bottles from account_product_performance vs invoices).
