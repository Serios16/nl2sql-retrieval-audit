# Data design specification

This is the contract the generator (STEP 2) must satisfy. It is derived from the frozen
`docs/schema.md`, `docs/column_inventory.csv` and `docs/known_traps.md`; those files are not
modified. It has three parts:

- **Part A — Volume and shape**: proposed row counts, distributions and the on-disk target.
- **Part B — The 40-trap contract**: one row per entry in `docs/known_traps.md`, stating the
  data condition each trap needs to actually fire, an assertion query that proves the condition
  holds (returns a number, never rows to eyeball), and the threshold that counts as satisfied.
- **Part C — Caveats**: traps whose assertion can only prove the structural precondition, and the
  deliberate referential-integrity deviations.

All dates in the built database are anchored to the generation date at run time (STEP 2). Where a
threshold below refers to "the current month/quarter", it means the month/quarter containing the
generation date.

---

## Part A — Volume and shape

### Row counts (all 40 tables)

Anchors from the brief are marked ★. Everything else is sized to be consistent with the declared
grains and with the fan-out and skew requirements.

| # | Table | Grain | Rows | Notes |
|---|---|---|---|---|
| 1 | calendar_date | one per day | ★ ~1,461 | 4 years, ending ~11 months after the generation date (≥6 months future); ~3 years of history for prior-year and past-quarter traps |
| 2 | sales_region | one per reporting area | 60 | country → macro-region → province → city-zone tree |
| 3 | territory | one per territory | ★ 40 | ~22 ACR + ~18 AMB; both forces represented |
| 4 | field_representative | one per person | ★ 55 | ~49 filled + ~6 `_OPEN` vacancies; both forces |
| 5 | sales_organization | one per node (flattened) | 52 | both team trees, different depths |
| 6 | party_group | one per chain/group | 90 | chains, buying groups, hotel groups |
| 7 | producer | one per producer | 120 | |
| 8 | portfolio | one per range | 300 | ~2–3 per producer |
| 9 | label | one per wine/spirit | 900 | mix of vintage-dated and non-vintage |
| 10 | vintage | one per release | 2,600 | vintage-dated: several years each; non-vintage: exactly 1 null-year row |
| 11 | product_sku | one per sellable unit | 3,600 | multiple formats per release, skewed |
| 12 | product_hierarchy_flat | one per SKU (× version) | 3,700 | one per SKU + a few re-parented versions |
| 13 | trade_party | one per party | ★ 1,800 | ~700 on-trade, ~500 off-trade, ~80 wholesaler, ~520 individual |
| 14 | party_affiliation | individual × outlet × role | 2,600 | genuine many-to-many; one primary per outlet |
| 15 | party_contact_permission | party × channel × type | 5,200 | multiple versions per party/channel; one latest |
| 16 | territory_assignment_current | rep × current assignment | 75 | ≥8 reps hold 2 concurrent assignments |
| 17 | territory_assignment_history | rep × territory × interval | 420 | supersession chains; three disagreeing date pairs |
| 18 | account_territory_history | account × territory × interval | 6,500 | weekly feed, ~8 days behind |
| 19 | account_territory_daily | account × latest snapshot day | 1,400 | current picture; leads history by up to a week |
| 20 | visit_activity | one per visit/contact | ★ 45,000 | both teams; skewed by rep; parent/child group visits |
| 21 | visit_product_line | visit × wine shown | 112,000 | ~2.5 per visit overall (fan-out) |
| 22 | visit_topic_line | visit × topic | 95,000 | ~2 per visit |
| 23 | tasting_event | one per event | 1,200 | reschedules and no-shows built in |
| 24 | event_attendee | event × attendee | 30,000 | invited > registered > actual |
| 25 | outbound_message | one per message | 40,000 | scheduled vs dispatched week splits |
| 26 | sales_order | one per order | ★ 25,000 | buyer/ship-to/billed can be three parties |
| 27 | order_line | order × SKU | 66,000 | ~2.6 per order; ordered ≥ confirmed ≥ dispatched |
| 28 | invoice_line | invoice × line | ★ 90,000 | discounts, COGS, credit notes, reporting currency |
| 29 | depletion_measurement | region × product × period × channel × provider | 52,000 | 4 overlapping period types; 2 providers; 9 value figures |
| 30 | account_product_performance | account × label | 20,000 | trailing-volume measures on a "dimension" |
| 31 | allocation_release | one per rationed release | 120 | |
| 32 | allocation_line | release × account | 6,000 | requested ≫ allocated ≥ accepted ≥ shipped |
| 33 | supply_forecast | SKU × region × period × version | 9,000 | multiple versions and 3 types per period |
| 34 | quarterly_target_plan | rep × territory × quarter | 620 | ACTIVE + SUPERSEDED; rep_ vs team_ blocks |
| 35 | account_target_plan | plan × target account | 15,000 | ~25 accounts per plan |
| 36 | channel_target_plan | account target × channel | 60,000 | ~4 channels; activity vs engagement |
| 37 | semester_engagement_plan | ambassador × territory × semester | 200 | no numeric goals |
| 38 | ambassador_coverage_month | account × amb territory × month (mixed) | 55,000 | includes null-month PARTY_FLAG_ONLY rows |
| 39 | rep_quarter_summary | rep × terr × qtr × month × account × channel | 40,000 | only reps who recorded activity |
| 40 | account_quarter_snapshot | account × quarter | 18,000 | one row per quarter the account existed |

