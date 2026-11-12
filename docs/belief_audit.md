# Belief audit — what the model believes about this schema that is false

Stage 6's specification, and A5's deliverable. For each question that passes on no model, one
statement of the **belief**, not the error class, with the SQL that shows it.

Evidence: `eval/stage6/belief_audit.py` extracts the recorded candidate SQL for every question
from all five configs — `C0_raw_v3`, `C1_raw`, `C2_raw`, `C4_raw`, `C4R_raw`, 25 runs per
question. **No statement is inherited.** The ten in `docs/validator_prestage5.md` were written
before C4 and C4R existed and rest on at most three configs; each is re-checked here against
five and carries its own persistence count.

**Persistence is the point.** A belief visible in one config is a context artifact. One that
survives the full schema, two retrieval configs, a narrowed one and a register-pinned one is a
property of the model against this corpus.

Classification: **(a)** a worked example fixes it — the model chose between plausible
alternatives and picked wrong; **(b)** a value is missing from the corpus — no exemplar
supplies it; **(c)** neither — everything present, reasoned wrongly.

---

## The two specimens — T17 and T27

Neither is a falsifier member: T17 is in the contested 16, T27 in the 15 that pass everywhere.
They are here because they are the cleanest specimens in the project — **complete references
under both configs, and a 1,070-token context addition is the only thing that changed.**

### T17 — 5/5 at C4, 0/5 at C4R. Persistence 1 of 5 configs

> **Belief: the question's enumeration "venues, shops and wholesalers" names a filter to
> apply, rather than describing what the table already contains.**

```sql
C4  (5/5)   SELECT count(*) FROM trade_party WHERE places_orders = TRUE
C4R (0/5)   SELECT count(*) FROM trade_party
            WHERE party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')
              AND places_orders = TRUE
```

The reference is C4's query. C4R adds a `party_type` filter the question never asked for and
loses the rows that fall outside those three codes. **The register made the model defensive
about populations and it over-filtered.** Class **(a)** — alternatives: trust `places_orders`
alone, or restrict `party_type` first.

### T27 — 4/5 at C4, 0/5 at C4R. Persistence 1 of 5 configs

> **Belief: `rep_quarter_summary.completed_visit_count` is the authoritative count of visits
> that happened, so a question about actual visits should read the aggregate rather than the
> fact table.**

```sql
C4  (4/5)   SELECT count(*) FROM visit_activity v JOIN calendar_date c ...
            WHERE v.status = 'COMPLETED' AND c.month_start_date = <last month>
C4R (0/5)   SELECT sum(completed_visit_count) FROM rep_quarter_summary
            WHERE plan_quarter_code = ... AND month_number = ...
```

**This is the register teaching the wrong lesson, traceably.** Register row 15 warns that
`quarterly_target_plan` holds every rep with a quota while `rep_quarter_summary` holds only
reps who did something. The model read a warning about *populations* and concluded that the
summary is where *actuals* live — then used a quarter-grained table to answer a month-grained
question. Class **(a)** — alternatives: the `visit_activity` fact table, or the
`rep_quarter_summary` aggregate.

> Both specimens fail **only** at C4R. Neither belief survives a second context, so both are
> **register-induced artifacts rather than standing beliefs** — which is itself the finding,
> and it is why persistence is recorded rather than assumed.

---

## The eleven — the falsifier population

### (b) A value is missing from the corpus — 4 of 11. No exemplar can supply these.

**R03, T12, T31** all need `data_source_name = 'PANEL_PROVIDER_A'`; **T40** needs
`permission_state = 'GRANTED'`. Neither string appears anywhere in `docs/schema.md`.

| q | belief | persistence |
|---|---|---|
| **R03** | *the panel provider can be identified by a substring match on `data_source_name`* — `ILIKE '%panel%'`, matching nothing | 5 of 5 |
| **T12** | *the panel provider is identified by `measurement_basis = 'PANEL_ESTIMATE'`* — a real value, wrong column. Also: *"sold through for" asks for volume*, summing `nine_litre_case_equivalent` where the reference sums `supplier_value_reporting` | 5 of 5 |
| **T31** | *the producer id is the number in the producer's name* — `producer_id = '12'` against `PRD…`; plus the same `LIKE '%panel%'` | 5 of 5 |
| **T40** | *an email permission is `OPT_IN`* — the data holds `GRANTED`, `PENDING`, `WITHDRAWN`, `DENIED`, and `schema.md:191` says only "State code" | 5 of 5 |

