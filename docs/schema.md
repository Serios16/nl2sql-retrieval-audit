# Wine & Spirits Distribution — Data Warehouse Schema

## Domain

This is the commercial data warehouse of a business-to-business wine and spirits distributor. The company imports and represents producers, and sells their wines and spirits to two very different kinds of customer: **on-trade** accounts — restaurants, hotels, bars and wine bars, where volumes are small, the relationship is everything, and the prize is a listing on the wine list or back bar — and **off-trade** accounts — retail chains, independent bottle shops and wholesalers, where purchase volume is the currency and the buyer signs the order. Two field teams work these accounts with very different rhythms: **account representatives**, who carry quarterly volume and distribution targets and visit frequently, and **brand ambassadors**, who work to a semester plan, run tastings, masterclasses and staff trainings, and are measured on activity and account development rather than on bottles sold. The warehouse also tracks territories and who covered them over time, orders and invoices, third-party market measurement, and the allocation of scarce wines across accounts that all want more than there is.

---

## Naming conventions

- **snake_case** throughout, English, no abbreviations that need a glossary.
- **Table names are singular** (`sales_order`, not `sales_orders`).
- **Primary key** is always `<table_name>_id`.
- **Foreign key** is always `<referenced_table>_id`, except where the business genuinely distinguishes several roles of the same entity on one row — then the role is prefixed (`buying_trade_party_id`, `ship_to_trade_party_id`). Both forms point at the same table.
- **Date columns** end in `_date` (DATE) or `_at` (TIMESTAMP). The name always states which event it marks.
- **Booleans** begin `is_` or `has_`.
- **Enumerated codes** end in `_status`, `_type`, `_code`, `_category` or `_basis`. The permitted values are listed in the column description.
- **Volume measures** are named for their unit (`_bottles`, `_cases`, `_litres`). **Money measures** end in `_amount` and are always accompanied by a currency column.
- **Level columns** in flattened hierarchies are `level_N_id` / `level_N_name` / `level_N_type`.

---

## A note on description quality

Description quality across this catalogue deliberately varies, because a real data warehouse is never documented uniformly. Seven tables — `producer`, `portfolio`, `party_group`, `party_contact_permission`, `event_attendee`, `allocation_release` and `visit_topic_line` — carry only terse technical descriptions in the register a DBA would type, and a small number of columns elsewhere carry no description text at all. The structure of those tables is fully intact: names, types, grain and joins are as complete as anywhere else. This variation exists so that retrieval can be measured on tables and columns that lexical matching on the description text cannot reach.

---

## Declared lexicon

The complete allowlist of domain nouns and modifiers used in this schema. Nothing outside this list appears.

**Parties and places**: account, outlet, venue, on-trade, off-trade, on-premise, wholesaler, retailer, retail chain, independent shop, restaurant, hotel, bar, wine bar, club, supermarket, buying group, chain, head office, group, trade party, customer, buyer, sommelier, beverage director, head bartender, wine buyer, owner, contact, individual, prospect, region, province, city, zone, postal code, country, market, export market, home market.

**Product**: producer, estate, cooperative, négociant house, distillery, brand owner, portfolio, label, vintage, non-vintage, SKU, bottle, case, magnum, appellation, sub-appellation, grape, base spirit, colour, red, white, rosé, amber, style, alcohol by volume, still wine, sparkling wine, fortified wine, spirit, vermouth, tier, entry, classic, prestige, icon, allocation, release, cuvée, gift box, barcode, duty, excise.

**Commercial**: order, order line, invoice, credit note, listing, delisting, by-the-glass, wine list, back bar, assortment, depletion, shipment, scan data, panel, distribution, weighted distribution, price, list price, supplier price, wholesale price, retail price, discount, promotion, net sales, gross sales, margin, cost of goods, freight, payment terms, currency, exchange rate, fiscal period, quota, target, goal, attainment, forecast.

**Field work**: representative, account representative, brand ambassador, territory, assignment, visit, call, tasting, masterclass, staff training, winemaker dinner, portfolio showcase, trade fair, pour, flight, coverage, objective, outcome, follow-up, coaching, quarter, semester, plan, event, attendee, walk-in, invitation, registration.

**Modifiers**: planned, actual, estimated, committed, confirmed, requested, allocated, accepted, dispatched, delivered, invoiced, cancelled, active, dormant, closed, current, historic, primary, secondary, exclusive, organic, biodynamic, key, priority.

---

## Table manifest

| Table | Type | Purpose |
|---|---|---|
| `trade_party` | dimension | Every account, wholesaler and individual contact we deal with, in one place |
| `party_affiliation` | bridge | Which people work at which outlets, in what role, and since when |
| `party_contact_permission` | dimension | What each party has agreed to be contacted about, and on which channel |
| `party_group` | dimension | Chains, buying groups and hotel groups that outlets belong to |
| `field_representative` | dimension | The people who work the field — both account reps and brand ambassadors |
| `territory` | dimension | The patches the field is divided into |
| `territory_assignment_current` | dimension | Who currently covers which territory |
| `territory_assignment_history` | dimension | Who covered which territory, over time |
| `account_territory_history` | dimension | Which territory each account sat in, over time |
| `account_territory_daily` | dimension | Yesterday's account-to-territory picture, refreshed nightly |
| `sales_organization` | dimension | The management hierarchy above the territories, flattened |
| `producer` | dimension | The estates, houses and distilleries we represent |
| `portfolio` | dimension | Ranges within a producer |
| `label` | dimension | The individual wines and spirits we sell |
| `vintage` | dimension | Year-by-year releases of a label, including non-vintage releases |
| `product_sku` | dimension | The sellable unit — a bottle size in a pack format |
| `product_hierarchy_flat` | dimension | Producer to SKU flattened onto one row for reporting |
| `calendar_date` | dimension | One row per day, with trading days, quarters and semesters |
| `sales_region` | dimension | Geographic reporting areas |
| `visit_activity` | fact | Every recorded visit or contact with an account, by either field team |
| `visit_product_line` | fact | Which wines were shown or poured on a visit |
| `visit_topic_line` | fact | What was discussed on a visit |
| `tasting_event` | fact | Tastings, masterclasses, trainings and dinners we run |
| `event_attendee` | fact | Who came to each event |
| `outbound_message` | fact | Offers, invitations and price lists sent to accounts |
| `sales_order` | fact | Orders placed by accounts |
| `order_line` | fact | The wines on each order |
| `invoice_line` | fact | What was actually billed, with all the money on it |
| `depletion_measurement` | fact | Third-party market measurement of what sold through, by region and period |
| `account_product_performance` | dimension | Per-account, per-label listing status and trailing volumes |
| `allocation_release` | fact | Each scarce-wine release we have to ration |
| `allocation_line` | fact | How much of a release each account asked for, got, and took |
| `supply_forecast` | fact | Expected availability by product and region |
| `quarterly_target_plan` | fact | The account rep's quarterly quota sheet |
| `account_target_plan` | fact | Which accounts a quarterly quota covers, and progress on each |
| `channel_target_plan` | fact | Contact-channel goals underneath each account target |
| `semester_engagement_plan` | dimension | The brand ambassador's semester plan — themes and scope, no quota |
| `ambassador_coverage_month` | aggregate | Which accounts each ambassador was covering, month by month |
| `rep_quarter_summary` | aggregate | Recorded account-rep activity rolled up by quarter and month |
| `account_quarter_snapshot` | aggregate | Account attributes frozen as they stood at each quarter end |

---

# Subject area 1 — Trade parties

## trade_party
**Type**: dimension
**Grain**: one row per trade party — an on-trade venue, an off-trade outlet, a wholesaler, or an individual person
**Description**: The master list of everyone we deal with commercially. It deliberately holds both the businesses that place and pay for orders and the individual people — sommeliers, beverage directors, head bartenders, wine buyers — who decide what a venue lists without ever signing an order themselves. The `party_type` column tells you which kind of row you are looking at, and large blocks of columns are only populated for one kind.
**Columns**:
- trade_party_id — VARCHAR(18) — Unique identifier for the account, wholesaler or individual. Referenced by almost every fact table.
- party_type — VARCHAR(20) — What kind of party this is: ON_TRADE_VENUE, OFF_TRADE_OUTLET, WHOLESALER, INDIVIDUAL.
- party_name — VARCHAR(200) — Trading name of the outlet, or the person's full name for individuals.
- legal_name — VARCHAR(200) — Registered company name, which often differs from the trading name on the door.
- parent_trade_party_id — VARCHAR(18) — The outlet or company this one reports into, for multi-site operators. Self-reference.
- party_group_id — VARCHAR(18) — The chain, buying group or hotel group this outlet belongs to. Null for genuine independents.
- status — VARCHAR(20) — Commercial state of the relationship: ACTIVE, DORMANT, CLOSED, PROSPECT. Not an order or visit state.
- venue_category — VARCHAR(30) — On-trade format: RESTAURANT, HOTEL, BAR, WINE_BAR, CLUB. Null for every other party type.
- retail_format — VARCHAR(30) — Off-trade format: SUPERMARKET, SPECIALIST_SHOP, ONLINE, CONVENIENCE. Null for every other party type.
- job_title — VARCHAR(100) — The person's title as they give it. Null unless party_type is INDIVIDUAL.
- individual_role — VARCHAR(30) — SOMMELIER, BEVERAGE_DIRECTOR, HEAD_BARTENDER, WINE_BUYER, OWNER. Null unless INDIVIDUAL.
- influences_selection — BOOLEAN — True if this party shapes what gets listed. Set for most individuals and some venues.
- places_orders — BOOLEAN — True if this party actually raises purchase orders. Can disagree with party_type, which records what kind of party it is.
- price_tier — VARCHAR(20) — Where the outlet sits on price: ENTRY, MID, PREMIUM, LUXURY.
- service_style — VARCHAR(50) — Primary style of the venue, for example FINE_DINING, TRATTORIA, COCKTAIL_BAR, HOTEL_RESTAURANT.
- service_style_secondary — VARCHAR(50) — A second style where the venue spans two, for example a hotel that also runs a public bar.
- service_style_display — VARCHAR(50) — The tidied label shown on reports. Derived from service_style but edited by hand, so it can drift.
- assortment_focus — VARCHAR(50) — What the list or shelf leans towards, for example LOCAL, CLASSIC_FRANCE, NATURAL, SPIRITS_LED.
- assortment_focus_secondary — VARCHAR(50) — A second focus where the buyer splits attention across two areas.
- wine_list_size_band — VARCHAR(20) — Rough count of references on the list: UNDER_30, 30_TO_100, 100_TO_300, OVER_300.
- has_by_the_glass_program — BOOLEAN — True where the venue pours wine by the glass, which changes what is worth showing them.
- seat_count — INTEGER — Covers the venue can seat at once. Null for off-trade and individuals.
- annual_covers_band — VARCHAR(20) — Rough yearly customer count: UNDER_10K, 10K_TO_50K, 50K_TO_200K, OVER_200K.
- sales_region_id — VARCHAR(18) — The geographic reporting area this party's main address falls in.
- postal_code — VARCHAR(12) — Postal code of the main trading address, used to assign the account to a territory and a city zone.
- city — VARCHAR(100) — City of the main trading address. Where a representative would go to visit, not where stock is delivered.
- country_code — VARCHAR(3) — Country of the main trading address, as a three-letter code.
- street_address — VARCHAR(200) —
- delivery_address — VARCHAR(200) —
- phone — VARCHAR(40) —
- email — VARCHAR(150) —
- website — VARCHAR(200) —
- licence_number — VARCHAR(50) — Alcohol retail or on-sale licence reference required before we may ship.
- licence_expiry_date — DATE — When the alcohol licence lapses. Shipping is blocked past this date; unrelated to the relationship end.
- vat_number — VARCHAR(30) — Tax registration number printed on every invoice raised to this party. Required before an account can trade.
- external_reference_order_system — VARCHAR(50) — This party's identifier in the order-entry system, for reconciliation.
- external_reference_finance — VARCHAR(50) — This party's identifier in the finance ledger, which uses a different numbering scheme.
- is_key_account — BOOLEAN — Flagged for head-office attention, usually a chain or a landmark venue.
- is_allocation_eligible — BOOLEAN — True where this account may be offered scarce releases at all. Accounts failing this are never even asked.
- is_export_customer — BOOLEAN — True where the party is outside the home market and ships under export terms.
- first_order_date — DATE — Date of the very first order this party ever placed. Never changes once set.
- last_order_date — DATE — Date of the most recent order. Refreshed nightly, so it lags a live order by a day.
- relationship_start_date — DATE — When we opened the account, which can be well before the first order.
- record_created_at — TIMESTAMP — When the row was first created in the source system. Not a commercial date.
- record_updated_at — TIMESTAMP — When any field on the row last changed. Touched by trivial edits such as a phone correction as well as by real changes.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. A load stamp written by the nightly run, unrelated to anything the party did.

**Joins**:
- trade_party.parent_trade_party_id -> trade_party.trade_party_id
- trade_party.party_group_id -> party_group.party_group_id
- trade_party.sales_region_id -> sales_region.sales_region_id

---

