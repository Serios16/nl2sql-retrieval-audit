"""
warehouse/documentation_errors.py — where warehouse/schema.md contradicts the data, measured.

warehouse/schema.md is the text the model is given and the text retrieval searches. Some of
its sentences are false against the database. They are a property of this warehouse, as wrong
documentation is of a real one, and they are left as they are: this script changes nothing in
the schema text. It measures each known contradiction on the built database and writes
warehouse/documentation_errors.md.

For every row of ROWS below it:
  1. checks that each quoted sentence is still in the schema text, word for word, inside the
     block of the table the row names (and stops if one is not);
  2. runs the row's queries, read-only, with the current date bound to the build anchor;
  3. lists the gold questions whose reference query names the row's table and one of its
     columns;
  4. where the statement decides a reference answer, measures that answer under the other
     reading.

The list of rows is the set of contradictions found so far. It is not complete: most column
descriptions have never been tested against the data.

RETRIEVAL NEVER READS THE OUTPUT. retrieval/chunks.py indexes one file, warehouse/schema.md, by
path. tests/documentation_errors.py checks that it refuses this one.

    python3 warehouse/documentation_errors.py            writes warehouse/documentation_errors.md
    python3 warehouse/documentation_errors.py --check    compares, writes nothing; exit 1 if the
                                                         file differs from what would be written
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import duckdb                                                              # noqa: E402
from core import gold_questions                                           # noqa: E402
from grading import grader                                                 # noqa: E402
from grading.dates import anchored                                         # noqa: E402

SCHEMA = os.path.join(HERE, "schema.md")
OUT = os.path.join(HERE, "documentation_errors.md")
ANSWERABLE = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]
ACCOUNTS = "('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')"


def ref(q):
    return grader.load_reference_sql(q)


def variant(q, old, new):
    """The reference query of q with one fragment replaced; the fragment must occur once."""
    sql = ref(q)
    if sql.count(old) != 1:
        raise SystemExit(f"{q}: the fragment {old!r} occurs {sql.count(old)} times in its reference")
    return sql.replace(old, new)


def counted(sql):
    return f"SELECT count(*) FROM ({sql})"


# One entry per contradicted statement or group of statements on one table.
#   says      sentences quoted from the schema text; each must be in the table's block
#   measure   name -> query returning one value
#   shows     what the data shows, with the measured values filled in
#   answer    absent, or (questions, changes, text): the questions whose reference answer was
#             measured under the other reading, whether it changes, and the answers, filled
#             with the measured values too
ROWS = [
    dict(table="product_sku", columns=["launched_date"],
         says=["Orders cannot exist before this date, though pre-release pours can."],
         measure={
             "lines": "SELECT count(*) FROM order_line",
             "early": "SELECT count(*) FROM order_line ol JOIN sales_order so USING (sales_order_id) "
                      "JOIN product_sku s USING (product_sku_id) WHERE so.order_date < s.launched_date",
             "skus": "SELECT count(DISTINCT ol.product_sku_id) FROM order_line ol JOIN sales_order so "
                     "USING (sales_order_id) JOIN product_sku s USING (product_sku_id) "
                     "WHERE so.order_date < s.launched_date",
             "days": "SELECT max(s.launched_date - so.order_date) FROM order_line ol JOIN sales_order so "
                     "USING (sales_order_id) JOIN product_sku s USING (product_sku_id)"},
         shows="{early:,} of {lines:,} order lines, on {skus:,} products, are on orders dated before "
               "it, by up to {days:,} days."),
    dict(table="product_sku", columns=["is_active"],
         says=["True while the SKU can be ordered."],
         measure={
             "lines": "SELECT count(*) FROM order_line ol JOIN sales_order so USING (sales_order_id) "
                      "JOIN product_sku s USING (product_sku_id) WHERE NOT s.is_active "
                      "AND so.order_date > CURRENT_DATE - 30 AND so.order_date <= CURRENT_DATE",
             "skus": "SELECT count(DISTINCT ol.product_sku_id) FROM order_line ol JOIN sales_order so "
                     "USING (sales_order_id) JOIN product_sku s USING (product_sku_id) WHERE NOT s.is_active "
                     "AND so.order_date > CURRENT_DATE - 30 AND so.order_date <= CURRENT_DATE",
             "b03": ref("B03"),
             "b03_alt": "SELECT count(*) FROM product_sku s WHERE s.is_active OR s.product_sku_id IN ("
                        "SELECT ol.product_sku_id FROM order_line ol JOIN sales_order so USING (sales_order_id) "
                        "WHERE so.order_date > CURRENT_DATE - 30 AND so.order_date <= CURRENT_DATE)"},
         shows="{lines:,} order lines were placed on {skus:,} inactive products in the 30 days up to "
               "the build date.",
         answer=("B03", True, "The reference counts the active products: {b03:,}. Counting also the inactive "
                        "ones ordered in those 30 days gives {b03_alt:,}.")),
    dict(table="product_hierarchy_flat", columns=["level_2_id", "level_2_name", "level_2_type"],
         says=["on non-vintage labels level 2 holds the label again rather than a year",
               "Identifier of the release. On non-vintage labels this repeats the label rather than a year.",
               "Name of the release, or the label name again where the label is not vintage-dated.",
               "On placeholder rows the level 2 columns repeat the label, not a year."],
         measure={
             "rows": "SELECT count(*) FROM product_hierarchy_flat",
             "sku": "SELECT count(*) FROM product_hierarchy_flat WHERE level_2_id = product_sku_id "
                    "AND level_2_name LIKE 'Level2 SKU%'",
             "label": "SELECT count(*) FROM product_hierarchy_flat WHERE level_2_id = level_3_id",
             "vintage": "SELECT count(*) FROM product_hierarchy_flat WHERE level_2_id IN "
                        "(SELECT vintage_id FROM vintage)",
             "placeholder": "SELECT count(*) FROM product_hierarchy_flat "
                            "WHERE level_2_type = 'NON_VINTAGE_PLACEHOLDER'"},
         shows="On {sku:,} of the {rows:,} rows, vintage or not, `level_2_id` is the product's own id "
               "and `level_2_name` is \"Level2\" followed by that id. It is the label's id on {label} "
               "rows and a vintage's id on {vintage}. {placeholder:,} rows are placeholders. Only "
               "`level_2_type` tells a vintage row from a non-vintage one."),
    dict(table="product_hierarchy_flat",
         columns=["product_hierarchy_flat_id", "product_sku_id", "hierarchy_valid_from_date",
                  "hierarchy_valid_to_date"],
         says=["one per SKU per version of the product hierarchy.",
               "Labels do move between portfolios.",
               "When this shape of the chain was superseded."],
         measure={
             "two": "SELECT count(*) FROM (SELECT product_sku_id FROM product_hierarchy_flat "
                    "GROUP BY 1 HAVING count(*) = 2)",
             "more": "SELECT count(*) FROM (SELECT product_sku_id FROM product_hierarchy_flat "
                     "GROUP BY 1 HAVING count(*) > 2)",
             "closed": "SELECT count(*) FROM product_hierarchy_flat "
                       "WHERE hierarchy_valid_to_date <> DATE '9999-12-31'",
             "moved": "SELECT count(*) FROM (SELECT product_sku_id FROM product_hierarchy_flat "
                      "GROUP BY 1 HAVING count(DISTINCT level_4_id) > 1)",
             "t26_dup": "SELECT count(*) FROM (SELECT product_sku_id FROM product_hierarchy_flat "
                        "WHERE level_3_id = 'LB000000000015' GROUP BY 1 HAVING count(*) > 1)"},
         shows="{closed} rows are closed: every row ends on 9999-12-31. {two} products have two open "
               "rows each ({more} have more), so a join on the product can double its rows. {moved} "
               "products change portfolio between their rows.",
         answer=("T26", False, "{t26_dup} products of the label T26 names have two rows, so its total "
                        "isn't doubled. Another label could be.")),
    dict(table="visit_product_line", columns=["was_poured", "bottles_opened"],
         says=["True where the bottle was actually opened, false where it was only discussed."],
         measure={
             "rows": "SELECT count(*) FROM visit_product_line",
             "not_poured_opened": "SELECT count(*) FROM visit_product_line "
                                  "WHERE NOT was_poured AND bottles_opened > 0",
             "poured_none": "SELECT count(*) FROM visit_product_line WHERE was_poured AND bottles_opened = 0",
             "t04": ref("T04"),
             "t04_opened": variant("T04", "AND l.was_poured", "AND l.bottles_opened > 0"),
             "t04_both": variant("T04", "AND l.was_poured", "AND l.was_poured AND l.bottles_opened > 0")},
         shows="Of {rows:,} lines, {not_poured_opened:,} are not poured and have bottles opened, and "
               "{poured_none:,} are poured with none opened. Neither column implies the other.",
         answer=("T04", True, "The reference reads `was_poured`: {t04:,} visits. Reading "
                        "`bottles_opened` gives {t04_opened:,}; requiring both gives {t04_both:,}.")),
    dict(table="label", columns=["colour"],
         says=["RED, WHITE, ROSE, AMBER, or NOT_APPLICABLE for spirits."],
         measure={
             "na": "SELECT count(*) FROM label WHERE colour = 'NOT_APPLICABLE'",
             "na_not_spirit": "SELECT count(*) FROM label l JOIN portfolio p USING (portfolio_id) "
                              "WHERE l.colour = 'NOT_APPLICABLE' AND p.beverage_category <> 'SPIRIT'",
             "spirit": "SELECT count(*) FROM label l JOIN portfolio p USING (portfolio_id) "
                       "WHERE p.beverage_category = 'SPIRIT'",
             "spirit_coloured": "SELECT count(*) FROM label l JOIN portfolio p USING (portfolio_id) "
                                "WHERE p.beverage_category = 'SPIRIT' AND l.colour <> 'NOT_APPLICABLE'",
             "t04": ref("T04"),
             "t04_na": variant("T04", "lb.colour = 'RED'", "lb.colour IN ('RED','NOT_APPLICABLE')"),
             "t04_na_wine": variant(
                 "T04", "lb.colour = 'RED'",
                 "(lb.colour = 'RED' OR (lb.colour = 'NOT_APPLICABLE' AND lb.portfolio_id IN "
                 "(SELECT portfolio_id FROM portfolio WHERE beverage_category <> 'SPIRIT')))"),
             "b04": counted(ref("B04")),
             "b04_na": "SELECT count(*) FROM label WHERE colour IN ('RED','NOT_APPLICABLE')",
             "b04_na_wine": "SELECT count(*) FROM label l JOIN portfolio p USING (portfolio_id) WHERE "
                            "l.colour = 'RED' OR (l.colour = 'NOT_APPLICABLE' AND p.beverage_category <> 'SPIRIT')"},
         shows="{na} labels are NOT_APPLICABLE and {na_not_spirit} of them are not spirits. "
               "{spirit_coloured} of the {spirit} spirit labels carry a wine colour. The value means "
               "\"colour not recorded\", not \"spirit\".",
         answer=("T04, B04", True, "If an unrecorded colour may be red. T04's reference: {t04:,}; with the "
                             "NOT_APPLICABLE labels that aren't spirits {t04_na_wine:,}; with all of them "
                             "{t04_na:,}. B04's reference: {b04} labels; {b04_na_wine} and {b04_na} on the "
                             "same two readings.")),
    dict(table="outbound_message", columns=["delivery_status"],
         says=["Only DELIVERED reached an inbox."],
         measure={"opened": "SELECT count(*) FROM outbound_message WHERE first_opened_at IS NOT NULL "
                            "AND delivery_status <> 'DELIVERED'",
                  "queued": "SELECT count(*) FROM outbound_message WHERE first_opened_at IS NOT NULL "
                            "AND delivery_status = 'QUEUED'"},
         shows="{opened:,} messages with another status were opened, {queued:,} of them still QUEUED."),
    dict(table="outbound_message", columns=["open_count"],
         says=["Total opens across all time."],
         measure={"never": "SELECT count(*) FROM outbound_message WHERE first_opened_at IS NULL AND open_count > 0",
                  "zero": "SELECT count(*) FROM outbound_message WHERE first_opened_at IS NOT NULL AND open_count = 0"},
         shows="{never:,} messages that were never opened have a positive count, and {zero:,} opened "
               "ones have a count of zero."),
    dict(table="order_line", columns=["ordered_cases"],
         says=["The same demand expressed in cases, which is how the trade talks about volume."],
         measure={"lines": "SELECT count(*) FROM order_line",
                  "twelve": "SELECT count(*) FROM order_line WHERE ordered_cases = round(ordered_bottles / 12.0, 2)",
                  "differ": "SELECT count(*) FROM order_line ol JOIN product_sku s USING (product_sku_id) "
                            "WHERE ol.ordered_cases <> round(ol.ordered_bottles * 1.0 / s.bottles_per_case, 2)"},
         shows="On {twelve:,} of {lines:,} lines it is the bottles divided by 12, whatever the "
               "product's own `bottles_per_case`; on {differ:,} lines that isn't the product's case size."),
    dict(table="depletion_measurement", columns=["transaction_count_first_time_buyer"],
         says=["a subset of new customers."],
         measure={"rows": "SELECT count(*) FROM depletion_measurement",
                  "over": "SELECT count(*) FROM depletion_measurement "
                          "WHERE transaction_count_first_time_buyer > transaction_count_new_customer"},
         shows="On {over:,} of {rows:,} rows it is larger than `transaction_count_new_customer`."),
    dict(table="depletion_measurement", columns=["transaction_count_new_customer"],
         says=["Occasions from customers with no prior purchase of this product.",
               "Purchase occasions measured in the period, where the provider reports them."],
         measure={"over": "SELECT count(*) FROM depletion_measurement "
                          "WHERE transaction_count_new_customer > transaction_count_total"},
         shows="On {over:,} rows it is larger than `transaction_count_total`, the count of all "
               "occasions."),
    dict(table="depletion_measurement", columns=["consumption_span_months"],
         says=["The same consumption estimate expressed in months"],
         measure={"rows": "SELECT count(*) FROM depletion_measurement",
                  "off": "SELECT count(*) FROM depletion_measurement WHERE abs(consumption_span_months - "
                         "consumption_span_weeks / 4.345) > 0.05 * abs(consumption_span_weeks / 4.345)"},
         shows="On {off:,} of {rows:,} rows it is more than 5% away from the weeks figure divided by "
               "4.345. It is a separate estimate, not a conversion."),
    dict(table="account_product_performance", columns=["is_listed"],
         says=["True where the wine is currently on the list or the shelf at this account."],
         measure={"delisted": "SELECT count(*) FROM account_product_performance WHERE listing_status = 'DELISTED'",
                  "delisted_true": "SELECT count(*) FROM account_product_performance "
                                   "WHERE listing_status = 'DELISTED' AND is_listed",
                  "mismatch": "SELECT count(*) FROM account_product_performance "
                              "WHERE is_listed <> (listing_status <> 'NEVER_LISTED')"},
         shows="All {delisted_true:,} of the {delisted:,} DELISTED rows are true. The flag is true for "
               "every status but NEVER_LISTED ({mismatch} exceptions)."),
    dict(table="account_product_performance", columns=["bottles_last_two_months"],
         says=["Includes last month, so the two overlap."],
         measure={"lower": "SELECT count(*) FROM account_product_performance "
                           "WHERE bottles_last_two_months < bottles_last_month"},
         shows="On {lower} rows it is lower than `bottles_last_month`."),
    dict(table="tasting_event", columns=["cost_per_attendee_amount"],
         says=["Actual cost divided by actual attendees. Recalculated at reconciliation."],
         measure={"reconciled": "SELECT count(*) FROM tasting_event WHERE status = 'RECONCILED'",
                  "off": "SELECT count(*) FROM tasting_event WHERE status = 'RECONCILED' "
                         "AND actual_attendee_count > 0 AND abs(cost_per_attendee_amount - "
                         "actual_cost_amount / actual_attendee_count) > 0.005"},
         shows="On {off} of the {reconciled} RECONCILED events it differs from that ratio by more than "
               "half a cent."),
    dict(table="tasting_event", columns=["actual_start_date"],
         says=["This is the date the business means when it says an event took place."],
         measure={"cancelled": "SELECT count(*) FROM tasting_event WHERE status = 'CANCELLED'",
                  "dated": "SELECT count(*) FROM tasting_event WHERE status = 'CANCELLED' "
                           "AND actual_start_date IS NOT NULL",
                  "t28": ref("T28"),
                  "t28_any": variant("T28", "WHERE status IN ('HELD','RECONCILED')\n  AND", "WHERE")},
         shows="All {dated} of the {cancelled} CANCELLED events carry one.",
         answer=("T28", True, "The reference keeps the events that were held or reconciled: {t28}. "
                        "Counting every event with a date in the month, as the sentence allows, gives "
                        "{t28_any}.")),
    dict(table="allocation_line", columns=["accepted_date"],
         says=["Null while an offer is outstanding or was declined."],
         measure={"accepted": "SELECT count(*) FROM allocation_line WHERE accepted_bottles > 0",
                  "null": "SELECT count(*) FROM allocation_line WHERE accepted_bottles > 0 "
                          "AND accepted_date IS NULL"},
         shows="{null:,} of the {accepted:,} lines with accepted bottles have no date."),
    dict(table="allocation_line", columns=["allocation_release_id"],
         says=["All lines against one release share its fixed bottle ceiling."],
         measure={"releases": "SELECT count(DISTINCT allocation_release_id) FROM allocation_line",
                  "over": "SELECT count(*) FROM (SELECT al.allocation_release_id FROM allocation_line al "
                          "JOIN allocation_release r USING (allocation_release_id) GROUP BY 1, "
                          "r.total_bottles_available HAVING sum(al.allocated_bottles) > r.total_bottles_available)"},
         shows="On {over} of the {releases} releases with lines, the allocated bottles add up to more "
               "than the release's `total_bottles_available`."),
    dict(table="quarterly_target_plan", columns=["total_days_in_quarter"],
         says=["Trading days available in the quarter, taken from the calendar rather than counted "
               "as calendar days."],
         measure={"plans": "SELECT count(*) FROM quarterly_target_plan",
                  "equal": "SELECT count(*) FROM quarterly_target_plan q WHERE q.total_days_in_quarter = "
                           "(SELECT count(*) FROM calendar_date c WHERE c.calendar_date BETWEEN "
                           "q.quarter_start_date AND q.quarter_end_date AND c.is_trading_day)"},
         shows="On {equal} of {plans} plans it equals the calendar's count of trading days in the "
               "quarter."),
    dict(table="quarterly_target_plan", columns=["total_target_account_count"],
         says=["Covered plus not yet covered."],
         measure={"plans": "SELECT count(*) FROM quarterly_target_plan",
                  "off": "SELECT count(*) FROM quarterly_target_plan WHERE total_target_account_count "
                         "<> covered_account_count + not_yet_covered_account_count"},
         shows="On {off} of {plans} plans it isn't that sum."),
    dict(table="account_target_plan", columns=["covered_account_count", "not_yet_covered_account_count"],
         says=["Plan-level count of covered accounts, copied down onto every row.",
               "Plan-level count of uncovered accounts, copied down onto every row."],
         measure={"rows": "SELECT count(*) FROM account_target_plan",
                  "covered": "SELECT count(*) FROM account_target_plan a JOIN quarterly_target_plan q "
                             "USING (quarterly_target_plan_id) WHERE a.covered_account_count <> q.covered_account_count",
                  "uncovered": "SELECT count(*) FROM account_target_plan a JOIN quarterly_target_plan q "
                               "USING (quarterly_target_plan_id) "
                               "WHERE a.not_yet_covered_account_count <> q.not_yet_covered_account_count",
                  "either": "SELECT count(*) FROM account_target_plan a JOIN quarterly_target_plan q "
                            "USING (quarterly_target_plan_id) WHERE a.covered_account_count <> q.covered_account_count "
                            "OR a.not_yet_covered_account_count <> q.not_yet_covered_account_count",
                  "total": "SELECT count(*) FROM account_target_plan a JOIN quarterly_target_plan q "
                           "USING (quarterly_target_plan_id) "
                           "WHERE a.total_target_account_count <> q.total_target_account_count"},
         shows="{either:,} of {rows:,} rows differ from their plan's figure: {covered:,} on the covered "
               "count, {uncovered:,} on the uncovered one. The total count does match ({total} differ)."),
    dict(table="channel_target_plan", columns=["covered_account_count", "not_yet_covered_account_count"],
         says=["Plan-level covered-account count copied down onto every channel row.",
               "Plan-level uncovered-account count copied down onto every channel row."],
         measure={"rows": "SELECT count(*) FROM channel_target_plan",
                  "either": "SELECT count(*) FROM channel_target_plan c JOIN quarterly_target_plan q "
                            "USING (quarterly_target_plan_id) WHERE c.covered_account_count <> q.covered_account_count "
                            "OR c.not_yet_covered_account_count <> q.not_yet_covered_account_count"},
         shows="{either:,} of {rows:,} rows differ from their plan's figure on one count or the other."),
    dict(table="channel_target_plan", columns=["is_channel_active"],
         says=["Inactive rows keep zero goals."],
         measure={"inactive": "SELECT count(*) FROM channel_target_plan WHERE NOT is_channel_active",
                  "goal": "SELECT count(*) FROM channel_target_plan WHERE NOT is_channel_active AND ("
                          "coalesce(rep_activity_count_goal, 0) <> 0 OR coalesce(rep_engagement_count_goal, 0) <> 0 "
                          "OR coalesce(team_activity_count_goal, 0) <> 0 OR coalesce(team_engagement_count_goal, 0) <> 0)"},
         shows="{goal:,} of the {inactive:,} inactive rows carry a goal that isn't zero."),
    dict(table="channel_target_plan", columns=["rep_activity_attainment_percent"],
         says=["Always higher than the engagement figure."],
         measure={"rows": "SELECT count(*) FROM channel_target_plan",
                  "lower": "SELECT count(*) FROM channel_target_plan "
                           "WHERE rep_activity_attainment_percent < rep_engagement_attainment_percent"},
         shows="On {lower:,} of {rows:,} rows it is lower."),
    dict(table="calendar_date", columns=["is_public_holiday_home_market"],
         says=["when almost no on-trade visiting happens at all."],
         measure={
             "days": "SELECT count(*) FROM calendar_date c WHERE c.is_public_holiday_home_market AND c.calendar_date "
                     "BETWEEN (SELECT min(visit_date) FROM visit_activity WHERE status = 'COMPLETED') "
                     "AND (SELECT max(visit_date) FROM visit_activity WHERE status = 'COMPLETED')",
             "visits": "SELECT count(*) FROM visit_activity v JOIN calendar_date c ON c.calendar_date = v.visit_date "
                       "WHERE v.status = 'COMPLETED' AND c.is_public_holiday_home_market",
             "other_days": "SELECT count(*) FROM calendar_date c WHERE NOT c.is_public_holiday_home_market "
                           "AND c.calendar_date BETWEEN (SELECT min(visit_date) FROM visit_activity WHERE "
                           "status = 'COMPLETED') AND (SELECT max(visit_date) FROM visit_activity WHERE status = 'COMPLETED')",
             "other_visits": "SELECT count(*) FROM visit_activity v JOIN calendar_date c ON c.calendar_date = "
                             "v.visit_date WHERE v.status = 'COMPLETED' AND NOT c.is_public_holiday_home_market"},
         shows="{visits:,} completed visits fall on the {days} holidays in the period visits cover, "
               "{per_holiday} a day, against {per_other} a day on the other {other_days:,} days.",
         derive=lambda m: {"per_holiday": f"{m['visits'] / m['days']:.1f}",
                           "per_other": f"{m['other_visits'] / m['other_days']:.1f}"}),
    dict(table="invoice_line", columns=["product_sku_id"],
         says=["normally but not always the SKU that was originally ordered."],
         measure={"lines": "SELECT count(*) FROM invoice_line il JOIN order_line ol USING (order_line_id)",
                  "differ": "SELECT count(*) FROM invoice_line il JOIN order_line ol USING (order_line_id) "
                            "WHERE il.product_sku_id <> ol.product_sku_id"},
         shows="{differ} of {lines:,} invoice lines carry another product than their order line."),
    dict(table="invoice_line", columns=["gross_sales_amount"],
         says=["Always the largest revenue figure here."],
         measure={"lines": "SELECT count(*) FROM invoice_line",
                  "smaller": "SELECT count(*) FROM invoice_line WHERE gross_sales_amount < net_sales_amount",
                  "credit": "SELECT count(*) FROM invoice_line WHERE gross_sales_amount < net_sales_amount "
                            "AND invoiced_bottles < 0"},
         shows="On {smaller:,} of {lines:,} lines it is smaller than `net_sales_amount`. {credit:,} of "
               "those {smaller:,} are credit-note lines, where both figures are negative."),
    dict(table="party_contact_permission", columns=["is_latest_for_channel"],
         says=["Y/N latest per channel."],
         measure={
             "flagged": "SELECT count(*) FROM party_contact_permission WHERE is_latest_for_channel",
             "latest": "SELECT count(*) FROM party_contact_permission p WHERE is_latest_for_channel AND captured_date = "
                       "(SELECT max(captured_date) FROM party_contact_permission p2 WHERE "
                       "p2.trade_party_id = p.trade_party_id AND p2.contact_channel = p.contact_channel)",
             "t40": ref("T40"),
             "t40_date": "WITH l AS (SELECT *, row_number() OVER (PARTITION BY trade_party_id ORDER BY "
                         "captured_date DESC, party_contact_permission_id DESC) rn FROM party_contact_permission "
                         "WHERE contact_channel = 'EMAIL') SELECT count(DISTINCT trade_party_id) FROM l "
                         "WHERE rn = 1 AND permission_state = 'GRANTED'"},
         shows="{latest:,} of the {flagged:,} flagged rows are the latest of their party and channel by "
               "`captured_date`; the other {not_latest:,} are not.",
         derive=lambda m: {"not_latest": m["flagged"] - m["latest"]},
         answer=("T40", True, "The reference trusts the flag: {t40}. Taking each party's latest email row "
                        "by `captured_date` gives {t40_date}.")),
    dict(table="sales_organization", columns=["level_1_name"],
         says=["which matches the name held on the territory table."],
         measure={"match": "SELECT count(*) FROM sales_organization so JOIN territory t "
                           "ON t.territory_name = so.level_1_name",
                  "t38": counted(ref("T38").replace("ORDER BY 1", "")),
                  "t38_territory": "SELECT count(*) FROM territory t JOIN sales_organization so "
                                   "ON so.sales_organization_id = t.sales_organization_id "
                                   "WHERE t.territory_code LIKE 'ACR%' AND date_trunc('year', CURRENT_DATE) "
                                   "- INTERVAL 6 MONTH BETWEEN so.valid_from_date AND so.valid_to_date"},
         shows="{match} rows match a territory by name.",
         answer=("T38", True, "The reference lists the patches as this table names them: {t38} rows. "
                        "Listing the territories and their regions gives {t38_territory} rows.")),
    dict(table="supply_forecast", columns=["sales_region_id"],
         says=["The same product is forecast separately per market."],
         measure={"skus": "SELECT count(DISTINCT product_sku_id) FROM supply_forecast",
                  "several": "SELECT count(*) FROM (SELECT product_sku_id FROM supply_forecast "
                             "GROUP BY 1 HAVING count(DISTINCT sales_region_id) > 1)"},
         shows="{several} of the {skus} forecast products have a forecast in more than one region."),
    dict(table="territory", columns=["territory_id"],
         says=["Every visit, order and quota is credited to one of these."],
         measure={"on_facts": "SELECT count(*) FROM information_schema.columns WHERE column_name = 'territory_id' "
                              "AND table_name IN ('visit_activity','sales_order','order_line','invoice_line')",
                  "unmatched": "SELECT count(*) FROM visit_activity v WHERE v.status = 'COMPLETED' AND NOT EXISTS ("
                               "SELECT 1 FROM territory_assignment_history h WHERE h.field_representative_id = "
                               "v.field_representative_id AND v.visit_date BETWEEN h.valid_from_date AND h.valid_to_date)"},
         shows="The column is on {on_facts} of the four visit, order and invoice tables: visits and "
               "orders reach a territory only through the rep's assignment. {unmatched} completed visits "
               "fall inside no assignment of their rep."),
    dict(table="territory_assignment_current", columns=["is_current"],
         says=["Stale rows are kept but flagged false."],
         measure={"rows": "SELECT count(*) FROM territory_assignment_current",
                  "true": "SELECT count(*) FROM territory_assignment_current WHERE is_current"},
         shows="All {true} of {rows} rows are true. The table keeps no stale row."),
    dict(table="territory_assignment_history", columns=["valid_from_date", "valid_to_date"],
         says=["This is the pair the load logic uses to decide which row was live."],
         measure={
             "visits": "SELECT count(*) FROM visit_activity WHERE status = 'COMPLETED'",
             "several": "SELECT count(*) FROM (SELECT v.visit_activity_id FROM visit_activity v JOIN "
                        "territory_assignment_history h ON h.field_representative_id = v.field_representative_id "
                        "AND v.visit_date BETWEEN h.valid_from_date AND h.valid_to_date "
                        "WHERE v.status = 'COMPLETED' GROUP BY 1 HAVING count(*) > 1)",
             "none": "SELECT count(*) FROM visit_activity v WHERE v.status = 'COMPLETED' AND NOT EXISTS ("
                     "SELECT 1 FROM territory_assignment_history h WHERE h.field_representative_id = "
                     "v.field_representative_id AND v.visit_date BETWEEN h.valid_from_date AND h.valid_to_date)",
             "t22": counted(ref("T22")),
             "t22_primary": counted(ref("T22") + "\n  AND assignment_type = 'PRIMARY'")},
         shows="Of {visits:,} completed visits, {several:,} fall inside more than one row of their "
               "rep and {none} inside none. The windows overlap and leave gaps.",
         answer=("T22", True, "The question asks which rep held a territory; the reference returns "
                        "{t22} reps, because their windows overlap. Keeping the PRIMARY assignment gives "
                        "{t22_primary}.")),
    dict(table="territory_assignment_history", columns=["effective_end_date"],
         says=["Can differ from valid_to_date by weeks."],
         measure={"rows": "SELECT count(*) FROM territory_assignment_history",
                  "differ": "SELECT count(*) FROM territory_assignment_history "
                            "WHERE effective_end_date IS DISTINCT FROM valid_to_date"},
         shows="It differs on {differ} of {rows} rows."),
]


# ---------------------------------------------------------------- measurement

def table_blocks(schema_text):
    """table name -> its block of the schema text (from its `## ` heading to the next)."""
    blocks = {}
    for part in re.split(r"(?m)^## ", schema_text)[1:]:
        blocks[part.split("\n", 1)[0].strip()] = part
    return blocks


def missing_quotes(rows, schema_text):
    """(table, sentence) pairs that are not in that table's block, word for word."""
    blocks = table_blocks(schema_text)
    return [(r["table"], s) for r in rows for s in r["says"]
            if s not in blocks.get(r["table"], "")]