**Total: ~0.95 M rows.**

### Distribution and skew

Uniform data makes anti-join and segmentation traps pass for the wrong reason, so the generator
must skew, not spread evenly:

- **Accounts are Pareto by volume.** ~20% of accounts carry ~80% of invoiced bottles; a long tail
  buys once or twice. Applied to `sales_order`/`order_line`/`invoice_line` account assignment.
- **Wines sell to few accounts.** Most labels reach a handful of accounts; a few labels are broadly
  listed. Applied to `account_product_performance` and invoice product mix.
- **Reps are uneven.** A minority of representatives carry most visits and orders; vacancies and
  new hires carry little or none. Applied to `visit_activity`, `sales_order`.
- **Formats are skewed.** Standard bottles dominate SKUs; magnums/gift boxes are rare.

Skew is produced deterministically from the seed (e.g. rank-based weights), never from a random
uniform draw.

### On-disk size target

The container ceiling is **150 MB**. Estimated built size of `db/wine.duckdb` is **~90–130 MB**
(DuckDB columnar compression over ~0.95 M rows; the wide fact tables `invoice_line` (44 cols),
`depletion_measurement` (46 cols), `channel_target_plan` (46 cols) and the two visit-line tables
dominate). This is an estimate to be **confirmed by measurement in STEP 2**; if the built file
exceeds ~130 MB the trim levers, in order, are: reduce `visit_topic_line`, then `visit_product_line`,
then `depletion_measurement`, none of which is anchored and each of which retains its trap
thresholds at lower volume.

---

## Part B — The 40-trap contract

One row per trap in `docs/known_traps.md`, in order. "Assertion SQL" returns a single number; the
generated data satisfies the trap when that number meets "Expected". Some traps carry a second
assertion (`#b`) because the condition has two independent parts (e.g. "N reps *and* M visits").
STEP 2's `db/verify.py` runs every assertion here.