## party_affiliation
**Type**: bridge
**Grain**: one row per individual × outlet × role, bounded by a validity period
**Description**: Connects the people who influence what gets listed to the outlets where they work. A sommelier can consult for three restaurants at once, and a restaurant can have a beverage director, a head sommelier and an owner all with a say — so this is genuinely many-to-many. Each row carries the role, whether this is the main contact at that venue, and the dates the relationship held.
**Columns**:
- party_affiliation_id — VARCHAR(18) — Unique identifier for this link between a person and an outlet, in one role, over one period.
- individual_trade_party_id — VARCHAR(18) — The person. Points at trade_party rows where party_type is INDIVIDUAL.
- outlet_trade_party_id — VARCHAR(18) — The venue or shop they work at. Points at the same trade_party table as the person.
- affiliation_role — VARCHAR(30) — Their role at this outlet: SOMMELIER, BEVERAGE_DIRECTOR, BUYER, OWNER, CONSULTANT.
- is_primary_contact — BOOLEAN — True for the one person we treat as the main contact here. An outlet with four contacts has four rows and one flagged true.
- is_decision_maker — BOOLEAN — True where this person can add or drop a listing on their own authority.
- has_ordering_authority — BOOLEAN — True where this person can actually raise a purchase order, which is often someone else entirely.
- influence_weight — DECIMAL(4,2) — Rep's judgement of how much sway this person holds at this outlet, from 0 to 1.
- relationship_start_date — DATE — When this person started working at this outlet, as far as the field has told us. Often approximate.
- relationship_end_date — DATE — When they left this outlet. Null while the affiliation is live, which is how you find current contacts.
- is_contactable_by_email — BOOLEAN — Whether they accept email at this outlet. May contradict the party-level permission record.
- is_contactable_by_phone — BOOLEAN — Whether they accept calls at this outlet. May contradict the party-level permission record.
- introduced_by_representative_id — VARCHAR(18) — The rep or ambassador who first put this person on our books.
- affiliation_source — VARCHAR(30) — How we learned of the link: FIELD_VISIT, EVENT, TRADE_PRESS, IMPORT, SELF_REPORTED.
- record_created_at — TIMESTAMP — When this person-to-outlet link was first entered. A system stamp; the job start is on relationship_start_date.
- record_updated_at — TIMESTAMP — When the link was last edited. Moves for spelling fixes as well as real changes; departures are on the end date.

**Joins**:
- party_affiliation.individual_trade_party_id -> trade_party.trade_party_id
- party_affiliation.outlet_trade_party_id -> trade_party.trade_party_id
- party_affiliation.introduced_by_representative_id -> field_representative.field_representative_id

---

## party_contact_permission
**Type**: dimension
**Grain**: one row per trade party × contact channel × permission type
**Description**: Permission dim. One row per party/channel/type. CDC load.
**Columns**:
- party_contact_permission_id — VARCHAR(18) — Surrogate PK.
- trade_party_id — VARCHAR(18) — FK -> trade_party.
- contact_channel — VARCHAR(20) — Channel code.
- permission_type — VARCHAR(30) — Type code.
- permission_state — VARCHAR(20) — State code.
- captured_date — DATE — Capture dt.
- signed_date — DATE — Sign dt.
- confirmed_date — DATE — Confirm dt. Nullable.
- expiry_date — DATE — Expiry dt. Nullable.
- last_notified_date — DATE — Notify dt.
- capture_method — VARCHAR(30) — Method code.
- captured_by_representative_id — VARCHAR(18) — FK -> field_representative.
- is_latest_for_channel — BOOLEAN — Y/N latest per channel.
- is_latest_this_year — BOOLEAN — Y/N latest YTD.
- withdrawal_reason — VARCHAR(100) —
- warehouse_loaded_at — TIMESTAMP — Load ts.

**Joins**:
- party_contact_permission.trade_party_id -> trade_party.trade_party_id
- party_contact_permission.captured_by_representative_id -> field_representative.field_representative_id

---

## party_group
**Type**: dimension
**Grain**: one row per chain, buying group or hotel group
**Description**: Group master. Parent lookup for trade_party. Full-load dim.
**Columns**:
- party_group_id — VARCHAR(18) — Surrogate PK.
- party_group_name — VARCHAR(200) —
- group_type — VARCHAR(30) — Type code.
- head_office_country_code — VARCHAR(3) —
- negotiated_terms_reference — VARCHAR(50) —
- member_outlet_count — INTEGER — Derived count.
- record_created_at — TIMESTAMP — Create ts.
- record_updated_at — TIMESTAMP — Update ts.

**Joins**:
- party_group.party_group_id -> trade_party.party_group_id

---

# Subject area 2 — Field organisation and territory

## field_representative
**Type**: dimension
**Grain**: one row per person who works the field
**Description**: Everyone who goes out to accounts, whether they carry a quarterly sales quota or work a semester development plan. This table deliberately does not say which team someone is on — that comes from the territory they are assigned to, because people move between teams and cover for each other.
**Columns**:
- field_representative_id — VARCHAR(18) — Unique identifier for the person. Used to credit visits, orders and quota attainment back to them.
- representative_code — VARCHAR(20) — Payroll-style code. Codes ending _OPEN mark unfilled positions carried in the structure, with no person behind them.
- full_name — VARCHAR(150) — Display name as it appears on reports, order paperwork and event invitations sent under their name.
- given_name — VARCHAR(80) — First name, held separately so correspondence and event badges can be personalised.
- family_name — VARCHAR(80) — Surname, held separately so reports and event attendee lists can be sorted properly.
- work_email — VARCHAR(150) —
- mobile_phone — VARCHAR(40) —
- employment_start_date — DATE — First day in the field role. Activity before this date belongs to a predecessor.
- employment_end_date — DATE — Last day in the field role. Null for current staff. Activity after this date belongs to a successor.
- line_manager_representative_id — VARCHAR(18) — Who this person reports to. Self-reference within this table, used to roll activity up to a manager.
- record_created_at — TIMESTAMP — When the person was first set up in the system, which is usually a little before their start date.
- record_updated_at — TIMESTAMP — When their record last changed. Touched by contact-detail edits as well as by genuine role changes.

**Joins**:
- field_representative.line_manager_representative_id -> field_representative.field_representative_id

---

## territory
**Type**: dimension
**Grain**: one row per territory
**Description**: The patches the field is divided into. Each team has its own set of territories covering the same ground differently — account reps work tight geographic patches, brand ambassadors work much wider ones. Which team a territory belongs to is carried in the first segment of the territory code, not in a column of its own.
**Columns**:
- territory_id — VARCHAR(18) — Unique identifier for the territory. Every visit, order and quota is credited to one of these.
- territory_code — VARCHAR(30) — Structured code. The first segment is ACR for account-rep territories and AMB for ambassador territories.
- territory_name — VARCHAR(150) — Readable name, usually a city or province plus a word identifying which field team works it.
- sales_organization_id — VARCHAR(18) — The node in the management hierarchy this territory hangs under.
- sales_region_id — VARCHAR(18) — The geographic reporting area the territory sits in. A territory can span two provinces, so the two differ.
- parent_territory_id — VARCHAR(18) — The territory immediately above this one in the tree. Self-reference; null at the top of each team's tree.
- hierarchy_level — INTEGER — Depth in the territory tree, 1 to 6. A level means different things per team: 3 is a district on one, a region on the other.
- is_active — BOOLEAN — True while the territory is in use. Retired territories stay for historic reporting.
- opened_date — DATE — When the territory came into existence, usually at a redraw. Activity before this belongs to a predecessor.
- closed_date — DATE — When the territory was retired. Null while active. Retired territories stay for historic reporting.
- record_created_at — TIMESTAMP — When the territory row was created in the system, which can be before the territory formally opened.
- record_updated_at — TIMESTAMP — When the territory row last changed, including renames that do not affect who actually covers it.

**Joins**:
- territory.sales_organization_id -> sales_organization.sales_organization_id
- territory.sales_region_id -> sales_region.sales_region_id
- territory.parent_territory_id -> territory.territory_id

---

## territory_assignment_current
**Type**: dimension
**Grain**: one row per representative × territory assignment, current state only
**Description**: Who covers which territory right now. A representative can appear more than once here — a primary patch plus cover for a colleague on leave — and each row carries its own assignment_rank, with 1 marking the main current assignment.
**Columns**:
- territory_assignment_current_id — VARCHAR(18) — Unique identifier for this current assignment row. One person can hold several of these at once.
- field_representative_id — VARCHAR(18) — The representative holding the assignment. Their territory's code prefix is what carries the field team.
- territory_id — VARCHAR(18) — The territory they cover. Its code prefix is what identifies the field team, since no fact table records the team.
- assignment_type — VARCHAR(20) — Nature of the assignment: PRIMARY for their own patch, COVER while standing in, SHARED where two work it.
- assignment_start_date — DATE — When this assignment began. Present but not used to filter; use assignment_rank instead.
- assignment_end_date — DATE — When it is due to end. Frequently null even for assignments that have lapsed.
- position_code — VARCHAR(40) — Structured post code. Its second segment carries the team, ACR or AMB, matching the territory code.
- assignment_rank — INTEGER — 1 marks the person's main current assignment. Higher numbers are cover and secondary patches.
- is_current — BOOLEAN — True for live assignments. Stale rows are kept but flagged false.
- record_created_at — TIMESTAMP — When the assignment was first recorded. Not the date the person actually took over the patch.
- record_updated_at — TIMESTAMP — When the assignment row last changed, including rank changes when cover arrangements shift.

**Joins**:
- territory_assignment_current.field_representative_id -> field_representative.field_representative_id
- territory_assignment_current.territory_id -> territory.territory_id

---

## territory_assignment_history
**Type**: dimension
**Grain**: one row per representative × territory × validity interval
**Description**: The full history of who covered which territory, one row per assignment per interval it held. The table carries three different pairs of validity dates that were loaded from three different systems and do not always agree.
**Columns**:
- territory_assignment_history_id — VARCHAR(18) — Unique identifier for this version of a person-to-territory assignment. Several versions exist per person.
- field_representative_id — VARCHAR(18) — The representative who held the assignment during this interval, which may not be who holds it now.
- territory_id — VARCHAR(18) — The territory they held during this interval. Territories are redrawn, so check the dates too.
- position_code — VARCHAR(40) — Structured post code held at the time, with the team in its second segment.
- assignment_type — VARCHAR(20) — Nature of the assignment during this interval: PRIMARY, COVER, SHARED. Cover intervals tend to be short.
- valid_from_date — DATE — Start of the warehouse validity window. This is the pair the load logic uses to decide which row was live.
- valid_to_date — DATE — End of the warehouse validity window. Open-ended rows carry 9999-12-31 rather than null.
- effective_start_date — DATE — Start of the business-effective window as agreed with the field. Can precede valid_from_date.
- effective_end_date — DATE — End of the business-effective window. Can differ from valid_to_date by weeks.
- system_start_at — TIMESTAMP — When the source system first recorded this version. A technical stamp, not a business window.
- system_end_at — TIMESTAMP — When the source system closed this version. A technical stamp, unrelated to the business validity window.
- is_current_version — BOOLEAN — True on the live version only. Every superseded version of the same assignment carries false.
- change_reason — VARCHAR(50) — Why the assignment changed: NEW_HIRE, RESTRUCTURE, LEAVER, COVER_START, COVER_END.
- superseded_by_id — VARCHAR(18) — The assignment version that replaced this one. Self-reference.
- record_created_at — TIMESTAMP — When this version row was written by the load. The date it took effect is valid_from_date.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- territory_assignment_history.field_representative_id -> field_representative.field_representative_id
- territory_assignment_history.territory_id -> territory.territory_id
- territory_assignment_history.superseded_by_id -> territory_assignment_history.territory_assignment_history_id

---

## account_territory_history
**Type**: dimension
**Grain**: one row per trade party × territory × validity interval
**Description**: Which territory each account belonged to, over time. Accounts move between patches as territories are redrawn, so any question about who was responsible for an account at a point in the past has to come through here. The feed runs weekly and lands roughly eight days behind, so the current week is not reliable from this table alone.
**Columns**:
- account_territory_history_id — VARCHAR(18) — Unique identifier for this version of the account-to-territory link.
- trade_party_id — VARCHAR(18) — The account being assigned to a territory. Accounts move between patches whenever territories are redrawn.
- territory_id — VARCHAR(18) — The territory the account sat in during this interval, which drives who was responsible for it.
- valid_from_date — DATE — First day this account-to-territory assignment was in force. Join on the activity date, not on today.
- valid_to_date — DATE — Last day it was in force. Open-ended rows carry 9999-12-31 rather than a null, which is this feed's sentinel.
- is_current_version — BOOLEAN — True on the live version. Past months are represented by the rows where this is false.
- was_in_coverage_population — BOOLEAN — Whether the account counted towards ambassador coverage at that time, as judged then.
- assignment_source — VARCHAR(30) — Where the assignment came from: TERRITORY_RULE, MANUAL_OVERRIDE, ACCOUNT_MOVE, IMPORT.
- change_reason — VARCHAR(50) — Why it changed: REDRAW, ACCOUNT_OPENED, ACCOUNT_CLOSED, MANUAL.
- superseded_by_id — VARCHAR(18) — The version of this assignment that replaced this one. Self-reference, useful for tracing a redraw.
- record_created_at — TIMESTAMP — When this version row was written by the weekly load. The date it took effect is valid_from_date.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed the row. Runs about eight days behind the source.

**Joins**:
- account_territory_history.trade_party_id -> trade_party.trade_party_id
- account_territory_history.territory_id -> territory.territory_id
- account_territory_history.superseded_by_id -> account_territory_history.account_territory_history_id

---

## account_territory_daily
**Type**: dimension
**Grain**: one row per trade party × territory, as at one snapshot day
**Description**: Last night's picture of which account sits in which territory. It exists because the historic table lands about a week late. This feed runs one to two days behind live, so for the current month the two tables disagree.
**Columns**:
- account_territory_daily_id — VARCHAR(18) — Unique identifier for one account's territory on one snapshot day. A fresh set is written nightly.
- trade_party_id — VARCHAR(18) — The account whose territory this snapshot records, as at last night's extract.
- territory_id — VARCHAR(18) — The territory the account currently sits in, as of last night's extract from the source system.
- snapshot_date — DATE — The day this picture was taken. There is one set of rows per day.
- is_in_coverage_population — BOOLEAN — Whether the account counts towards ambassador coverage as of this snapshot day.
- assignment_type — VARCHAR(20) — Nature of the coverage as at this snapshot: PRIMARY, COVER, SHARED. Cover rows are temporary.
- is_preferred_account — BOOLEAN — Marked by the representative as one they prioritise within the patch. A field judgement, not a rule.
- source_system — VARCHAR(30) — Which upstream system produced the row: FIELD_APP or ORDER_SYSTEM.
- extracted_at — TIMESTAMP — When the extract ran at source. Usually one to two days behind live.
- warehouse_loaded_at — TIMESTAMP — When the warehouse ingested last night's extract. A load stamp, not the day the picture describes.
- record_checksum — VARCHAR(64) — Hash of the row used to spot unchanged records between nightly runs, so only real changes are stored.