def reference_reads():
    """question -> (tables, columns) its reference query names."""
    out = {}
    for q in ANSWERABLE:
        tables, cols, _ = grader._identifiers(ref(q))
        out[q] = (set(tables), set(cols))
    return out


def touched(row, reads):
    return [q for q in ANSWERABLE
            if row["table"] in reads[q][0] and reads[q][1] & set(row["columns"])]


def scalar(con, sql):
    rows = con.execute(anchored(sql)).fetchall()
    if len(rows) != 1 or len(rows[0]) != 1:
        raise SystemExit(f"a measurement returned {len(rows)} rows, not one value: {sql[:80]}")
    return rows[0][0]


def measure(con, rows):
    reads = reference_reads()
    out = []
    for r in rows:
        m = {k: scalar(con, sql) for k, sql in r["measure"].items()}
        if "derive" in r:
            m.update(r["derive"](m))
        entry = {"table": r["table"], "columns": r["columns"], "says": r["says"],
                 "shows": r["shows"].format(**m), "questions": touched(r, reads),
                 "answer": None, "values": m}
        if r.get("answer"):
            qs, changes, text = r["answer"]
            entry["answer"] = (qs, changes, ("Yes. " if changes else "No. ") + text.format(**m))
        out.append(entry)
    return out


# ---------------------------------------------------------------- report

