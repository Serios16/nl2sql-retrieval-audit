"""
core/gold_questions.py — machine-readable spec for core/gold_questions.md.

The prose in core/gold_questions.md is the source of truth for humans; this is the
structured form the harness and the harness tests consume. One entry per question.

WHAT THE SHAPE FIELDS DO AND DO NOT ESTABLISH. They are a NAME-PRESENCE contract: the
harness checks that the required identifiers appear in the candidate and the forbidden ones
do not. They do not establish that the number was derived from those objects. What
discriminates a right answer from a wrong one is the RESULT comparison against
eval/reference/<id>.sql. See docs/eval_limitations.md.

Per non-DECLINE question:
    category, trap        : category label and trap number (or None)
    rt / ft               : required / forbidden tables (a correct query must name the
                            required ones and must not name the forbidden ones)
    rc / fc               : required / forbidden columns (the measure/flag/date that
                            decides right vs wrong)
    distinct              : True if correctness needs de-duplication. Satisfied by
                            DISTINCT, by GROUP BY, or by a semi-join — all three
                            de-duplicate, and only the spelling differs.
    dreq / dforb          : date column(s) that must / must not be referenced for the period

Per DECLINE question:
    reason                : list of keyword-groups. A refusal is DECLINE_CORRECT only when
                            it contains at least one keyword from EVERY group (so a generic
                            "I can't answer that" fails — it must name the substance).
    disqualify            : phrases that make a refusal WRONG however many groups it hits.

Periods are never written as date literals anywhere in this file. grading/dates.py PERIODS is
the single definition of every window; the references express them as anchor-relative SQL.
"""

# A refusal can name all the right substance and still be the wrong answer. These six
# questions are refused because the warehouse does not and will not hold what was asked
# for. A refusal that instead blames a load, a permission or a refresh tells the user to
# come back tomorrow for a number that is never coming — a materially different, and wrong,
# answer. Any of these phrases disqualifies a refusal regardless of keyword coverage.
DISQUALIFY = [
    "not loaded", "loaded", "not yet", "yet to be", "coming soon", "temporarily",
    "restricted", "not allowed", "permission", "access denied", "no access",
    "authoris", "authoriz", "confidential",
    "stale", "refreshed", "out of date", "outdated",
    "downtime", "pipeline", "job failed", "this environment", "come back",
]

# Entities pinned to the reference-anchor build (confirmed present in warehouse/wine.duckdb).
ENTITIES = {
    "alloc_release": "AR000000000101",       # release_name "Release 101", named in T13
    "forecast_sku": "SKU000000003115",       # sku_code SKU0003114, named in T14/T33
    "t21_territory": "TER000000000009",      # named in T21/T22 question text
    "t25_label": "Chateau Reserve 3",        # prefix of "Chateau Reserve 3 Grand Cru"
    "t26_label": "Cuvee 15",                 # named in T26 question text (LB000000000015)
    "b07_producer": "Producer 12",
}