**Joins**:
- account_territory_daily.trade_party_id -> trade_party.trade_party_id
- account_territory_daily.territory_id -> territory.territory_id

---

## sales_organization
**Type**: dimension
**Grain**: one row per node in the management hierarchy, with all levels above it flattened onto the same row
**Description**: The reporting structure above the territories, from the individual patch up through area, district, region, country and group. Every level is repeated across the row so a report can group at any depth without a recursive query. The two field teams have different depths, so the same numbered level does not always mean the same management job.
**Columns**:
- sales_organization_id — VARCHAR(18) — Unique identifier for this node of the management hierarchy, at whatever level it happens to sit.
- organization_node_name — VARCHAR(150) — Name of this node as it appears on management reports, for example a district or a region name.
- node_level — INTEGER — Which level this node itself sits at, 1 to 6. Levels above it are populated; levels below repeat its own values.
- level_1_id — VARCHAR(18) — Identifier of the territory-level ancestor, the finest level of the management tree.
- level_1_name — VARCHAR(150) — Name of the territory-level ancestor, which matches the name held on the territory table.
- level_2_id — VARCHAR(18) — Identifier of the area-level ancestor, the first grouping of territories above an individual patch.
- level_2_name — VARCHAR(150) — Name of the area-level ancestor, usually a cluster of neighbouring cities or provinces.
- level_3_id — VARCHAR(18) — Identifier of the level-3 ancestor. This is the district for account reps but the region for ambassadors.
- level_3_name — VARCHAR(150) — Name of the level-3 ancestor. It is a district on the account-representative side and a region on the ambassador side.
- level_4_id — VARCHAR(18) — Identifier of the region-level ancestor. Null where the team has no district tier.
- level_4_name — VARCHAR(150) — Name of the region-level ancestor. Null where the team has no district tier and level 3 is already the region.
- level_5_id — VARCHAR(18) — Identifier of the country-level ancestor, above which only the group level remains.
- level_5_name — VARCHAR(150) — Name of the country-level ancestor, the level most cross-market reporting is cut at.
- level_6_id — VARCHAR(18) — Identifier of the group-level ancestor, the top of the tree.
- level_6_name — VARCHAR(150) — Name of the group-level ancestor, the top of the tree and the same value on almost every row.
- manager_representative_id — VARCHAR(18) — The person who runs this node. Used to attribute a territory's activity up to a named manager.
- valid_from_date — DATE — When this shape of the hierarchy came into force. The structure is redrawn most years.
- valid_to_date — DATE — When it was superseded. Open-ended rows carry 9999-12-31; the structure is redrawn most years.

**Joins**:
- sales_organization.manager_representative_id -> field_representative.field_representative_id

---

# Subject area 3 — Product

## producer
**Type**: dimension
**Grain**: one row per producer we represent
**Description**: Producer master. One row per source entity. Full-load dim from supplier feed.
**Columns**:
- producer_id — VARCHAR(18) — Surrogate PK.
- producer_name — VARCHAR(200) —
- producer_type — VARCHAR(30) — Type code.
- country_of_origin — VARCHAR(3) —
- region_of_origin — VARCHAR(100) —
- founded_year — INTEGER —
- is_organic_certified — BOOLEAN —
- is_biodynamic_certified — BOOLEAN —
- supplier_agreement_start_date — DATE — Agreement start dt.
- supplier_agreement_end_date — DATE — Agreement end dt. Nullable.
- has_exclusive_import_rights — BOOLEAN — Y/N.
- record_created_at — TIMESTAMP — Create ts.
- record_updated_at — TIMESTAMP — Update ts.

**Joins**:
- producer.producer_id -> portfolio.producer_id

---

## portfolio
**Type**: dimension
**Grain**: one row per named range within a producer
**Description**: Portfolio dim. Child of producer. One row per range node.
**Columns**:
- portfolio_id — VARCHAR(18) — Surrogate PK.
- producer_id — VARCHAR(18) — FK -> producer.
- portfolio_name — VARCHAR(150) —
- portfolio_tier — VARCHAR(20) — Tier code.
- beverage_category — VARCHAR(30) — Category code.
- is_exclusive_to_us — BOOLEAN —
- launched_date — DATE — Launch dt.
- discontinued_date — DATE — End dt. Nullable.
- record_updated_at — TIMESTAMP — Update ts.

**Joins**:
- portfolio.producer_id -> producer.producer_id

---

## label
**Type**: dimension
**Grain**: one row per individual wine or spirit
**Description**: The individual wines and spirits we sell — what a sommelier means when they name something on the list. Some labels are released with a vintage year and some are not, and the is_vintage_dated flag is what tells you which, Non-vintage sparkling wines, most of the spirits and all of the vermouths are released without a year.
**Columns**:
- label_id — VARCHAR(18) — Unique identifier for the wine or spirit. This is what a customer means when they name something.
- portfolio_id — VARCHAR(18) — The range this label sits in, and through it the producer. The route up the product chain.
- label_name — VARCHAR(200) — Name on the bottle. Several labels share a leading name, one being a strict prefix of another.
- is_vintage_dated — BOOLEAN — True where the label is released by year. False for non-vintage sparkling wines, most spirits and vermouths.
- appellation — VARCHAR(100) — Protected origin name the wine is sold under, or the spirit's legal category.
- sub_appellation — VARCHAR(100) — Narrower origin within the appellation, for example a named village or vineyard.
- colour — VARCHAR(20) — RED, WHITE, ROSE, AMBER, or NOT_APPLICABLE for spirits. Drives how a wine is grouped on a list.
- style_descriptor — VARCHAR(100) — Short style note used in selling, for example CRISP_DRY, FULL_OAKED, PEATED, AROMATIC.
- grape_or_base_composition — VARCHAR(200) — Grape varieties for wine, or the base material for a spirit.
- alcohol_by_volume_percent — DECIMAL(4,1) — Strength as printed on the label, used for duty and for listing rules.
- is_allocation_controlled — BOOLEAN — True where demand exceeds supply and the label has to be rationed across accounts.
- typical_case_size — INTEGER — Bottles in the usual trade case for this label, before any special pack formats.
- first_release_date — DATE — When the label first came to market through us. Earlier volumes came via another importer.
- discontinued_date — DATE — When the producer stopped making it. Null while live. Stock can still sell for years afterwards.
- record_created_at — TIMESTAMP — When the label was first set up, usually before the first release is actually available to sell.
- record_updated_at — TIMESTAMP — When the label record last changed, including appellation corrections and style note rewrites.

**Joins**:
- label.portfolio_id -> portfolio.portfolio_id

---

## vintage
**Type**: dimension
**Grain**: one row per release of a label — one per year for vintage-dated labels, one single row for non-vintage labels
**Description**: The year-by-year releases of a wine. Labels that are not vintage-dated still get exactly one row here so that the chain down to SKU is unbroken, but that row carries a null vintage_year and is_non_vintage set true. On those rows vintage_year is null and is_non_vintage is true, which is the intended state rather than a data gap.
**Columns**:
- vintage_id — VARCHAR(18) — Unique identifier for this release of the label. Every label has at least one, dated or not.
- label_id — VARCHAR(18) — The wine or spirit this release belongs to. The route up to the portfolio and the producer.
- vintage_year — INTEGER — Harvest or release year. Null on non-vintage releases, which is not a data gap.
- is_non_vintage — BOOLEAN — True on the single placeholder release used by labels that are not vintage-dated.
- release_date — DATE — When this release was put on sale to the trade, which is often years after the harvest year.
- drink_from_year — INTEGER — First year the producer suggests drinking it. Used when advising a wine list.
- drink_until_year — INTEGER — Last year the producer suggests drinking it. Used when advising a venue what to hold and what to pour.
- critic_score — INTEGER — Best published score for this release, out of 100. Null where nobody has reviewed it.
- bottles_produced — INTEGER — Total bottles the producer made of this release, which drives how tight allocation gets.
- record_updated_at — TIMESTAMP — When the release record last changed, including critic scores added after publication.

**Joins**:
- vintage.label_id -> label.label_id

---

## product_sku
**Type**: dimension
**Grain**: one row per sellable unit — a bottle size of one release in one pack format
**Description**: What actually gets ordered, picked and invoiced. The same release can exist as a standard bottle in a cardboard case, a magnum in a wooden crate and a gift box, and each is a separate SKU with its own price and minimum order.
**Columns**:
- product_sku_id — VARCHAR(18) — Unique identifier for the sellable unit. This is what gets ordered, picked, shipped and invoiced.
- vintage_id — VARCHAR(18) — The release this SKU packages. Several SKUs of different sizes can package the same release.
- sku_code — VARCHAR(30) — Warehouse code used on picking lists and order paperwork, and quoted by accounts when they reorder.
- sku_description — VARCHAR(200) — Full readable description including size and pack, as it prints on an invoice line.
- bottle_size_millilitres — INTEGER — Bottle volume in millilitres, for example 750 for a standard bottle and 1500 for a magnum.
- bottles_per_case — INTEGER — How many bottles are in one trade case of this SKU. Needed to convert between bottle and case volumes.
- package_type — VARCHAR(30) — CASE_CARDBOARD, CASE_WOOD, SINGLE_BOTTLE, GIFT_BOX, MAGNUM_CRATE.
- list_price_per_bottle_amount — DECIMAL(12,2) — Published trade price for one bottle, before any account discount.
- list_price_per_case_amount — DECIMAL(12,2) — Published trade price for a full case, which is not always the bottle price times the count.
- currency_code — VARCHAR(3) — Currency both list prices on this row are quoted in. Accounts in other markets are quoted separately.
- duty_band — VARCHAR(20) — Excise band the SKU falls in, driven by strength and category.
- is_active — BOOLEAN — True while the SKU can be ordered. Delisted SKUs stay for historic reporting.
- is_allocation_controlled — BOOLEAN — True where this SKU has to be rationed. Can differ from the label-level flag for special formats.
- minimum_order_quantity — INTEGER — Fewest bottles an account may order at once. Often a full case, and higher for allocated wines.
- barcode — VARCHAR(20) — Retail barcode, needed by off-trade accounts that scan at till.
- warehouse_location_code — VARCHAR(20) — Where the stock physically sits in the warehouse. Used by picking, of no interest to commercial reporting.
- launched_date — DATE — When the SKU first became orderable. Orders cannot exist before this date, though pre-release pours can.
- delisted_date — DATE — When the SKU stopped being orderable. Null while active. Historic orders against it remain valid.
- record_created_at — TIMESTAMP — When the SKU was first set up in the system, normally shortly before it became orderable.
- record_updated_at — TIMESTAMP — When the SKU record last changed, including list price revisions, which happen at least yearly.

**Joins**:
- product_sku.vintage_id -> vintage.vintage_id

---

## product_hierarchy_flat
**Type**: dimension
**Grain**: one row per SKU, with the whole chain up to producer flattened onto it
**Description**: The producer-to-SKU chain denormalised so a report can group at any level without walking five joins. The level columns are numbered from the finest upwards, and each carries a type column saying what that level actually is on that row — which matters, because on non-vintage labels level 2 holds the label again rather than a year.
**Columns**:
- product_hierarchy_flat_id — VARCHAR(18) — Unique identifier for this flattened row, one per SKU per version of the product hierarchy.
- product_sku_id — VARCHAR(18) — The SKU this flattened row describes. Every level column above resolves from this one.
- level_1_id — VARCHAR(18) — Identifier at the finest level, which is always the SKU itself, repeated here for consistency.
- level_1_name — VARCHAR(200) — Name at the finest level, the full SKU description including bottle size and pack format.
- level_1_type — VARCHAR(20) — Always SKU on this level. Held anyway so that every level column pairs with a type column.
- level_2_id — VARCHAR(18) — Identifier of the release. On non-vintage labels this repeats the label rather than a year.
- level_2_name — VARCHAR(200) — Name of the release, or the label name again where the label is not vintage-dated.
- level_2_type — VARCHAR(20) — VINTAGE or NON_VINTAGE_PLACEHOLDER. On placeholder rows the level 2 columns repeat the label, not a year.
- level_3_id — VARCHAR(18) — Identifier of the label, the level most commercial questions about a wine are actually asked at.
- level_3_name — VARCHAR(200) — Name of the label, which is what a customer or a sommelier would call the wine in conversation.
- level_3_type — VARCHAR(20) — Always LABEL on this level. The one level whose meaning never shifts between vintage and non-vintage.
- level_4_id — VARCHAR(18) — Identifier of the portfolio, the producer's own grouping of related labels into a range.
- level_4_name — VARCHAR(200) — Name of the portfolio, the range the label belongs to within its producer.
- level_4_type — VARCHAR(20) — Always PORTFOLIO on this level, whatever the label's vintage treatment happens to be.
- level_5_id — VARCHAR(18) — Identifier of the producer, the top of the product chain and the coarsest reporting level here.
- level_5_name — VARCHAR(200) — Name of the producer, the estate, house or distillery behind everything below this level.
- level_5_type — VARCHAR(20) — Always PRODUCER on this level, the only level guaranteed to be populated on every row.
- hierarchy_valid_from_date — DATE — When this shape of the chain took effect. Labels do move between portfolios.
- hierarchy_valid_to_date — DATE — When this shape of the chain was superseded. Open-ended rows carry 9999-12-31 rather than a null.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last rebuilt this row. A load stamp; the hierarchy dates say when it was true.

**Joins**:
- product_hierarchy_flat.product_sku_id -> product_sku.product_sku_id

---

# Subject area 4 — Time and geography