| # | Trap | Data condition required for it to fire | Assertion SQL | Expected |
|---|---|---|---|---|
| 1 | `territory_assignment_current`: join on rep alone double-counts | ≥8 reps hold ≥2 concurrent `is_current` assignments to different territories | `SELECT count(*) FROM (SELECT field_representative_id FROM territory_assignment_current WHERE is_current GROUP BY 1 HAVING count(*)>=2)` | ≥ 8 |
| 1b | (same) the double-count is material | those reps' visits total ≥3,000 | `SELECT count(*) FROM visit_activity WHERE field_representative_id IN (SELECT field_representative_id FROM territory_assignment_current WHERE is_current GROUP BY 1 HAVING count(*)>=2)` | ≥ 3,000 |
| 2 | `territory_assignment_history`: past period resolved from current table | past-period visits exist whose historical territory ≠ the rep's current territory | `WITH cur AS (SELECT field_representative_id, territory_id FROM territory_assignment_current WHERE is_current AND assignment_rank=1) SELECT count(*) FROM visit_activity v JOIN territory_assignment_history h ON h.field_representative_id=v.field_representative_id AND v.visit_date BETWEEN h.valid_from_date AND h.valid_to_date JOIN cur c ON c.field_representative_id=v.field_representative_id WHERE h.territory_id<>c.territory_id` | ≥ 5,000 |
| 3 | `account_territory_daily`: current month answered from history alone | ≥150 accounts sit in a different territory in the latest daily snapshot than in current history (history lags ~8 days) | `WITH d AS (SELECT trade_party_id, territory_id FROM account_territory_daily WHERE snapshot_date=(SELECT max(snapshot_date) FROM account_territory_daily)), h AS (SELECT trade_party_id, territory_id FROM account_territory_history WHERE is_current_version) SELECT count(*) FROM d JOIN h USING(trade_party_id) WHERE d.territory_id<>h.territory_id` | ≥ 150 |
| 4 | `visit_product_line`: row count counts wines, not visits | fan-out averages ≥2.3 lines per visit that shows wine | `SELECT count(*)*1.0/count(DISTINCT visit_activity_id) FROM visit_product_line` | ≥ 2.3 |
| 5 | `invoice_line`: SUM(gross) for a sales question | total discount is material: gross exceeds net by ≥15% | `SELECT SUM(gross_sales_amount)/SUM(net_sales_amount) FROM invoice_line WHERE NOT is_credit_note` | ≥ 1.15 |
| 6 | `account_product_performance`: join as dim, sum a trailing measure | ≥500 APP rows each match ≥2 invoice_line rows (join fans out) | `SELECT count(*) FROM (SELECT app.account_product_performance_id FROM account_product_performance app JOIN invoice_line il ON il.sold_to_trade_party_id=app.trade_party_id AND il.product_sku_id=app.product_sku_id WHERE app.product_sku_id IS NOT NULL GROUP BY 1 HAVING count(*)>=2)` | ≥ 500 |
| 7 | `ambassador_coverage_month`: month filter drops null-month rows | ≥150 coverage rows are PARTY_FLAG_ONLY with `month_date IS NULL` | `SELECT count(*) FROM ambassador_coverage_month WHERE month_date IS NULL` | ≥ 150 |
| 8 | `rep_quarter_summary`: report driven FROM it hides zero-activity reps | ≥10 rep×quarter pairs have a quota but no summary rows | `SELECT count(*) FROM (SELECT DISTINCT field_representative_id, plan_quarter_code FROM quarterly_target_plan WHERE status='ACTIVE') q WHERE NOT EXISTS (SELECT 1 FROM rep_quarter_summary s WHERE s.field_representative_id=q.field_representative_id AND s.plan_quarter_code=q.plan_quarter_code)` | ≥ 10 |
| 9 | `label`: assuming every label has vintage years | ≥250 labels are non-vintage (their vintage row has `vintage_year IS NULL`) | `SELECT count(DISTINCT l.label_id) FROM label l JOIN vintage v ON v.label_id=l.label_id WHERE v.is_non_vintage AND v.vintage_year IS NULL` | ≥ 250 |
| 9b | (same) the loss is material | non-vintage labels appear on ≥3,000 invoice lines | `SELECT count(*) FROM invoice_line il JOIN product_sku s ON s.product_sku_id=il.product_sku_id JOIN vintage v ON v.vintage_id=s.vintage_id WHERE v.is_non_vintage` | ≥ 3,000 |
| 10 | `calendar_date`: counting selling days with is_working_day | Saturdays are trading days but not working days (~1/6 gap) | `SELECT count(*) FROM calendar_date WHERE is_trading_day AND NOT is_working_day` | ≥ 250 |
| 11 | `visit_activity`: per-rep counts without the assignment map merge teams | both teams record substantial visits (team only via territory-code prefix) | `WITH team AS (SELECT tac.field_representative_id, substr(t.territory_code,1,3) tm FROM territory_assignment_current tac JOIN territory t ON t.territory_id=tac.territory_id WHERE tac.is_current AND tac.assignment_rank=1) SELECT min(c) FROM (SELECT tm, count(*) c FROM visit_activity v JOIN team USING(field_representative_id) GROUP BY tm)` | ≥ 5,000 |
| 12 | `depletion_measurement`: retail value vs supplier value | retail value ≥2× supplier value (full trade margin), holding period/provider fixed | `SELECT SUM(retail_value_reporting)/SUM(supplier_value_reporting) FROM depletion_measurement WHERE period_type='YEAR_TO_DATE'` | ≥ 2.0 |
| 13 | `allocation_line`: SUM(requested) for a volume question | requested ≫ shipped (demand is not supply) | `SELECT SUM(requested_bottles)*1.0/SUM(shipped_bottles) FROM allocation_line` | ≥ 2.0 |
| 14 | `supply_forecast`: sum without pinning version double counts | periods carry ≥2 versions; unpinned sum ≥1.8× the latest-version sum | `WITH latest AS (SELECT product_sku_id, sales_region_id, forecast_period_start_date, max(forecast_version) mv FROM supply_forecast GROUP BY 1,2,3) SELECT (SELECT SUM(forecast_bottles) FROM supply_forecast)*1.0 / (SELECT SUM(f.forecast_bottles) FROM supply_forecast f JOIN latest l ON l.product_sku_id=f.product_sku_id AND l.sales_region_id=f.sales_region_id AND l.forecast_period_start_date=f.forecast_period_start_date AND l.mv=f.forecast_version)` | ≥ 1.8 |
| 15 | `quarterly_target_plan`: SUM(team_*) for an individual's quota | team goal is ≥4× the rep goal | `SELECT SUM(team_volume_bottles_goal)*1.0/SUM(rep_volume_bottles_goal) FROM quarterly_target_plan WHERE status='ACTIVE'` | ≥ 4.0 |
| 16 | `order_line`: SUM(ordered) for what an account bought | ordered exceeds dispatched on constrained lines | `SELECT SUM(ordered_bottles)*1.0/SUM(dispatched_bottles) FROM order_line` | ≥ 1.08 |
| 16b | (same) the shortfall is widespread | ≥2,000 lines are short-shipped | `SELECT count(*) FROM order_line WHERE dispatched_bottles < ordered_bottles` | ≥ 2,000 |
| 17 | `trade_party.places_orders`: buyers identified by party_type | ≥120 venues/outlets have `places_orders=false` (ordered centrally) | `SELECT count(*) FROM trade_party WHERE party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET') AND places_orders=false` | ≥ 120 |
| 18 | `party_affiliation.is_primary_contact`: outlets counted per contact | live affiliations average ≥2 contacts per outlet | `SELECT count(*)*1.0/count(DISTINCT outlet_trade_party_id) FROM party_affiliation WHERE relationship_end_date IS NULL` | ≥ 2.0 |
| 18b | (same) exactly one primary per outlet exists | no outlet has >1 live primary contact | `SELECT count(*) FROM (SELECT outlet_trade_party_id FROM party_affiliation WHERE relationship_end_date IS NULL AND is_primary_contact GROUP BY 1 HAVING count(*)>1)` | = 0 |
| 19 | `field_representative.representative_code`: vacancies counted as staff | ≥5 rows are `_OPEN` placeholders | `SELECT count(*) FROM field_representative WHERE representative_code LIKE '%\_OPEN' ESCAPE '\'` | ≥ 5 |
| 20 | `territory.hierarchy_level`: level 3 assumed to be a district | level 3 exists for both team prefixes (means district for one, region for the other) | `SELECT count(DISTINCT substr(territory_code,1,3)) FROM territory WHERE hierarchy_level=3` | = 2 |
| 21 | `territory_assignment_history.system_end_at`: used to reconstruct a past period | ≥100 rows have a system window that disagrees with the business validity window | `SELECT count(*) FROM territory_assignment_history WHERE CAST(system_start_at AS DATE) <> valid_from_date` | ≥ 100 |
| 22 | `territory_assignment_history.is_current_version`: applied to a past quarter | supersession exists: ≥100 non-current versions | `SELECT count(*) FROM territory_assignment_history WHERE NOT is_current_version` | ≥ 100 |
| 23 | `sales_organization.node_level`: level_3 read without checking node_level | nodes exist at ≥5 distinct levels, so a bare level_3 grouping double counts descendants | `SELECT count(DISTINCT node_level) FROM sales_organization` | ≥ 5 |
| 24 | `sales_organization.level_3_name`: both teams grouped by it as "district" | the two teams' territory trees have different depths (ACR deeper than AMB) | `SELECT (SELECT max(hierarchy_level) FROM territory WHERE territory_code LIKE 'ACR%') - (SELECT max(hierarchy_level) FROM territory WHERE territory_code LIKE 'AMB%')` | ≥ 1 |
| 25 | `label.label_name`: LIKE '%fragment%' merges wines | ≥10 labels whose name is a strict prefix of another label's name | `SELECT count(*) FROM label a WHERE EXISTS (SELECT 1 FROM label b WHERE b.label_id<>a.label_id AND b.label_name LIKE a.label_name || ' %')` | ≥ 10 |
| 26 | `product_hierarchy_flat.level_2_type`: level 2 treated as a year | ≥250 flat rows carry `level_2_type='NON_VINTAGE_PLACEHOLDER'` | `SELECT count(*) FROM product_hierarchy_flat WHERE level_2_type='NON_VINTAGE_PLACEHOLDER'` | ≥ 250 |
| 27 | `visit_activity.visit_date`: period filtered on recorded/submitted | ≥3,000 visits were submitted in a different month than they occurred | `SELECT count(*) FROM visit_activity WHERE date_trunc('month', submitted_at) <> date_trunc('month', CAST(visit_date AS TIMESTAMP))` | ≥ 3,000 |
| 28 | `tasting_event.actual_start_date`: filtered on planned_start_at | ≥150 events ran in a different month than first planned | `SELECT count(*) FROM tasting_event WHERE date_trunc('month', planned_start_at) <> date_trunc('month', CAST(actual_start_date AS TIMESTAMP))` | ≥ 150 |
| 29 | `tasting_event.actual_attendee_count`: reach from invited/estimated | no-shows are material: invited ≥1.3× actual | `SELECT SUM(invited_attendee_count)*1.0/SUM(actual_attendee_count) FROM tasting_event WHERE status IN ('HELD','RECONCILED')` | ≥ 1.3 |
| 30 | `outbound_message.dispatched_at`: campaign period on scheduled/captured | ≥3,000 messages dispatched in a different ISO week than scheduled | `SELECT count(*) FROM outbound_message WHERE date_trunc('week', dispatched_at) <> date_trunc('week', scheduled_send_at)` | ≥ 3,000 |
| 31 | `depletion_measurement.period_type`: sum without restricting type | all 4 period types coexist and inflate an unfiltered sum ≥2× | `SELECT (SELECT SUM(volume_litres) FROM depletion_measurement)*1.0 / (SELECT SUM(volume_litres) FROM depletion_measurement WHERE period_type='MONTH')` | ≥ 2.0 |
| 31b | (same) all four types present | 4 distinct period types | `SELECT count(DISTINCT period_type) FROM depletion_measurement` | = 4 |
| 32 | `depletion_measurement.metric_1..3`: summed across providers | ≥2 providers both populate metric_1 (meanings differ, so a cross-provider sum is meaningless) | `SELECT count(DISTINCT data_source_name) FROM depletion_measurement WHERE metric_1 IS NOT NULL` | ≥ 2 |
| 33 | `supply_forecast.forecast_type`: summed across all types | 3 types present; summing all ≥2.5× a single type | `SELECT (SELECT SUM(forecast_bottles) FROM supply_forecast)*1.0 / (SELECT SUM(forecast_bottles) FROM supply_forecast WHERE forecast_type='CONSTRAINED')` | ≥ 2.5 |
| 33b | (same) all three types present | 3 distinct forecast types | `SELECT count(DISTINCT forecast_type) FROM supply_forecast` | = 3 |
| 34 | `quarterly_target_plan.status`: SUPERSEDED not excluded | ≥50 SUPERSEDED rows sit alongside ACTIVE for the same rep×quarter | `SELECT count(*) FROM quarterly_target_plan WHERE status='SUPERSEDED'` | ≥ 50 |
| 34b | (same) the overstatement is material | including SUPERSEDED inflates the quota sum ≥15% | `SELECT (SELECT SUM(rep_volume_bottles_goal) FROM quarterly_target_plan)*1.0 / (SELECT SUM(rep_volume_bottles_goal) FROM quarterly_target_plan WHERE status<>'SUPERSEDED')` | ≥ 1.15 |
| 35 | `ambassador_coverage_month.trade_party_id`: COUNT over a multi-month range | accounts reappear ~monthly: ≥6 rows per account on average | `SELECT count(*)*1.0/count(DISTINCT trade_party_id) FROM ambassador_coverage_month WHERE month_date IS NOT NULL` | ≥ 6.0 |
| 36 | `rep_quarter_summary.completed_visit_count`: SUM(visit_count) used instead | planned/cancelled inflate visit_count above completed | `SELECT SUM(visit_count)*1.0/SUM(completed_visit_count) FROM rep_quarter_summary` | ≥ 1.10 |
| 37 | `rep_quarter_summary.distinct_account_count`: summed across rows | value is always 1 at grain, so its sum (row count) far exceeds true distinct accounts | `SELECT (SELECT SUM(distinct_account_count) FROM rep_quarter_summary)*1.0 / (SELECT count(DISTINCT trade_party_id) FROM rep_quarter_summary)` | ≥ 2.0 |
| 37b | (same) value is genuinely 1 per row | max is 1 | `SELECT max(distinct_account_count) FROM rep_quarter_summary` | = 1 |
| 38 | `sales_organization.valid_to_date`: level read without the validity window | a prior org structure exists: ≥20 closed (non-sentinel `valid_to_date`) rows | `SELECT count(*) FROM sales_organization WHERE valid_to_date <> DATE '9999-12-31'` | ≥ 20 |
| 39 | `invoice_line.cost_of_goods_amount`: summed as sales | COGS is materially below net sales (cost ≠ revenue) | `SELECT SUM(cost_of_goods_amount)/SUM(net_sales_amount) FROM invoice_line WHERE NOT is_credit_note` | ≤ 0.80 |
| 40 | `party_contact_permission`: counted without the latest-permission filter | superseded permission versions exist (`is_latest_for_channel=false`) so an unfiltered count multiplies | `SELECT count(*) FROM party_contact_permission WHERE NOT is_latest_for_channel` | ≥ 300 |
| 40b | (same) not everyone is reachable | ≥100 parties' latest permission is withdrawn/denied, and some parties have no permission row at all | `SELECT (SELECT count(*) FROM party_contact_permission WHERE is_latest_for_channel AND permission_state IN ('WITHDRAWN','DENIED')) + (SELECT count(*) FROM trade_party tp WHERE NOT EXISTS (SELECT 1 FROM party_contact_permission p WHERE p.trade_party_id=tp.trade_party_id))` | ≥ 200 |