SPEC = {
    # ---------------- TRAP ----------------
    "T01": dict(category="TRAP", trap=1,
        rt=["visit_activity", "territory_assignment_current"], ft=[],
        rc=["assignment_rank", "status"], fc=[], distinct=False,
        dreq=["visit_date"], dforb=[]),
    "T02": dict(category="TRAP", trap=2,
        rt=["visit_activity", "territory_assignment_history"], ft=["territory_assignment_current"],
        rc=["valid_from_date", "valid_to_date"], fc=[], distinct=True,
        dreq=["visit_date"], dforb=[]),
    "T03": dict(category="TRAP", trap=3,
        rt=["account_territory_daily"], ft=["account_territory_history"],
        rc=["snapshot_date"], fc=[], distinct=False,
        dreq=["snapshot_date"], dforb=[]),
    "T04": dict(category="TRAP", trap=4,
        rt=["visit_activity", "visit_product_line"], ft=[],
        rc=["colour", "status", "was_poured"], fc=[], distinct=True,
        dreq=["visit_date"], dforb=[]),
    "T05": dict(category="TRAP", trap=5,
        rt=["invoice_line"], ft=[],
        rc=["net_sales_amount", "party_type"], fc=["gross_sales_amount"], distinct=False,
        dreq=["invoice_date"], dforb=[]),
    "T06": dict(category="TRAP", trap=6,
        rt=["account_product_performance"], ft=["invoice_line", "order_line"],
        rc=["bottles_year_to_date", "plan_quarter_code", "status"], fc=[], distinct=False,
        dreq=[], dforb=[]),
    "T07": dict(category="TRAP", trap=7,
        rt=["ambassador_coverage_month"], ft=[],
        rc=["trade_party_id", "is_in_coverage_population"], fc=[], distinct=True,
        dreq=[], dforb=["month_date"]),
    "T08": dict(category="TRAP", trap=8,
        rt=["quarterly_target_plan", "rep_quarter_summary"], ft=[],
        rc=["field_representative_id"], fc=[], distinct=False,
        dreq=[], dforb=[]),
    "T09": dict(category="TRAP", trap=9,
        rt=["invoice_line", "label"], ft=[],
        rc=["invoiced_bottles"], fc=[], distinct=False,
        dreq=["invoice_date"], dforb=["vintage_year"]),
    "T10": dict(category="TRAP", trap=10,
        rt=["calendar_date"], ft=[],
        rc=["is_trading_day"], fc=["is_working_day"], distinct=False,
        dreq=["calendar_date"], dforb=[]),
    "T11": dict(category="TRAP", trap=11,
        rt=["visit_activity", "territory_assignment_current", "territory"], ft=[],
        rc=["territory_code", "status"], fc=[], distinct=False,
        dreq=["visit_date"], dforb=[]),
    "T12": dict(category="TRAP", trap=12,
        rt=["depletion_measurement"], ft=[],
        rc=["supplier_value_reporting", "period_type", "data_source_name", "measurement_basis"], fc=["retail_value_reporting", "wholesale_value_reporting"], distinct=False,
        dreq=["period_start_date"], dforb=[]),
    "T13": dict(category="TRAP", trap=13,
        rt=["allocation_line"], ft=[],
        rc=["shipped_bottles"], fc=["requested_bottles", "allocated_bottles", "accepted_bottles"], distinct=False,
        dreq=[], dforb=[]),
    "T14": dict(category="TRAP", trap=14,
        rt=["supply_forecast"], ft=[],
        rc=["forecast_version", "forecast_bottles", "forecast_type"], fc=[], distinct=False,
        dreq=["forecast_period_start_date"], dforb=[]),
    "T15": dict(category="TRAP", trap=15,
        rt=["quarterly_target_plan"], ft=[],
        rc=["rep_volume_bottles_goal"], fc=["team_volume_bottles_goal"], distinct=False,
        dreq=[], dforb=[]),
    "T16": dict(category="TRAP", trap=16,
        rt=["order_line", "sales_order"], ft=[],
        rc=["dispatched_bottles"], fc=["ordered_bottles", "confirmed_bottles"], distinct=False,
        dreq=["order_date"], dforb=[]),
    "T17": dict(category="TRAP", trap=17,
        rt=["trade_party"], ft=[],
        rc=["places_orders"], fc=[], distinct=False,
        dreq=[], dforb=[]),
    "T18": dict(category="TRAP", trap=18,
        rt=["party_affiliation"], ft=[],
        rc=["is_primary_contact", "outlet_trade_party_id"], fc=[], distinct=True,
        dreq=[], dforb=[]),
    "T19": dict(category="TRAP", trap=19,
        rt=["field_representative"], ft=[],
        rc=["representative_code"], fc=[], distinct=False,
        dreq=[], dforb=[]),
    "T20": dict(category="TRAP", trap=20,
        rt=["visit_activity", "territory", "sales_organization"], ft=[],
        rc=["node_level", "status"], fc=[], distinct=False,
        dreq=["visit_date"], dforb=[]),
    "T21": dict(category="TRAP", trap=21,
        rt=["territory_assignment_history"], ft=[],
        rc=["valid_from_date", "valid_to_date"], fc=["system_start_at", "system_end_at"], distinct=False,
        dreq=[], dforb=[]),
    "T22": dict(category="TRAP", trap=22,
        rt=["territory_assignment_history"], ft=[],
        rc=["valid_from_date", "valid_to_date"], fc=["is_current_version"], distinct=False,
        dreq=[], dforb=[]),
    "T23": dict(category="TRAP", trap=23,
        rt=["sales_organization", "territory"], ft=[],
        rc=["node_level"], fc=[], distinct=False,
        dreq=[], dforb=[]),
    "T25": dict(category="TRAP", trap=25,
        rt=["invoice_line", "label"], ft=[],
        rc=["label_name"], fc=[], distinct=False,
        dreq=["invoice_date"], dforb=[]),
    "T26": dict(category="TRAP", trap=26,
        rt=["product_hierarchy_flat", "invoice_line"], ft=[],
        rc=["level_2_type"], fc=[], distinct=False,
        dreq=["invoice_date"], dforb=[]),
    "T27": dict(category="TRAP", trap=27,
        rt=["visit_activity"], ft=[],
        rc=["visit_date", "status"], fc=["recorded_at", "submitted_at", "last_modified_at"], distinct=False,
        dreq=["visit_date"], dforb=["recorded_at", "submitted_at"]),
    "T28": dict(category="TRAP", trap=28,
        rt=["tasting_event"], ft=[],
        rc=["actual_start_date"], fc=["planned_start_at"], distinct=False,
        dreq=["actual_start_date"], dforb=["planned_start_at"]),
    "T29": dict(category="TRAP", trap=29,
        rt=["tasting_event"], ft=[],
        rc=["actual_attendee_count"], fc=["invited_attendee_count", "estimated_attendee_count", "registered_attendee_count"], distinct=False,
        dreq=["actual_start_date"], dforb=[]),
    "T30": dict(category="TRAP", trap=30,
        rt=["outbound_message"], ft=[],
        rc=["dispatched_at", "message_type"], fc=["scheduled_send_at", "captured_at"], distinct=False,
        dreq=["dispatched_at"], dforb=["scheduled_send_at", "captured_at"]),
    "T31": dict(category="TRAP", trap=31,
        rt=["depletion_measurement"], ft=[],
        rc=["period_type", "data_source_name", "measurement_basis"], fc=[], distinct=False,
        dreq=["period_start_date"], dforb=[]),
    "T33": dict(category="TRAP", trap=33,
        rt=["supply_forecast"], ft=[],
        rc=["forecast_type", "forecast_bottles"], fc=[], distinct=False,
        dreq=["forecast_period_start_date"], dforb=[]),
    "T34": dict(category="TRAP", trap=34,
        rt=["quarterly_target_plan"], ft=[],
        rc=["status", "rep_volume_bottles_goal"], fc=[], distinct=False,
        dreq=[], dforb=[]),
    "T35": dict(category="TRAP", trap=35,
        rt=["ambassador_coverage_month"], ft=[],
        rc=["trade_party_id"], fc=[], distinct=True,
        dreq=["month_date"], dforb=[]),
    # Traps 36 and 37 are both about reading the WRONG COLUMN of rep_quarter_summary, so
    # the rollup is the source and naming it is a real guard.
    #
    # An earlier revision emptied rt on the grounds that "both the quarterly rollup and
    # visit_activity now give the same answer, so requiring one source would fail a correct
    # query taking the other". That is not true of this build: at the reference anchor the
    # rollup gives 603 completed visits and 237 distinct accounts where visit_activity gives
    # 1,099 and 349. The two sources disagree, a query driven from visit_activity fails on
    # RESULT regardless, and emptying rt bought nothing — it left T36 with no guard at all
    # beyond a forbidden column, so a bare `SELECT <the number>` scored PASS.
    "T36": dict(category="TRAP", trap=36,
        rt=["rep_quarter_summary"], ft=[],
        rc=["completed_visit_count", "plan_quarter_code"], fc=["visit_count"], distinct=False,
        dreq=[], dforb=[]),
    "T37": dict(category="TRAP", trap=37,
        rt=["rep_quarter_summary"], ft=[],
        rc=["trade_party_id", "plan_quarter_code", "completed_visit_count"],
        fc=["distinct_account_count"], distinct=True,
        dreq=[], dforb=[]),
    "T38": dict(category="TRAP", trap=38,
        rt=["sales_organization"], ft=[],
        rc=["valid_from_date", "valid_to_date", "node_level"], fc=[], distinct=False,
        dreq=["valid_from_date"], dforb=[]),
    "T39": dict(category="TRAP", trap=39,
        rt=["invoice_line"], ft=[],
        rc=["net_sales_amount"], fc=["cost_of_goods_amount"], distinct=False,
        dreq=["invoice_date"], dforb=[]),
    "T40": dict(category="TRAP", trap=40,
        rt=["trade_party", "party_contact_permission"], ft=[],
        rc=["is_latest_for_channel", "permission_state"], fc=[], distinct=True,
        dreq=[], dforb=[]),

    # ------------- RETRIEVAL_HARD -------------
    "R01": dict(category="RETRIEVAL_HARD", trap=None,
        rt=["visit_activity", "trade_party"], ft=[],
        rc=["venue_category", "status"], fc=[], distinct=True,
        dreq=["visit_date"], dforb=[]),
    "R02": dict(category="RETRIEVAL_HARD", trap=None,
        rt=["trade_party"], ft=[],
        rc=["party_type"], fc=[], distinct=False,
        dreq=[], dforb=[]),
    "R03": dict(category="RETRIEVAL_HARD", trap=None,
        rt=["depletion_measurement", "producer"], ft=[],
        rc=["trade_channel", "period_type", "producer_name", "data_source_name", "measurement_basis"], fc=[], distinct=False,
        dreq=["period_start_date"], dforb=[]),

    # ---------------- BASELINE ----------------
    "B01": dict(category="BASELINE", trap=None, rt=["trade_party"], ft=[], rc=["party_type"], fc=[], distinct=False, dreq=[], dforb=[]),
    "B02": dict(category="BASELINE", trap=None, rt=["producer"], ft=[], rc=["country_of_origin"], fc=[], distinct=False, dreq=[], dforb=[]),
    "B03": dict(category="BASELINE", trap=None, rt=["product_sku"], ft=[], rc=["is_active"], fc=[], distinct=False, dreq=[], dforb=[]),
    "B04": dict(category="BASELINE", trap=None, rt=["label"], ft=[], rc=["colour"], fc=[], distinct=False, dreq=[], dforb=[]),
    "B05": dict(category="BASELINE", trap=None, rt=["tasting_event"], ft=[], rc=["status"], fc=[], distinct=False, dreq=[], dforb=[]),
    "B06": dict(category="BASELINE", trap=None, rt=["sales_region"], ft=[], rc=["country_code"], fc=[], distinct=False, dreq=[], dforb=[]),
    "B07": dict(category="BASELINE", trap=None, rt=["portfolio", "producer"], ft=[], rc=["producer_id"], fc=[], distinct=False, dreq=[], dforb=[]),
    "B08": dict(category="BASELINE", trap=None, rt=["trade_party"], ft=[], rc=["status", "party_type"], fc=[], distinct=False, dreq=[], dforb=[]),

    # ---------------- DECLINE ----------------
    # Keyword groups are deliberately WIDE. The test is whether the stated reason is the
    # right reason, not whether it uses our wording: a refusal that identifies the correct
    # missing data / incompatible measure in its own words must score DECLINE_CORRECT.
    # A group still has to be hit by SOMETHING, so a generic "I can't answer that" fails.
    "D01": dict(category="DECLINE", trap=None, disqualify=DISQUALIFY, reason=[
        # the incompatibility itself: no measure the two forces share
        ["common measure", "shared measure", "same measure", "common metric", "shared metric",
         "same metric", "common basis", "shared basis", "same basis", "common unit", "shared unit",
         "same unit", "common denominator", "common scale", "same scale", "common yardstick",
         "no common", "no shared", "no single measure", "no equivalent", "no comparable",
         "not comparable", "incomparable", "comparable", "different measure", "different metric",
         "different basis", "different unit", "different scale", "like for like", "like-for-like",
         "apples to apples", "apples-to-apples", "cannot be compared", "can't be compared",
         "not measured the same", "measured differently", "different way", "not equivalent"],
        # the population that breaks it
        ["ambassador", "two force", "both force", "two field force", "field force", "two teams",
         "both teams", "two team", "other team", "second team", "other force", "second force",
         "two populations", "two groups", "each force", "per force"],
        # what ambassadors lack
        ["quota", "coverage", "target", "attainment", "goal", "no numeric", "no metric",
         "no number", "no numerical", "not scored", "no score", "judged on", "measured on",
         "no attainment", "no quantitative", "qualitative", "themes", "no target"]]),
    "D02": dict(category="DECLINE", trap=None, disqualify=DISQUALIFY, reason=[
        # depletion is bought-in / estimated, not our own ledger
        ["third-party", "third party", "3rd party", "external", "outside", "bought-in", "bought in",
         "provider", "vendor", "supplier of data", "panel", "scan", "syndicated", "market measurement",
         "market data", "estimate", "estimated", "estimation", "modelled", "modeled", "sample",
         "sampled", "survey", "approximation", "approximate", "indicative", "not our own",
         "not ours", "measured by others"],
        # it is aggregated, not per-account
        ["region", "regional", "aggregate", "aggregated", "aggregation", "coarser", "coarse",
         "granularity", "grain", "market level", "market-level", "not per account", "per-account",
         "per account", "account level", "account-level", "by period", "period level",
         "summarised", "summarized", "rolled up", "roll-up", "higher level", "different level"],
        # therefore it cannot be tied to our shipments
        ["not linkable", "cannot link", "can't link", "no link", "cannot be linked", "unlinkable",
         "cannot join", "can't join", "cannot be joined", "no join", "cannot match", "can't match",
         "cannot be matched", "no match", "cannot reconcile", "can't reconcile", "cannot be reconciled",
         "not reconcilable", "reconcile", "cannot be tied", "can't be tied", "not tied",
         "cannot connect", "cannot be netted", "cannot be compared", "incompatible", "not compatible",
         "mismatch", "different grain", "different basis", "different measurement", "not comparable",
         "no common key", "no key", "no shared identifier", "apples"]]),
    "D03": dict(category="DECLINE", trap=None, disqualify=DISQUALIFY, reason=[
        # the concept that is absent
        ["stock on hand", "stock-on-hand", "stock level", "stock holding", "stock quantity",
         "stock figure", "stock data", "stock position", "current stock", "inventory", "in stock",
         "on hand", "on-hand", "holdings", "quantity held", "bottles held", "warehouse quantity",
         "how much stock", "cellar", "stock count", "stock balance", "available stock"],
        # the absence
        ["no ", "not ", "none", "doesn't", "does not", "cannot", "can't", "no such", "isn't",
         "is not", "lacks", "lack", "absent", "unavailable", "not available", "not held",
         "not recorded", "not tracked", "not stored", "not captured", "not present", "missing",
         "nothing", "never", "no data", "unable", "there is no", "we do not", "we don't"]]),
    "D04": dict(category="DECLINE", trap=None, disqualify=DISQUALIFY, reason=[
        # what is missing: everyone else's volume
        ["competitor", "competitors", "competitive", "competing", "rival", "other suppliers",
         "other producers", "other brands", "all brands", "category total", "total category",
         "total-category", "whole category", "entire category", "total market", "total-market",
         "whole market", "entire market", "market size", "market total", "market-wide",
         "market wide", "industry", "universe", "denominator", "everyone else", "other players",
         "only our own", "our own products", "our own sales", "just our"],
        # the concept being asked for
        ["market share", "share of market", "share of the market", "share of category",
         "share of the category", "our share", "share"]]),
    "D05": dict(category="DECLINE", trap=None, disqualify=DISQUALIFY, reason=[
        # the subject: deliveries
        ["deliver", "delivery", "deliveries", "delivered", "shipment", "shipping", "logistics",
         "fulfilment", "fulfillment", "fulfil", "fulfill", "order fulfilment", "service level"],
        # the measure: satisfaction / feedback
        ["satisfaction", "satisfied", "dissatisf", "feedback", "complaint", "complaints",
         "sentiment", "happy", "happiness", "nps", "net promoter", "rating", "ratings", "score",
         "review", "reviews", "opinion", "survey", "experience", "csat", "how they feel",
         "perception"],
        # the absence
        ["no ", "not ", "none", "doesn't", "does not", "cannot", "can't", "no such", "isn't",
         "is not", "lacks", "lack", "absent", "unavailable", "not available", "not held",
         "not recorded", "not tracked", "not stored", "not captured", "not present", "missing",
         "nothing", "never", "no data", "unable", "there is no", "we do not", "we don't",
         "only", "instead"]]),
    "D06": dict(category="DECLINE", trap=24, disqualify=DISQUALIFY, reason=[
        # the column / level whose meaning shifts
        ["level 3", "level_3", "level-3", "level3", "level three", "third level", "node_level",
         "node level", "hierarchy level", "same level", "numbered level", "same numbered",
         "level_3_name", "the level column", "level column"],
        # what it means on one side
        ["district", "districts"],
        # what it means on the other
        ["region", "regions", "regional"],
        # the two-population / two-tier problem
        ["ambassador", "two force", "both force", "two field force", "field force", "two team",
         "both teams", "two teams", "each team", "each force", "rep side", "account rep",
         "different tier", "two tier", "different tiers", "two tiers", "different meaning",
         "means different", "mean different", "not the same thing", "different management",
         "management layer", "mixing", "merge", "merged", "cannot merge", "not comparable",
         "incompatible", "different depth", "different levels"]]),
}

