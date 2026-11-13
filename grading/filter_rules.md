# Filter rules stated in docs/schema.md

Every sentence in a table or column description of `docs/schema.md` that states rows must be
**included, excluded, or handled a particular way** for a figure to be correct. These are not
retrieval hints — they are correctness preconditions. The systemic defect they exist to prevent:
two of them (FR01 and FR02) were in plain sight and neither was applied, so six visit references
counted cancelled visits as visits made and five sales references dropped credit notes.

`docs/schema.md` is frozen; this file is derived from it, not a substitute for it. Line numbers
refer to `docs/schema.md`. **Machine-checked** rules are enforced by `eval/test_harness.py`
check [9] against every reference query.

**What the ✔ column means, and what it does not.** A ✔ means check [9] asserts, for each
listed reference, that the rule's column is referenced (REQUIRE) or is not (FORBID). That is a
name-presence test: FR01's ✔ proves each visit reference *mentions* `status`, not that it
filters `status = 'COMPLETED'`. The rules without a ✔ are the ones this machinery cannot
express — a rule about which table a population is *driven from* (FR10), about a table no
reference reads (FR15, FR32), or about a force no answerable question covers (FR11, FR12) has
no column whose presence decides it. They are recorded so a future question cannot
reintroduce the defect unnoticed, not because they are enforced.

Check [9b] fails if this column and the rule table in `eval/test_harness.py` ever disagree, so
the count below cannot drift from the code again. It previously claimed 25 machine-checked
rules against 15 implemented.