## calendar_date
**Type**: dimension
**Grain**: one row per calendar day
**Description**: The company calendar. It carries two different notions of a usable day — the days our own office and warehouse work, and the days our customers are open and can be visited — The two are not the same: our own warehouse is shut on a Saturday and most of our customers are not. It also carries the quarter boundaries the account-rep plans run on and the semester boundaries the ambassador plans run on.
**Columns**:
- calendar_date_id — INTEGER — Unique identifier for the day in YYYYMMDD form, used where a numeric date key is preferred.
- calendar_date — DATE — The calendar day itself, held as a true date alongside the numeric key on the row above it.
- is_working_day — BOOLEAN — True where our own office and warehouse operate. Excludes weekends and company holidays.
- is_trading_day — BOOLEAN — True where customers are typically open and visitable. Includes most Saturdays, so it differs from is_working_day.
- day_of_week_name — VARCHAR(10) — Name of the weekday. Useful because on-trade visiting patterns differ sharply by day of week.
- week_number — INTEGER — Week within the year, numbered from 1. Used for the weekly ordering and shipping cycle.
- week_start_date — DATE — Monday of the week this day falls in, shared by all seven days of that week as one common value.
- month_number — INTEGER — Month within the year, 1 to 12. Brand-ambassador coverage is reported at this level.
- month_name — VARCHAR(12) — Name of the month, held alongside the month number so both a label and a sort key are available.
- month_start_date — DATE — First day of the month this day falls in, used to align facts to the monthly coverage snapshots.
- month_end_date — DATE — Last day of the month this day falls in, used to close monthly reporting periods.
- quarter_number — INTEGER — Quarter within the year, 1 to 4. Account-rep plans run on these.
- quarter_start_date — DATE — First day of the quarter this day falls in, shared by every day that falls in the same quarter.
- quarter_end_date — DATE — Last day of the quarter this day falls in, which is when account-representative quotas close.
- semester_number — INTEGER — Half-year, 1 or 2. Brand-ambassador plans run on semesters, not quarters, which is the cadence split.
- semester_start_date — DATE — First day of the half-year this day falls in, shared by every day that falls in the same semester.
- semester_end_date — DATE — Last day of the half-year this day falls in, which is when ambassador plans close.
- year_number — INTEGER — Calendar year. Note that the finance year used on invoices does not always match this.
- is_public_holiday_home_market — BOOLEAN — True on public holidays in our home market, when almost no on-trade visiting happens at all.
- is_public_holiday_export_market — BOOLEAN — True on public holidays in the main export market, which fall on different days.

**Joins**:
- calendar_date.calendar_date -> visit_activity.visit_date
- calendar_date.calendar_date -> sales_order.order_date

---

## sales_region
**Type**: dimension
**Grain**: one row per geographic reporting area
**Description**: The geography reports are cut by — countries, macro-regions within a country, provinces and city zones. Territories map onto regions but are not the same thing, because a territory can span two provinces and a busy city is split into several zones served by one patch.
**Columns**:
- sales_region_id — VARCHAR(18) — Unique identifier for the geographic reporting area. Market measurement is delivered at this level.
- region_name — VARCHAR(150) — Name of the area as it appears on reports, for example a province or a named city zone.
- region_code — VARCHAR(20) — Short code used in file feeds from market-measurement providers and on printed price lists.
- country_code — VARCHAR(3) — Country the area sits in, as a three-letter code. The top of the geographic tree.
- parent_sales_region_id — VARCHAR(18) — The larger area this one rolls into. Self-reference, so city zones roll into provinces and countries.
- region_type — VARCHAR(20) — How wide the area is: COUNTRY, MACRO_REGION, PROVINCE, CITY_ZONE.
- is_active — BOOLEAN — True while the area is still used for reporting. Retired areas stay for historic comparison.
- record_created_at — TIMESTAMP — When the area was first set up, usually at a reporting-structure change rather than a real event.
- record_updated_at — TIMESTAMP — When the area record last changed, including renames that do not move any account between areas.

**Joins**:
- sales_region.parent_sales_region_id -> sales_region.sales_region_id

---

# Subject area 5 — Field activity

## visit_activity
**Type**: fact
**Grain**: one row per recorded visit or contact with a trade party
**Description**: Every time someone from the field goes to see an account, or speaks to them by video or phone, it is recorded here. Both teams write into this table — an account rep's sales call and a brand ambassador's staff training sit side by side — and there is no column on this table naming the team. The team is carried on the representative's territory assignment. The columns below support recording a group visit as a parent row plus one child row per person seen; this dataset contains no group visits, so every row is a standalone visit.
**Columns**:
- visit_activity_id — VARCHAR(18) — Unique identifier for the visit or contact. Two line tables hang off this, so it fans out easily.
- trade_party_id — VARCHAR(18) — The outlet, wholesaler or individual who was visited. The account side of the visit.
- field_representative_id — VARCHAR(18) — Who made the visit. Their territory assignment is what carries the field team for this row.
- parent_visit_activity_id — VARCHAR(18) — For a group visit, the header row. Null on standalone visits, which is every row in this dataset. Self-reference.
- is_parent_visit — INTEGER — 1 on the header of a group visit, 0 on the per-person children and on standalone visits. Stored as a number, not a boolean. It is 0 on every row in this dataset.
- visit_type — VARCHAR(30) — SALES_CALL, TASTING, STAFF_TRAINING, DELIVERY_CHECK, RELATIONSHIP_CALL.
- status — VARCHAR(20) — PLANNED, IN_PROGRESS, COMPLETED, CANCELLED. Only COMPLETED rows are visits that actually happened.
- channel — VARCHAR(20) — How the contact happened: IN_PERSON, VIDEO_CALL, PHONE, TRADE_FAIR. Not the same list as plan channels.
- visit_date — DATE — The day the visit took place. This is the date the business means when it says when a visit happened.
- planned_date — DATE — The day it was originally scheduled for. Differs from visit_date whenever a visit is moved.
- recorded_at — TIMESTAMP — When the rep saved the record on their device, often that evening or the next morning.
- submitted_at — TIMESTAMP — When the record was sent to head office. Can be days later, and drives the on-time flag.
- last_modified_at — TIMESTAMP — When any field was last edited. Moves for trivial corrections long after the visit.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed the row. A load stamp from the nightly run, unrelated to the visit.
- duration_minutes — INTEGER — How long the visit lasted, as entered by the representative. Self-reported and usually rounded.
- visit_objective — VARCHAR(200) —
- visit_outcome — VARCHAR(200) —
- visit_notes — VARCHAR(2000) —
- next_step_notes — VARCHAR(1000) —
- was_manager_present — BOOLEAN — True where a line manager rode along on the visit, whether for coaching or for a key account.
- is_coaching_visit — BOOLEAN — True where the purpose was coaching the rep rather than selling to the account.
- bottles_opened_count — INTEGER — How many bottles were opened to taste during the visit. Drives what the call cost us in stock.
- bottles_left_with_account — INTEGER — Bottles left behind for the account to try later, which need a licence check before handover.
- tasting_event_id — VARCHAR(18) — The event this visit was part of, where it was. Null for ordinary visits.
- sales_order_id — VARCHAR(18) — An order taken during the visit, where one was. Null otherwise.
- planner_prompt_reference — VARCHAR(50) — Reference to the planner entry that prompted this visit, where it came off the planner.
- location_city — VARCHAR(100) — City the visit happened in, which can differ from the account's registered city.
- location_postal_code — VARCHAR(12) — Postal code where the visit actually happened, which can differ from the account's registered code.
- attendee_count — INTEGER — How many people from the account took part. Higher for staff trainings than for a buying call.
- new_listings_secured_count — INTEGER — Listings agreed during this visit. Counts agreements, not orders placed.
- delivery_address_line_1 — VARCHAR(200) —
- delivery_address_line_2 — VARCHAR(200) —
- delivery_city — VARCHAR(100) — City the bottles were dropped at, which can differ from where the visit itself happened.
- delivery_postal_code — VARCHAR(12) — Postal code the bottles were dropped at, captured for the licence and compliance record.
- recipient_licence_reference — VARCHAR(50) — The receiving party's alcohol licence, captured whenever bottles change hands.
- recipient_licence_expiry_date — DATE — When that licence lapses. A compliance date, nothing to do with the visit period.
- recipient_licence_status — VARCHAR(20) — State of the licence when checked: VALID, EXPIRED, NOT_CHECKED.
- expense_amount — DECIMAL(12,2) — What the representative spent on the visit, where anything was spent. Null on most routine calls.
- expense_currency_code — VARCHAR(3) — Currency the expense was incurred in, which matters for visits made across a market border.
- expense_status — VARCHAR(20) — Where the claim stands: NOT_CLAIMED, SUBMITTED_FOR_APPROVAL, APPROVED, REJECTED.
- device_used — VARCHAR(30) — What the record was entered on: TABLET, PHONE, LAPTOP, WEB. Web entry usually means a late catch-up.
- signature_captured_at — TIMESTAMP — When the account signed for the bottles handed over, where a signature was required.
- signature_name — VARCHAR(150) — Name of the person who signed for the bottles at the account. Blank where nothing changed hands.
- created_by_user — VARCHAR(80) —
- last_modified_by_user — VARCHAR(80) —

**Joins**:
- visit_activity.trade_party_id -> trade_party.trade_party_id
- visit_activity.field_representative_id -> field_representative.field_representative_id
- visit_activity.parent_visit_activity_id -> visit_activity.visit_activity_id
- visit_activity.tasting_event_id -> tasting_event.tasting_event_id
- visit_activity.sales_order_id -> sales_order.sales_order_id

---

## visit_product_line
**Type**: fact
**Grain**: one row per visit × wine shown
**Description**: Which wines and spirits were actually put in front of the account on a visit, and whether they were poured or just talked about. A visit that covers six wines produces six rows here, one per wine, each with its own pour and reaction detail.
**Columns**:
- visit_product_line_id — VARCHAR(18) — Unique identifier for one wine shown on one visit. Several of these share a single visit.
- visit_activity_id — VARCHAR(18) — The visit this wine was shown on. Several rows share one visit, which is what makes this fan out.
- product_sku_id — VARCHAR(18) — The sellable unit that was shown, down to bottle size, because format changes the conversation.
- presentation_order — INTEGER — Where this wine came in the running order of the tasting, from 1. Order matters to how it lands.
- was_poured — BOOLEAN — True where the bottle was actually opened, false where it was only discussed.
- bottles_opened — INTEGER — How many bottles of this particular wine were opened during the visit, which is usually one.
- flight_code — VARCHAR(30) — The tasting flight this wine was poured in, for example WHITES_FIRST or NEW_RELEASES.
- reaction_code — VARCHAR(20) — How it landed: ENTHUSIASTIC, POSITIVE, NEUTRAL, DECLINED, ALREADY_LISTED.
- is_parent_visit_line — INTEGER — 1 where the line belongs to a group-visit header, 0 where it belongs to a per-person child or a standalone visit. It is 0 on every row in this dataset.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.
- record_created_at — TIMESTAMP — When this wine-shown line was first written, normally alongside the rest of the visit record.

**Joins**:
- visit_product_line.visit_activity_id -> visit_activity.visit_activity_id
- visit_product_line.product_sku_id -> product_sku.product_sku_id

---

## visit_topic_line
**Type**: fact
**Grain**: one row per visit × topic discussed
**Description**: Topic child of visit_activity. One row per visit/topic. Append load.
**Columns**:
- visit_topic_line_id — VARCHAR(18) — Surrogate PK.
- visit_activity_id — VARCHAR(18) — FK -> visit_activity.
- topic_code — VARCHAR(30) — Topic code.
- topic_detail — VARCHAR(500) —
- flight_code — VARCHAR(30) — Group code.
- discussion_minutes — INTEGER — Mins int. Nullable.
- requires_follow_up — BOOLEAN —
- warehouse_loaded_at — TIMESTAMP — Load ts.
- record_created_at — TIMESTAMP — Create ts.

**Joins**:
- visit_topic_line.visit_activity_id -> visit_activity.visit_activity_id

---

## tasting_event
**Type**: fact
**Grain**: one row per organised event
**Description**: Trade tastings, masterclasses, winemaker dinners, staff trainings and portfolio showcases. Attendance and cost are each held several ways — what we invited, what we expected, what turned up — because they diverge badly and the trade press number is rarely the number finance uses. Events that run as a series have a parent event above them.
**Columns**:
- tasting_event_id — VARCHAR(18) — Unique identifier for the event. Visits and outbound messages can both point back at it.
- parent_tasting_event_id — VARCHAR(18) — The umbrella event this one belongs to, for roadshows and series. Self-reference.
- event_name — VARCHAR(200) — Name the event was promoted under to the trade, which is what attendees will recognise.
- event_type — VARCHAR(30) — TRADE_TASTING, MASTERCLASS, WINEMAKER_DINNER, STAFF_TRAINING, PORTFOLIO_SHOWCASE.
- status — VARCHAR(20) — DRAFT, APPROVED, HELD, CANCELLED, RECONCILED. Only HELD and RECONCILED events actually took place.
- host_representative_id — VARCHAR(18) — Who ran the event. Usually a brand ambassador, since events are that team's main tool.
- venue_trade_party_id — VARCHAR(18) — The outlet that hosted it, where it was held at a customer's site.
- sales_region_id — VARCHAR(18) — The geographic area the event is reported under, meaning where the guests came from, not the venue.
- planned_start_at — TIMESTAMP — Scheduled start time, including the time of day the doors open.
- planned_end_at — TIMESTAMP — Scheduled finish time including time of day, used for venue booking rather than for reporting.
- actual_start_date — DATE — The day it actually ran. This is the date the business means when it says an event took place.
- actual_end_date — DATE — The day it finished, which differs from the start for multi-day showcases.
- invited_attendee_count — INTEGER — How many invitations went out. Always the largest of the attendance numbers.
- registered_attendee_count — INTEGER — How many accepted in advance. Excludes anyone who turned up unannounced.
- estimated_attendee_count — INTEGER — What we told the venue to cater for. Set before the event and rarely corrected after.
- actual_attendee_count — INTEGER — How many people were actually there, counted at the door on the day, walk-ins included.
- walk_in_attendee_count — INTEGER — How many arrived without registering. Included within actual_attendee_count.
- provision_requesting_count — INTEGER — How many asked for food alongside the tasting, which drives the venue bill.
- estimated_cost_amount — DECIMAL(12,2) — What we budgeted before the event. Set at approval and rarely revised, so it drifts from actual.
- committed_cost_amount — DECIMAL(12,2) — What we had contractually agreed to spend once bookings were made.
- actual_cost_amount — DECIMAL(12,2) — What was finally invoiced. Only reliable once status reaches RECONCILED.
- cost_per_attendee_amount — DECIMAL(12,2) — Actual cost divided by actual attendees. Recalculated at reconciliation.
- provision_cost_per_person_amount — DECIMAL(12,2) — Food element of the cost per head, held separately for compliance reporting.
- currency_code — VARCHAR(3) — Currency all five cost figures on this row are stated in. Events abroad are booked in local currency.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- tasting_event.parent_tasting_event_id -> tasting_event.tasting_event_id
- tasting_event.host_representative_id -> field_representative.field_representative_id
- tasting_event.venue_trade_party_id -> trade_party.trade_party_id
- tasting_event.sales_region_id -> sales_region.sales_region_id