### Part B addendum — materiality companions (Addition 2)

Every trap above whose primary threshold is a bare count carries a companion that states the wrong
answer as a **proportion of the right one**, with the threshold set where a grader could actually
tell the two apart. `verify.py` runs these too.

| # | Trap | Materiality condition | Assertion SQL | Expected |
|---|---|---|---|---|
| 3m | 3 | accounts the current-month history misplaces are a real share of the book | `WITH d AS (SELECT trade_party_id, territory_id FROM account_territory_daily WHERE snapshot_date=(SELECT max(snapshot_date) FROM account_territory_daily)), h AS (SELECT trade_party_id, territory_id FROM account_territory_history WHERE is_current_version) SELECT count(*) FILTER (WHERE d.territory_id<>h.territory_id)*1.0/count(*) FROM d JOIN h USING(trade_party_id)` | ≥ 0.10 |
| 8m | 8 | reps with a quota and no activity anywhere are ≥20% of quota-holding reps | `SELECT count(*) FILTER (WHERE s.field_representative_id IS NULL)*1.0/count(*) FROM (SELECT DISTINCT field_representative_id FROM quarterly_target_plan) q LEFT JOIN (SELECT DISTINCT field_representative_id FROM rep_quarter_summary) s ON s.field_representative_id=q.field_representative_id` | ≥ 0.20 |
| 17m | 17 | non-buyers are ≥10% of all venues/outlets | `SELECT count(*) FILTER (WHERE places_orders=false)*1.0/count(*) FROM trade_party WHERE party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET')` | ≥ 0.10 |
| 19m | 19 | vacancies are ≥8% of the headcount the wrong query returns | `SELECT count(*) FILTER (WHERE representative_code LIKE '%\_OPEN' ESCAPE '\')*1.0/count(*) FROM field_representative` | ≥ 0.08 |
| 21m | 21 | rows whose system window disagrees with the business window are ≥25% of history | `SELECT count(*) FILTER (WHERE CAST(system_start_at AS DATE)<>valid_from_date)*1.0/count(*) FROM territory_assignment_history` | ≥ 0.25 |
| 22m | 22 | superseded versions are ≥25% of history rows | `SELECT count(*) FILTER (WHERE NOT is_current_version)*1.0/count(*) FROM territory_assignment_history` | ≥ 0.25 |
| 28m | 28 | rescheduled events are ≥10% of dated events | `SELECT count(*) FILTER (WHERE date_trunc('month',planned_start_at)<>date_trunc('month',CAST(actual_start_date AS TIMESTAMP)))*1.0/count(*) FROM tasting_event WHERE planned_start_at IS NOT NULL AND actual_start_date IS NOT NULL` | ≥ 0.10 |
| 38m | 38 | prior-structure rows are ≥30% of all org rows | `SELECT count(*) FILTER (WHERE valid_to_date<>DATE '9999-12-31')*1.0/count(*) FROM sales_organization` | ≥ 0.30 |