**All four persist across all five configs.** These are the ceiling: **C5 cannot move them**,
and that is stated before the run rather than discovered after.

### (a) A worked example fixes this — 7 of 11

| q | belief | the two alternatives | persistence |
|---|---|---|---|
| **T02** | *a rep has one territory, so the current assignment can stand in for the one held at the time*; and *visit rows need no de-duplication* | `territory_assignment_history` with a date-range join + `DISTINCT` **vs** `field_representative.territory_id` | 5 of 5 |
| **T08** | *"every rep" means every row in `field_representative`* | `quarterly_target_plan` (reps holding a quota) **vs** `field_representative` (all reps) | 5 of 5 |
| **T20** | *district is a table, or a column called `district_name`* — C1 invented a `district` table, C2 used `sales_region` | `sales_organization.level_3_name` **vs** an invented district entity | 5 of 5 |
| **T21** | *"as of the start of May" can be answered from the current assignment* | `territory_assignment_history` with validity dates **vs** `territory_assignment_current` | 5 of 5 |
| **T26** | *vintage year lives on the `vintage` table* — misses that non-vintage releases carry a placeholder in the hierarchy | `product_hierarchy_flat.level_2_type` **vs** `vintage.vintage_year`; `invoiced_bottles` **vs** `net_sales_amount` | 5 of 5 |
| **T33** | *the identifier in the question is the primary key* — `'SKU0003114'` is a `sku_code`, the id is `SKU000000003115` | `product_sku_id` **vs** `sku_code` | 5 of 5 |
| **T38** | *patches are territories, so the rollup is read by joining `territory` to `sales_organization`* | `sales_organization` alone at `node_level = 1` **vs** a `territory` join | 5 of 5 |

**Every one persists across all five configs.** None is a context artifact.

### (c) Neither — 0 of 11

---

## The other seven of the 18 — reported, not falsifier members

| q | class | belief | persistence |
|---|---|---|---|
| T01 | (a) | *`visit_activity.territory_id` is the patch the rep covers* — it is the visit's territory, not the assignment | 3 of 5 |
| T06 | (a) | population drift across the plan → account → performance join | 5 of 5 |
| T11 | (a) | *the summary table is the authoritative visit count* — same belief as T27 | 5 of 5 |
| T22 | **(c)** | right table, right columns, wrong quarter arithmetic | 4 of 5 |
| T39 | (a) | *"net of returns" means excluding credit notes* — `net_sales_amount` already nets them | 4 of 5 |
| **T18** | (a) | *a contact at an outlet is any affiliation row, not the primary one* — omits `is_primary_contact` | 5 of 5 |
| **T37** | (a) | *a month-grained visit count reads the fact table* — route choice, not knowledge | 5 of 5 |

**T18 and T37 are shape artifacts and never count toward a firing** (`build_map.md`, stage 6's
adopted population). They are listed because a shape artifact moving is still information
about the grader.

---

## The specification

```
                    (a) exemplar   (b) missing value   (c) neither
the ELEVEN               7                4                 0
other 7 of the 18        5                0                 1      (incl. T18, T37)
--------------------------------------------------------------
across the 18           12                4                 1
```

> **C5's addressable set within the falsifier population is 7 of 11.**
> **The ceiling is 7** — R03, T12, T31 and T40 need a string literal the corpus does not
> contain, and no exemplar supplies a value. This is pre-registered, not discovered.

**Eleven of the twelve (a)-class beliefs persist across all five configs**, so they are
properties of the model against this corpus rather than artifacts of any one context. The two
that do not persist are the specimens, T17 and T27 — both register-induced, both appearing at
C4R only.

**The distinct belief classes**, which is what sizes the exemplar corpus rather than the
question count:

1. **current-state table substituted for a history table** — T02, T21 *(and T01)*
2. **aggregate substituted for the fact table** — T11, T37 *(and T27)*
3. **wrong population drives the row set** — T08, T06
4. **a business word mapped to the wrong hierarchy level** — T20, T38
5. **a natural-language identifier used as a primary key** — T33
6. **a measure column chosen by name rather than by definition** — T26, T39, *T12's second belief*
7. **over-filtering on a population the question only described** — T17

**Seven classes cover twelve questions.** That is the exemplar corpus's size, if the corpus is
sized by belief rather than by question.