---

## event_attendee
**Type**: fact
**Grain**: one row per event × attendee
**Description**: Attendee child of tasting_event. One row per event/attendee. Append load.
**Columns**:
- event_attendee_id — VARCHAR(18) — Surrogate PK.
- tasting_event_id — VARCHAR(18) — FK -> tasting_event.
- attendee_kind — VARCHAR(20) — Kind code.
- trade_party_id — VARCHAR(18) — FK -> trade_party. Nullable.
- field_representative_id — VARCHAR(18) — FK -> field_representative. Nullable.
- walk_in_name — VARCHAR(150) —
- attendee_status — VARCHAR(20) — Status code.
- registered_at — TIMESTAMP — Register ts. Nullable.
- checked_in_at — TIMESTAMP — Check-in ts. Nullable.
- job_title — VARCHAR(100) —
- company_name — VARCHAR(200) —
- email_address — VARCHAR(150) —
- has_requested_provision — BOOLEAN —
- feedback_score — INTEGER — Score int. Nullable.
- warehouse_loaded_at — TIMESTAMP — Load ts.
- record_created_at — TIMESTAMP — Create ts.

**Joins**:
- event_attendee.tasting_event_id -> tasting_event.tasting_event_id
- event_attendee.trade_party_id -> trade_party.trade_party_id
- event_attendee.field_representative_id -> field_representative.field_representative_id

---

## outbound_message
**Type**: fact
**Grain**: one row per message sent to a trade party
**Description**: Allocation offers, new-release announcements, price lists and event invitations sent out to accounts. Because an offer can be scheduled, queued, dispatched, opened and clicked at quite different moments, the row carries a timestamp for each stage and picking the wrong one shifts a campaign into the wrong week.
**Columns**:
- outbound_message_id — VARCHAR(18) — Unique identifier for the message sent to one party. One campaign produces many of these.
- trade_party_id — VARCHAR(18) — The account or individual the message was sent to. Permission is checked against this party.
- field_representative_id — VARCHAR(18) — Whose name the message went out under, so that replies route back to the right person.
- message_type — VARCHAR(30) — ALLOCATION_OFFER, NEW_RELEASE, PRICE_LIST, EVENT_INVITE, NEWSLETTER.
- subject_line — VARCHAR(200) — Subject line as the recipient saw it, which is what drives whether it was opened at all.
- scheduled_send_at — TIMESTAMP — When it was queued to go. Set when the campaign is built, sometimes weeks ahead.
- dispatched_at — TIMESTAMP — When it actually left our system, as stamped by the platform that dispatched it.
- captured_at — TIMESTAMP — When the record landed in the warehouse feed. A processing stamp, not a send date.
- first_opened_at — TIMESTAMP — When the recipient first opened it, which for most messages is within a day of dispatch.
- last_opened_at — TIMESTAMP — When they most recently opened it, which can be months later.
- last_clicked_at — TIMESTAMP — When they last followed a link in the message, which can be a long time after the send.
- open_count — INTEGER — Total opens across all time. Counts repeat opens by the same person.
- click_count — INTEGER — Total link clicks across all time, counting repeat clicks by the same recipient.
- delivery_status — VARCHAR(20) — QUEUED, DISPATCHED, DELIVERED, BOUNCED, BLOCKED. Only DELIVERED reached an inbox.
- has_valid_permission — BOOLEAN — Whether a live permission covered this message type and channel at dispatch.
- visit_activity_id — VARCHAR(18) — The visit this message followed up, where it was tied to one.
- tasting_event_id — VARCHAR(18) — The event this message was inviting to, where it was an invitation.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- outbound_message.trade_party_id -> trade_party.trade_party_id
- outbound_message.field_representative_id -> field_representative.field_representative_id
- outbound_message.visit_activity_id -> visit_activity.visit_activity_id
- outbound_message.tasting_event_id -> tasting_event.tasting_event_id

---

# Subject area 6 — Orders and revenue

## sales_order
**Type**: fact
**Grain**: one row per order placed by an account
**Description**: Orders as they come in from the field, the phone, the portal and electronic feeds. Three different parties can be involved in one order — the one who buys, the one the stock goes to, and the one who pays — and on chain business those are routinely three different rows in the party master. The order moves through several dated stages and each has its own column.
**Columns**:
- sales_order_id — VARCHAR(18) — Unique identifier for the order. Order lines and invoice lines both hang off this row.
- order_reference — VARCHAR(30) — Human-readable order number quoted on paperwork and in conversation.
- buying_trade_party_id — VARCHAR(18) — The account that placed the order and owns the commercial relationship.
- ship_to_trade_party_id — VARCHAR(18) — Where the stock physically goes, often a central depot rather than the buying outlet.
- billed_trade_party_id — VARCHAR(18) — Who receives and settles the invoice, often the group head office.
- field_representative_id — VARCHAR(18) — The representative credited with the order, which drives commission and quota attainment.
- status — VARCHAR(20) — DRAFT, CONFIRMED, PICKED, DISPATCHED, DELIVERED, CANCELLED. Cancelled orders keep their lines.
- order_date — DATE — The day the account placed the order. This is the date the business means when it says an order came in.
- requested_delivery_date — DATE — When the account asked for it. An aspiration, not a commitment.
- confirmed_date — DATE — When we accepted the order and committed stock against it. Unrelated to permission confirmation.
- dispatched_date — DATE — When it left the warehouse. This is the date the business means when it says stock went out.
- delivered_date — DATE — When the account signed for it. Null until proof of delivery comes back.
- invoiced_date — DATE — When the invoice was raised, which can lag dispatch by days.
- order_channel — VARCHAR(20) — How the order reached us: FIELD, TELESALES, PORTAL, ELECTRONIC_FEED. Field orders credit a visit.
- currency_code — VARCHAR(3) — Currency the order was taken in, which for export accounts is not the reporting currency.
- payment_terms_code — VARCHAR(20) — Agreed settlement terms such as NET_30 or NET_60, inherited from the group agreement where there is one.
- is_allocation_order — BOOLEAN — True where the order draws on a rationed release rather than free stock.
- created_at — TIMESTAMP — When the order record was created in the source system, which for portal orders is the order date.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- sales_order.buying_trade_party_id -> trade_party.trade_party_id
- sales_order.ship_to_trade_party_id -> trade_party.trade_party_id
- sales_order.billed_trade_party_id -> trade_party.trade_party_id
- sales_order.field_representative_id -> field_representative.field_representative_id

---

## order_line
**Type**: fact
**Grain**: one row per order × SKU
**Description**: The wines and spirits on an order, with what was asked for and what we were able to confirm and send. Ordered, confirmed and dispatched quantities routinely differ when stock is short: ordered is what was asked for, confirmed is what we committed, dispatched is what physically left.
**Columns**:
- order_line_id — VARCHAR(18) — Unique identifier for one wine on one order. Invoice lines point back at this row.
- sales_order_id — VARCHAR(18) — The order this line belongs to. Every order has at least one line and most have several.
- product_sku_id — VARCHAR(18) — The sellable unit ordered, down to bottle size and pack format rather than just the wine.
- line_number — INTEGER — Position of the line on the order, from 1. Reflects the sequence the order was keyed in.
- ordered_bottles — INTEGER — Bottles the account asked for. Demand, before any stock constraint.
- ordered_cases — DECIMAL(10,2) — The same demand expressed in cases, which is how the trade talks about volume.
- confirmed_bottles — INTEGER — Bottles we accepted and committed stock against. Lower than ordered when short.
- dispatched_bottles — INTEGER — Bottles that actually left the warehouse. The nearest thing on this table to a sale.
- unit_price_amount — DECIMAL(12,2) — Price per bottle agreed on this line, after account-level negotiation.
- line_discount_amount — DECIMAL(12,2) — Value taken off this line, whether promotional or negotiated.
- line_net_amount — DECIMAL(12,2) — What the line comes to after discount. Not the invoiced value; short shipments change it.
- currency_code — VARCHAR(3) — Currency this line is priced in, always matching the order header the line belongs to.
- allocation_line_id — VARCHAR(18) — The allocation entitlement this line draws down, for rationed wines.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- order_line.sales_order_id -> sales_order.sales_order_id
- order_line.product_sku_id -> product_sku.product_sku_id
- order_line.allocation_line_id -> allocation_line.allocation_line_id

---

## invoice_line
**Type**: fact
**Grain**: one row per invoice × line
**Description**: What was actually billed, and the single source of truth for money the business recognises. It carries several different revenue figures — before discount, after discount, direct-channel only, and restated into the reporting currency — and they are all legitimately called sales by somebody in the business. The fiscal period columns follow the finance calendar, which does not line up with the calendar quarters used everywhere else.
**Columns**:
- invoice_line_id — VARCHAR(18) — Unique identifier for the invoice line. The finest grain at which revenue is recognised.
- invoice_reference — VARCHAR(30) — Invoice number as printed, shared by all lines on the same document.
- invoice_line_number — INTEGER — Position of this line on the printed invoice, from 1. Several lines share one invoice reference.
- sales_order_id — VARCHAR(18) — The order being billed. Null on manual invoices raised without an order.
- order_line_id — VARCHAR(18) — The specific order line billed, where the invoice was raised from an order.
- product_sku_id — VARCHAR(18) — The sellable unit billed, which is normally but not always the SKU that was originally ordered.
- sold_to_trade_party_id — VARCHAR(18) — The account that bought. This is the party sales reporting is normally cut by.
- ship_to_trade_party_id — VARCHAR(18) — Where the stock went, which on chain business is a depot, not the buyer.
- billed_trade_party_id — VARCHAR(18) — Who was invoiced and settles, which on chain business is a head office.
- sales_region_id — VARCHAR(18) — Geographic area credited with the sale, resolved from the account at the time of invoicing.
- invoice_date — DATE — The date printed on the invoice. Finance recognises the revenue on this date.
- document_date — DATE — The date the finance document was created, which can differ from the invoice date on backdated bills.
- posting_date — DATE — The date the entry hit the ledger. This is what the finance period is derived from.
- due_date — DATE — When settlement is contractually due, from the payment terms.
- paid_date — DATE — When the money actually arrived against this line. Null while outstanding; not a revenue date.
- fiscal_year — INTEGER — Finance year the posting falls in. Does not necessarily match the calendar year.
- fiscal_period — INTEGER — Finance period within the year, 1 to 12. Period boundaries are not calendar month ends.
- fiscal_year_period — VARCHAR(10) — Finance year and period combined, as the finance system writes it, for example 2026-007.
- fiscal_calendar_variant — VARCHAR(10) — Which finance calendar this entity uses, since not all subsidiaries share one.
- calendar_year — INTEGER — Ordinary calendar year of the invoice date, for reconciling against commercial reporting.
- calendar_week — INTEGER — Ordinary calendar week of the invoice date, for reconciling finance figures to commercial reporting.
- invoiced_bottles — INTEGER — Bottles billed on this line. The volume figure finance stands behind.
- invoiced_cases — DECIMAL(10,2) — The same billed volume expressed in cases, which is how the trade normally talks about quantity.
- invoiced_litres — DECIMAL(12,3) — The same volume expressed in litres, used for duty and for comparing across bottle sizes.
- gross_sales_amount — DECIMAL(14,2) — Line value at list price, before any discount. Always the largest revenue figure here.
- line_discount_amount — DECIMAL(14,2) — Negotiated discount taken off this line, agreed with the account rather than funded by a promotion.
- promotional_discount_amount — DECIMAL(14,2) — Promotion-funded discount, tracked apart from negotiated discount.
- net_sales_amount — DECIMAL(14,2) — Gross less both discounts. This is what the business normally means by sales.
- direct_channel_sales_amount — DECIMAL(14,2) — Portion sold direct rather than through a wholesaler. A subset of net, not an addition.
- excise_duty_amount — DECIMAL(14,2) — Duty charged on this line, driven by the SKU duty band and strength. Not part of net sales.
- freight_amount — DECIMAL(14,2) — Delivery charge recovered on this line, where it was charged on rather than absorbed by us.
- cost_of_goods_amount — DECIMAL(14,2) — What the stock on this line cost us. A cost input to margin, not itself a sales figure.
- gross_margin_amount — DECIMAL(14,2) — Net sales less cost of goods on this line. Excludes freight and duty, so it is not a full profit.
- transaction_currency_code — VARCHAR(3) — Currency the invoice was actually raised in, which for export business is the customer's currency.
- reporting_currency_code — VARCHAR(3) — Currency group reporting is consolidated in. The same value on almost every row in one market.
- exchange_rate — DECIMAL(12,6) — Rate used to restate this line into the reporting currency, fixed at posting date and never revised.
- net_sales_amount_reporting_currency — DECIMAL(14,2) — Net sales restated into the reporting currency. Use for cross-market totals.
- document_type — VARCHAR(20) — INVOICE, CREDIT_NOTE, DEBIT_NOTE, PROFORMA. Credit notes carry negative values.
- order_reason_code — VARCHAR(20) — Why the document was raised, for example NORMAL_SALE, RETURN, BREAKAGE, SAMPLE.
- distribution_channel_code — VARCHAR(20) — Finance's own channel classification: ON_TRADE, OFF_TRADE, WHOLESALE, EXPORT, DUTY_FREE.
- customer_group_code — VARCHAR(20) — Finance grouping of the customer, which is coarser than party_type.
- company_code — VARCHAR(10) — Legal entity that raised the invoice. Different entities can bill the same account in one market.
- is_credit_note — BOOLEAN — True on credits. Omitting this from a sales total overstates revenue.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- invoice_line.sales_order_id -> sales_order.sales_order_id
- invoice_line.order_line_id -> order_line.order_line_id
- invoice_line.product_sku_id -> product_sku.product_sku_id
- invoice_line.sold_to_trade_party_id -> trade_party.trade_party_id
- invoice_line.ship_to_trade_party_id -> trade_party.trade_party_id
- invoice_line.billed_trade_party_id -> trade_party.trade_party_id
- invoice_line.sales_region_id -> sales_region.sales_region_id