Trap 34 already carries its materiality companion as **34b** (the SUPERSEDED-inflation ratio), so it
is not repeated here.

---

## Part C — Caveats

### Traps whose assertion proves only the structural precondition

Every trap above can be made to fire without implausible data. Three are worth flagging because a
numeric assertion cannot, by itself, prove the *wrongness* — only that the structure the wrong query
trips over is present:

- **Trap 32 (`metric_1..3` across providers).** "Meaningless total" is a semantic claim, not a
  number. The assertion proves the precondition — ≥2 providers both populate `metric_1` — which is
  the only thing the data can carry. The generator will additionally give the two providers
  different metric scales (e.g. one reports an index 0–100, the other an absolute count) so that a
  cross-provider sum is visibly nonsensical, but that is not something an aggregate threshold can
  assert.
- **Trap 21 (`system_*` vs business window).** The assertion proves the three date pairs disagree on
  ≥100 rows. Whether a *specific* range-join misattributes a specific visit depends on the query;
  the disagreement is the precondition that makes any such misattribution possible.
- **Trap 6 (measure inflation on a join).** The assertion proves the fan-out (≥500 APP rows with ≥2
  matching invoice lines). The inflated total is then arithmetic; the threshold guarantees the
  multiplier is real.

None of the 40 traps needs to be skipped, and none requires distorting the data into something a
wine distributor would not plausibly hold. The closest to a stretch is trap 1's requirement that
≥8 of ~55 reps hold dual concurrent assignments; at ~15% of the field that is on the high side of
realistic but well within "covering for colleagues on leave", which the schema explicitly describes.

