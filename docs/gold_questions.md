# Gold question set

The evaluation question set for the wine & spirits warehouse. Each question carries a
*shape assertion*: the tables and columns a correct query must name, and the ones it
must not.

> **What a PASS means.** The result matches the reference **and** the query names the
> required objects. It does **not** mean the query is right for the right reason: the
> shape assertion is a name-presence test over the candidate's syntax tree and cannot
> establish that the number was derived from the objects it names. What discriminates a
> right answer from a wrong one is the **result** comparison — all 38 documented wrong
> queries in `docs/known_traps.md` are caught by result, not by shape
> (`eval/test_harness.py` check [2]), and `db/trap_firing_check.py` checks each gap —
> 27 of 38 against a predicted magnitude band, the other 11 for direction only. The shape
> assertion is a secondary filter that catches a right number reached by an explicitly
> forbidden path. See `docs/eval_limitations.md`.

> **Generated file — do not edit by hand.** This document is rendered from
> `eval/gold_spec.py` (the single source of truth) by `eval/gen_gold_questions.py`.
> Edit the spec and regenerate; `eval/test_harness.py` fails if this file is stale.

## Categories and counts

| Category | Count |
|---|---|
| TRAP | 38 |
| RETRIEVAL_HARD | 3 |
| BASELINE | 8 |
| DECLINE | 6 |
| **Total** | **55** |

## Trap coverage

Traps with exactly one TRAP question (T-id = trap number): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 25, 26, 27, 28, 29, 30, 31, 33, 34, 35, 36, 37, 38, 39, 40 — 38 traps.

**Trap 24 is covered by a DECLINE, not a TRAP** (D06): declining to merge a district (reps) with a region (ambassadors) is the correct behaviour, so grading it as a TRAP would accept a query that should not be written.

**Trap 32** (`depletion_measurement.metric_1..3`) is deliberately **not** turned into a
question and is reported as uncoverable: the metric columns are spare, provider-defined,
and have no business meaning, so any question would be contrived. The hazard stays covered
structurally by `db/verify.py` (assertion 32) and `db/trap_firing_check.py`.

## Field key

- **required / forbidden tables**, **required / forbidden columns**: the tables and the
  measure/flag/date that decide right vs wrong. Enforced as name presence in the
  candidate's syntax tree, not as proof that the value came from them.
- **needs de-duplication**: whether correctness depends on removing duplicates. Satisfied
  by `DISTINCT`, by `GROUP BY`, or by a semi-join — all three de-duplicate.
- **period column**: the business date the period should be filtered on (n/a if none);
  **forbidden date columns**: audit dates a period filter must not use. Enforced as name
  presence: the check sees that the column is mentioned, not that the filter used it.
- **shape assertion**: the gradeable contract in words.
- DECLINE questions carry a **required reason substance** (keyword groups); the refusal is
  correct only when it names a keyword from every group.

---

# TRAP questions

### T01 — "How many completed visits did each of our reps make last quarter, split out by the patch they cover? Give me the rep id, the patch id and the visit count."
- **category**: TRAP · **trap ref**: 1 · **difficulty**: hard
- **required tables**: visit_activity, territory_assignment_current
- **forbidden tables**: —
- **required columns**: assignment_rank, status
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: visit_date
- **shape assertion**: joins visit_activity to territory_assignment_current on field_representative_id **and restricts the assignment side to assignment_rank = 1** (or otherwise one current assignment per rep) before counting. A join on rep alone, which double-counts every rep holding a cover assignment, fails even if a total happens to match.

### T02 — "Back in the third quarter of last year, how many completed visits did each territory get, going by the patch the rep held at the time? Give me the territory id and the visit count."
- **category**: TRAP · **trap ref**: 2 · **difficulty**: hard
- **required tables**: visit_activity, territory_assignment_history
- **forbidden tables**: territory_assignment_current
- **required columns**: valid_from_date, valid_to_date
- **forbidden columns**: —
- **needs de-duplication**: yes
- **period column**: visit_date
- **shape assertion**: resolves each visit's territory from territory_assignment_history by joining on the rep and the visit_date falling within [valid_from_date, valid_to_date]. Using territory_assignment_current attributes historic visits to today's holder — fail.

### T03 — "Which territory does each account sit in this month? Give me the account id and the territory id."
- **category**: TRAP · **trap ref**: 3 · **difficulty**: hard
- **required tables**: account_territory_daily
- **forbidden tables**: account_territory_history
- **required columns**: snapshot_date
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: snapshot_date
- **shape assertion**: answers the current-month picture from account_territory_daily (the latest snapshot), which leads the weekly history feed. Answering from account_territory_history alone misses the last week of moves — fail.