---

## depletion_measurement
**Type**: fact
**Grain**: one row per region × SKU × period × trade channel, as measured by a third party
**Description**: Bought-in measurement of what actually sold through in the market, from panel and scan providers. It is the only view we have of what our wholesalers sold on to their own customers. Volume is stated three ways and value three ways in two currencies, because different providers and different internal audiences each insist on their own basis — so this table alone carries nine different figures that each describe how much sold.
**Columns**:
- depletion_measurement_id — VARCHAR(18) — Unique identifier for one measurement: one product, region, period, channel and provider.
- sales_region_id — VARCHAR(18) — Geographic area the measurement covers. Providers rarely resolve finer than a province.
- product_sku_id — VARCHAR(18) — The sellable unit measured, where the provider resolves to that depth.
- label_id — VARCHAR(18) — The wine or spirit measured, populated even when the provider cannot resolve a SKU.
- portfolio_id — VARCHAR(18) — The range the measurement rolls up to, populated even where the provider cannot resolve a SKU.
- producer_id — VARCHAR(18) — The producer the measurement rolls up to, the coarsest product level available on this row.
- period_start_date — DATE — First day of the measured period. Rows of different period_type cover overlapping spans of the same days.
- period_end_date — DATE — Last day of the measured period, inclusive. Moving-annual rows span a full twelve months.
- period_type — VARCHAR(20) — MONTH, QUARTER, YEAR_TO_DATE, MOVING_ANNUAL. All four coexist for one product and cover overlapping spans.
- trade_channel — VARCHAR(20) — Channel the measurement covers: ON_TRADE, OFF_TRADE, WHOLESALE, EXPORT, DUTY_FREE.
- trade_sub_channel — VARCHAR(30) — Narrower split within the channel, for example SUPERMARKET or INDEPENDENT.
- data_source_name — VARCHAR(50) — Which provider supplied the row. Two providers can cover the same region and disagree.
- measurement_basis — VARCHAR(20) — DEPLETION, SHIPMENT, SCAN, PANEL_ESTIMATE. Bases are not comparable to each other.
- normalised_comparison_units — DECIMAL(14,3) — Volume in the provider's own normalised unit, built so different bottle sizes can be compared directly.
- pack_level_units — DECIMAL(14,3) — Volume counted in selling packs, whatever pack the market sells in.
- raw_bottle_count — DECIMAL(14,3) — Volume as a plain bottle count, ignoring bottle size entirely. Not comparable across formats.
- nine_litre_case_equivalent — DECIMAL(14,3) — Volume in nine-litre cases, the trade's usual comparison unit.
- volume_litres — DECIMAL(14,3) — Volume in litres, the only unit here that is directly comparable across every bottle size.
- supplier_price_amount_local — DECIMAL(12,4) — Price per unit at the supplier level, in local currency. The lowest of the three price bases.
- supplier_price_amount_reporting — DECIMAL(12,4) — The same supplier price restated into the reporting currency.
- wholesale_price_amount_local — DECIMAL(12,4) — Price per unit at the wholesale level, in local currency. Sits between supplier and retail price.
- wholesale_price_amount_reporting — DECIMAL(12,4) — The same wholesale price restated into the reporting currency.
- retail_price_amount_local — DECIMAL(12,4) — Shelf or list price per unit, in local currency. The highest of the three price bases here.
- retail_price_amount_reporting — DECIMAL(12,4) — The same retail price restated into the reporting currency at the provider's own rate.
- supplier_value_local — DECIMAL(16,2) — Volume valued at supplier price, local currency. The lowest of the three value bases.
- supplier_value_reporting — DECIMAL(16,2) — Supplier-priced value restated into the reporting currency. The lowest of the three value bases here.
- wholesale_value_local — DECIMAL(16,2) — Volume valued at wholesale price, in local currency. Between the supplier and retail figures.
- wholesale_value_reporting — DECIMAL(16,2) — Wholesale-priced value restated into the reporting currency.
- retail_value_local — DECIMAL(16,2) — Volume valued at retail price, local currency. The largest of the three value bases.
- retail_value_reporting — DECIMAL(16,2) — Retail-priced value restated into the reporting currency. The largest sales figure in this schema.
- local_currency_code — VARCHAR(3) — Currency the local figures on this row are stated in, set by the market the data covers.
- reporting_currency_code — VARCHAR(3) — Currency the restated figures are stated in, the same across every market for consolidation.
- transaction_count_total — INTEGER — Purchase occasions measured in the period, where the provider reports them.
- transaction_count_new_customer — INTEGER — Occasions from customers with no prior purchase of this product.
- transaction_count_first_time_buyer — INTEGER — Occasions from customers new to the category entirely, a subset of new customers.
- consumption_span_weeks — DECIMAL(10,2) — Estimated weeks of consumption the measured volume represents.
- consumption_span_months — DECIMAL(10,2) — The same consumption estimate expressed in months, for audiences that dislike weeks.
- distribution_points_count — INTEGER — Outlets stocking the product in the period, as counted by the provider.
- weighted_distribution_percent — DECIMAL(6,2) — Share of category turnover in outlets that stock it. Not the same as outlet count.
- attribute_1 — VARCHAR(100) — Spare provider-defined attribute. Meaning varies by data_source_name.
- attribute_2 — VARCHAR(100) — Second spare provider-defined attribute. Its meaning depends entirely on data_source_name.
- attribute_3 — VARCHAR(100) — Third spare provider-defined attribute. Its meaning depends entirely on data_source_name.
- metric_1 — DECIMAL(16,4) — Spare provider-defined measure. Meaning varies by data_source_name.
- metric_2 — DECIMAL(16,4) — Second spare provider-defined measure. Its meaning depends entirely on data_source_name.
- metric_3 — DECIMAL(16,4) — Third spare provider-defined measure. Its meaning depends entirely on data_source_name.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- depletion_measurement.sales_region_id -> sales_region.sales_region_id
- depletion_measurement.product_sku_id -> product_sku.product_sku_id
- depletion_measurement.label_id -> label.label_id
- depletion_measurement.portfolio_id -> portfolio.portfolio_id
- depletion_measurement.producer_id -> producer.producer_id

---

## account_product_performance
**Type**: dimension
**Grain**: one row per trade party × label
**Description**: How each wine is doing at each account — whether it is listed, whether it is poured by the glass, and how much has moved recently against target. It is built and refreshed as a lookup for the field, which is why it is described as a dimension, though most of what sits on it is measures rather than attributes.
**Columns**:
- account_product_performance_id — VARCHAR(18) — Unique identifier for one account-and-label combination, the grain the field works this table at.
- trade_party_id — VARCHAR(18) — The account. Every wine this account lists, or has ever listed, gets its own row here.
- label_id — VARCHAR(18) — The wine or spirit. Listing decisions are made at label level, not at bottle-size level.
- product_sku_id — VARCHAR(18) — The specific format listed, where the account lists only one.
- is_listed — BOOLEAN — True where the wine is currently on the list or the shelf at this account. Trials count as listed.
- listing_status — VARCHAR(20) — LISTED, DELISTED, TRIAL, NEVER_LISTED. Trial listings count as listed for coverage.
- is_by_the_glass — BOOLEAN — True where the venue pours it by the glass, which moves far more volume than bottle-only.
- listed_since_date — DATE — When the listing began. Reset if a wine is delisted and later relisted.
- delisted_date — DATE — When the listing ended. Null while listed. Reset if the wine is later relisted, losing the history.
- bottles_last_month — INTEGER — Bottles this account took in the previous full calendar month.
- bottles_last_two_months — INTEGER — Bottles taken across the previous two full months. Includes last month, so the two overlap.
- bottles_year_to_date — INTEGER — Bottles this account has taken since the start of the calendar year, not the finance year.
- bottles_prior_year_to_date — INTEGER — Bottles taken over the same span of the previous year, for a like-for-like read.
- bottles_prior_full_year — INTEGER — Bottles taken across the whole of last year, for judging whether this year is on track.
- value_year_to_date_amount — DECIMAL(14,2) — Net invoiced value taken since the start of the calendar year, in the reporting currency.
- value_prior_year_to_date_amount — DECIMAL(14,2) — Net value over the same span of last year, so that the comparison is genuinely like for like.
- annual_volume_objective_bottles — INTEGER — Bottles this account is expected to take this year. A target, not an actual.
- annual_value_objective_amount — DECIMAL(14,2) — Value this account is expected to generate this year. A target, not an actual.
- growth_percent_versus_prior_year — DECIMAL(8,2) — Year-to-date volume change against the same span last year. Stored, so it lags the volumes above.
- share_of_account_category_percent — DECIMAL(6,2) — This wine's share of everything the account buys in its category from us.
- rank_within_account — INTEGER — Where this wine sits by volume among everything the account takes from us.
- headroom_score — INTEGER — The representative's judgement of how much untapped room this wine has at this account, 1 to 10.
- last_calculated_date — DATE — When the trailing measures on this row were last recomputed.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- account_product_performance.trade_party_id -> trade_party.trade_party_id
- account_product_performance.label_id -> label.label_id
- account_product_performance.product_sku_id -> product_sku.product_sku_id

---

# Subject area 7 — Allocation of scarce wines

## allocation_release
**Type**: fact
**Grain**: one row per scarce-wine release that has to be rationed
**Description**: Release header. One row per rationed drop. Manual plus feed.
**Columns**:
- allocation_release_id — VARCHAR(18) — Surrogate PK.
- label_id — VARCHAR(18) — FK -> label.
- vintage_id — VARCHAR(18) — FK -> vintage.
- release_name — VARCHAR(200) —
- total_bottles_available — INTEGER — Qty int.
- announced_date — DATE — Announce dt.
- offer_opens_date — DATE — Open dt.
- offer_closes_date — DATE — Close dt.
- shipment_expected_date — DATE — Ship dt. Est.
- allocation_basis — VARCHAR(30) — Basis code.
- status — VARCHAR(20) — Status code.
- warehouse_loaded_at — TIMESTAMP — Load ts.

**Joins**:
- allocation_release.label_id -> label.label_id
- allocation_release.vintage_id -> vintage.vintage_id

---

## allocation_line
**Type**: fact
**Grain**: one row per release × account
**Description**: What each account asked for, what we offered them, what they took and what finally shipped. All four numbers differ on almost every row, which is the whole point of allocation: they describe four successive stages of the same entitlement.
**Columns**:
- allocation_line_id — VARCHAR(18) — Unique identifier for one account's stake in one release. Order lines draw down against it.
- allocation_release_id — VARCHAR(18) — The release being shared out. All lines against one release share its fixed bottle ceiling.
- trade_party_id — VARCHAR(18) — The account being offered a share. Only accounts flagged allocation-eligible ever appear here.
- product_sku_id — VARCHAR(18) — The format allocated, where a release covers more than one bottle size or pack type.
- requested_bottles — INTEGER — What the account asked for. Almost always far more than they get, and an ask rather than a commitment.
- allocated_bottles — INTEGER — What we offered them under the release basis. The entitlement.
- accepted_bottles — INTEGER — What they said yes to. Can be less than allocated if they baulk at the price.
- shipped_bottles — INTEGER — What physically went. Can be less than accepted if the producer short-supplies.
- offered_date — DATE — When the offer was put to the account, which starts their window in which to accept.
- accepted_date — DATE — When they confirmed. Null while an offer is outstanding or was declined.
- shipped_date — DATE — When the stock physically went. Null until it does, often months after acceptance.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- allocation_line.allocation_release_id -> allocation_release.allocation_release_id
- allocation_line.trade_party_id -> trade_party.trade_party_id
- allocation_line.product_sku_id -> product_sku.product_sku_id

---

## supply_forecast
**Type**: fact
**Grain**: one row per SKU × region × forecast period × forecast version
**Description**: What we expect to be able to supply, by product and region. Several versions of the same period coexist because the forecast is revised, each carrying its own forecast_version and forecast_created_date.
**Columns**:
- supply_forecast_id — VARCHAR(18) — Unique identifier for one version of one forecast, for one product in one region and period.
- product_sku_id — VARCHAR(18) — The sellable unit being forecast, down to bottle size, since formats are allocated separately.
- sales_region_id — VARCHAR(18) — The geographic area the forecast applies to. The same product is forecast separately per market.
- forecast_period_start_date — DATE — First day of the period being forecast. Several versions of the same period coexist here.
- forecast_created_date — DATE — When this version of the forecast was made. Distinguishes revisions of the same period.
- forecast_bottles — INTEGER — Bottles expected to be available in the period. A supply figure, not a demand or a sales figure.
- forecast_version — INTEGER — Revision number for this period and product, incrementing from 1.
- forecast_type — VARCHAR(20) — BASELINE, CONSENSUS, CONSTRAINED. The three are alternative views of one period, not additive parts.
- confidence_band — VARCHAR(20) — How firm the forecast is: HIGH, MEDIUM, LOW. Low-confidence rows are not committed to accounts.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- supply_forecast.product_sku_id -> product_sku.product_sku_id
- supply_forecast.sales_region_id -> sales_region.sales_region_id