def cell(text):
    return text.replace("|", "\\|")


def render(entries, fingerprint, anchor):
    L = []
    w = L.append
    w("# Where the schema text contradicts the data")
    w("")
    w("`warehouse/schema.md` is the documentation the model reads and the text retrieval searches. "
      "Some of its sentences are false against the database. That is a property of this warehouse, "
      "as it is of real ones, and it is documented here, not repaired: the schema text is unchanged, "
      "and so are the questions.")
    w("")
    w(f"Written by `warehouse/documentation_errors.py`, which measures every row on the built "
      f"database (fingerprint `{fingerprint}`, build date {anchor}) and checks that each quoted "
      f"sentence is still in the schema text.")
    w("")
    w("- **Statement:** the sentence as the schema text has it.")
    w("- **Questions:** the gold questions whose reference query reads that table and column.")
    w("- **Changes a right answer?** Whether the reference answer of a question depends on taking "
      "the false sentence at its word, with the answer under each reading.")
    w("")
    w("Retrieval never reads this file: the indexer takes `warehouse/schema.md` by path and "
      "refuses any other file.")
    w("")
    w("| # | Table and column | Statement | What the data shows | Questions | Changes a right answer? |")
    w("|---|---|---|---|---|---|")
    for n, e in enumerate(entries, 1):
        where = f"`{e['table']}`: " + ", ".join(f"`{c}`" for c in e["columns"])
        says = "<br>".join(f"\"{cell(s)}\"" for s in e["says"])
        qs = ", ".join(e["questions"]) or "none"
        ans = cell(e["answer"][2]) if e["answer"] else "No."
        w(f"| {n} | {where} | {says} | {cell(e['shows'])} | {qs} | {ans} |")
    w("")
    changed = sorted({q.strip() for e in entries if e["answer"] and e["answer"][1]
                      for q in e["answer"][0].split(",")})
    w(f"{len(entries)} rows. {len(changed)} questions have a reference answer that depends on one "
      f"of them: {', '.join(changed)}.")
    w("")
    w("## What this table leaves out")
    w("")
    w("- **Sentences nobody has tested.** The rows above are the contradictions found so far. "
      "Most column descriptions have never been compared with the data.")
    w("- **Values the text never lists.** Four reference queries filter on a value the schema "
      "text doesn't give: `PANEL_PROVIDER_A` in `depletion_measurement.data_source_name` (R03, "
      "T12, T31), and `GRANTED` and `EMAIL` in `party_contact_permission` (T40). That is an "
      "omission, not a contradiction.")
    w("- **A list wider than the data.** `depletion_measurement.trade_channel` lists five "
      "values, and the data holds two of them, ON_TRADE and OFF_TRADE.")
    w("")
    return "\n".join(L)