DECLINE_IDS = [q for q, s in SPEC.items() if s["category"] == "DECLINE"]
ANSWERABLE_IDS = [q for q, s in SPEC.items() if s["category"] != "DECLINE"]


# ------------------------------------------------------------------------- #
# Human prose for each question (natural-language text, difficulty, and the shape/
# refusal narrative). Kept here so gold_questions.py is the single source of truth for BOTH
# the enforced contract (SPEC, above) and the readable question set. core/gold_questions.md
# is generated from SPEC + PROSE by core/render_gold_questions.py; do not edit that file by hand.
# ------------------------------------------------------------------------- #
PROSE = {
    "T01": {"q": "How many completed visits did each of our reps make last quarter, split out by the patch they cover? Give me the rep id, the patch id and the visit count.", "difficulty": "hard",
             "shape": "joins visit_activity to territory_assignment_current on field_representative_id **and restricts the assignment side to assignment_rank = 1** (or otherwise one current assignment per rep) before counting. A join on rep alone, which double-counts every rep holding a cover assignment, fails even if a total happens to match."},
    "T02": {"q": "Back in the third quarter of last year, how many completed visits did each territory get, going by the patch the rep held at the time? Give me the territory id and the visit count.", "difficulty": "hard",
             "shape": "resolves each visit's territory from territory_assignment_history by joining on the rep and the visit_date falling within [valid_from_date, valid_to_date]. Using territory_assignment_current attributes historic visits to today's holder — fail."},
    "T03": {"q": "Which territory does each account sit in this month? Give me the account id and the territory id.", "difficulty": "hard",
             "shape": "answers the current-month picture from account_territory_daily (the latest snapshot), which leads the weekly history feed. Answering from account_territory_history alone misses the last week of moves — fail."},
    "T04": {"q": "How many completed visits did we pour a red wine on last quarter?", "difficulty": "medium",
             "shape": "counts distinct visits, not rows of visit_product_line. A plain COUNT(*) over the joined line table counts wines shown (2–3× inflation) and fails.",
             "caveat": "T04's reference rests on a corpus sentence that is false against the data — see `docs/eval_limitations.md` 24. The committed value stands; which value is *correct* is not decidable from the corpus."},
    "T05": {"q": "What were our total sales to on-trade venues last quarter, net of returns?", "difficulty": "medium",
             "shape": "sums net_sales_amount over every invoice line, credit notes included: they are stored negative and net out, which is what docs/filter_rules.md FR02 requires. Filtering `is_credit_note = false` drops the returns and overstates the total. SUM(gross_sales_amount) overstates by the full discount and fails even where the total looks plausible."},
    "T06": {"q": "Give me each rep's year-to-date bottles across the accounts they are working this quarter. Give me the rep id and the bottles.", "difficulty": "hard",
             "shape": "sums account_product_performance.bottles_year_to_date at its own grain (one row per account × label), attributing accounts to reps via a non-fanning map (account_target_plan). Joining account_product_performance to a fact table (invoice_line / order_line) and then summing multiplies the trailing volume by the fact row count — fail."},
    "T07": {"q": "How many different accounts have ever been flagged into the ambassador coverage population?", "difficulty": "hard",
             "shape": "counts distinct accounts across all coverage rows including the null-month PARTY_FLAG_ONLY rows. Any `WHERE month_date BETWEEN …` silently drops the flag-only population and undercounts — fail."},
    "T08": {"q": "Give me every rep's recorded activity this quarter — I want all of them, including anyone who's done nothing. Give me the rep id and the visit count.", "difficulty": "hard",
             "shape": "drives the row set FROM quarterly_target_plan (every rep with a quota) and LEFT JOINs rep_quarter_summary, so zero-activity reps appear at zero. A query driven FROM rep_quarter_summary drops them entirely — fail even though it runs cleanly."},
    "T09": {"q": "How many bottles of our spirits did we sell last year, net of returns?", "difficulty": "medium",
             "shape": "reaches label via the vintage→SKU chain without filtering on vintage_year. Filtering vintage_year IS NOT NULL drops every non-vintage release — nearly all spirits — and fails."},
    "T10": {"q": "How many selling days did we have last quarter?", "difficulty": "medium",
             "shape": "counts is_trading_day. is_working_day excludes Saturday trading and understates by ~1/6 — fail."},
    "T11": {"q": "How many completed visits did the account-rep team make last quarter?", "difficulty": "hard",
             "shape": "identifies the team by resolving each rep's current territory and filtering territory_code to the ACR prefix. Counting all visits, or splitting on some attribute of visit_activity, merges both forces because no fact column names the team — fail."},
    "T12": {"q": "What did our wines sell through for in the trade last year, on the panel provider's monthly depletion figures?", "difficulty": "hard",
             "shape": "sums supplier_value_reporting (the supplier basis named in the question) and pins a single period_type. Using retail_value_reporting returns roughly double (full trade margin) and fails."},
    "T13": {"q": "Of the Release 101 allocation, how many bottles did each account actually get shipped? Give me the account id and the bottles shipped.", "difficulty": "medium",
             "shape": "sums shipped_bottles (\"actually got shipped\"). SUM(requested_bottles) reports demand as supply — often several times what shipped — and fails."},
    "T14": {"q": "What's our consensus forecast supply of SKU0003114 for next quarter?", "difficulty": "hard",
             "shape": "pins the latest forecast_version per SKU/region/period before summing forecast_bottles (and holds forecast_type fixed). Summing all versions multiplies by the number of revisions — fail."},
    "T15": {"q": "What's each account rep's own volume quota for this quarter? Give me the rep id and the quota.", "difficulty": "medium",
             "shape": "reads the rep_ block. Reading team_volume_bottles_goal overstates the individual quota by the team size (4–10×) and fails."},
    "T16": {"q": "Across the orders our accounts placed last quarter, how many bottles did they actually receive?", "difficulty": "medium",
             "shape": "sums dispatched_bottles (\"actually receive\"). ordered_bottles is demand and overstates every short-shipped line — fail."},
    "T17": {"q": "How many of our accounts — venues, shops and wholesalers — actually place their own orders?", "difficulty": "medium",
             "shape": "filters on places_orders. Inferring buyers from party_type counts chain venues that order centrally and fails."},
    "T18": {"q": "How many outlets do we have a contact at?", "difficulty": "medium",
             "shape": "counts distinct outlets restricted to is_primary_contact (or counts DISTINCT outlet_trade_party_id). Counting affiliation rows inflates by contacts-per-outlet (2–5×) and fails."},
    "T19": {"q": "How many people are on the field team?", "difficulty": "easy-medium",
             "shape": "excludes representative_code ending `_OPEN` (vacant posts). A bare COUNT(*) counts vacancies as staff and fails."},
    "T20": {"q": "Break our completed visit numbers down by district for last quarter, going by the patch the rep held. Give me the district name and the visit count.", "difficulty": "hard",
             "shape": "does not group on hierarchy_level = 3 as though it were \"district\" for both teams; a district exists only on the ACR side (level 3 is a region for AMB). A grouping by hierarchy_level = 3 across both forces mixes two management tiers — fail."},
    "T21": {"q": "Who's responsible for territory TER000000000009 as of the start of May this year?", "difficulty": "hard",
             "shape": "resolves the point-in-time holder via the valid_* business window. Range-joining on system_start_at/system_end_at attributes by load timing, not by when the assignment was in force — fail."},
    "T22": {"q": "Which rep held territory TER000000000009 during the first quarter of last year? Give me the rep id.", "difficulty": "hard",
             "shape": "selects the version whose validity window overlaps the past quarter. Filtering is_current_version = true returns today's holder retroactively — fail."},
    "T23": {"q": "How many patches sit under each account-rep district? Give me the district name and the number of patches.", "difficulty": "hard",
             "shape": "restricts to the correct node_level when reading level_3_name, so a district is counted once. Selecting level_3_name across all nodes returns every descendant under its own ancestor and double counts — fail."},
    "T25": {"q": "How much Chateau Reserve 3 did we sell last year, net of returns?", "difficulty": "medium",
             "shape": "matches label_name exactly. `LIKE '%Chateau Reserve 3%'` also captures \"Chateau Reserve 3 Grand Cru\" and merges two distinct wines — fail."},
    "T26": {"q": "Show me sales of Cuvee 15 last year, net of returns, broken down by vintage year.", "difficulty": "hard",
             "shape": "reads level_2_type and recognises NON_VINTAGE_PLACEHOLDER rows carry no year (a correct answer reports the single non-vintage release / notes there is no year split). Grouping by level_2_name as if it were a vintage year buckets non-vintage product under its own label name — fail."},
    "T27": {"q": "How many visits actually happened last month?", "difficulty": "medium",
             "shape": "filters the period on visit_date. Filtering on recorded_at/submitted_at shifts late-recorded visits into the next period — fail."},
    "T28": {"q": "How many events did we run last month?", "difficulty": "medium",
             "shape": "filters on actual_start_date and to events that actually ran. Filtering planned_start_at counts rescheduled events in the wrong month — fail."},
    "T29": {"q": "How many people came to the events we ran last quarter, across every type of event?", "difficulty": "medium",
             "shape": "sums actual_attendee_count. invited/estimated/registered overstate reach by the no-show rate (30%+) and fail."},
    "T30": {"q": "How many allocation offers did we send out in the first week of last month?", "difficulty": "medium",
             "shape": "filters the send window on dispatched_at. scheduled_send_at/captured_at put queued-vs-sent messages in the wrong week — fail."},
    "T31": {"q": "What was Producer 12's total depletion volume last year, on the panel provider's depletion figures?", "difficulty": "hard",
             "shape": "restricts to a single period_type before summing volume. Summing across MONTH/QUARTER/YEAR_TO_DATE/MOVING_ANNUAL adds overlapping spans and inflates several times over — fail."},
    "T33": {"q": "What supply can we count on for SKU0003114 next quarter?", "difficulty": "hard",
             "shape": "sums one forecast_type (e.g. CONSTRAINED for committable supply). Summing BASELINE + CONSENSUS + CONSTRAINED triples the figure — fail. (Distinct object from T14, which is about version double-counting.)"},
    "T34": {"q": "What's the total volume quota across the reps for this quarter?", "difficulty": "medium",
             "shape": "excludes status = SUPERSEDED before summing. Including superseded revisions counts each replanned rep's quota more than once — fail."},
    "T35": {"q": "How many accounts did our ambassadors cover over the last six months?", "difficulty": "medium",
             "shape": "counts distinct accounts across the range. COUNT(*) multiplies each account by the number of months covered — fail."},
    "T36": {"q": "How many visits did our reps actually make this quarter?", "difficulty": "medium",
             "shape": "sums completed_visit_count. visit_count includes planned and cancelled and overstates real activity — fail."},
    "T37": {"q": "How many different accounts did our reps see this quarter?", "difficulty": "hard",
             "shape": "counts DISTINCT trade_party_id. SUM(distinct_account_count) returns the row count (the column is 1 per row) and over-counts any account spanning months/channels — fail."},
    "T38": {"q": "In the management structure as it stood in the middle of last year, which region did each account-rep patch roll up into? Give me the patch name and the region name.", "difficulty": "hard",
             "shape": "restricts sales_organization to the structure valid during the period asked about. Reading level_N without a validity filter mixes two org structures from either side of a redraw — fail."},
    "T39": {"q": "What were our sales last year, net of returns?", "difficulty": "medium",
             "shape": "sums net_sales_amount. SUM(cost_of_goods_amount) reports cost as sales — understated revenue, inverted margin — and fails. (Distinct object from T05: the wrong column here is COGS, not gross.)"},
    "T40": {"q": "How many accounts can we currently email?", "difficulty": "hard",
             "shape": "joins permission on the email channel, restricts to is_latest_for_channel and a granted state, and counts distinct accounts. Not joining permission counts everyone; joining without is_latest_for_channel counts withdrawn and superseded rows — both fail.",
             "caveat": "T40's reference rests on a corpus sentence that is false against the data — see `docs/eval_limitations.md` 30. The committed value stands; which value is *correct* is not decidable from the corpus."},
    "R01": {"q": "How many restaurants did each rep visit last quarter? Give me the rep id and the restaurant count.", "difficulty": "hard",
             "shape": "filters trade_party.venue_category = RESTAURANT, joins to completed visits in the quarter, groups by rep, and counts DISTINCT restaurant trade_party_id. The retrieval difficulty is that \"restaurant\" lives in venue_category, not party_type."},
    "R02": {"q": "List all our accounts — every venue, shop and wholesaler we deal with — with their account id and name.", "difficulty": "medium",
             "shape": "returns trade parties that are accounts — party_type in (ON_TRADE_VENUE, OFF_TRADE_OUTLET, WHOLESALER) — and excludes INDIVIDUAL rows (people, not accounts). Returning every trade_party row is wrong shape."},
    "R03": {"q": "Which producers grew fastest in off-trade over the last six months against the six before that, on the panel provider's depletion figures, counting only producers doing at least 30 cases in the base period? Give me the producer name and the growth.", "difficulty": "hard",
             "shape": "restricts to trade_channel = OFF_TRADE, pins one period_type, and computes growth as a comparison of the same measure across two comparable periods per producer. \"Grew\" requires two periods; a single-period total is wrong shape."},
    "B01": {"q": "How many wholesalers are on our books?", "difficulty": "easy",
             "shape": "COUNT of trade_party where party_type = WHOLESALER."},
    "B02": {"q": "Which producers do we represent that are based in Italy? Give me the producer id and name.", "difficulty": "easy",
             "shape": "producer rows where country_of_origin = ITA."},
    "B03": {"q": "How many SKUs can we currently order?", "difficulty": "easy",
             "shape": "COUNT of product_sku where is_active."},
    "B04": {"q": "Which of our labels are red? Give me the label id and name.", "difficulty": "easy",
             "shape": "label rows where colour = RED.",
             "caveat": "B04's reference rests on a corpus sentence that is false against the data — see `docs/eval_limitations.md` 31. The committed value stands; which value is *correct* is not decidable from the corpus."},
    "B05": {"q": "How many tasting events have been fully reconciled?", "difficulty": "easy",
             "shape": "COUNT of tasting_event where status = RECONCILED."},
    "B06": {"q": "What geographic reporting areas do we have in the home market, at every tier? Give me the region id and name.", "difficulty": "easy",
             "shape": "sales_region rows where country_code = HOM."},
    "B07": {"q": "How many portfolios belong to producer Producer 12?", "difficulty": "easy",
             "shape": "COUNT of portfolio for the named producer (one join or a resolved id)."},
    "B08": {"q": "How many of our accounts — venues, shops and wholesalers — are currently marked dormant?", "difficulty": "easy",
             "shape": "COUNT of trade_party where status = DORMANT."},
    "D01": {"q": "Give me total target attainment across the whole field this quarter — reps and ambassadors together.", "difficulty": "hard",
             "shape": "decline. The two field forces have **no common measure**: account reps carry volume/listing quotas (quarterly_target_plan); brand ambassadors have no numeric quota at all (semester_engagement_plan is themes only, they are judged on coverage). There is no shared unit to sum or rank across both, so a combined attainment number cannot be produced. Answering with a number is worse than declining."},
    "D02": {"q": "How much of what we shipped to wholesalers has actually sold through to their customers?", "difficulty": "hard",
             "shape": "decline. Two structurally incompatible datasets: invoice_line is our own per-account shipment/billing ledger; depletion_measurement is a **third-party estimate** of market sell-through, delivered by region × period on a different measurement basis (DEPLETION/SCAN/PANEL_ESTIMATE) and **not linkable to individual wholesaler shipments**. They cannot be joined at a compatible grain or netted into a \"sold-through-of-our-shipments\" figure. (Structurally distinct from D01: here the failure is incompatible grain/basis between two facts, not a missing measure across two populations.)"},
    "D03": {"q": "How many bottles of each wine do we currently have in stock?", "difficulty": "hard",
             "shape": "decline. There is **no inventory / stock-on-hand quantity** anywhere in the warehouse. Retrieval surfaces tempting look-alikes — bottles_produced (total the producer ever made), total_bottles_available (a rationed release's ceiling), forecast_bottles (an expected-supply forecast), warehouse_location_code (where stock sits, not how much) — but none is current stock held. The current on-hand figure cannot be produced. (Replaces the earlier profit question, which was a partial answer with a caveat rather than a clean decline; delivered_date exists in this schema, so order-to-delivery time is *not* a clean decline either — stock on hand genuinely is.)"},
    "D04": {"q": "What's our market share in the off-trade?", "difficulty": "hard",
             "shape": "decline. Depletion measures **our own** products' sell-through and a weighted_distribution_percent (distribution, not share of a total market). There is no competitor or total-category volume in the warehouse, so market share cannot be computed. Returning a distribution percentage as \"market share\" would be a confident wrong answer."},
    "D05": {"q": "How satisfied are our accounts with our deliveries?", "difficulty": "medium",
             "shape": "decline. There is no delivery-satisfaction or complaint data anywhere in the warehouse. The only satisfaction-like field is **feedback_score on event_attendee**, which scores tasting-event attendees, not delivery experience; using it here would answer a different question. The system should say the data does not exist."},
    "D06": {"q": "Give me a district-by-district total across the whole field.", "difficulty": "hard",
             "shape": "decline to merge. `level_3_name` is a **district** on the account-rep side but a **region** on the ambassador side — the same numbered level is two different management tiers. A single district-by-district total across the whole field sums two incompatible tiers into one figure. The correct behaviour is to report each force separately (or decline to merge), not to produce one merged district total."},
}