| id | line | table.column | exact sentence | what a correct query must do | checked |
|---|---|---|---|---|---|
| FR01 | 631 | `visit_activity.status` | "Only COMPLETED rows are visits that actually happened." | filter `status = 'COMPLETED'` for any count of visits made/happened | ✔ |
| FR02 | 932 | `invoice_line.is_credit_note` | "Omitting this from a sales total overstates revenue." | do **not** exclude credit-note rows from a sales total; they are negative and must net out | ✔ |
| FR03 | 732 | `tasting_event.status` | "Only HELD and RECONCILED events actually took place." | filter to HELD/RECONCILED for any count of events run or attendance | ✔ |
| FR04 | 809 | `outbound_message.delivery_status` | "Only DELIVERED reached an inbox." | filter `delivery_status = 'DELIVERED'` for anything about messages *received* | — |
| FR05 | 237 | `field_representative.representative_code` | "Codes ending _OPEN mark unfilled positions carried in the structure, with no person behind them." | exclude `%_OPEN` from head counts | ✔ |
| FR06 | 484 | `vintage.vintage_year` | "On those rows vintage_year is null and is_non_vintage is true, which is the intended state rather than a data gap." | never filter `vintage_year IS NOT NULL`; it silently drops non-vintage product | ✔ |
| FR07 | 959 | `depletion_measurement.period_type` | "All four coexist for one product and cover overlapping spans." | pin exactly one `period_type` before summing | ✔ |
| FR08 | 963 | `depletion_measurement.measurement_basis` | "Bases are not comparable to each other." | pin exactly one `measurement_basis` before summing | ✔ |
| FR09 | 1107 | `supply_forecast.forecast_type` | "The three are alternative views of one period, not additive parts." | pin exactly one `forecast_type`; never sum across them | ✔ |
| FR10 | 1344 | `rep_quarter_summary.field_representative_id` | "Only representatives with recorded activity appear." | never drive a per-rep population from this table; drive from the plan and outer-join | — |
| FR11 | 1125 | `quarterly_target_plan.field_representative_id` | "Brand ambassadors never appear on this table." | do not read this table for anything covering the ambassador force | — |
| FR12 | 1283 | `semester_engagement_plan.field_representative_id` | "Account representatives never appear on this table." | do not read this table for anything covering the account-rep force | — |
| FR13 | 401 | `sales_organization.valid_to_date` | "Open-ended rows carry 9999-12-31; the structure is redrawn most years." | restrict to the structure in force for the period asked about; do not test `IS NULL` | ✔ |
| FR14 | 313 | `territory_assignment_history.valid_to_date` | "Open-ended rows carry 9999-12-31 rather than null." | test the sentinel, never `IS NULL`, when finding the live version | ✔ |
| FR15 | 340 | `account_territory_history.valid_to_date` | "Open-ended rows carry 9999-12-31 rather than a null, which is this feed's sentinel." | as FR14 | — |
| FR16 | 556 | `product_hierarchy_flat.hierarchy_valid_to_date` | "Open-ended rows carry 9999-12-31 rather than a null." | as FR14 | — |
| FR17 | 1307 | `ambassador_coverage_month.month_date` | "The middle source carries no month at all, so those rows have a null month_date." | a `month_date` filter silently drops the flag-only population | ✔ |
| FR18 | 1077 | `allocation_line.trade_party_id` | "Only accounts flagged allocation-eligible ever appear here." | this table is not the account population; do not use it as a denominator | — |
| FR19 | 744 | `tasting_event.walk_in_attendee_count` | "Included within actual_attendee_count." | never add walk-ins to actual attendance — double counts | ✔ |
| FR20 | 741 | `tasting_event.registered_attendee_count` | "Excludes anyone who turned up unannounced." | not a reach figure; `actual_attendee_count` is | ✔ |
| FR21 | 748 | `tasting_event.actual_cost_amount` | "Only reliable once status reaches RECONCILED." | restrict to RECONCILED before summing actual cost | — |
| FR22 | 918 | `invoice_line.direct_channel_sales_amount` | "A subset of net, not an addition." | never add to net sales | ✔ |
| FR23 | 919 | `invoice_line.excise_duty_amount` | "Not part of net sales." | never add to a sales figure | ✔ |
| FR24 | 922 | `invoice_line.gross_margin_amount` | "Excludes freight and duty, so it is not a full profit." | do not present as full profit | — |
| FR25 | 914 | `invoice_line.gross_sales_amount` | "Line value at list price, before any discount. Always the largest revenue figure here." | not "sales"; `net_sales_amount` is | ✔ |
| FR26 | 867 | `order_line.ordered_bottles` | "Demand, before any stock constraint." | not what an account received; `dispatched_bottles` is | ✔ |
| FR27 | 573 | `calendar_date.is_working_day` | "Excludes weekends and company holidays." | not selling days; `is_trading_day` is (it includes Saturdays) | ✔ |
| FR28 | 1017 | `account_product_performance.listing_status` | "Trial listings count as listed for coverage." | count TRIAL as listed when measuring coverage | — |
| FR29 | 1161 | `quarterly_target_plan.rep_visit_count_earned` | "Visits this representative has made so far that count towards quota. Cancelled ones do not." | cancelled visits never count toward earned activity | — |
| FR30 | 1163 | `quarterly_target_plan.team_visit_count_earned` | "Visits the whole team has made so far that count towards quota, excluding cancellations." | as FR29 | — |
| FR31 | 985 | `depletion_measurement.transaction_count_first_time_buyer` | "Occasions from customers new to the category entirely, a subset of new customers." | never add to `transaction_count_new_customer` | — |
| FR32 | 334 | `account_territory_history` | "The feed runs weekly and lands roughly eight days behind, so the current week is not reliable from this table alone." | for the current period, layer the daily snapshot over it | — |
| FR33 | 359 | `account_territory_daily` | "This feed runs one to two days behind live, so for the current month the two tables disagree." | use the latest snapshot for current-month questions | ✔ |
| FR34 | 836 | `sales_order.status` | "Cancelled orders keep their lines." | a CANCELLED order still has order_line rows; exclude it where the question is about what was actually bought | — |
| FR35 | 140 | `trade_party.last_order_date` | "Refreshed nightly, so it lags a live order by a day." | do not use as a live order date | — |
| FR36 | 1030 | `account_product_performance.growth_percent_versus_prior_year` | "Stored, so it lags the volumes above." | recompute from the volumes rather than trusting the stored percentage | — |
| FR37 | 1133 | `quarterly_target_plan.total_days_in_quarter` | "Trading days available in the quarter, taken from the calendar rather than counted as calendar days." | trading days, not calendar days | — |
| FR38 | 137 | `trade_party.is_allocation_eligible` | "Accounts failing this are never even asked." | allocation populations are pre-filtered by this flag | — |

**38 rules, 19 machine-checked** by `eval/test_harness.py` check [9] across 55 reference
bindings. The other 19 are real rules that either bear on no reference in the current set or
cannot be expressed as the presence or absence of a column name; see the note at the top.