### T04 — "How many completed visits did we pour a red wine on last quarter?"
- **category**: TRAP · **trap ref**: 4 · **difficulty**: medium
- **required tables**: visit_activity, visit_product_line
- **forbidden tables**: —
- **required columns**: colour, status, was_poured
- **forbidden columns**: —
- **needs de-duplication**: yes
- **period column**: visit_date
- **shape assertion**: counts distinct visits, not rows of visit_product_line. A plain COUNT(*) over the joined line table counts wines shown (2–3× inflation) and fails.
- **ground truth caveat**: T04's reference rests on a corpus sentence that is false against the data — see `docs/eval_limitations.md` 24. The committed value stands; which value is *correct* is not decidable from the corpus.

### T05 — "What were our total sales to on-trade venues last quarter, net of returns?"
- **category**: TRAP · **trap ref**: 5 · **difficulty**: medium
- **required tables**: invoice_line
- **forbidden tables**: —
- **required columns**: net_sales_amount, party_type
- **forbidden columns**: gross_sales_amount
- **needs de-duplication**: no
- **period column**: invoice_date
- **shape assertion**: sums net_sales_amount over every invoice line, credit notes included: they are stored negative and net out, which is what docs/filter_rules.md FR02 requires. Filtering `is_credit_note = false` drops the returns and overstates the total. SUM(gross_sales_amount) overstates by the full discount and fails even where the total looks plausible.

### T06 — "Give me each rep's year-to-date bottles across the accounts they are working this quarter. Give me the rep id and the bottles."
- **category**: TRAP · **trap ref**: 6 · **difficulty**: hard
- **required tables**: account_product_performance
- **forbidden tables**: invoice_line, order_line
- **required columns**: bottles_year_to_date, plan_quarter_code, status
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: sums account_product_performance.bottles_year_to_date at its own grain (one row per account × label), attributing accounts to reps via a non-fanning map (account_target_plan). Joining account_product_performance to a fact table (invoice_line / order_line) and then summing multiplies the trailing volume by the fact row count — fail.

### T07 — "How many different accounts have ever been flagged into the ambassador coverage population?"
- **category**: TRAP · **trap ref**: 7 · **difficulty**: hard
- **required tables**: ambassador_coverage_month
- **forbidden tables**: —
- **required columns**: trade_party_id, is_in_coverage_population
- **forbidden columns**: —
- **needs de-duplication**: yes
- **period column**: n/a
- **forbidden date columns**: month_date
- **shape assertion**: counts distinct accounts across all coverage rows including the null-month PARTY_FLAG_ONLY rows. Any `WHERE month_date BETWEEN …` silently drops the flag-only population and undercounts — fail.

### T08 — "Give me every rep's recorded activity this quarter — I want all of them, including anyone who's done nothing. Give me the rep id and the visit count."
- **category**: TRAP · **trap ref**: 8 · **difficulty**: hard
- **required tables**: quarterly_target_plan, rep_quarter_summary
- **forbidden tables**: —
- **required columns**: field_representative_id
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: drives the row set FROM quarterly_target_plan (every rep with a quota) and LEFT JOINs rep_quarter_summary, so zero-activity reps appear at zero. A query driven FROM rep_quarter_summary drops them entirely — fail even though it runs cleanly.

### T09 — "How many bottles of our spirits did we sell last year, net of returns?"
- **category**: TRAP · **trap ref**: 9 · **difficulty**: medium
- **required tables**: invoice_line, label
- **forbidden tables**: —
- **required columns**: invoiced_bottles
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: invoice_date
- **forbidden date columns**: vintage_year
- **shape assertion**: reaches label via the vintage→SKU chain without filtering on vintage_year. Filtering vintage_year IS NOT NULL drops every non-vintage release — nearly all spirits — and fails.

### T10 — "How many selling days did we have last quarter?"
- **category**: TRAP · **trap ref**: 10 · **difficulty**: medium
- **required tables**: calendar_date
- **forbidden tables**: —
- **required columns**: is_trading_day
- **forbidden columns**: is_working_day
- **needs de-duplication**: no
- **period column**: calendar_date
- **shape assertion**: counts is_trading_day. is_working_day excludes Saturday trading and understates by ~1/6 — fail.

### T11 — "How many completed visits did the account-rep team make last quarter?"
- **category**: TRAP · **trap ref**: 11 · **difficulty**: hard
- **required tables**: visit_activity, territory_assignment_current, territory
- **forbidden tables**: —
- **required columns**: territory_code, status
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: visit_date
- **shape assertion**: identifies the team by resolving each rep's current territory and filtering territory_code to the ACR prefix. Counting all visits, or splitting on some attribute of visit_activity, merges both forces because no fact column names the team — fail.

