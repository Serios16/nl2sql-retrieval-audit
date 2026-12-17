# Build notes: the fingerprint and the processor

These notes record how the differences between processors were investigated, and how the recorded fingerprints changed over time. What the build does and how to check it is in [README.md](README.md). The values `verify.py` compares against are in `reference_build.json`, and nowhere else.

## One fingerprint per processor type

The build is deterministic for a given set of pinned versions and a given set of numpy low-level routines. It is not deterministic per architecture, and not per machine.

numpy picks different SIMD routines depending on the instruction sets the processor offers. The generator uses them indirectly, through the random draws (`rng.poisson`, `rng.normal`). A difference in the last bit of one draw changes a row count, and every row generated after it shifts.

`reference_build.json` therefore records one fingerprint per pair of architecture and numpy dispatch: `aarch64` with `ASIMD`, `x86_64` with `AVX2`, and `x86_64` with `AVX512F`. `verify.py` takes the entry that matches the running machine on both. If none is recorded for that pair it fails and prints the entry to add. It never accepts a value because another processor type produced it.

**x86-64 alone is not a sufficient key, and that was measured.** The x86-64 build produced two different fingerprints over 23 runs of the automated build: one on 18 runs and the other on 5. In the five runs that also recorded numpy's dispatch, the fingerprint followed whether numpy had found AVX-512, without exception. Two of those runs were on the same processor model, with the same kernel and the same numpy, and dispatched differently.

## What was ruled out

Each of these was measured, not assumed.

- **Tie-breaking under parallel execution.** All 40 fingerprint queries order by a unique key: no table has duplicates in the ordering column. The fingerprint is identical with 1, 2, 4, 8 and 16 threads.
- **Float storage.** The database has no DOUBLE, FLOAT or REAL column. Every measure is a fixed-scale DECIMAL, rounded before insert.
- **Explicit math-library calls in the generator.** `np.power` and `**` were removed from the data path, and weighted selection uses integer arithmetic only.

The remaining difference is inside numpy's own routines. The goal of one fingerprint for every processor was not reached, and the search stopped there on purpose.

## What the builds share

The three builds differ in exact row content. All three pass the 86 data checks. The published results were computed on the ARM build, and the grading reports refuse a log that was graded against another build unless told otherwise.

## History of the recorded values

All three values changed on 2026-08-02, when `product_sku.delisted_date` was tied to `is_active` to match the schema document ("Null while active"). A column-by-column comparison of all 784 columns before and after showed that column moving and no other, because the sequence of random draws was left untouched.

The values before that change were `28da15637304c7b63e0b8e410baa787b` on ARM, and `832d0d7c706c59f3913a4599382f4f3f` and `1669f0cd676b3dbaab103cd3176468ad` on x86-64: the same two-way split as now, recorded at the time as if the second were the only one. One saved log of the first run, `runs/generation/C0_raw.jsonl`, was generated against that earlier ARM build.

## The versions the fingerprints are valid at

numpy's random stream, DuckDB's storage and SQL behaviour, and pandas' grouping order all decide what is generated. Another release gives another fingerprint, and that is not a regression.

| | Version |
|---|---|
| Python | 3.10.12 |
| duckdb | 1.5.5 |
| numpy | 2.2.6 |
| pandas | 2.3.3 |
| sqlglot | 30.13.0 |

`sqlglot` doesn't affect the data. It parses the answers' SQL for the grader, and it is pinned for the same reason: its syntax tree changes between releases.

## The database file is not byte-identical

The data is identical from one build to the next at the same date and seed, which the fingerprint shows. The bytes of the `.duckdb` file are not: DuckDB samples row groups to choose a compression per column, and that choice is not reproducible, so file size and block layout vary slightly. This is why determinism is checked on the data and not by hashing the file.
