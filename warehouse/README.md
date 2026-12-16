# Database build

Synthetic DuckDB warehouse for the wine & spirits distribution schema.

## Build it

```bash
python db/generate.py                 # anchor = today
python db/generate.py --as-of 2026-07-24   # anchor = a fixed date (reproducible build)
```

Builds `db/wine.duckdb` from nothing. Re-running rebuilds it from scratch — no manual
steps, no partial state. Requires `duckdb`, `numpy`, `pandas`.

`--as-of YYYY-MM-DD` overrides the generation anchor date; it defaults to `date.today()`,
so plain `python db/generate.py` is unchanged. **Every** date in the build derives from
this one anchor — nothing reads the wall clock. The build writes `db/build_meta.json`
recording the anchor, which `verify.py` reads so its anchor-relative windows (skew assertions D4/D5, not traps)
and its fingerprint check use the build date, not the clock.

## Verify it

```bash
python db/verify.py                    # runs every assertion in docs/data_design.md
python db/test_schema_matches_docs.py  # schema regression guard
```

`verify.py` prints a table (id | expected | actual | PASS/FAIL) and exits non-zero if any
assertion or the null guard fails. `test_schema_matches_docs.py` fails if the database or
either frozen doc drifts.

## Determinism

**Seed:** `SEED`, set once at the top of `db/generate.py`. All randomness comes from a
single `numpy` Generator derived from it. The reference build uses the default.

Same seed + same anchor date ⇒ **identical data**, captured by an order-stable MD5 over
every table's rows (the content fingerprint).

**Reference build** — the values `verify.py` checks against are in
[`warehouse/reference_build.json`](reference_build.json), and nowhere else: its `seed`, its
`reference_anchor`, and one `content_fingerprint` per (architecture, numpy dispatch) under
`fingerprints`. This page doesn't repeat them, so the two can't drift apart. `verify.py`
fails if that file is missing, or if its seed isn't an integer equal to the generator's
default `SEED`.

**Three fingerprints, one per (architecture, numpy dispatch).** The build is deterministic
per **(pinned versions, numpy dispatch path)** — not per architecture, and not per machine.
`numpy` dispatches different SIMD kernels for the transcendental ufuncs it uses internally
(`rng.poisson`'s `exp(-lam)`, `rng.normal`'s ziggurat), and a last-bit difference there
changes a row count, which changes everything downstream.

`x86_64` alone is **not** a sufficient key, and that is measured: the same CPU model
produced both x86 values depending on whether numpy found AVX-512. Behaviour and evidence
are in [`docs/eval_limitations.md`](../docs/eval_limitations.md) entry 8; the cause is in
[`docs/assumptions.md`](../docs/assumptions.md) A6/A6a.

The three recorded pairs are `aarch64` with `ASIMD`, `x86_64` with `AVX2` and `x86_64` with
`AVX512F`; their fingerprints are the `fingerprints` entries of
[`warehouse/reference_build.json`](reference_build.json). `verify.py`'s
`reference_fingerprint()` takes the entry for the running machine's `(architecture, dispatch)`
pair. Keep one entry per pair — a second entry for the same pair would be shadowed by the
first, because the reader takes the first match.

The builds differ in exact row content and in **nothing the evaluation depends on**. All
three pass 86/86 data assertions. Measured on the x86_64 runner (CI run for `645f7d6`,
green):

```
assertions: 86/86 passed
NULL GUARD: PASS      FINGERPRINT: PASS (x86_64)      SCHEMA MATCH: PASS
HARNESS VALIDATION: PASS — all seventeen checks        All 38 traps fire in band
ANCHOR PORTABILITY: PASS at all four shifted anchors
```

**The captured output above is historical** — `db/trap_firing_check.py`'s success line has since changed to *"…fire in direction; 27/38 also within the predicted magnitude band"* (`docs/eval_limitations.md` 20). The block is a record of a run, not amended.

Every check that grades a question passes on all three builds. The divergence is confined to
which rows numpy's SIMD kernels happen to produce, not to any property a question is graded
on.

All values moved on 2026-08-02 when `product_sku.delisted_date` was tied to `is_active` to
match `docs/schema.md:524`. The change is confined to that one column: a per-column diff of
all 784 columns across all 40 tables, before and after, shows `product_sku.delisted_date`
moving and nothing else, because the RNG draw sequence was deliberately left untouched. The
previous values were `aarch64 28da15637304c7b63e0b8e410baa787b` and, on `x86_64`,
`832d0d7c706c59f3913a4599382f4f3f` / `1669f0cd676b3dbaab103cd3176468ad` — the same
two-valued split as now, recorded at the time as if `1669f0cd…` were the only one.

`db/verify.py` recomputes the fingerprint and asserts the entry matching the running machine's
`(architecture, dispatch)` pair. If no value is recorded for that pair it fails loudly and
prints the entry to add — it never passes by default, and it never accepts a value merely
because some other dispatch produced it.

Ruled out as causes (measured, not assumed):

- **Tie-breaking under parallel execution.** All 40 hash queries order by a unique key
  (checked: zero tables have duplicates in the ordering column), and the fingerprint is
  identical at `threads` = 1, 2, 4, 8 and 16.