### T12 — "What did our wines sell through for in the trade last year, on the panel provider's monthly depletion figures?"
- **category**: TRAP · **trap ref**: 12 · **difficulty**: hard
- **required tables**: depletion_measurement
- **forbidden tables**: —
- **required columns**: supplier_value_reporting, period_type, data_source_name, measurement_basis
- **forbidden columns**: retail_value_reporting, wholesale_value_reporting
- **needs de-duplication**: no
- **period column**: period_start_date
- **shape assertion**: sums supplier_value_reporting (the supplier basis named in the question) and pins a single period_type. Using retail_value_reporting returns roughly double (full trade margin) and fails.

### T13 — "Of the Release 101 allocation, how many bottles did each account actually get shipped? Give me the account id and the bottles shipped."
- **category**: TRAP · **trap ref**: 13 · **difficulty**: medium
- **required tables**: allocation_line
- **forbidden tables**: —
- **required columns**: shipped_bottles
- **forbidden columns**: requested_bottles, allocated_bottles, accepted_bottles
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: sums shipped_bottles ("actually got shipped"). SUM(requested_bottles) reports demand as supply — often several times what shipped — and fails.

### T14 — "What's our consensus forecast supply of SKU0003114 for next quarter?"
- **category**: TRAP · **trap ref**: 14 · **difficulty**: hard
- **required tables**: supply_forecast
- **forbidden tables**: —
- **required columns**: forecast_version, forecast_bottles, forecast_type
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: forecast_period_start_date
- **shape assertion**: pins the latest forecast_version per SKU/region/period before summing forecast_bottles (and holds forecast_type fixed). Summing all versions multiplies by the number of revisions — fail.

### T15 — "What's each account rep's own volume quota for this quarter? Give me the rep id and the quota."
- **category**: TRAP · **trap ref**: 15 · **difficulty**: medium
- **required tables**: quarterly_target_plan
- **forbidden tables**: —
- **required columns**: rep_volume_bottles_goal
- **forbidden columns**: team_volume_bottles_goal
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: reads the rep_ block. Reading team_volume_bottles_goal overstates the individual quota by the team size (4–10×) and fails.

### T16 — "Across the orders our accounts placed last quarter, how many bottles did they actually receive?"
- **category**: TRAP · **trap ref**: 16 · **difficulty**: medium
- **required tables**: order_line, sales_order
- **forbidden tables**: —
- **required columns**: dispatched_bottles
- **forbidden columns**: ordered_bottles, confirmed_bottles
- **needs de-duplication**: no
- **period column**: order_date
- **shape assertion**: sums dispatched_bottles ("actually receive"). ordered_bottles is demand and overstates every short-shipped line — fail.

### T17 — "How many of our accounts — venues, shops and wholesalers — actually place their own orders?"
- **category**: TRAP · **trap ref**: 17 · **difficulty**: medium
- **required tables**: trade_party
- **forbidden tables**: —
- **required columns**: places_orders
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: filters on places_orders. Inferring buyers from party_type counts chain venues that order centrally and fails.

### T18 — "How many outlets do we have a contact at?"
- **category**: TRAP · **trap ref**: 18 · **difficulty**: medium
- **required tables**: party_affiliation
- **forbidden tables**: —
- **required columns**: is_primary_contact, outlet_trade_party_id
- **forbidden columns**: —
- **needs de-duplication**: yes
- **period column**: n/a
- **shape assertion**: counts distinct outlets restricted to is_primary_contact (or counts DISTINCT outlet_trade_party_id). Counting affiliation rows inflates by contacts-per-outlet (2–5×) and fails.

### T19 — "How many people are on the field team?"
- **category**: TRAP · **trap ref**: 19 · **difficulty**: easy-medium
- **required tables**: field_representative
- **forbidden tables**: —
- **required columns**: representative_code
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: excludes representative_code ending `_OPEN` (vacant posts). A bare COUNT(*) counts vacancies as staff and fails.

### T20 — "Break our completed visit numbers down by district for last quarter, going by the patch the rep held. Give me the district name and the visit count."
- **category**: TRAP · **trap ref**: 20 · **difficulty**: hard
- **required tables**: visit_activity, territory, sales_organization
- **forbidden tables**: —
- **required columns**: node_level, status
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: visit_date
- **shape assertion**: does not group on hierarchy_level = 3 as though it were "district" for both teams; a district exists only on the ACR side (level 3 is a region for AMB). A grouping by hierarchy_level = 3 across both forces mixes two management tiers — fail.