---

# Subject area 8 — Plans and quotas

## quarterly_target_plan
**Type**: fact
**Grain**: one row per account representative × territory × quarter
**Description**: The account representative's quota sheet for a quarter. Everything on it is measured twice — once for what this rep personally has to deliver and once for what their whole team has to deliver — and again split between new listings won and bottles moved. The rep figures and the team figures sit side by side under a rep_ and a team_ prefix, and the team ones are several times larger.
**Columns**:
- quarterly_target_plan_id — VARCHAR(18) — Unique identifier for one representative's quota sheet for one quarter in one territory.
- field_representative_id — VARCHAR(18) — The account representative the quota belongs to. Brand ambassadors never appear on this table.
- territory_id — VARCHAR(18) — The territory the quota covers. Its code prefix will always be the account-representative team.
- plan_quarter_code — VARCHAR(10) — The quarter this plan runs for, as year and quarter, for example 2026-Q1.
- quarter_start_date — DATE — First day of the quarter this quota covers, copied down from the calendar for convenience.
- quarter_end_date — DATE — Last day of the quarter this quota covers. Attainment is judged as at this date.
- plan_created_date — DATE — When the plan was drafted, usually shortly before the quarter opens.
- plan_approved_date — DATE — When a manager signed it off. Quotas are not binding before this.
- status — VARCHAR(20) — DRAFT, ACTIVE, CLOSED, SUPERSEDED. Superseded plans stay for audit, so one quarter can hold several rows.
- total_days_in_quarter — INTEGER — Trading days available in the quarter, taken from the calendar rather than counted as calendar days.
- days_remaining — INTEGER — Trading days left as at the last refresh. A stored value, stale between runs.
- percent_quarter_elapsed — DECIMAL(6,2) — How far through the quarter we are, stored rather than derived.
- rep_listing_count_goal — INTEGER — New listings this representative personally must win in the quarter.
- rep_listing_count_earned — INTEGER — New listings this representative has personally won so far this quarter, against their own goal.
- rep_listing_count_cap — INTEGER — Most listings that can count towards the quota, above which extras earn nothing.
- rep_listing_count_remaining — INTEGER — Goal less earned, floored at zero. Stored, so it can lag the earned figure.
- rep_listing_attainment_percent — DECIMAL(6,2) — Earned as a percentage of goal, for listings, for this representative.
- rep_listing_status — VARCHAR(20) — BEHIND, ON_TRACK, ACHIEVED, CAPPED, for this representative's listing quota.
- rep_volume_bottles_goal — INTEGER — Bottles this representative personally must move in the quarter.
- rep_volume_bottles_earned — INTEGER — Bottles credited to this representative personally so far this quarter, against their own goal.
- rep_volume_bottles_cap — INTEGER — Most bottles that can count towards this representative's quota. Volume above this earns nothing.
- rep_volume_bottles_remaining — INTEGER — This representative's volume goal less what they have earned, floored at zero. Stored, so it can lag.
- rep_volume_attainment_percent — DECIMAL(6,2) — Earned as a percentage of goal, for volume, for this representative.
- rep_volume_status — VARCHAR(20) — BEHIND, ON_TRACK, ACHIEVED, CAPPED, for this representative's volume quota.
- team_listing_count_goal — INTEGER — New listings the whole team must win. Several times the individual figure.
- team_listing_count_earned — INTEGER — New listings the whole team has won so far this quarter, several times the individual figure.
- team_listing_count_cap — INTEGER — Most listings that can count towards the team quota, above which extra listings earn nothing.
- team_listing_count_remaining — INTEGER — Team listing goal less what the team has earned, floored at zero. Stored, so it can lag.
- team_listing_attainment_percent — DECIMAL(6,2) — Earned as a percentage of goal, for listings, across the team.
- team_listing_status — VARCHAR(20) — BEHIND, ON_TRACK, ACHIEVED, CAPPED, for the team's listing quota.
- team_volume_bottles_goal — INTEGER — Bottles the whole team must move. Several times the individual figure.
- team_volume_bottles_earned — INTEGER — Bottles credited to the whole team so far this quarter, several times the individual figure.
- team_volume_bottles_cap — INTEGER — Most bottles that can count towards the team quota, above which extra volume earns nothing.
- team_volume_bottles_remaining — INTEGER — Team volume goal less what the team has earned, floored at zero. Stored, so it can lag.
- team_volume_attainment_percent — DECIMAL(6,2) — Earned as a percentage of goal, for volume, across the team.
- team_volume_status — VARCHAR(20) — BEHIND, ON_TRACK, ACHIEVED, CAPPED, for the team's volume quota.
- rep_visit_count_goal — INTEGER — Visits this representative must make in the quarter, counted across every contact channel.
- rep_visit_count_earned — INTEGER — Visits this representative has made so far that count towards quota. Cancelled ones do not.
- team_visit_count_goal — INTEGER — Visits the whole team must make in the quarter, counted across every contact channel.
- team_visit_count_earned — INTEGER — Visits the whole team has made so far that count towards quota, excluding cancellations.
- covered_account_count — INTEGER — Target accounts visited at least once this quarter. Coverage, not volume, is the measure here.
- not_yet_covered_account_count — INTEGER — Target accounts nobody has visited yet this quarter. The gap the representative has left to close.
- total_target_account_count — INTEGER — All accounts in scope for the quota. Covered plus not yet covered.
- forecast_listing_count_goal — INTEGER — Revised listing goal from the latest reforecast, where the quarter has been reset.
- forecast_volume_bottles_goal — INTEGER — Revised volume goal from the latest reforecast, where targets have been reset partway through.
- plan_owner_manager_id — VARCHAR(18) — The manager who owns and signs off this plan, usually the representative's own line manager.
- record_created_at — TIMESTAMP — When the plan row was created, which is normally shortly before the quarter itself opens.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- quarterly_target_plan.field_representative_id -> field_representative.field_representative_id
- quarterly_target_plan.territory_id -> territory.territory_id
- quarterly_target_plan.plan_owner_manager_id -> field_representative.field_representative_id

---

## account_target_plan
**Type**: fact
**Grain**: one row per quarterly plan × target account
**Description**: Which accounts a representative's quarterly quota actually covers, and how each one is going. This is the table that tells you whether an account was in scope for the quarter at all, which is a different question from whether anyone visited it.
**Columns**:
- account_target_plan_id — VARCHAR(18) — Unique identifier for this account's place in a quarterly plan.
- quarterly_target_plan_id — VARCHAR(18) — The quarterly quota this account target belongs to. The route up to the representative's plan.
- trade_party_id — VARCHAR(18) — The account being targeted this quarter. Presence here is what puts it in scope for the quota.
- field_representative_id — VARCHAR(18) — The representative responsible for this account this quarter, repeated from the plan header.
- is_priority_target — BOOLEAN — True for the handful of accounts the quarter is really about.
- target_tier — VARCHAR(20) — How hard this account is being worked: CORE, DEVELOP, MAINTAIN, WATCH.
- rep_listing_count_goal — INTEGER — New listings sought at this account by this representative over the course of the quarter.
- rep_listing_count_earned — INTEGER — New listings won at this account so far this quarter, against the goal on the same row.
- rep_listing_attainment_percent — DECIMAL(6,2) — Listings earned as a percentage of the goal at this account.
- rep_volume_bottles_goal — INTEGER — Bottles sought from this account by this representative over the course of the quarter.
- rep_volume_bottles_earned — INTEGER — Bottles credited from this account so far this quarter, against the goal on the same row.
- rep_volume_attainment_percent — DECIMAL(6,2) — Volume earned as a percentage of the goal at this account, for this representative alone.
- team_listing_count_goal — INTEGER — New listings the team seeks at this account, where more than one person works it.
- team_listing_count_earned — INTEGER — New listings the team has won at this account, where more than one person works it.
- team_volume_bottles_goal — INTEGER — Bottles the team collectively seeks from this account over the course of the quarter.
- team_volume_bottles_earned — INTEGER — Bottles the team has collectively taken from this account so far this quarter.
- planned_visit_count — INTEGER — Visits intended at this account over the quarter, set when the plan was originally drawn up.
- actual_visit_count — INTEGER — Visits actually recorded at this account so far, alongside the planned count set at quarter start.
- covered_account_count — INTEGER — Plan-level count of covered accounts, copied down onto every row. A roll-up, not a per-row value.
- not_yet_covered_account_count — INTEGER — Plan-level count of uncovered accounts, copied down onto every row.
- total_target_account_count — INTEGER — Plan-level count of all target accounts, copied down onto every row.
- first_visit_date — DATE — First visit to this account in the quarter. Null where nobody has been yet.
- last_visit_date — DATE — Most recent visit to this account in the quarter, used to spot accounts that are going quiet.
- record_created_at — TIMESTAMP — When the target row was created, normally at the same time as the plan header above it.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- account_target_plan.quarterly_target_plan_id -> quarterly_target_plan.quarterly_target_plan_id
- account_target_plan.trade_party_id -> trade_party.trade_party_id
- account_target_plan.field_representative_id -> field_representative.field_representative_id

---

## channel_target_plan
**Type**: fact
**Grain**: one row per account target × contact channel
**Description**: The finest level of the quarterly quota: how often each account should be reached on each channel. It counts two different things that sound the same in conversation — activity, which is every attempt made, and engagement, which is only the attempts that produced a real conversation — and each of those is again held for the individual and for the team.
**Columns**:
- channel_target_plan_id — VARCHAR(18) — Unique identifier for one channel goal at one account within one quarterly plan.
- account_target_plan_id — VARCHAR(18) — The account target this channel goal sits under. Each account has several channel rows.
- quarterly_target_plan_id — VARCHAR(18) — The quarterly quota the whole chain belongs to, repeated on this row as well as on the account target.
- trade_party_id — VARCHAR(18) — The account this channel goal applies to, repeated from the account target row above it.
- contact_channel — VARCHAR(20) — Which channel this goal covers: IN_PERSON, VIDEO_CALL, PHONE, EMAIL, EVENT.
- channel_name — VARCHAR(50) — Readable label for the channel as it appears on the rep's planner.
- rep_activity_count_goal — INTEGER — Attempts on this channel this representative should make, whether or not they connect.
- rep_activity_count_earned — INTEGER — Attempts made so far on this channel by this representative.
- rep_activity_count_cap — INTEGER — Most attempts that can count towards this representative's attempt goal on this channel.
- rep_activity_count_remaining — INTEGER — This representative's attempt goal less attempts made, floored at zero. Stored, so it can lag.
- rep_activity_attainment_percent — DECIMAL(6,2) — Attempts made as a percentage of the attempt goal. Always higher than the engagement figure.
- rep_activity_status — VARCHAR(20) — BEHIND, ON_TRACK, ACHIEVED, CAPPED, for this representative's attempts.
- rep_engagement_count_goal — INTEGER — Real conversations this representative should have. Always lower than the attempt goal.
- rep_engagement_count_earned — INTEGER — Real conversations achieved so far. Excludes attempts that did not connect.
- rep_engagement_count_cap — INTEGER — Most real conversations that can count towards this representative's engagement goal.
- rep_engagement_count_remaining — INTEGER — Engagement goal less conversations achieved, floored at zero. Stored, so it can lag the earned figure.
- rep_engagement_attainment_percent — DECIMAL(6,2) — Conversations achieved as a percentage of the conversation goal.
- rep_engagement_status — VARCHAR(20) — BEHIND, ON_TRACK, ACHIEVED, CAPPED, for this representative's conversations.
- team_activity_count_goal — INTEGER — Attempts on this channel the whole team should make, several times the individual figure.
- team_activity_count_earned — INTEGER — Attempts the whole team has made so far on this channel, whether or not they connected.
- team_activity_count_cap — INTEGER — Most team attempts that can count towards the team attempt goal on this channel.
- team_activity_count_remaining — INTEGER — Team activity goal less team activity earned, floored at zero.
- team_activity_attainment_percent — DECIMAL(6,2) — Team attempts as a percentage of the team attempt goal, not of the individual goal.
- team_activity_status — VARCHAR(20) — BEHIND, ON_TRACK, ACHIEVED, CAPPED, for the team's attempts.
- team_engagement_count_goal — INTEGER — Real conversations the whole team should have on this channel.
- team_engagement_count_earned — INTEGER — Real conversations the whole team has had so far on this channel, excluding failed attempts.
- team_engagement_count_cap — INTEGER — Most team conversations that can count towards the team engagement goal on this channel.
- team_engagement_count_remaining — INTEGER — Team engagement goal less team engagement earned, floored at zero.
- team_engagement_attainment_percent — DECIMAL(6,2) — Team conversations as a percentage of the team conversation goal.
- team_engagement_status — VARCHAR(20) — BEHIND, ON_TRACK, ACHIEVED, CAPPED, for the team's conversations.
- rep_volume_bottles_goal — INTEGER — Bottles this representative should move through this channel.
- rep_volume_bottles_earned — INTEGER — Bottles credited through this channel so far for this representative.
- team_volume_bottles_goal — INTEGER — Bottles the whole team should move through this channel over the course of the quarter.
- team_volume_bottles_earned — INTEGER — Bottles the whole team has moved through this channel so far this quarter.
- forecast_activity_count_goal — INTEGER — Revised attempt goal from the latest reforecast, where the quarter was reset partway through.
- forecast_engagement_count_goal — INTEGER — Revised conversation goal from the latest reforecast, where the quarter was reset partway.
- covered_account_count — INTEGER — Plan-level covered-account count copied down onto every channel row.
- not_yet_covered_account_count — INTEGER — Plan-level uncovered-account count copied down onto every channel row.
- total_target_account_count — INTEGER — Plan-level target-account count copied down onto every channel row.
- channel_priority — INTEGER — Where this channel ranks for this account, from 1 as the preferred route.
- minimum_interval_days — INTEGER — Fewest days that should pass between two contacts on this channel.
- flight_code — VARCHAR(30) — Which wave of the quarter's activity plan this channel goal was generated in.
- plan_quarter_code — VARCHAR(10) — The quarter, repeated here so the row can be filtered without joining upwards.
- is_channel_active — BOOLEAN — True where the channel is in use for this account. Inactive rows keep zero goals.
- record_created_at — TIMESTAMP — When the channel goal was created, normally with the rest of the plan at the quarter start.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- channel_target_plan.account_target_plan_id -> account_target_plan.account_target_plan_id
- channel_target_plan.quarterly_target_plan_id -> quarterly_target_plan.quarterly_target_plan_id
- channel_target_plan.trade_party_id -> trade_party.trade_party_id

