# The sales warehouse

This folder builds the database every question in this project is asked about: the commercial data warehouse of a fictional business-to-business wine and spirits distributor. It is synthetic, generated from a seed: 40 tables, 784 columns and about 688,000 rows.

## The business

The company imports and represents producers, and sells their wines and spirits to two kinds of customer:

- **On-trade accounts:** restaurants, hotels, bars and wine bars. Volumes are small, and the prize is a listing on the wine list.
- **Off-trade accounts:** retail chains, independent bottle shops and wholesalers. Purchase volume is what counts, and the buyer signs the order.

The warehouse is built around the sales force. Two field teams work these accounts in different ways:

- **Account representatives** carry quarterly volume and distribution targets, and visit accounts often.
- **Brand ambassadors** work to a semester plan. They run tastings, masterclasses and staff trainings, and are measured on activity and account development, not on bottles sold.

## What it holds

| Area | Examples of tables |
|---|---|
| Accounts and people | `trade_party`, `party_affiliation`, `party_group` |
| The field organisation | `field_representative`, `territory`, `territory_assignment_history`, `sales_organization` |
| Products | `producer`, `label`, `vintage`, `product_sku` |
| Field activity | `visit_activity`, `tasting_event`, `outbound_message` |
| Orders and billing | `sales_order`, `order_line`, `invoice_line` |
| Market measurement | `depletion_measurement` |
| Scarce-wine allocation and supply | `allocation_release`, `allocation_line`, `supply_forecast` |
| Targets and plans | `quarterly_target_plan`, `account_target_plan`, `semester_engagement_plan` |
| Summaries and snapshots | `rep_quarter_summary`, `account_quarter_snapshot`, `ambassador_coverage_month` |

The full description of every table and column is in [schema.md](schema.md). That document is also the only text the retrieval step may read.

## The problems it reproduces

These problems are modelled on ones I met in real commercial warehouses. The difficulty is deliberate: it is what the project measures.

**Business rules that the structure doesn't show**

- Four tables can all answer "how much was sold", and they disagree. Only the business rule says which one a question means.
- A visit has eight date columns. One is the business date. The others are the planned date, four stamps of when the row was saved, submitted, edited or loaded, a signature time and a licence expiry date.
- Quota tables carry a personal copy and a team copy of every measure. The team figure is 4 to 10 times larger and looks just as plausible.
- The field team is not a column. It is encoded in the prefix of a territory code, and a vacant position is marked by a suffix on the representative code.
- Level 3 of the management hierarchy is a district for one team and a region for the other.

**Load mechanics that are not written as business rules**

- The territory history carries three pairs of validity dates. Only one pair is the business window. The other two record when the warehouse and the source system held the row. Their start dates differ from it by up to 9 days and by up to 4 weeks.
- A "current version" flag is correct for today and wrong for any past period: it applies every later reassignment backwards.
- Summary tables only contain people who did something. A report built on them silently drops everyone with a target and no activity.
- Detail tables multiply their parents. Counting rows after joining visits to the wines shown counts wines, not visits.
- Snapshot tables repeat each account once per period, so an unfiltered count is inflated by the number of periods.

**Uneven documentation**

Seven tables carry only terse technical descriptions: `producer`, `portfolio`, `party_group`, `party_contact_permission`, `event_attendee`, `allocation_release` and `visit_topic_line`. Their structure is complete; only the prose is thin. That lets retrieval be measured on tables that word matching can't reach.

**Documentation that contradicts the data**

The schema document is wrong in 34 places, on 21 tables. I didn't plant these. They are mistakes made while writing the document, found later by checking its claims against the data, and they are left as they are. Some examples:

- A flag described as marking listed products is also true on every delisted one.
- The cost per attendee is wrong on 379 of the 380 reconciled events.
- The acceptance date is empty on 1,196 accepted lines.
- Assignment windows overlap where the text implies they can't.

The full list, with what the data shows for each: [documentation_errors.md](documentation_errors.md). Retrieval can't read that file.

The first two kinds of problem are recorded as 40 documented traps: places where a natural query returns a plausible wrong number and no error. [data_design.md](data_design.md) states what the data must contain for each trap to exist, and `verify.py` checks it.

## Build it

```bash
python3 warehouse/build.py --as-of 2026-07-24    # the build the results were measured on (~25 s)
python3 warehouse/build.py                       # the same data shape, with today as its date
```

The build writes `warehouse/wine.duckdb` from nothing, and `warehouse/build_meta.json`, which records the reference date. Both are git-ignored. It needs `duckdb`, `numpy` and `pandas` at the versions pinned in `requirements.txt`.

- **`--as-of YYYY-MM-DD`** sets the reference date, the database's own "today". Every date in the data derives from it; nothing reads the clock after that. Without the option, it is the day of the build.
- **`--seed N`** changes the random seed. The default is the reference seed. Two of the 86 checks are tied to one product that two questions name, and they fail at most other seeds.

The calendar runs from about 3 years before the reference date to about 11 months after it, so "this quarter" and "last month" always find data.

## Check it

```bash
python3 warehouse/verify.py               # 86 data checks and the fingerprint
python3 warehouse/check_schema_docs.py    # the database still matches schema.md
```

`verify.py` prints one line per check and exits with an error if any check fails. It recomputes the fingerprint from the database itself; it trusts nothing the build printed.

## Determinism

The same seed, reference date and pinned versions give the same data. That is checked by a content fingerprint: an MD5 over every table's rows, in a stable order.

- **The reference build** uses seed 20260723 and the date 2026-07-24. These values and the recorded fingerprints are in `reference_build.json`, which `verify.py` reads.
- **The fingerprint depends on the processor type.** numpy uses different low-level routines on each. A difference in the last bit of one random draw changes how many rows a step generates, and every row after it shifts. Fingerprints are recorded for ARM (aarch64) and for x86-64 with AVX2 or AVX-512.
- **The builds don't hold exactly the same rows.** All three pass the 86 data checks. The published results were computed on the ARM build.
- **On a processor with no recorded fingerprint,** `verify.py` fails that step and prints the value to record.
- **At another date or seed** there is no reference value, and `verify.py` prints the fingerprint for information.
- **The `.duckdb` file's bytes differ between builds,** because DuckDB's compression is not reproducible. The data is the same; that is why the check is on the data.

The fingerprints are valid at the versions pinned in `requirements.txt`. How the differences between processors were investigated: [build_notes.md](build_notes.md).

## Known issues

- Some forecast and invoice rows are dated after the reference date. No reference query reads those dates. See "Dates after 'today' in the data" in [docs/limitations.md](../docs/limitations.md).
- The data contains no group visits, although the visit tables have columns for them. `schema.md` says so.
- Three reference queries were wrong; corrected versions are in `grading/reference_corrected/`.

## What's in this folder

| File | Purpose |
|---|---|
| `build.py` | The generator |
| `schema.sql` | The table definitions: 40 tables, 784 columns, 99 foreign keys |
| `schema.md` | The schema document: every table and column described, with the joins between them |
| `column_inventory.csv` | One row per column, with its type and role |
| `data_design.md` | What the data must contain, and the 86 checks |
| `documentation_errors.md` | The 34 places where `schema.md` contradicts the data |
| `documentation_errors.py` | Measures each of those 34 on the built database and writes that file |
| `verify.py` | Runs the 86 checks and the fingerprint |
| `reference_build.json` | The seed, the reference date and the recorded fingerprints |
| `check_schema_docs.py` | Checks that the database and the documents still agree |
| `build_notes.md` | How the fingerprint differences were investigated, and its history |