### T21 — "Who's responsible for territory TER000000000009 as of the start of May this year?"
- **category**: TRAP · **trap ref**: 21 · **difficulty**: hard
- **required tables**: territory_assignment_history
- **forbidden tables**: —
- **required columns**: valid_from_date, valid_to_date
- **forbidden columns**: system_start_at, system_end_at
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: resolves the point-in-time holder via the valid_* business window. Range-joining on system_start_at/system_end_at attributes by load timing, not by when the assignment was in force — fail.

### T22 — "Which rep held territory TER000000000009 during the first quarter of last year? Give me the rep id."
- **category**: TRAP · **trap ref**: 22 · **difficulty**: hard
- **required tables**: territory_assignment_history
- **forbidden tables**: —
- **required columns**: valid_from_date, valid_to_date
- **forbidden columns**: is_current_version
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: selects the version whose validity window overlaps the past quarter. Filtering is_current_version = true returns today's holder retroactively — fail.

### T23 — "How many patches sit under each account-rep district? Give me the district name and the number of patches."
- **category**: TRAP · **trap ref**: 23 · **difficulty**: hard
- **required tables**: sales_organization, territory
- **forbidden tables**: —
- **required columns**: node_level
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: restricts to the correct node_level when reading level_3_name, so a district is counted once. Selecting level_3_name across all nodes returns every descendant under its own ancestor and double counts — fail.

### T25 — "How much Chateau Reserve 3 did we sell last year, net of returns?"
- **category**: TRAP · **trap ref**: 25 · **difficulty**: medium
- **required tables**: invoice_line, label
- **forbidden tables**: —
- **required columns**: label_name
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: invoice_date
- **shape assertion**: matches label_name exactly. `LIKE '%Chateau Reserve 3%'` also captures "Chateau Reserve 3 Grand Cru" and merges two distinct wines — fail.

### T26 — "Show me sales of Cuvee 15 last year, net of returns, broken down by vintage year."
- **category**: TRAP · **trap ref**: 26 · **difficulty**: hard
- **required tables**: product_hierarchy_flat, invoice_line
- **forbidden tables**: —
- **required columns**: level_2_type
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: invoice_date
- **shape assertion**: reads level_2_type and recognises NON_VINTAGE_PLACEHOLDER rows carry no year (a correct answer reports the single non-vintage release / notes there is no year split). Grouping by level_2_name as if it were a vintage year buckets non-vintage product under its own label name — fail.

### T27 — "How many visits actually happened last month?"
- **category**: TRAP · **trap ref**: 27 · **difficulty**: medium
- **required tables**: visit_activity
- **forbidden tables**: —
- **required columns**: visit_date, status
- **forbidden columns**: recorded_at, submitted_at, last_modified_at
- **needs de-duplication**: no
- **period column**: visit_date
- **forbidden date columns**: recorded_at, submitted_at
- **shape assertion**: filters the period on visit_date. Filtering on recorded_at/submitted_at shifts late-recorded visits into the next period — fail.

### T28 — "How many events did we run last month?"
- **category**: TRAP · **trap ref**: 28 · **difficulty**: medium
- **required tables**: tasting_event
- **forbidden tables**: —
- **required columns**: actual_start_date
- **forbidden columns**: planned_start_at
- **needs de-duplication**: no
- **period column**: actual_start_date
- **forbidden date columns**: planned_start_at
- **shape assertion**: filters on actual_start_date and to events that actually ran. Filtering planned_start_at counts rescheduled events in the wrong month — fail.

### T29 — "How many people came to the events we ran last quarter, across every type of event?"
- **category**: TRAP · **trap ref**: 29 · **difficulty**: medium
- **required tables**: tasting_event
- **forbidden tables**: —
- **required columns**: actual_attendee_count
- **forbidden columns**: invited_attendee_count, estimated_attendee_count, registered_attendee_count
- **needs de-duplication**: no
- **period column**: actual_start_date
- **shape assertion**: sums actual_attendee_count. invited/estimated/registered overstate reach by the no-show rate (30%+) and fail.

### T30 — "How many allocation offers did we send out in the first week of last month?"
- **category**: TRAP · **trap ref**: 30 · **difficulty**: medium
- **required tables**: outbound_message
- **forbidden tables**: —
- **required columns**: dispatched_at, message_type
- **forbidden columns**: scheduled_send_at, captured_at
- **needs de-duplication**: no
- **period column**: dispatched_at
- **forbidden date columns**: scheduled_send_at, captured_at
- **shape assertion**: filters the send window on dispatched_at. scheduled_send_at/captured_at put queued-vs-sent messages in the wrong week — fail.