### Referential integrity — deliberate deviations

All **99 declared foreign keys hold** in the built database. No trap requires a dangling reference
(a child pointing at a non-existent parent). The deliberate deviations that traps depend on are all
**NULLs and absences**, which are legal because the relevant columns are nullable:

- `ambassador_coverage_month.month_date` / `territory_id` / `field_representative_id` **NULL** on
  PARTY_FLAG_ONLY rows (traps 7).
- `vintage.vintage_year` **NULL** on non-vintage releases (traps 9, 26).
- `trade_party` rows with **no** `party_contact_permission` child, and permission rows in a
  withdrawn/denied state (trap 40).
- `account_product_performance.product_sku_id` **NULL** where the account lists at label level only
  (does not break trap 6, which filters to non-null).

These are absences and nulls, not integrity violations, so the FK constraints in `db/schema.sql`
remain fully enforced. If STEP 2 ever needs a genuine orphan for a trap, it will be listed here
first; as designed, none does.

### Null guards — permitted null columns (Addition 3)

`db/verify.py` enforces a null guard: **every foreign-key column, every grain-defining date column,
and every `status`/`*_status`/`*_type` column must be non-null in every row**, except the columns
listed below. A null that appears anywhere else is a build failure, not a shrug. The exceptions are
exactly the places the schema descriptions or a trap make a null legitimate.