def build():
    """(entries, the text of the file) measured now on the built database."""
    import json
    with open(grader.BUILD_META) as fh:
        meta = json.load(fh)
    con = duckdb.connect(grader.DB_PATH, read_only=True)
    try:
        entries = measure(con, ROWS)
    finally:
        con.close()
    return entries, render(entries, meta["content_fingerprint"], meta["anchor_date"]) + "\n"


def main(argv):
    check = "--check" in argv
    with open(SCHEMA) as fh:
        schema_text = fh.read()
    gone = missing_quotes(ROWS, schema_text)
    if gone:
        for table, sentence in gone:
            print(f"NOT IN THE SCHEMA TEXT ({table}): {sentence}")
        print("STOP: a quoted sentence is not in warehouse/schema.md. Nothing written.")
        return 1
    entries, text = build()
    for n, e in enumerate(entries, 1):
        print(f"{n:2} {e['table']}.{'/'.join(e['columns'])}: {e['shows']}")
        if e["answer"]:
            print(f"     {e['answer'][0]}: {e['answer'][2]}")
    if check:
        with open(OUT) as fh:
            same = fh.read() == text
        print("warehouse/documentation_errors.md " + ("is what would be written" if same else "DIFFERS"))
        return 0 if same else 1
    with open(OUT, "w") as fh:
        fh.write(text)
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {len(entries)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