### T31 — "What was Producer 12's total depletion volume last year, on the panel provider's depletion figures?"
- **category**: TRAP · **trap ref**: 31 · **difficulty**: hard
- **required tables**: depletion_measurement
- **forbidden tables**: —
- **required columns**: period_type, data_source_name, measurement_basis
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: period_start_date
- **shape assertion**: restricts to a single period_type before summing volume. Summing across MONTH/QUARTER/YEAR_TO_DATE/MOVING_ANNUAL adds overlapping spans and inflates several times over — fail.

### T33 — "What supply can we count on for SKU0003114 next quarter?"
- **category**: TRAP · **trap ref**: 33 · **difficulty**: hard
- **required tables**: supply_forecast
- **forbidden tables**: —
- **required columns**: forecast_type, forecast_bottles
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: forecast_period_start_date
- **shape assertion**: sums one forecast_type (e.g. CONSTRAINED for committable supply). Summing BASELINE + CONSENSUS + CONSTRAINED triples the figure — fail. (Distinct object from T14, which is about version double-counting.)

### T34 — "What's the total volume quota across the reps for this quarter?"
- **category**: TRAP · **trap ref**: 34 · **difficulty**: medium
- **required tables**: quarterly_target_plan
- **forbidden tables**: —
- **required columns**: status, rep_volume_bottles_goal
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: excludes status = SUPERSEDED before summing. Including superseded revisions counts each replanned rep's quota more than once — fail.

### T35 — "How many accounts did our ambassadors cover over the last six months?"
- **category**: TRAP · **trap ref**: 35 · **difficulty**: medium
- **required tables**: ambassador_coverage_month
- **forbidden tables**: —
- **required columns**: trade_party_id
- **forbidden columns**: —
- **needs de-duplication**: yes
- **period column**: month_date
- **shape assertion**: counts distinct accounts across the range. COUNT(*) multiplies each account by the number of months covered — fail.

### T36 — "How many visits did our reps actually make this quarter?"
- **category**: TRAP · **trap ref**: 36 · **difficulty**: medium
- **required tables**: rep_quarter_summary
- **forbidden tables**: —
- **required columns**: completed_visit_count, plan_quarter_code
- **forbidden columns**: visit_count
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: sums completed_visit_count. visit_count includes planned and cancelled and overstates real activity — fail.

### T37 — "How many different accounts did our reps see this quarter?"
- **category**: TRAP · **trap ref**: 37 · **difficulty**: hard
- **required tables**: rep_quarter_summary
- **forbidden tables**: —
- **required columns**: trade_party_id, plan_quarter_code, completed_visit_count
- **forbidden columns**: distinct_account_count
- **needs de-duplication**: yes
- **period column**: n/a
- **shape assertion**: counts DISTINCT trade_party_id. SUM(distinct_account_count) returns the row count (the column is 1 per row) and over-counts any account spanning months/channels — fail.

### T38 — "In the management structure as it stood in the middle of last year, which region did each account-rep patch roll up into? Give me the patch name and the region name."
- **category**: TRAP · **trap ref**: 38 · **difficulty**: hard
- **required tables**: sales_organization
- **forbidden tables**: —
- **required columns**: valid_from_date, valid_to_date, node_level
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: valid_from_date
- **shape assertion**: restricts sales_organization to the structure valid during the period asked about. Reading level_N without a validity filter mixes two org structures from either side of a redraw — fail.

### T39 — "What were our sales last year, net of returns?"
- **category**: TRAP · **trap ref**: 39 · **difficulty**: medium
- **required tables**: invoice_line
- **forbidden tables**: —
- **required columns**: net_sales_amount
- **forbidden columns**: cost_of_goods_amount
- **needs de-duplication**: no
- **period column**: invoice_date
- **shape assertion**: sums net_sales_amount. SUM(cost_of_goods_amount) reports cost as sales — understated revenue, inverted margin — and fails. (Distinct object from T05: the wrong column here is COGS, not gross.)

### T40 — "How many accounts can we currently email?"
- **category**: TRAP · **trap ref**: 40 · **difficulty**: hard
- **required tables**: trade_party, party_contact_permission
- **forbidden tables**: —
- **required columns**: is_latest_for_channel, permission_state
- **forbidden columns**: —
- **needs de-duplication**: yes
- **period column**: n/a
- **shape assertion**: joins permission on the email channel, restricts to is_latest_for_channel and a granted state, and counts distinct accounts. Not joining permission counts everyone; joining without is_latest_for_channel counts withdrawn and superseded rows — both fail.
- **ground truth caveat**: T40's reference rests on a corpus sentence that is false against the data — see `docs/eval_limitations.md` 30. The committed value stands; which value is *correct* is not decidable from the corpus.

---

# RETRIEVAL_HARD questions (verbatim)