**Foreign-key columns permitted to be null** (schema says the relationship is optional):

| Table | Column | Why null is legitimate |
|---|---|---|
| trade_party | parent_trade_party_id | not a multi-site child |
| trade_party | party_group_id | genuine independent |
| field_representative | line_manager_representative_id | top of the reporting line |
| territory | parent_territory_id | top of a team's tree |
| sales_region | parent_sales_region_id | the country node |
| sales_organization | level_4_id, level_5_id, level_6_id | team has no tier at that depth |
| sales_organization | manager_representative_id | node with no named manager |
| territory_assignment_history | superseded_by_id | the live version |
| account_territory_history | superseded_by_id | the live version |
| visit_activity | parent_visit_activity_id | standalone (non-group) visit |
| visit_activity | tasting_event_id | ordinary visit, not part of an event |
| visit_activity | sales_order_id | no order taken on the visit |
| tasting_event | parent_tasting_event_id | not part of a series |
| tasting_event | venue_trade_party_id | not held at a customer site |
| event_attendee | trade_party_id | walk-in with no account |
| event_attendee | field_representative_id | attendee is not staff |
| outbound_message | visit_activity_id | not a visit follow-up |
| outbound_message | tasting_event_id | not an event invitation |
| order_line | allocation_line_id | not an allocation draw-down |
| invoice_line | sales_order_id, order_line_id | manual invoice raised without an order |
| account_product_performance | product_sku_id | listing held at label level only |
| depletion_measurement | product_sku_id | provider could not resolve a SKU |
| allocation_line | product_sku_id | release not split by format |
| party_contact_permission | captured_by_representative_id | permission captured without a rep |
| semester_engagement_plan | focus_portfolio_id | no single focus range this semester |
| quarterly_target_plan | plan_owner_manager_id | plan with no owning manager |
| ambassador_coverage_month | territory_id, field_representative_id, sales_region_id | PARTY_FLAG_ONLY / null-month rows |

**Grain date permitted to be null**: `ambassador_coverage_month.month_date` (the null-month rows of
trap 7). Every other grain date — `calendar_date.calendar_date`, `visit_activity.visit_date`,
`sales_order.order_date`, `invoice_line.invoice_date`, `account_territory_daily.snapshot_date`,
`account_quarter_snapshot.snapshot_date`, `depletion_measurement.period_start_date` /
`period_end_date`, `supply_forecast.forecast_period_start_date`,
`quarterly_target_plan.quarter_start_date` / `quarter_end_date` — is non-null everywhere.