---

## semester_engagement_plan
**Type**: dimension
**Grain**: one row per brand ambassador × territory × semester
**Description**: The brand ambassador's plan for a half-year. Unlike the account representative's quota sheet it carries no numbers to hit — no bottle goal, no listing goal, no attainment. It says which themes the ambassador will work on and which part of the range they are pushing, and that is all. Ambassadors are judged on what they covered, which comes from the monthly coverage table, not from anything here.
**Columns**:
- semester_engagement_plan_id — VARCHAR(18) — Unique identifier for one ambassador's plan for one half-year in one territory.
- field_representative_id — VARCHAR(18) — The brand ambassador the plan belongs to. Account representatives never appear on this table.
- territory_id — VARCHAR(18) — The ambassador territory the plan covers. Its code prefix will always be the ambassador team.
- semester_code — VARCHAR(10) — The half-year this plan runs for, as year and half, for example 2026-H1.
- semester_start_date — DATE — First day of the half-year this plan covers, copied down from the calendar for convenience.
- semester_end_date — DATE — Last day of the half-year this plan covers. Nothing numeric is scored against it at this date.
- development_theme — VARCHAR(200) — What the half-year is about, for example building sparkling listings in hotel groups.
- focus_portfolio_id — VARCHAR(18) — The range the ambassador is prioritising this semester, which shapes what they take to tastings.
- education_priority — VARCHAR(100) — The training emphasis for the half-year, for example service temperature or food matching.
- plan_narrative — VARCHAR(2000) — The ambassador's own written account of how they intend to work the semester.
- approved_date — DATE — When a manager signed off the plan. There are no numeric goals to approve, only scope and themes.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last refreshed this row. Moves on every reload, including reloads that change nothing about the row itself.

**Joins**:
- semester_engagement_plan.field_representative_id -> field_representative.field_representative_id
- semester_engagement_plan.territory_id -> territory.territory_id
- semester_engagement_plan.focus_portfolio_id -> portfolio.portfolio_id

---

# Subject area 9 — Reporting aggregates

## ambassador_coverage_month
**Type**: aggregate
**Grain**: mixed — most rows are one per account × ambassador territory × month, but rows sourced from the party flag alone carry no month at all
**Description**: Which accounts each brand ambassador was responsible for, month by month. It is the denominator for everything the ambassador team is measured on. It is built by stacking three sources: the formal territory history, accounts flagged on the party master that never made it into a territory, and accounts that were visited without ever being formally assigned. The middle source carries no month at all, so those rows have a null month_date.
**Columns**:
- ambassador_coverage_month_id — VARCHAR(18) — Unique identifier for one coverage row, whether or not that row carries a month at all.
- trade_party_id — VARCHAR(18) — The account being covered. It appears once for every month it was covered, so one account has many rows.
- territory_id — VARCHAR(18) — The ambassador territory it was covered from. Null on rows built from the party flag alone.
- field_representative_id — VARCHAR(18) — The ambassador responsible that month. Null on rows built from the party flag alone.
- month_date — DATE — First day of the month covered. Null on rows built from the party flag alone, which is by design.
- year_number — INTEGER — Year of the covered month. Null on rows built from the party flag alone, which carry no month.
- month_number — INTEGER — Month of the covered month, 1 to 12. Null where month_date is null.
- is_in_coverage_population — BOOLEAN — True where the account formally counted towards coverage that month.
- coverage_source — VARCHAR(30) — ASSIGNMENT_HISTORY, DAILY_SNAPSHOT, PARTY_FLAG_ONLY, VISIT_ONLY. Explains why the row exists.
- party_name — VARCHAR(200) — Account name as it stood that month, copied in at build time and frozen at that month's value.
- party_type — VARCHAR(20) — Account kind as it stood that month, copied in at build time and frozen at that month's value.
- venue_category — VARCHAR(30) — On-trade format as it stood that month, copied in at build time and frozen at that month's value.
- sales_region_id — VARCHAR(18) — Geographic area the account sat in that month, copied in at build time and frozen at that value.
- district_name — VARCHAR(150) — Management district as it stood that month, resolved from the hierarchy.
- region_name — VARCHAR(150) — Management region as it stood that month, resolved from the hierarchy.
- position_code — VARCHAR(40) — The ambassador's post code that month, with the team in its second segment.
- first_visit_date_in_month — DATE — First visit to this account in the month. Null where nobody went.
- visit_count_in_month — INTEGER — Visits recorded at this account in the month. Zero where the account was covered but not seen.
- record_created_at — TIMESTAMP — When the coverage row was written by the monthly rebuild, not the month that it describes.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last rebuilt the coverage table. A load stamp, not the month described.

**Joins**:
- ambassador_coverage_month.trade_party_id -> trade_party.trade_party_id
- ambassador_coverage_month.territory_id -> territory.territory_id
- ambassador_coverage_month.field_representative_id -> field_representative.field_representative_id
- ambassador_coverage_month.sales_region_id -> sales_region.sales_region_id

---

## rep_quarter_summary
**Type**: aggregate
**Grain**: one row per representative × territory × quarter × month × account × channel
**Description**: Recorded account-representative activity, rolled up for reporting. It only contains representatives who actually recorded something. Anyone who held a quota but recorded nothing has no rows here at all.
**Columns**:
- rep_quarter_summary_id — VARCHAR(18) — Unique identifier for one summary row, at representative, quarter, month, account and channel.
- field_representative_id — VARCHAR(18) — The account representative. Only representatives with recorded activity appear.
- territory_id — VARCHAR(18) — The territory the activity was credited to, resolved at the time the visit was recorded.
- plan_quarter_code — VARCHAR(10) — The quarter, as year and quarter, using the same code the quota sheet uses for that same quarter.
- month_number — INTEGER — Month within the quarter, so the same quarter appears on up to three rows per account.
- trade_party_id — VARCHAR(18) — The account visited. Accounts with no recorded activity in the month have no row here at all.
- contact_channel — VARCHAR(20) — Channel the activity happened on: IN_PERSON, VIDEO_CALL, PHONE, EMAIL, EVENT.
- is_target_account — BOOLEAN — True where the account was in the quarter's target list, false for opportunistic calls.
- is_recorded_on_time — BOOLEAN — True where the visit was submitted before the quarter's cut-off day.
- visit_count — INTEGER — Visits recorded in the month at this account, of any status including cancelled ones.
- completed_visit_count — INTEGER — Visits that actually took place, excluding those still planned and those that were cancelled.
- tasting_count — INTEGER — Of those visits, how many were tastings rather than ordinary buying calls.
- training_count — INTEGER — Of those visits, how many were staff trainings, which are usually ambassador-led.
- distinct_account_count — INTEGER — Distinct accounts behind this row. Always 1 at this grain, since the row is already one account.
- new_listing_count — INTEGER — Listings won in the month at this account. Counts agreements reached, not orders placed.
- ordered_bottles — INTEGER — Bottles ordered by this account in the month. Demand, before short shipment.
- invoiced_bottles — INTEGER — Bottles actually billed to this account in the month. The figure finance recognises.
- net_sales_amount — DECIMAL(14,2) — Net invoiced value for this account in the month, in reporting currency.
- record_created_at — TIMESTAMP — When the summary row was written by the rebuild, not when the activity itself happened.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last rebuilt the summary table. A load stamp, not the period described.

**Joins**:
- rep_quarter_summary.field_representative_id -> field_representative.field_representative_id
- rep_quarter_summary.territory_id -> territory.territory_id
- rep_quarter_summary.trade_party_id -> trade_party.trade_party_id

---

## account_quarter_snapshot
**Type**: aggregate
**Grain**: one row per account × quarter
**Description**: Account attributes frozen as they stood at each quarter end, appended once per quarter and never updated afterwards. It exists because the party master keeps no history, so without this there is no way to say what an account looked like when a past quarter's numbers were made. The same account appears once per quarter it existed in.
**Columns**:
- account_quarter_snapshot_id — VARCHAR(18) — Unique identifier for one account's frozen attributes at one quarter end.
- trade_party_id — VARCHAR(18) — The account. It appears once for every quarter it existed in, so one account has many rows.
- plan_quarter_code — VARCHAR(10) — The quarter this snapshot describes, as year and quarter, matching the code on the quota sheet.
- snapshot_date — DATE — The day the snapshot was taken, normally the first working day after quarter end.
- party_type — VARCHAR(20) — Account kind as it stood at quarter end, which can differ from the current value on the party.
- venue_category — VARCHAR(30) — On-trade format as it stood at quarter end, frozen even if the venue has since changed hands.
- price_tier — VARCHAR(20) — Price positioning as it stood at quarter end, frozen so that past quarters stay comparable.
- status — VARCHAR(20) — Commercial state at quarter end: ACTIVE, DORMANT, CLOSED, PROSPECT.
- sales_region_id — VARCHAR(18) — Geographic area the account sat in at quarter end, before any later reporting redraw.
- territory_id — VARCHAR(18) — Territory the account sat in at quarter end, before any later territory redraw moved it.
- is_key_account — BOOLEAN — Whether the account was flagged for head-office attention at quarter end.
- record_created_at — TIMESTAMP — When the snapshot row was appended. Rows are never updated afterwards, only appended.
- warehouse_loaded_at — TIMESTAMP — When the warehouse last ran the quarterly append. A load stamp, not the quarter described.

**Joins**:
- account_quarter_snapshot.trade_party_id -> trade_party.trade_party_id
- account_quarter_snapshot.sales_region_id -> sales_region.sales_region_id
- account_quarter_snapshot.territory_id -> territory.territory_id

---

# Ambiguity register

The traps below are deliberate. They are the reason this schema exists; a version with them tidied away would be a different and much easier problem. Section references point at the source-derivation analysis.

| # | Class | Where it lives here | Cost of getting it wrong |
|---|---|---|---|
| 1 | Individual vs team scope (§6.A1) | `quarterly_target_plan` and `channel_target_plan` carry `rep_*` and `team_*` copies of every measure | Wrong number, 4–10× too large, entirely plausible |
| 2 | Two goal families on one row (§6.A2) | `listing_*` vs `volume_*` blocks on the same quota rows | Wrong number, small enough to pass review |
| 3 | Near-synonyms with different rules (§6.A3) | `rep_activity_count_*` counts attempts, `rep_engagement_count_*` counts connections | Wrong number, small delta, undetectable |
| 4 | Goal / cap / remaining / earned / attainment (§6.A4) | Five columns per measure family on both plan tables | Wrong number |
| 5 | Attendance and cost variants (§6.A6) | `tasting_event` holds six attendance and five cost figures | Wrong number, often 30%+ out |
| 6 | Same key, different column names (§6.B2) | `buying_`, `ship_to_`, `billed_`, `sold_to_`, `outlet_`, `individual_` prefixed party keys | Wrong number, or no result on a bad guess |
| 7 | Business date buried among audit dates (§6.C) | `visit_activity` (8 dates), `sales_order` (8), `party_contact_permission` (6), `outbound_message` (6), `invoice_line` (5) | Wrong number on every period question |
| 8 | Three overlapping validity pairs (§6.C) | `territory_assignment_history` carries `valid_*`, `effective_*` and `system_*` pairs that disagree | Wrong number, wrong person credited |
| 9 | Overlapping revenue sources (§6.D) | `depletion_measurement`, `invoice_line`, `order_line`, `account_product_performance` | Wrong number, up to an order of magnitude |
| 10 | Reused column name, different meaning per table (§6.E1) | `status` on six tables with non-overlapping vocabularies; `flight_code` on three tables meaning a tasting flight, an agenda block and a planning wave | No result, or wrong number |
| 11 | Membership encoded in a string (§6.E4, E5) | Field team in the `territory_code` and `position_code` prefix; vacant posts by `_OPEN` suffix on `representative_code` | Wrong number, two teams silently merged |
| 12 | Level meaning is context-dependent (§6.E6) | `sales_organization.level_3_*` is a district for one team and a region for the other | Wrong number, wrong management layer |
| 13 | Mixed-grain union (§6.F1) | `ambassador_coverage_month` rows sourced from the party flag alone carry a null month | Wrong number, deflated by a month filter |
| 14 | Fan-out and snapshot inflation (§6.G1, G2, G5) | `visit_product_line` and `visit_topic_line` both multiply visits; `ambassador_coverage_month` and `account_quarter_snapshot` repeat entities per period | Wrong number, inflated 2–6× or by period count |
| 15 | Plan population vs actuals population (§6.G7) | `quarterly_target_plan` has every rep with a quota; `rep_quarter_summary` only reps who did something | Wrong number, badly deflated, and tidier-looking |

Two further traps did not fit the fifteen-row limit and are recorded here rather than dropped: **non-vintage releases** carry a null `vintage.vintage_year`, so joining or filtering on the year silently loses every non-vintage sparkling wine and nearly all the spirits; and **`label_name` values share leading words**, so a partial-match filter merges distinct wines into one.

Three source ambiguity classes were **deliberately not instantiated**, on instruction: catalogue drift and ghost objects (every table here physically exists), undescribed code columns (every column here has a real description), and the generic attribute-value family.