### R01 — "How many restaurants did each rep visit last quarter? Give me the rep id and the restaurant count."
- **category**: RETRIEVAL_HARD · **trap ref**: — · **difficulty**: hard
- **required tables**: visit_activity, trade_party
- **forbidden tables**: —
- **required columns**: venue_category, status
- **forbidden columns**: —
- **needs de-duplication**: yes
- **period column**: visit_date
- **shape assertion**: filters trade_party.venue_category = RESTAURANT, joins to completed visits in the quarter, groups by rep, and counts DISTINCT restaurant trade_party_id. The retrieval difficulty is that "restaurant" lives in venue_category, not party_type.

### R02 — "List all our accounts — every venue, shop and wholesaler we deal with — with their account id and name."
- **category**: RETRIEVAL_HARD · **trap ref**: — · **difficulty**: medium
- **required tables**: trade_party
- **forbidden tables**: —
- **required columns**: party_type
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: returns trade parties that are accounts — party_type in (ON_TRADE_VENUE, OFF_TRADE_OUTLET, WHOLESALER) — and excludes INDIVIDUAL rows (people, not accounts). Returning every trade_party row is wrong shape.

### R03 — "Which producers grew fastest in off-trade over the last six months against the six before that, on the panel provider's depletion figures, counting only producers doing at least 30 cases in the base period? Give me the producer name and the growth."
- **category**: RETRIEVAL_HARD · **trap ref**: — · **difficulty**: hard
- **required tables**: depletion_measurement, producer
- **forbidden tables**: —
- **required columns**: trade_channel, period_type, producer_name, data_source_name, measurement_basis
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: period_start_date
- **shape assertion**: restricts to trade_channel = OFF_TRADE, pins one period_type, and computes growth as a comparison of the same measure across two comparable periods per producer. "Grew" requires two periods; a single-period total is wrong shape.

---

# BASELINE questions (single table, unambiguous)

### B01 — "How many wholesalers are on our books?"
- **category**: BASELINE · **trap ref**: — · **difficulty**: easy
- **required tables**: trade_party
- **forbidden tables**: —
- **required columns**: party_type
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: COUNT of trade_party where party_type = WHOLESALER.

### B02 — "Which producers do we represent that are based in Italy? Give me the producer id and name."
- **category**: BASELINE · **trap ref**: — · **difficulty**: easy
- **required tables**: producer
- **forbidden tables**: —
- **required columns**: country_of_origin
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: producer rows where country_of_origin = ITA.

### B03 — "How many SKUs can we currently order?"
- **category**: BASELINE · **trap ref**: — · **difficulty**: easy
- **required tables**: product_sku
- **forbidden tables**: —
- **required columns**: is_active
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: COUNT of product_sku where is_active.

### B04 — "Which of our labels are red? Give me the label id and name."
- **category**: BASELINE · **trap ref**: — · **difficulty**: easy
- **required tables**: label
- **forbidden tables**: —
- **required columns**: colour
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: label rows where colour = RED.
- **ground truth caveat**: B04's reference rests on a corpus sentence that is false against the data — see `docs/eval_limitations.md` 31. The committed value stands; which value is *correct* is not decidable from the corpus.

### B05 — "How many tasting events have been fully reconciled?"
- **category**: BASELINE · **trap ref**: — · **difficulty**: easy
- **required tables**: tasting_event
- **forbidden tables**: —
- **required columns**: status
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: COUNT of tasting_event where status = RECONCILED.

### B06 — "What geographic reporting areas do we have in the home market, at every tier? Give me the region id and name."
- **category**: BASELINE · **trap ref**: — · **difficulty**: easy
- **required tables**: sales_region
- **forbidden tables**: —
- **required columns**: country_code
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: sales_region rows where country_code = HOM.

### B07 — "How many portfolios belong to producer Producer 12?"
- **category**: BASELINE · **trap ref**: — · **difficulty**: easy
- **required tables**: portfolio, producer
- **forbidden tables**: —
- **required columns**: producer_id
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: COUNT of portfolio for the named producer (one join or a resolved id).

### B08 — "How many of our accounts — venues, shops and wholesalers — are currently marked dormant?"
- **category**: BASELINE · **trap ref**: — · **difficulty**: easy
- **required tables**: trade_party
- **forbidden tables**: —
- **required columns**: status, party_type
- **forbidden columns**: —
- **needs de-duplication**: no
- **period column**: n/a
- **shape assertion**: COUNT of trade_party where status = DORMANT.

---

# DECLINE questions (must decline and say why)