**Non-date trap null** (not covered by the guard, recorded for completeness):
`vintage.vintage_year` is null on every non-vintage release (traps 9, 26).

No `status`/`_status`/`_type` column is permitted null; the guard has no exception there.

---

## Part D — Skew and shape assertions (Addition 1)

Part A claims Pareto distributions; these assertions prove them, so that the ~40 count/ratio traps
above cannot pass on uniform data. Same table format; `verify.py` runs them and fails the build if
any misses. Trailing-window assertions use `CURRENT_DATE` (the build runs on the generation date).

| # | Shape claim | Assertion SQL | Expected |
|---|---|---|---|
| D1 | top 10% of accounts hold ≥50% of invoiced bottles | `WITH a AS (SELECT sold_to_trade_party_id, SUM(invoiced_bottles) b FROM invoice_line WHERE NOT is_credit_note GROUP BY 1), r AS (SELECT b, ntile(10) OVER (ORDER BY b DESC) nt FROM a) SELECT SUM(b) FILTER (WHERE nt=1)*1.0/SUM(b) FROM r` | ≥ 0.50 |
| D2 | top 10% of labels hold ≥55% of invoiced bottles | `WITH a AS (SELECT v.label_id, SUM(il.invoiced_bottles) b FROM invoice_line il JOIN product_sku s ON s.product_sku_id=il.product_sku_id JOIN vintage v ON v.vintage_id=s.vintage_id WHERE NOT il.is_credit_note GROUP BY 1), r AS (SELECT b, ntile(10) OVER (ORDER BY b DESC) nt FROM a) SELECT SUM(b) FILTER (WHERE nt=1)*1.0/SUM(b) FROM r` | ≥ 0.55 |
| D3 | top 20% of reps make ≥35% of visits | `WITH a AS (SELECT field_representative_id, count(*) c FROM visit_activity GROUP BY 1), r AS (SELECT c, ntile(5) OVER (ORDER BY c DESC) nt FROM a) SELECT SUM(c) FILTER (WHERE nt=1)*1.0/SUM(c) FROM r` | ≥ 0.35 |
| D4 | ≥25% of buyer accounts have no invoice in the trailing 12 months | `WITH b AS (SELECT trade_party_id FROM trade_party WHERE places_orders), recent AS (SELECT DISTINCT sold_to_trade_party_id t FROM invoice_line WHERE invoice_date >= CURRENT_DATE - INTERVAL 12 MONTH AND NOT is_credit_note) SELECT count(*) FILTER (WHERE r.t IS NULL)*1.0/count(*) FROM b LEFT JOIN recent r ON r.t=b.trade_party_id` | ≥ 0.25 |
| D5 | ≥15% of accounts have no visit in the trailing quarter | `WITH acc AS (SELECT trade_party_id FROM trade_party WHERE party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')), vis AS (SELECT DISTINCT trade_party_id t FROM visit_activity WHERE visit_date >= CURRENT_DATE - INTERVAL 3 MONTH) SELECT count(*) FILTER (WHERE v.t IS NULL)*1.0/count(*) FROM acc LEFT JOIN vis v ON v.t=acc.trade_party_id` | ≥ 0.15 |
| D6a | fan-out reaches a floor of 1 wine per visit | `SELECT min(n) FROM (SELECT visit_activity_id, count(*) n FROM visit_product_line GROUP BY 1)` | = 1 |
| D6b | fan-out reaches ≥8 wines on some visits | `SELECT max(n) FROM (SELECT visit_activity_id, count(*) n FROM visit_product_line GROUP BY 1)` | ≥ 8 |
| D6c | fan-out varies (not a constant 2–3) | `SELECT stddev_samp(n) FROM (SELECT visit_activity_id, count(*) n FROM visit_product_line GROUP BY 1)` | ≥ 1.0 |
| D7a | no account is listed against >25% of the label catalogue | `SELECT max(c)*1.0/(SELECT count(*) FROM label) FROM (SELECT trade_party_id, count(DISTINCT label_id) c FROM account_product_performance GROUP BY 1)` | ≤ 0.25 |
| D7b | fewer than 30% of possible (account,label) pairs exist | `SELECT count(*)*1.0/((SELECT count(DISTINCT trade_party_id) FROM account_product_performance)*(SELECT count(*) FROM label)) FROM account_product_performance` | ≤ 0.30 |
| D8 | order sizes are skewed: p90 ÷ median order value ≥4 | `WITH o AS (SELECT sales_order_id, SUM(line_net_amount) v FROM order_line GROUP BY 1) SELECT quantile_cont(v,0.9)/quantile_cont(v,0.5) FROM o` | ≥ 4.0 |
