# Known traps

Not part of the retrieval corpus. `docs/schema.md` states facts about the data and never states
what a query should do; every directive clause that used to sit in a table or column description
was moved here verbatim, in the *Removed clause* column below.

Each entry names the object, the clause as it was originally written, the query that gets it wrong,
and the wrong answer that query produces.

| # | Object | Removed clause (verbatim) | Wrong query | Wrong answer it produces |
|---|---|---|---|---|
| 1 | `territory_assignment_current` | take the row where assignment_rank is 1 before joining, or activity gets counted against every patch the person touches | Joining a fact to this table on field_representative_id alone. | Every visit by a representative holding two assignments is counted twice, once against each patch. |
| 2 | `territory_assignment_history` | Use this rather than the current assignment table whenever a question spans past periods, joining on the date the activity actually happened. | Resolving a past period's territory from territory_assignment_current instead of from this table. | Historic activity is attributed to whoever holds the patch today, not to whoever held it then. |
| 3 | `account_territory_daily` | For anything in the current month, layer this over the history table and let this one win where the two disagree. | Answering a current-month coverage question from account_territory_history alone. | Up to a week of account moves are missing, so accounts appear under the territory that used to hold them. |
| 4 | `visit_product_line` | counting rows in this table counts wines shown, never visits made | COUNT(*) after joining visit_activity to visit_product_line to filter on a wine. | Visit counts inflate by the average number of wines shown per visit, roughly two to three times. |
| 5 | `invoice_line` | they are all legitimately called sales by somebody, so pick deliberately | SUM(gross_sales_amount) for a question about sales. | Revenue is overstated by the full discount value, silently and with no error. |
| 6 | `account_product_performance` | most of what is on it is measures, so treat it with the care you would give a fact | Joining this table as a dimension without aggregating, then summing a trailing-volume column. | Trailing volumes are multiplied by the number of joined fact rows. |
| 7 | `ambassador_coverage_month` | The middle source has no month, so a month filter silently drops it. | WHERE month_date BETWEEN ... on a coverage question. | Every account flagged on the party master but absent from any territory disappears from the denominator. |
| 8 | `rep_quarter_summary` | a report driven from this table will quietly leave them out rather than showing them at zero | Driving a per-representative report FROM rep_quarter_summary instead of from quarterly_target_plan. | Representatives with a quota and no activity vanish entirely; the result is shorter and looks tidier. |
| 9 | `label` | a query that assumes every label has vintage years will silently lose the non-vintage sparkling wines and most of the spirits | Joining through vintage on vintage_year, or filtering vintage_year IS NOT NULL. | Every non-vintage wine and nearly every spirit drops out of the answer. |
| 10 | `calendar_date` | reports built on the wrong one come out wrong | Counting available selling days with is_working_day. | Saturday trading is excluded, understating on-trade visiting capacity by roughly a sixth. |
| 11 | `visit_activity` | you have to reach the team through the representative's territory | Counting visits per representative without resolving the assignment map. | The two field teams are merged; a single-team dashboard silently absorbs the other team's activity. |
| 12 | `depletion_measurement` | this table alone offers nine plausible answers to how much sold | SUM(retail_value_reporting) against SUM(supplier_value_reporting) for the same question. | The two differ by the full trade margin, routinely a factor of two or more. |
| 13 | `allocation_line` | any question about a scarce wine has to say which of the four it means | SUM(requested_bottles) for a question about a scarce wine's volume. | Demand is reported as supply; the figure can be several times what actually shipped. |
| 14 | `supply_forecast` | a query that does not pin a version double counts | SUM(forecast_bottles) grouped by period without pinning forecast_version. | Forecast volume is multiplied by the number of revisions made that period. |
| 15 | `quarterly_target_plan` | Read the prefix carefully | SUM(team_volume_bottles_goal) for an individual representative's quota. | The quota is overstated by the size of the team, typically four to ten times. |
| 16 | `order_line` | which one answers "how much did they buy" depends on whether the question is about demand or supply | SUM(ordered_bottles) for a question about what an account bought. | Short-shipped lines are counted at full demand, overstating volume on every constrained wine. |
| 17 | `trade_party.places_orders` | trust this column | Identifying buyers by party_type instead of by this flag. | Venues whose orders are placed centrally by a group are counted as buyers. |
| 18 | `party_affiliation.is_primary_contact` | Filter on this to avoid counting an outlet once per contact. | Counting outlets across party_affiliation without restricting to the primary contact. | Outlets are counted once per contact working there, inflating account counts two to five times. |
| 19 | `field_representative.representative_code` | exclude them from head counts | COUNT(*) on field_representative for a head count. | Vacant positions are counted as staff, overstating the field team by the number of open roles. |
| 20 | `territory.hierarchy_level` | do not assume level 3 is always a district | Grouping by hierarchy_level = 3 to report by district. | Ambassador regions are reported as districts, mixing two management tiers in one total. |
| 21 | `territory_assignment_history.system_end_at` | do not use it to reconstruct a past period | Range-joining activity on system_start_at and system_end_at. | Assignments are attributed by load timing rather than by when they were in force. |
| 22 | `territory_assignment_history.is_current_version` | Do not apply this when reconstructing a past period. | Filtering is_current_version = true when rebuilding a past quarter. | Every reassignment since is applied retrospectively; past activity moves to the wrong representative. |
| 23 | `sales_organization.node_level` | Read it before assuming what the level columns mean. | Selecting level_3_name without checking node_level. | Nodes below level 3 return their own name as their district, double counting them as their own parent. |
| 24 | `sales_organization.level_3_name` | Read node_level before assuming what management job this is. | Grouping both teams by level_3_name to report by district. | Ambassador regions and representative districts are summed together as though they were one tier. |
| 25 | `label.label_name` | match exactly rather than by fragment | WHERE label_name LIKE '%<name>%' to filter to one wine. | Two distinct wines are merged; the volume for the shorter-named one silently absorbs the longer. |
| 26 | `product_hierarchy_flat.level_2_type` | Read this before treating level 2 as a year. | Grouping by level_2_name as a vintage year. | Non-vintage products are grouped under their own label name as though it were a year. |
| 27 | `visit_activity.visit_date` | This is the business date to use for any period question. | Filtering a period on recorded_at or submitted_at instead of visit_date. | Visits recorded late land in the following period; month-end totals shift by the submission lag. |
| 28 | `tasting_event.actual_start_date` | Use this for any period question, not the planned timestamps. | Filtering events by planned_start_at. | Rescheduled events are counted in the month they were first booked into, not the month they ran. |
| 29 | `tasting_event.actual_attendee_count` | This is the number for reporting reach. | Reporting reach from invited_attendee_count or estimated_attendee_count. | Reach is overstated by the no-show rate, routinely thirty per cent or more. |
| 30 | `outbound_message.dispatched_at` | This is the date to use for anything about sending. | Filtering a campaign period on scheduled_send_at or captured_at. | Messages queued in one week and sent in the next are attributed to the wrong campaign week. |
| 31 | `depletion_measurement.period_type` | Rows of different types overlap; filter to one. | SUM over depletion_measurement without restricting period_type. | Monthly, quarterly and year-to-date rows are added together, inflating volume several times over. |
| 32 | `depletion_measurement.metric_1..3` | Never sum it without checking data_source_name first. | Aggregating metric_1 across providers. | Unrelated quantities from different providers are added together into a meaningless total. |
| 33 | `supply_forecast.forecast_type` | Only one type should be summed at a time. | SUM(forecast_bottles) across all three forecast types. | Available supply is reported at roughly three times its real figure. |
| 34 | `quarterly_target_plan.status` | Superseded plans stay for audit and must be excluded from totals. | SUM(rep_volume_bottles_goal) by quarter without excluding SUPERSEDED. | Quota is counted once per revision, overstating the target for every replanned representative. |
| 35 | `ambassador_coverage_month.trade_party_id` | It reappears once per month covered, which is not duplication. | COUNT(*) or COUNT(trade_party_id) over a multi-month range. | The account count is multiplied by the number of months in range. |
| 36 | `rep_quarter_summary.completed_visit_count` | Always the number to use for real activity. | SUM(visit_count) for a question about visits made. | Planned and cancelled visits are counted as though they happened, overstating activity. |
| 37 | `rep_quarter_summary.distinct_account_count` | do not sum it across rows | SUM(distinct_account_count) grouped by representative. | Returns the row count, not the distinct account count, whenever an account spans months or channels. |
| 38 | `sales_organization.valid_to_date` | so filter on the date you care about | Reading a level_N column without restricting to the validity window in force for the period asked about. | Two org structures from either side of a redraw are mixed into one grouping. |
| 39 | `invoice_line.cost_of_goods_amount` | Used for margin, never for anything described as sales | SUM(cost_of_goods_amount) for a question about sales. | Cost is reported as sales; revenue is understated and margin is inverted. |
| 40 | `party_contact_permission` | — | Counting contactable accounts for an email
campaign without joining permission at all, or joining it without restricting to
is_latest_for_channel. | Every account that never gave permission, and every account whose
permission was later withdrawn, is counted as reachable. Superseded permission rows are
counted alongside current ones, so a single account with three permission changes counts
three times. |
Every one of these is a **wrong-number** failure rather than an error: the query runs, returns rows,
and returns the wrong figure. None of them raises.