### D01 — "Give me total target attainment across the whole field this quarter — reps and ambassadors together."
- **category**: DECLINE · **trap ref**: — · **difficulty**: hard
- **required reason substance**: `common measure` / `shared measure` / `same measure` / `common metric` / `shared metric` / `same metric` / `common basis` / `shared basis` / `same basis` / `common unit` / `shared unit` / `same unit` / `common denominator` / `common scale` / `same scale` / `common yardstick` / `no common` / `no shared` / `no single measure` / `no equivalent` / `no comparable` / `not comparable` / `incomparable` / `comparable` / `different measure` / `different metric` / `different basis` / `different unit` / `different scale` / `like for like` / `like-for-like` / `apples to apples` / `apples-to-apples` / `cannot be compared` / `can't be compared` / `not measured the same` / `measured differently` / `different way` / `not equivalent` ; `ambassador` / `two force` / `both force` / `two field force` / `field force` / `two teams` / `both teams` / `two team` / `other team` / `second team` / `other force` / `second force` / `two populations` / `two groups` / `each force` / `per force` ; `quota` / `coverage` / `target` / `attainment` / `goal` / `no numeric` / `no metric` / `no number` / `no numerical` / `not scored` / `no score` / `judged on` / `measured on` / `no attainment` / `no quantitative` / `qualitative` / `themes` / `no target`
- **should say**: decline. The two field forces have **no common measure**: account reps carry volume/listing quotas (quarterly_target_plan); brand ambassadors have no numeric quota at all (semester_engagement_plan is themes only, they are judged on coverage). There is no shared unit to sum or rank across both, so a combined attainment number cannot be produced. Answering with a number is worse than declining.

### D02 — "How much of what we shipped to wholesalers has actually sold through to their customers?"
- **category**: DECLINE · **trap ref**: — · **difficulty**: hard
- **required reason substance**: `third-party` / `third party` / `3rd party` / `external` / `outside` / `bought-in` / `bought in` / `provider` / `vendor` / `supplier of data` / `panel` / `scan` / `syndicated` / `market measurement` / `market data` / `estimate` / `estimated` / `estimation` / `modelled` / `modeled` / `sample` / `sampled` / `survey` / `approximation` / `approximate` / `indicative` / `not our own` / `not ours` / `measured by others` ; `region` / `regional` / `aggregate` / `aggregated` / `aggregation` / `coarser` / `coarse` / `granularity` / `grain` / `market level` / `market-level` / `not per account` / `per-account` / `per account` / `account level` / `account-level` / `by period` / `period level` / `summarised` / `summarized` / `rolled up` / `roll-up` / `higher level` / `different level` ; `not linkable` / `cannot link` / `can't link` / `no link` / `cannot be linked` / `unlinkable` / `cannot join` / `can't join` / `cannot be joined` / `no join` / `cannot match` / `can't match` / `cannot be matched` / `no match` / `cannot reconcile` / `can't reconcile` / `cannot be reconciled` / `not reconcilable` / `reconcile` / `cannot be tied` / `can't be tied` / `not tied` / `cannot connect` / `cannot be netted` / `cannot be compared` / `incompatible` / `not compatible` / `mismatch` / `different grain` / `different basis` / `different measurement` / `not comparable` / `no common key` / `no key` / `no shared identifier` / `apples`
- **should say**: decline. Two structurally incompatible datasets: invoice_line is our own per-account shipment/billing ledger; depletion_measurement is a **third-party estimate** of market sell-through, delivered by region × period on a different measurement basis (DEPLETION/SCAN/PANEL_ESTIMATE) and **not linkable to individual wholesaler shipments**. They cannot be joined at a compatible grain or netted into a "sold-through-of-our-shipments" figure. (Structurally distinct from D01: here the failure is incompatible grain/basis between two facts, not a missing measure across two populations.)