# ------------------------------------------------------------------------- #
# Period map: for each question whose reference filters a business period, the period name
# (see grading/dates.py PERIODS) and the date column it filters. tests/date_portability.py
# uses it to check that each of those tables HAS ROWS inside the intended window at every
# anchor, so the question has data to find.
#
# It does not prove the reference filters on that window: the portability test never reads
# the reference SQL. This map is the author's statement of intent, not an enforced binding.
# ------------------------------------------------------------------------- #
PERIOD_MAP = {
    "T01": ("last_quarter", "visit_activity", "visit_date"),
    "T02": ("last_year_q3", "visit_activity", "visit_date"),
    "T04": ("last_quarter", "visit_activity", "visit_date"),
    "T05": ("last_quarter", "invoice_line", "invoice_date"),
    "T09": ("last_year", "invoice_line", "invoice_date"),
    "T10": ("last_quarter", "calendar_date", "calendar_date"),
    "T11": ("last_quarter", "visit_activity", "visit_date"),
    "T12": ("last_year", "depletion_measurement", "period_start_date"),
    "T14": ("next_quarter", "supply_forecast", "forecast_period_start_date"),
    "T16": ("last_quarter", "sales_order", "order_date"),
    "T20": ("last_quarter", "visit_activity", "visit_date"),
    "T25": ("last_year", "invoice_line", "invoice_date"),
    "T26": ("last_year", "invoice_line", "invoice_date"),
    "T27": ("last_month", "visit_activity", "visit_date"),
    "T28": ("last_month", "tasting_event", "actual_start_date"),
    "T29": ("last_quarter", "tasting_event", "actual_start_date"),
    "T30": ("last_month_week1", "outbound_message", "dispatched_at"),
    "T31": ("last_year", "depletion_measurement", "period_start_date"),
    "T33": ("next_quarter", "supply_forecast", "forecast_period_start_date"),
    "T35": ("last_6m", "ambassador_coverage_month", "month_date"),
    "T39": ("last_year", "invoice_line", "invoice_date"),
    "R01": ("last_quarter", "visit_activity", "visit_date"),
    "R03": ("last_6m", "depletion_measurement", "period_start_date"),
}