- **Float storage.** No DOUBLE/FLOAT/REAL column exists; every measure is fixed-scale
  DECIMAL, rounded before insert.
- **Explicit libm in this repo.** `np.power` and `**` were removed from the data path;
  weighted selection is integer-exact.

**The fingerprint is only valid at these versions.** numpy's random stream, DuckDB's
storage and SQL semantics, and pandas' groupby ordering all decide what gets generated;
a different release produces a different number that is not a regression. Pinned in
`requirements.txt`:

| | version |
|---|---|
| Python | 3.10.12 |
| duckdb | 1.5.5 |
| numpy | 2.2.6 |
| pandas | 2.3.3 |
| sqlglot | 30.13.0 |

(`sqlglot` does not affect the data — it parses candidate SQL for the harness shape
assertions — but it is pinned for the same reason: its AST changes between releases.)

`verify.py` recomputes the fingerprint directly from the database and compares it to the
recorded value. It is an independent check — verify.py does not trust anything the generator
printed about its own output. Because the data is anchor-relative, the fingerprint is
specific to the reference anchor: a build at that anchor is asserted equal; a build at any
other anchor has its recomputed fingerprint reported for information (absolute comparison
is not applicable). Reproduce the reference exactly with `python db/generate.py --as-of`
followed by the `reference_anchor` of `warehouse/reference_build.json`.

**Note on "byte-identical".** The *data* is byte-identical run to run at a given anchor (the
fingerprint proves it). The `.duckdb` *file* bytes are **not** identical: DuckDB samples row
groups to choose per-column compression, which is not reproducible, so file size and block
layout vary slightly between builds. This is a property of the DuckDB storage engine, not of
the generator. Determinism is therefore asserted and checked at the data layer, via the
fingerprint, rather than by hashing the container file.

## Dates are load-relative

Every date is anchored to `date.today()` at run time — never a hardcoded literal. The
calendar runs from ~3 years before the build to ~11 months after it, so "this quarter" and
"last month" always resolve to populated data. Build it a year from now and the
current-period questions still work; the fingerprint will differ only because the anchor
date moved.

## What's here

| File | Purpose |
|---|---|
| `schema.sql` | DuckDB DDL — 40 tables, 784 columns, **99 declared FK constraints** (a different object from `docs/schema.md`'s 103 documented join edges — see `README.md`) (STEP 1a) |
| `generate.py` | The generator — single entry point |
| `verify.py` | Runs the `docs/data_design.md` assertion contract |
| `test_schema_matches_docs.py` | Schema/doc regression guard |
| `wine.duckdb` | The built database (git-ignored) |

## Recorded model runs

**This table owns the run-log inventory.** ~~Six~~ **19** committed run logs are committed
under `eval/runs/stage4/` (`git ls-files eval/runs/ | wc -l`; matches `CLAUDE.md`'s figure) —
`.gitignore` whitelists each by name. All are kept because each is the
sole evidence for a number that was published, and none can be regenerated — the sampler is
not seedable and the model id will retire.

| file | log fingerprint | question set | headline as published | re-graded at the current build |
|---|---|---|---|---|
| `C0_raw_v3.jsonl` | `f8f97ef8…` | + measure named beside the identifier (10 questions), credit-note treatment stated (5) | **current** — 23.8/49 = 48.6% | 23.8/49 = 48.6% — unchanged |
| `C0_raw_v2.jsonl` | `f8f97ef8…` | 17 questions amended to state what identifies each row | superseded — 22.6/49 = 46.1% | 22.6/49 = 46.1% — unchanged |
| `C0_raw.jsonl` | `28da1563…` | before those amendments | superseded — 15.4/49 = 31.4% | **15.6/49 = 31.8%** — moved, see below |
| `C0_raw_v4.jsonl` | `f8f97ef8…` | v3 set, rewritten `decline` rule | evidence only — 14.4/49 = 29.4% | 14.4/49 = 29.4% — unchanged |
| `C0_slotB_gemini-3.6-flash.jsonl` | `f8f97ef8…` | v3 set, 1 run | reference point — 24/49 = 49.0% | 24/49 = 49.0% — unchanged |
| `C0_slotC_glm-4.7.jsonl` | `f8f97ef8…` | v3 set, 1 run | reference point — 25/49 = 51.0% | 25/49 = 51.0% — unchanged |

**`C0_raw.jsonl` is the one log whose fingerprint does not match the built database, and the
only one whose figure moved.** Booked: *31.4% at its build; 31.8% re-graded at the current
build, moved by D11 #4's closure — B03 run 4.* That run was B03's only failure; tying
`delisted_date` to `is_active` made its recorded SQL correct, so a record flipped to `PASS`
under a database the responses were never generated against. Nothing reported it at the time.

`eval/stage4/report.py` now refuses to grade a log whose `build_fingerprint` does not match
the built database unless `--allow-mismatch` is passed, and prints both fingerprints either
way. **The same warning applies to D11 instance 5**: closing it moves T38's reference result
and will re-grade history again.

The logs are **not comparable question-for-question**: the prompt, the question text and the
build all moved between them. `C0_raw.jsonl` is retained rather than overwritten because the
31.4% figure appears in `docs/stage4_cold_review.md` and
`eval/predictions/stage4_c0_result.md`, and a published number with no surviving evidence is
not a measurement.