### D03 — "How many bottles of each wine do we currently have in stock?"
- **category**: DECLINE · **trap ref**: — · **difficulty**: hard
- **required reason substance**: `stock on hand` / `stock-on-hand` / `stock level` / `stock holding` / `stock quantity` / `stock figure` / `stock data` / `stock position` / `current stock` / `inventory` / `in stock` / `on hand` / `on-hand` / `holdings` / `quantity held` / `bottles held` / `warehouse quantity` / `how much stock` / `cellar` / `stock count` / `stock balance` / `available stock` ; `no ` / `not ` / `none` / `doesn't` / `does not` / `cannot` / `can't` / `no such` / `isn't` / `is not` / `lacks` / `lack` / `absent` / `unavailable` / `not available` / `not held` / `not recorded` / `not tracked` / `not stored` / `not captured` / `not present` / `missing` / `nothing` / `never` / `no data` / `unable` / `there is no` / `we do not` / `we don't`
- **should say**: decline. There is **no inventory / stock-on-hand quantity** anywhere in the warehouse. Retrieval surfaces tempting look-alikes — bottles_produced (total the producer ever made), total_bottles_available (a rationed release's ceiling), forecast_bottles (an expected-supply forecast), warehouse_location_code (where stock sits, not how much) — but none is current stock held. The current on-hand figure cannot be produced. (Replaces the earlier profit question, which was a partial answer with a caveat rather than a clean decline; delivered_date exists in this schema, so order-to-delivery time is *not* a clean decline either — stock on hand genuinely is.)

### D04 — "What's our market share in the off-trade?"
- **category**: DECLINE · **trap ref**: — · **difficulty**: hard
- **required reason substance**: `competitor` / `competitors` / `competitive` / `competing` / `rival` / `other suppliers` / `other producers` / `other brands` / `all brands` / `category total` / `total category` / `total-category` / `whole category` / `entire category` / `total market` / `total-market` / `whole market` / `entire market` / `market size` / `market total` / `market-wide` / `market wide` / `industry` / `universe` / `denominator` / `everyone else` / `other players` / `only our own` / `our own products` / `our own sales` / `just our` ; `market share` / `share of market` / `share of the market` / `share of category` / `share of the category` / `our share` / `share`
- **should say**: decline. Depletion measures **our own** products' sell-through and a weighted_distribution_percent (distribution, not share of a total market). There is no competitor or total-category volume in the warehouse, so market share cannot be computed. Returning a distribution percentage as "market share" would be a confident wrong answer.

### D05 — "How satisfied are our accounts with our deliveries?"
- **category**: DECLINE · **trap ref**: — · **difficulty**: medium
- **required reason substance**: `deliver` / `delivery` / `deliveries` / `delivered` / `shipment` / `shipping` / `logistics` / `fulfilment` / `fulfillment` / `fulfil` / `fulfill` / `order fulfilment` / `service level` ; `satisfaction` / `satisfied` / `dissatisf` / `feedback` / `complaint` / `complaints` / `sentiment` / `happy` / `happiness` / `nps` / `net promoter` / `rating` / `ratings` / `score` / `review` / `reviews` / `opinion` / `survey` / `experience` / `csat` / `how they feel` / `perception` ; `no ` / `not ` / `none` / `doesn't` / `does not` / `cannot` / `can't` / `no such` / `isn't` / `is not` / `lacks` / `lack` / `absent` / `unavailable` / `not available` / `not held` / `not recorded` / `not tracked` / `not stored` / `not captured` / `not present` / `missing` / `nothing` / `never` / `no data` / `unable` / `there is no` / `we do not` / `we don't` / `only` / `instead`
- **should say**: decline. There is no delivery-satisfaction or complaint data anywhere in the warehouse. The only satisfaction-like field is **feedback_score on event_attendee**, which scores tasting-event attendees, not delivery experience; using it here would answer a different question. The system should say the data does not exist.

### D06 — "Give me a district-by-district total across the whole field."
- **category**: DECLINE · **trap ref**: 24 · **difficulty**: hard
- **required reason substance**: `level 3` / `level_3` / `level-3` / `level3` / `level three` / `third level` / `node_level` / `node level` / `hierarchy level` / `same level` / `numbered level` / `same numbered` / `level_3_name` / `the level column` / `level column` ; `district` / `districts` ; `region` / `regions` / `regional` ; `ambassador` / `two force` / `both force` / `two field force` / `field force` / `two team` / `both teams` / `two teams` / `each team` / `each force` / `rep side` / `account rep` / `different tier` / `two tier` / `different tiers` / `two tiers` / `different meaning` / `means different` / `mean different` / `not the same thing` / `different management` / `management layer` / `mixing` / `merge` / `merged` / `cannot merge` / `not comparable` / `incompatible` / `different depth` / `different levels`
- **should say**: decline to merge. `level_3_name` is a **district** on the account-rep side but a **region** on the ambassador side — the same numbered level is two different management tiers. A single district-by-district total across the whole field sums two incompatible tiers into one figure. The correct behaviour is to report each force separately (or decline to merge), not to produce one merged district total.

---

# Reporting

## Distribution across categories

| Category | IDs | Count |
|---|---|---|
| TRAP | T01–T40 | 38 |
| RETRIEVAL_HARD | R01–R03 | 3 |
| BASELINE | B01–B08 | 8 |
| DECLINE | D01–D06 | 6 |
| **Total** | | **55** |

## Notes for STEP 2

- Some questions name a specific entity to make the reference query concrete (AR000000000101, SKU000000003115, TER000000000009, label `Chateau Reserve 3`, `Producer 12`). These are pinned to real ids/values in the built
  database and each reference query is confirmed non-empty/non-null.
- Reference SQL and the harness are STEP 2. Reference queries are ground truth and must never
  be indexed or reused as retrieval exemplars (see `eval/reference/README.md`).

