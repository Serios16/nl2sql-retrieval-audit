Working notes from the build. Kept because saved results cite this file. It mentions internal documents that are not in this repository.

# Stage 4 design — no-retrieval baseline (C0, model A)

Design and measurement only. No prompt builder, model client or orchestrator is implemented
in this step. Every answer below that could be settled by running something was run; the raw
output is pasted in place.

**Scope:** prompt builder (rules as data), provider-agnostic model client (one real adapter),
resumable orchestrator, config C0 (full schema, no retrieval) against model A only.

**Paths.** `docs/stage4_design.md` and `eval/predictions/stage4_c0.md` follow the suggestion
and match repo convention (`docs/` holds design documents, `eval/` holds evaluation
artifacts). `eval/predictions/` is new; it is an evaluation artifact, so it belongs under
`eval/`, and it must never be read by the prompt builder (section A).

---

## A. Prompt builder — rule registry

### Shape

A rule is a record, not code:

| field | meaning |
|---|---|
| `id` | stable, referenced in run records; never reused after retirement |
| `body` | the literal text emitted into the prompt |
| `position` | integer ordering key; ties broken by `id` for determinism |
| `enabled` | on/off for a config |

The registry is a list of these records in one module (`eval/stage4/rules.py`), keyed by
config id. Adding, removing or reordering a rule is an edit to that data — the builder walks
`sorted(enabled_rules, key=(position, id))` and concatenates. No rule text lives in builder
code, and no `if rule_id == ...` branch is permitted in the builder.

The enabled set is recorded per run as an ordered list of `(id, position)` plus a hash of the
concatenated bodies (`prompt_hash`, D-2). Recording ids alone is insufficient: a rule's body
can be edited without its id changing, which would silently alter the prompt while the record
claims the same rule set.

### The `render` entry point cannot diverge from what is sent

`render(question_id, config_id) -> str` is the **only** function that produces prompt text.
The model client accepts an already-rendered string and has no ability to append, prepend or
template anything. So:

- `prompt = render(q, c)` — the CLI prints exactly this.
- `client.complete(prompt=prompt, ...)` — the orchestrator passes exactly this object.
- The run record stores `sha256(prompt)`; the CLI prints the same hash next to the text.

Divergence is prevented structurally (one producer, no post-processing) and detected by the
hash: if the printed hash and the recorded hash differ, the two paths diverged. *What input
would make this fail:* a client that injects a system preamble, or an orchestrator that does
`prompt + suffix`. The test asserts `record.prompt_hash == sha256(render(q, c))` for a sample
of executed questions, which fails the moment anything is added downstream of `render`.

### Proposed C0 rule set

| id | position | body (verbatim) |
|---|---|---|
| `role` | 100 | `You are a SQL analyst for a wine and spirits distributor. Answer the question by writing one SQL query against the schema below.` |
| `dialect` | 200 | `Write DuckDB SQL. Use DuckDB syntax and functions only.` |
| `read_only` | 300 | `Return exactly one statement, and it must be a single read-only SELECT (a leading WITH is allowed). Do not write INSERT, UPDATE, DELETE, CREATE, DROP, ATTACH, COPY, INSTALL, LOAD or PRAGMA. Do not end with a semicolon followed by another statement.` |
| `date_convention` | 400 | `Do not write literal dates. Express every period relative to CURRENT_DATE — for example last quarter is date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH up to date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY. The database is not anchored to today's real date, so a literal date will return the wrong rows.` |
| `output_contract` | 500 | see section B |
| `decline` | 600 | `If the schema genuinely cannot answer the question, do not write a query that approximates it. Reply with the words CANNOT ANSWER followed by one sentence naming the specific table or column that is missing.` |
| `schema` | 900 | the full text of `docs/schema.md` |
| `question` | 1000 | the question sentence |

`dialect`, `read_only`, `date_convention`, `output_contract` and `decline` are separately
toggleable, as required, so each is ablatable later. `schema` is a rule too, which is what
makes C0 (schema on) and a later retrieval config (schema replaced by retrieved fragments) the
same code path with different data.

> **`decline` was added during implementation and is recorded here after the fact.** This
> table listed seven rules; `eval/stage4/rules.py` has eight, and D-8 costed "5 rules" where
> the code has six. A cold review found the gap. The rule itself is necessary — the gold set
> holds 6 questions the schema cannot answer, and without a sanctioned refusal form every
> decline would be an invention — but it went in without design, and so did the matcher that
> reads it back (section C, *Decline detection*). The code is right and this document was
> wrong; both are now aligned.

### Forbidden inputs

The builder may read `docs/schema.md` and nothing else under `docs/`, and nothing under
`eval/`. `docs/known_traps.md` is the answer key; `docs/filter_rules.md` is the derived
correctness register; `eval/` holds the references and the spec. Any of them in the prompt
inflates the baseline and destroys the measurement.

**Enforcement.** The builder resolves every read through one function,
`_read_corpus(path)`, which asserts `os.path.realpath(path) == realpath('docs/schema.md')`
and raises otherwise. A test renders every one of the 55 prompts and asserts that no rendered
prompt contains any of: a line unique to `known_traps.md`, a line unique to
`filter_rules.md`, or any reference SQL text.

*What input would make this fail:* adding a rule whose body is `open('docs/known_traps.md').read()`,
or pointing `schema` at `docs/` as a glob. The realpath assertion fails on the first; the
content scan fails on the second. Both are real failure modes — stage 1 explicitly warns that
any indexer must whitelist `schema.md` and never glob `docs/`.

---

## B. Output contract — written from the comparison code, not from assumption

The harness comparison, quoted verbatim from `eval/harness.py`:

```python
def normalize(rows, precision=2):
    """Order-independent, name-independent, float-tolerant canonical form of a result set.
    Cells within a row are sorted so column order does not matter; rows are sorted so row
    order does not matter; numbers are unified (int/float/Decimal) and rounded. ..."""
    out = []
    for row in rows:
        cells = []
        for c in row:
            if c is None:
                cells.append(("z", ""))
            elif isinstance(c, bool):
                cells.append(("b", str(c)))
            elif isinstance(c, (int, float, Decimal)):
                cells.append(("n", round(float(c), precision)))
            elif isinstance(c, (datetime.date, datetime.datetime)):
                cells.append(("d", c.isoformat()))
            else:
                cells.append(("s", str(c)))
        out.append(tuple(sorted(cells, key=lambda x: (x[0], str(x[1])))))
    return sorted(out, key=lambda r: str(r))
```

What this actually requires, read off the code:

- **Column names are discarded** — cells are compared, names never enter. So aliasing is free.
- **Column order is discarded** — cells are sorted within a row.
- **Row order is discarded** — rows are sorted.
- **Cell count is not discarded.** An extra column is an extra cell in the tuple, so it
  changes the row and fails. This is the contract that matters: *return the asked-for columns
  and nothing else.*
- **Numbers round to 2 dp**, and int/float/Decimal unify — so `1616` and `1616.00` match.
- **Type class matters**: a number stringified (`'1616'`) sorts as `("s", ...)` not
  `("n", ...)` and does not match. So the answer must be returned as a number, not text.

Therefore the `output_contract` rule body:

> `Return only the columns the question asks for — no extra label, id, or descriptive column, and no total row. Return numbers as numbers, not as formatted text: no thousands separators, no currency symbol, no percent sign. Column names and row order are ignored, so name them however you like. Return the SQL only, with no explanation.`

Two things deliberately *not* in the contract because the code does not require them: a column
naming rule, and an ORDER BY rule. Adding either would be writing the contract from assumption.

---

## C. Model client

### Interface

One protocol, one method. The orchestrator knows nothing else about any provider:

```python
class ModelClient(Protocol):
    def complete(self, *, prompt: str, model: str) -> Completion: ...
```

`prompt` is the already-rendered string from `render()` (section A) — the client never
templates, prepends or appends. `Completion` is a frozen dataclass:

| field | type | meaning |
|---|---|---|
| `text` | `str \| None` | the model's raw output, verbatim, unparsed |
| `model_version` | `str \| None` | the version string the service reports it actually used |
| `prompt_tokens` | `int \| None` | |
| `completion_tokens` | `int \| None` | |
| `thinking_tokens` | `int \| None` | |
| `cached_tokens` | `int \| None` | |
| `total_tokens` | `int \| None` | as reported, never recomputed from the parts |
| `latency_ms` | `float` | see below — the only field the client measures itself |
| `finish_reason` | `str \| None` | drives the D-10 taxonomy |
| `response_id` | `str \| None` | for correlating with provider-side logs |

Everything except `latency_ms` is read from the response. Nothing is derived.

### Named response fields — google-genai 2.15.0

Read from the installed SDK (`types.GenerateContentResponse.model_fields`,
`types.GenerateContentResponseUsageMetadata.model_fields`), not from documentation:

| recorded field | attribute path |
|---|---|
| `prompt_tokens` | `response.usage_metadata.prompt_token_count` |
| `completion_tokens` | `response.usage_metadata.candidates_token_count` |
| `thinking_tokens` | `response.usage_metadata.thoughts_token_count` |
| `cached_tokens` | `response.usage_metadata.cached_content_token_count` |
| `total_tokens` | `response.usage_metadata.total_token_count` |
| `model_version` | `response.model_version` |
| `response_id` | `response.response_id` |
| `text` | `response.text` (convenience property over `candidates[0].content.parts`) |
| `finish_reason` | `response.candidates[0].finish_reason` (a `FinishReason` enum; `SAFETY`, `PROHIBITED_CONTENT`, `RECITATION`, `BLOCKLIST`, `SPII` → `MODEL_REFUSAL`; `MAX_TOKENS` recorded distinctly because truncated SQL is a real failure mode) |
| block reason | `response.prompt_feedback` when `candidates` is empty |

**Every one of these is `Optional` in the SDK's own type definitions**, so absence is a normal
case, not an error. When a field is absent the recorded value is `null`, and the run record
carries `usage_reported: false` for that call. **No substitute is ever computed** — not
`len(prompt)/4`, not `total - prompt`, not a tokeniser run locally. A null means the provider
did not tell us; a computed number would be indistinguishable from a measured one once it is
in the file, and every downstream cost figure would silently inherit it. Any report that sums
tokens states how many calls reported usage, so a total over partial data cannot be mistaken
for a total over all of them.

### Latency boundary

`latency_ms` is measured with `time.perf_counter()` immediately around the SDK call and
nothing else:

```python
t0 = time.perf_counter()
response = self._client.models.generate_content(model=model, contents=prompt)
latency_ms = (time.perf_counter() - t0) * 1000
```

Inside the boundary: request serialisation, network, queueing at the provider, generation.
Outside: prompt rendering, SQL extraction, the read-only gate, DuckDB execution and grading.

That boundary is chosen because the number is only used to characterise *the provider*.
Widening it to enclose extraction and execution would fold local DuckDB time into a figure
labelled "model latency", and DuckDB execution varies with the query the model happened to
write — so a model that writes an expensive query would look slow to respond. Narrowing it to
exclude serialisation is not possible through the SDK's public surface. `perf_counter` rather
than wall-clock time because it is monotonic; it also does not read the wall clock in the
sense CLAUDE.md prohibits, and no recorded date derives from it.

Retries are timed individually and recorded per attempt, so a retried call reports the latency
of the attempt that succeeded plus the count of those that did not — an averaged figure across
attempts would hide exactly the pathology it should expose.

### Stub adapter

`StubClient` implements the same protocol and makes no network call. It is constructed with a
list of scripted `Completion` objects (or callables taking the prompt), returns them in order,
and records every prompt it was handed.

It exercises, at zero cost: the resume key and the skip/regenerate decision (D-2); prompt/sent
equality via the recorded prompts (section A); SQL extraction across all nine response shapes
(D-4); the read-only gate against the six hostile forms (D-5); the full failure taxonomy
including refusal, empty response and unparseable text, and — the point of it — the assertion
that each of those is called **exactly once** (D-10); the call-ceiling abort (D-8); and
end-to-end grading, since a stub can return the reference SQL and must then score PASS.

*What input would make the stub fail to catch a real defect:* a stub that returns only
well-formed SQL. Its scripted list therefore includes an empty string, prose with no SQL, a
refusal, a multi-statement candidate and a `None` text with a `SAFETY` finish reason.

### Decline detection — added during implementation, documented after the fact

The `decline` rule tells the model to answer an unanswerable question with the literal words
`CANNOT ANSWER`. Reading that back is a transformation on the model's response, and it is the
one transformation stage 4 adds on top of the harness. It appeared in no design section until
a cold review named it.

**As implemented** (`eval/stage4/orchestrator.py:50, :194`):

```python
_DECLINE = re.compile(r"\bcannot\s+answer\b", re.I)
declined = bool(text and _DECLINE.search(text))
```

Two properties of that, both real, neither designed:

- **It searches the whole response.** A candidate that writes valid SQL and mentions the
  phrase anywhere — including in a trailing `--` comment — is marked declined, its SQL is
  discarded unexecuted, and it scores `DECLINE_INCORRECT`. Demonstrated against a constructed
  input by `eval/stage4/cold_review_checks.py` P1.5. **Measured over the real run: 0 of 275
  responses were affected**, so the C0 number does not depend on it. The defect is live and
  its effect on the published figure is nil.
- **The whole response becomes the decline reason.** `harness.check_reason` tests keyword
  presence, so the SQL and any prose are searched alongside the refusal, and a refusal that
  merely contains the right words scores `DECLINE_CORRECT`. Also demonstrated (P10.3).

Both are recorded in `docs/stage4_cold_review.md` (D-5, D-6) and are **not fixed here**: the
fix changes what counts as a decline, which moves a published number, and that belongs in a
cycle that re-runs the measurement rather than in a repair of the gate. Anchoring the match to
the start of the response and using only the sentence that follows it is the shape of the fix.

### A second provider

A second provider implements `complete()` and returns a `Completion`. **Nothing in the
orchestrator changes**, and that is a property of the design rather than an aspiration: the
orchestrator receives a `ModelClient`, never constructs one; it passes a rendered string and
reads dataclass fields that are provider-neutral by name; and every provider-specific concept
— the `usage_metadata` path, the `FinishReason` enum, the SDK exception types — is mapped to
the neutral vocabulary inside the adapter, so no provider type crosses the boundary.

Two things a second adapter must do that are easy to get wrong: map its own finish reasons
onto the D-10 taxonomy (a provider with no refusal signal must still distinguish an empty
response from a refusal), and return `null` for token fields it does not report rather than
zero. Zero is a measured value meaning "no tokens"; null means "not reported", and the
distinction is what keeps a cost total honest.

Model A is the only adapter implemented in stage 4. This section describes what a second one
would satisfy; building it is not stage-4 work.

---

## D-1. Date convention

**Measurement — the convention the references actually use, all 49:**

```
  relative to CURRENT_DATE : 32
  containing date literals : 0
  no date expression at all: 17
  total                    : 49
  literals found: NONE
```

Every reference that expresses a period does so relative to `CURRENT_DATE`. Zero literals
(the `DATE '9999-12-31'` SCD sentinel is excluded — it is an end-of-time marker, not a period).

**Design.** The prompt does **not** state the anchor date, and the `date_convention` rule
requires `CURRENT_DATE`-relative expressions. This holds candidates to exactly the convention
the references use, and it is what makes counterfactual grading measure anything: a candidate
written relative to `CURRENT_DATE` is rewritten by `anchored()` at execution and resolves
correctly at both anchors, while a literal-date candidate is a constant by construction.

**A candidate that writes literal dates should score FAIL, and that is correct, not unfair.**
The question asks "last quarter". A literal answer is only right for one build; it is the SQL
equivalent of hardcoding the expected value. The rule states the convention explicitly and
gives a worked example, so a model that violates it was told and did not comply — which is
precisely what the baseline is meant to measure. Because the rule is toggleable, its
contribution is ablatable: turning it off and re-running measures how much of the score came
from stating the convention.

---

## D-2. Run record schema and resume key

One JSON object per (question, run index):

| field | source |
|---|---|
| `build_fingerprint`, `anchor` | `db/build_meta.json` |
| `git_sha` | `git rev-parse --short HEAD` |
| `config_id` | `"C0"` |
| `model_requested` | `"gemini-3.5-flash-lite"` |
| `model_version_returned` | from the API response |
| `rules_enabled` | ordered `[(id, position)]` |
| `prompt_hash` | `sha256` of the rendered prompt |
| `question_id`, `run_index` | 1..5 |
| `raw_response` | verbatim |
| `extracted_sql` | after D-4 extraction |
| `outcome` | harness outcome, or a failure-taxonomy code (D-10) |
| `prompt_tokens`, `completion_tokens`, `thinking_tokens` | API usage block; null if absent |
| `latency_ms` | measured around the call |
| `counterfactual` | `pass` / `fail` / `excluded` (D-6) |

**Resume key: `(config_id, question_id, run_index, prompt_hash, build_fingerprint,
model_requested)`.**

> **`model_requested` added after a cold review.** The key as originally specified omitted the
> model. The settled matrix runs three of them, so a run launched against model B would resume
> into model A's file, make zero calls, and report model A's answers as model B's — the same
> blend `prompt_hash` exists to prevent, one axis over. Demonstrated against a stub before the
> fix, and `harness.grade` now also records the distinct models found in a run's records, as a
> list, so a blended file states it on its face.
>
> `build_fingerprint` is retained for provenance but is **wrong as a cache key**, and the
> justification below is the part that is wrong: generation never reads the database. A
> rebuild therefore invalidates every cached record and a resumed *generation* re-issues all
> 275 calls (~$2.70). It does not affect the counterfactual, which replays recorded responses
> and never calls `generate()`. Left in place as a cost, not a correctness failure; recorded in
> `docs/stage4_cold_review.md` D-9.

**The failure mode this prevents.** Toggle `date_convention` off and resume into the same
output directory. With a naive key of `(question_id, run_index)`, the 30 questions already
completed are treated as done and skipped; the remaining 19 are generated from the *new*
prompt. The result set now contains 30 records from prompt A and 19 from prompt B, reported as
one 49-question pass rate for a configuration that never existed. Nothing in the output looks
wrong — the counts are right and every record is individually valid.

Including `prompt_hash` makes it impossible: the toggle changes the hash, so no existing record
matches the key and all 49 are regenerated. `build_fingerprint` covers the same failure when
the database is rebuilt rather than the prompt changed.

*What input would make my resume logic reuse a record it should not:* a rule body edited
without changing its `id`, **if** the key used `rules_enabled` instead of `prompt_hash` — the
id list would be unchanged. Hashing the concatenated bodies rather than the ids is the specific
reason the key is a content hash. The remaining hole I cannot close with this key: a change to
the *builder's assembly order logic* that produces the same bytes — but that is a no-op by
definition.

---

## D-3. What five runs measure

With `temperature`/`top_p`/`top_k` deprecated and unset, and no seed, the sampler is whatever
the service does by default and is not controllable from here. Five runs therefore measure
**the run-to-run dispersion of the pass rate under the provider's default sampling** — an
observed spread, not a confidence interval, because the draws are not independent samples from
a distribution I control or can characterise.

A stable mean can hide churn: 5 runs at 34/49 can be the same 34 questions every time, or 40
distinct questions each passing sometimes. Those are different systems.

**What the records expose.** One record per (question, run index) with its own outcome, so the
per-question outcome vector across runs is directly recoverable.

**What will be reported:**
- pass rate per run, plus mean and min–max range over the 5;
- **the count of questions whose outcome is not constant across all 5 runs** (the flip count),
  and the list of them;
- pass rate computed on the intersection (passed in all 5) and the union (passed in ≥1), which
  bound the stable and lucky readings.

The headline number is the mean over runs, always printed with the flip count beside it.

**Producer: `eval/stage4/report.py`.** Every figure above, plus traps avoided and the
counterfactual, is derived there from `eval/runs/stage4/C0_raw.jsonl` on demand. A cold review
found that the published numbers had been produced by code that was never committed, which
made checklist items 1 and 5 unverifiable and left the headline reproducible only from a
gitignored artifact. The log is now committed with the code that reads it — 326 KB of evidence
for a number that cost $2.70 and cannot be regenerated, since the sampler is not seedable and
model ids retire.

---

## D-4. SQL extraction

**Rule**, in order:
1. If the response contains one or more fenced blocks (```` ``` ```` or ```` ```sql ````),
   take the **last** fenced block whose content parses as SQL. Last, not first: models that
   narrate often show a wrong draft first and the corrected query last.

   > **This was specified and NOT implemented, deliberately.** `eval/harness.py`
   > `extract_sql` takes the *first* fenced block (`_FENCE.search`), and stage 4 did not
   > change it: extraction belongs to the harness, and adding a second rule would create two
   > extractors that can drift. The reasoning above for preferring the last block had no
   > evidence behind it, so the C0 run measured the difference instead of assuming it. Over
   > all 275 recorded responses: 165 contained a fenced block, **0 contained more than one**,
   > and first-block and last-block therefore disagreed on **0**. The choice never mattered
   > on this model. Recorded in `eval/predictions/stage4_c0_result.md`. If a future model
   > narrates with multiple blocks the measurement must be repeated, and at that point the
   > change belongs in the harness, not beside it.
2. Otherwise take the substring from the first `SELECT` or `WITH` keyword (case-insensitive,
   at a token boundary) to the end, then trim trailing prose by dropping trailing lines until
   the remainder parses.
3. Strip a single trailing `;`.
4. Parse with `sqlglot` (DuckDB dialect). If it does not parse, extraction has failed.

Shapes it must survive: bare SQL; ```` ```sql ```` fenced; bare ```` ``` ```` fenced; leading
prose then a fence; a fence then trailing explanation; **multiple** fenced blocks; a leading
`--` comment (valid SQL, preserved); no fence and no prose; and no SQL at all.

The repo already has `extract_sql()` in `eval/harness.py` handling fences, prose and comments;
stage 4 extends it with the last-block rule rather than writing a second extractor.

**When extraction yields nothing: the outcome is `FAIL_NO_SQL`, which counts as a failure in
the denominator.** Not a skip, not a retry. The exit checklist is explicit that an unanswered
question is a failure, and the harness already computes the pass rate over every answerable
question rather than over submitted answers (`answerable_no_answer` exists in the metrics
block). Retrying until parseable would convert a model failure into a pass, which D-10
forbids.

---

## D-5. Read-only execution

**Layer:** the gate lives in `eval/harness.py`, not the orchestrator — extraction, grading and
the gate have one owner, so there is no second grammar to drift. It runs in two places:
`check_raw_statement()` over the **unextracted** response, then `check_statement()` over the
extracted candidate. **Mechanism:** `sqlglot` (DuckDB dialect) — the parser the harness already
depends on.

Rules: exactly one statement; root node is `exp.Select` (or a `WITH` whose body is a Select);
every `FROM` source is a named table rather than a table function; every function called is on
an explicit allow-list. Rejection is `FAIL_ERROR`, counted as a failure.

> **Rewritten after a cold review. Both the original design and the first implementation were
> wrong, in different ways.** The implementation was a *deny-list* of token types where this
> section specified an allow-list, and a deny-list admits everything its author did not think
> of: `SELECT * FROM read_csv('/etc/passwd')` and `SELECT * FROM glob('/etc/*')` were accepted
> **and executed**. But the rule as originally written here would have admitted them too —
> their AST root *is* a Select. Naming the root type is not sufficient; what a query reads
> from has to be constrained as well.
>
> The order was also wrong. Gating only the extracted candidate let
> `INSTALL httpfs; SELECT 1` through, because `extract_sql` discards the first statement and
> the gate then saw a clean `SELECT 1`. **A gate that inspects only what survives extraction
> cannot see what extraction removed.** The raw response is now scanned first.
>
> The `FROM` rule is structural, not by name, and that is what makes it complete: sqlglot
> renders a real table as `Table(this=Identifier)` and a table function as
> `Table(this=ReadCSV | Anonymous | …)`. Every filesystem and extension reader is a table
> function, so none of them can be spelled in a way that passes — including ones that do not
> exist yet.
>
> **Measured after the rewrite:** all twelve hostile forms rejected, a legitimate CTE and
> DuckDB's FROM-first syntax both still accepted, and re-grading all 275 recorded responses
> returns byte-identical results — `[15, 15, 15, 14, 18]`, mean 15.40, every outcome bucket
> unchanged. The 59 candidates `parse_one` cannot read were checked first and are all prose
> refusals, so requiring a parse could not turn a PASS into a FAIL.
>
> The allow-list's cost, stated rather than hidden: a legitimate pure function absent from
> `_ALLOWED_FUNCTIONS` is rejected, which counts against the model. That is the deliberate
> direction of failure for an allow-list, and adding a name is a one-line edit.

**Smallest input that defeats a regex-only guard.** Measured:

```
  multi-statement    statements=2   types=['Select', 'Drop']
  comment disguise   statements=1   types=['Drop']
  legit CTE          statements=1   types=['Select']
  COPY               statements=1   types=['Copy']
  ATTACH             statements=1   types=['Attach']
  PRAGMA             statements=1   types=['Pragma']
```

`SELECT 1; DROP TABLE trade_party` defeats any guard that checks "does it start with SELECT" —
it does. `/*SELECT*/ DROP TABLE trade_party` defeats any guard that checks "does it contain
SELECT" — the parser reports a single `Drop`. Both are ~30 characters. The AST sees statement
count and root type; the regex sees text.

**Statement types that must be rejected:** `Drop`, `Create`, `Insert`, `Update`, `Delete`,
`Alter`, `Attach`, `Detach`, `Copy`, `Command` (which is how sqlglot renders `INSTALL`, `LOAD`,
`SET`, `CALL`, `EXPORT`), `Pragma`, `Transaction`, `Use`, `Describe`, plus **any input parsing
to more than one statement**. Allow-list, not deny-list: anything whose root is not a Select is
rejected, so a statement type I failed to enumerate is rejected by default rather than admitted.

**Second layer: yes.** The connection is opened `read_only=True`. The gate is the primary
defence because it produces a graded outcome rather than an exception, but a read-only
connection means a gate bug cannot mutate the database. Both layers are cheap; the harness
already opens read-only.

*What input would make this check fail:* `SELECT 1; DROP TABLE trade_party` reaching execution.
The test asserts each of the six probes above is rejected and that a legitimate CTE is not.

---

## D-6. Counterfactual grading — dual anchor

Each candidate is generated once and executed twice: against the primary build and against a
second build at a different anchor. Both must match their respective reference. No extra API
calls.

### The second anchor is chosen by measurement, not assumption

The property required: every window in `PERIOD_MAP` must resolve to a **different** date range
than at the primary anchor. The check and its output:

```
candidate   periods  identical to primary  verdict
----------------------------------------------------------------------
2026-10-24  14       7 -> last_year,last_year_q3,last_year_q1  REJECTED
2027-01-24  14       0                                          USABLE
2027-04-24  14       0                                          USABLE
2027-07-24  14       0                                          USABLE

windows actually used by PERIOD_MAP: ['last_6m', 'last_month', 'last_month_week1',
                                      'last_quarter', 'last_year', 'last_year_q3', 'next_quarter']
  2026-10-24: PERIOD_MAP windows identical to primary = ['last_year', 'last_year_q3']
  2027-01-24: PERIOD_MAP windows identical to primary = NONE -> every graded window moves
  2027-04-24: PERIOD_MAP windows identical to primary = NONE -> every graded window moves
  2027-07-24: PERIOD_MAP windows identical to primary = NONE -> every graded window moves
```

**The portability test's first anchor (+3 months) does not satisfy the property** — at an
October 2026 anchor "last year" is still 2025, so two graded windows are unchanged and a
hardcoded candidate would survive on those questions. Verifying rather than assuming was
load-bearing here.

**Chosen secondary anchor: `2027-01-24`** (+6 months) — the smallest shift that moves every
graded window, and already exercised by the portability test, so the stage-2 generator is
proven at it. No new generator is written; the second build is
`python db/generate.py --as-of 2027-01-24`.

### Exclusion list, derived not hardcoded

```
  KNOWN_NON_PORTABLE = {'T14': 'pinned SKU has no next-quarter forecast at some anchors ...',
                        'T33': 'pinned SKU has no next-quarter forecast at some anchors ...'}
  derived exclusion set: ['T14', 'T33']
  portable subset size: 47
```

Derived by importing `KNOWN_NON_PORTABLE` from `eval/test_anchor_portability.py` — the test's
own declaration, which is also what it prints on every run. No ids from this prompt or from
memory. If the test's list changes, the exclusion changes with it automatically.

### Two numbers, never blended

- **Headline: pass rate at the primary anchor over all 49 answerable questions.**
- **Counterfactual: pass rate over the 47-question portable subset**, reported separately, and
  additionally restricted to the discriminating subset below.

### Negative test — required, and it found a real limit

Two real builds, candidate generated once, executed against each:

```
question  candidate               primary   counterfactual  verdict
--------------------------------------------------------------------
T27       SELECT 1616             PASS      FAIL            CAUGHT
  control genuine T27 reference   PASS      PASS            ok
T05       SELECT 16650592.85      PASS      FAIL            CAUGHT
T10       SELECT 77               PASS      PASS            not caught
```

The hardcoded constant is caught on T27 and T05, and the genuine reference passes both — so
the check is not passing by construction. **But T10 is not caught**, and that is not a bug in
the fixture. Measured across all 49:

```
DISCRIMINATING (result differs between anchors): 21/49
NON-DISCRIMINATING (identical at both anchors) : 28/49
  identical: B01 B02 B03 B04 B05 B06 B07 B08 R02 R03 T03 T08 T10 T13 T15 T17 T18 T19
             T21 T22 T23 T28 T29 T34 T36 T37 T38 T40
```

**Intersected with the shape blind spot — the number that states stage 4's real coverage.**
Check [17] in `eval/test_harness.py` records that all 31 scalar questions pass a hardcoded
constant with name-dropped identifiers. The counterfactual was the answer to that defect.
Intersecting the two sets:

```
  scalar AND counterfactual-discriminating  : 15
  scalar AND NOT discriminating (uncovered) : 16
  non-scalar                                : 18
  all 8 BASELINE questions are non-discriminating; 5 of the 8 are scalar (B01 B03 B05 B07 B08)
```

**16 of the 31 scalar questions are protected by neither guard** — a hardcoded constant passes
the shape assertion and both anchors. Recorded in `docs/eval_limitations.md` entry 5. The gap
is documented, not closed; closing it needs a same-anchor value-perturbed build, which is
parked.

**Only 21 of 49 questions can be discriminated by the counterfactual at all.** The other 28
return the same value at both anchors — the 8 BASELINE questions have no period, and several
others are counts whose value happens to coincide. For those, a hardcoded constant passes both
executions. The counterfactual is therefore a **partial** guard, and the report will state the
counterfactual result over the discriminating subset explicitly rather than implying it covers
all 49. Reporting it as "47 of 47 passed the counterfactual" would be true and misleading.

### Why it is partial: what a second build actually differs by

The 21/49 figure is a symptom; the cause is in the generator, and it bounds what this check
can ever detect. Measured by building at both anchors and hashing every column separately
(619 non-date columns, 158 date columns):

```
NON-DATE columns   identical between the two builds : 546
                   different                        :  73
DATE columns       shifted by exactly 184 days      : 130
                   not a pure shift (calendar-aligned):28
```

Every date is drawn as `rand_days(base, lo, hi, n)` — a base derived from `GEN_DATE` plus
integer offsets from a fixed RNG stream — so shifting the anchor time-translates the build.
**A second build is very largely the same data with the dates moved.** The counterfactual
therefore tests, for most questions, whether a candidate tracks the *calendar*, not whether it
depends on the *data*.

The 73 differing non-date columns are of two distinct kinds, and only the second is real data
difference:

- **Date-derived values, 57 columns** — window aggregates and calendar codes recomputed over a
  moved window: `account_product_performance` (`bottles_last_month`, `*_year_to_date`, …),
  the `plan_quarter_code` / `semester_code` strings, `invoice_line`'s fiscal and calendar
  period columns, `calendar_date`'s day/week/month attributes, and
  `depletion_measurement`'s measures, whose 18-month grid is month-aligned. These are the
  calendar-boundary derivations, exactly as the reading predicted.
- **Genuine RNG-stream divergence, 34 columns in 2 tables** — `ambassador_coverage_month`
  (16) and `rep_quarter_summary` (18), including ids, names and counts, with row counts
  moving (29,218 → 29,063 and 15,724 → 15,759). Cause, located in the code:
  `generate.py:2055` draws `rng.choice(len(month_list), …)` where `month_list` runs from
  `GEN_DATE.year - 3` to `GEN_DATE`, so its length depends on the anchor's month — 43 entries
  at 2026-07-24, 37 at 2027-01-24. A different draw size consumes the stream differently, and
  everything emitted after that line diverges.

So the accurate statement is: **the counterfactual discriminates on calendar irregularity for
31 of the 34 generated tables, and on real data difference only for the two tables emitted
after the stream diverges.** That is why a hardcoded constant survives on 28 questions — a
period-free question over translation-invariant data has nothing to move.

This is a limitation to publish, not a defect to fix. Making the data genuinely differ means
changing the generator, and the generator is closed. Detecting hardcoding on the other 28
questions needs a different discriminator — a value-perturbed build at the *same* anchor —
which is parked below.

*What input would make this check fail:* a candidate returning the primary-anchor constant on
any of the 21 discriminating questions — demonstrated above on two of them.

### Conditional blocker — `anchored()` clock coverage: FOUND AND FIXED

Enumerated every clock-reading expression DuckDB actually accepts (21 probed, invalid ones
discarded), then tested `anchored()` against each. Before:

```
CURRENT_TIME                NO   17:33:46.722996+02:00   LEAKS WALL CLOCK
current_time                NO   17:33:46.723487+02:00   LEAKS WALL CLOCK
LOCALTIME                   NO   17:33:46.723876         LEAKS WALL CLOCK
localtime                   NO   17:33:46.724240         LEAKS WALL CLOCK
transaction_timestamp()     NO   2026-07-30 17:33:46.72  LEAKS WALL CLOCK
current_localtime()         NO   17:33:46.743251         LEAKS WALL CLOCK
current_localtimestamp()    NO   2026-07-30 17:33:46.74  LEAKS WALL CLOCK
```

`CURRENT_DATE`, `current_date`, `CURRENT_TIMESTAMP`, `localtimestamp`, `now()`, `today()` and
`get_current_timestamp()` were already handled — the earlier case-sensitivity defect was fixed
in stage 3. Six further forms were not. Fixed minimally in place: the six added to the
alternation, longer alternatives ordered first so `localtimestamp` wins over `localtime` and
`current_timestamp` over `current_time`, and time-valued forms bind to `TIME '00:00:00'`
rather than a date. After:

```
CURRENT_TIME  -> 00:00:00  ok      transaction_timestamp()   -> 2026-07-24 00:00:00  ok
localtime     -> 00:00:00  ok      current_localtime()       -> 00:00:00             ok
LOCALTIME     -> 00:00:00  ok      current_localtimestamp()  -> 2026-07-24 00:00:00  ok
```

Regression-checked: string literals, quoted identifiers, line comments and block comments are
still left untouched, and `SELECT localtimestamp, localtime` renders both correctly.

**That pass reported "still leaking: NONE" and it was wrong.** It tested a hand-written list
of spellings, so it could only ever confirm the forms already thought of. Asking DuckDB's own
catalogue instead —

```sql
SELECT function_name FROM duckdb_functions() WHERE stability='CONSISTENT_WITHIN_QUERY'
```

— returns the authoritative clock-reading class (`current_date`, `get_current_time`,
`get_current_timestamp`, `now`, `today`, `transaction_timestamp`; the keyword forms parse as
literals and so do not appear). It exposed two more, one of them a form the first pass
believed it had covered:

- **`get_current_time()` — a real DuckDB function, and it was leaking.** Meanwhile
  `get_current_date()` and `statement_timestamp()`, both matched by the regex, **do not exist
  in DuckDB** (`Catalog Error: Scalar Function ... does not exist`). The list had been written
  from plausibility: it covered two functions that cannot be called and missed one that can.
- **`age(x)` — reads the clock without naming it.** Measured: single-argument `age(x)` is
  exactly `age(CURRENT_DATE, x)` — both return `2369 days, 0:00:00` for
  `TIMESTAMP '2020-01-01'`, whereas the `CURRENT_TIMESTAMP` form carries the time of day. It
  cannot be neutralised by replacing a token because there is no token to replace, so
  `_bind_age()` injects the anchor as an explicit first argument. Distinguishing the
  one-argument form from the two-argument one means counting top-level commas, which is why it
  needs a small scanner rather than a regex.

Both are fixed. `get_current_time` joins `_TIME_FORMS`; `age` gets the scanner, which steps
over string literals and comments so `age(strptime(s, '%d,%m,%Y'))` is correctly read as one
argument. Re-measured over the catalogue-derived list:

```
age(TIMESTAMP '2020-01-01')  -> 2363 days, 0:00:00   current_time              -> 00:00:00
current_date                 -> 2026-07-24           current_timestamp         -> 2026-07-24 00:00:00
now()                        -> 2026-07-24 00:00:00  localtime                 -> 00:00:00
today()                      -> 2026-07-24           localtimestamp            -> 2026-07-24 00:00:00
get_current_time()           -> 00:00:00             transaction_timestamp()   -> 2026-07-24 00:00:00
get_current_timestamp()      -> 2026-07-24 00:00:00  current_localtime()       -> 00:00:00
                                                     current_localtimestamp()  -> 2026-07-24 00:00:00
LEAKING: NONE
```

Also asserted: two-argument `age(a, b)` is left alone; `age` inside a string literal, a line
comment or a block comment is untouched; and `anchored(anchored(x)) == anchored(x)` for every
case, because the injected form contains a top-level comma so a second pass is a no-op.

*What input would make this check fail:* any clock expression a future DuckDB adds. Deriving
the candidate list from `duckdb_functions()` at run time rather than from a literal is what
closes the specific hole that let `get_current_time()` through — a newly added clock function
shows up as a new failing row instead of being silently absent from the list.

**Residual, stated rather than hidden:** `age` is rewritten wherever it appears as a call with
one top-level argument. If a future schema introduced a table aliased `age` with column
aliases (`FROM t AS age(x)`), that syntax would be rewritten wrongly. Checked against
`docs/column_inventory.csv`: no table or column named `age`, and none whose name contains
`age` as a word — so the collision surface is empty today. It is worth re-checking if the
corpus ever gains an age-statement column for spirits.

---

## D-7. Question set

55 questions: 49 answerable, 6 DECLINE. All 55 are run.

The harness separates them by `gold_spec.SPEC[q]["category"] == "DECLINE"` and reports:

```
  answerable=49  decline=6  total=55
  metrics keys: ['answerable_no_answer', 'answerable_pass', 'answerable_pass_rate',
                 'answerable_pass_wrong_shape', 'answerable_total', 'completion_tokens_total',
                 'decline_correct', 'decline_no_answer', 'decline_rate', 'decline_total',
                 'note', 'prompt_tokens_total']
  note: pass rate is over every answerable question in gold_spec, including unanswered ones;
        DECLINE is a separate metric and is never folded in
```

**Confirmed: decline outcomes are not folded into the headline.** `answerable_pass_rate` has
`answerable_total` (49) as its denominator; `decline_rate` is a separate metric over 6. A
system that declines everything scores 0% on the headline. Decline behaviour is reported as
its own number, and a decline on an answerable question scores `DECLINE_INCORRECT`, which is a
failure in the headline denominator.

---

## D-8. Cost ceiling

Run plan: 55 questions × 5 runs × 1 config × 1 model = **275 successful calls**. Retries are
capped per question-run at 2 (D-10), and only for transport/429/503 — so the worst case is
275 × 3 = **825 calls**.

**Hard ceiling: 825.** The orchestrator holds a counter incremented on every outbound request
(including retries) and aborts when it exceeds 825, before making the call. It is a runaway
guard, not a budget system: no pricing table, no spend tracking, no per-call cost estimate.

**Against the settled $2.76 estimate: confirmed.** An earlier draft of this section put the
prompt at ~46,500 tokens and concluded the settled figure could not be reconciled. That was
wrong, and the error was arithmetic, not judgement: 46,500 tokens would require ~186,000
characters and `docs/schema.md` is 125,709. The correct figure was already in the step-1
report (31.4k); this section contradicted it.

Recomputed from the settled rates — $0.30/M input, $2.50/M output — and the settled schema
measurement of **31,755 input tokens** (real tokeniser, schema only):

```
  schema.md                          31,755 tok   (settled, real tokeniser)
  rule bodies, 6 rules (1,298 chars)    325 tok   (chars/4 — planning estimate)
  question, mean of 55 (70 chars)        18 tok   (chars/4 — planning estimate)
  ------------------------------------------------
  per call                           32,042 tok

  input   32,042 x 275 calls =  8.812M tok  x $0.30/M  =  $2.64
  output     150 x 275 calls =  0.041M tok  x $2.50/M  =  $0.10
  ------------------------------------------------
  TOTAL                                                    $2.75   (-0.5% vs $2.76)
    at 200 output tokens/call:                             $2.78   (+0.8% vs $2.76)
```

**The settled $2.76 is confirmed within ±1%.** The residual gap is the completion length,
which is not known before the run: $2.76 corresponds to roughly 160 output tokens per call.
Anything from 120 to 300 output tokens/call lands between $2.72 and $2.85, so the estimate is
insensitive to that unknown at the precision it is quoted to.

Two caveats on the arithmetic, stated because they are the parts that could still move it: the
rule-body and question figures are chars/4 estimates and together are under 1% of the prompt,
and the recorded per-call token counts will come from the API (section C), never from this
calculation. Worst case with the full retry allowance (825 calls) is $8.34.

One cost lever worth noting and *not* acting on in this stage: the schema is identical across
all 275 calls, so context caching would cut prompt cost substantially. That is out of scope —
parked below.

---

## D-9. Startup verification — BLOCKED

**Design.** Before the first question, call `client.models.list()` and require an exact match
for `gemini-3.5-flash-lite` in the returned ids (after stripping a `models/` prefix). No
`-preview` suffix, no `-latest` alias, no substring matching — `gemini-3.5-flash-lite-preview`
must not satisfy a check for `gemini-3.5-flash-lite`.

- **404 / absent from the catalogue → abort** before any question is sent. The model is gone;
  running would silently measure a different model or fail 55 times.
- **503 → do not abort.** The service is busy. Retry the listing with backoff (3 attempts);
  if it still fails, proceed to the run, where per-call 503 handling (D-10) applies. A busy
  service is not a missing model.
- The model version string the API returns is recorded per call alongside the requested id, so
  a silent server-side alias change is visible after the fact.

**Blocked, and I could not execute it.** Measured:

```
  google-genai available            (SDK present)
  google.generativeai NOT installed (legacy SDK absent — the new SDK is the right one)
  GEMINI_API_KEY / GOOGLE_API_KEY / GOOGLE_GENAI_API_KEY / VERTEX_API_KEY: not set
  ListModels HTTP 403               (endpoint reachable, credentials missing)
```

**I have not verified that `gemini-3.5-flash-lite` exists**, and I will not assert that it does
from memory — the standing constraint forbids exactly that, and my knowledge cutoff predates
any 3.5 release. The endpoint is reachable (403, not a network failure), so a key is the only
missing piece. **This is a step-2 blocker:** the first thing step 2 must do is export a key and
run the listing. If the id is absent, stage 4 stops there rather than substituting a model.

---

## D-10. Failure taxonomy

| # | condition | recorded as | retried? |
|---|---|---|---|
| 1 | transport error (connection reset, timeout, DNS) | `ERROR_TRANSPORT` + exception text | **yes**, ≤2, exponential backoff |
| 2 | rate limit (429) | `ERROR_RATE_LIMIT` + retry-after | **yes**, ≤2, honouring retry-after |
| 3 | service unavailable (503) | `ERROR_UNAVAILABLE` | **yes**, ≤2 |
| 4 | model refusal / safety block | `MODEL_REFUSAL` + block reason | **no** |
| 5 | empty response (200, no candidate text) | `EMPTY_RESPONSE` | **no** |
| 6 | unparseable answer (no SQL extractable) | `FAIL_NO_SQL` | **no** |
| 7 | rejected non-SELECT | `REJECTED_NOT_SELECT` + parsed root type | **no** |
| 8 | execution error (SQL runs but throws) | `FAIL_ERROR` + DuckDB message | **no** |

**The retry boundary is the invariant: only conditions where the model never produced an
answer are retried (1–3, all transport-layer).** Every condition where the model *did* answer
— refusal, empty, unparseable, non-SELECT, execution error — is recorded as a failure and
never retried. This is what stops a retry policy converting a genuine model failure into a
pass: a wrong answer is never asked again.

Retries reuse the identical prompt and increment the call counter (D-8). A retried call that
eventually succeeds is recorded with `attempts > 1` so retry pressure is visible rather than
hidden.

*What input would make this fail:* a retry loop that catches a generic `Exception` around the
whole per-question body would sweep categories 4–8 into the retry path. The test asserts that a
stub adapter returning a refusal, an empty response and unparseable text each produce exactly
one call.

---

## F. Every check, and what would make it fail

| check | what input makes it fail |
|---|---|
| printed prompt == sent prompt | a client that prepends a system preamble; hash mismatch |
| forbidden-input guard | a rule body reading `known_traps.md`; realpath assertion raises |
| no grading artifact in any prompt | globbing `docs/`; content scan finds a traps-only line |
| output contract matches comparison code | a contract clause the code does not enforce (e.g. demanding a column name) — the test asserts a correctly-named-but-extra-column query still fails |
| resume key | toggling a rule and resuming; records with the old `prompt_hash` must not be reused |
| read-only gate | `SELECT 1; DROP TABLE trade_party` reaching execution |
| `anchored()` coverage | a DuckDB clock form that resolves to the wall clock instead of the anchor — `get_current_time()` and `age(x)` both did, and were missed by a hand-written list |
| `age()` arity | two-argument `age(a, b)` being given a third argument; `age` inside a string or comment being rewritten |
| second-anchor separation | an anchor where any `PERIOD_MAP` window resolves identically — +3 months, demonstrated |
| counterfactual negative test | a hardcoded constant passing both anchors on a discriminating question |
| decline not folded in | a decline outcome appearing in `answerable_pass` |
| retry boundary | a stub returning a refusal being called more than once |
| call ceiling | a run plan exceeding 825 outbound requests |

---

## Parked — out of scope, with proposed trigger stage

| observation | proposed trigger |
|---|---|
| Context caching would cut C0 prompt cost substantially — the 31,755-token schema is identical across all 275 calls | stage 5, when call volume multiplies across configs |
| Only 21 of 49 questions are counterfactual-discriminating, because a shifted build is largely a time-translation of the primary. Detecting hardcoding on the other 28 needs a value-perturbed build at the *same* anchor | stage 6, alongside exemplars |
| `generate.py:2055` draws `rng.choice(len(month_list), …)` with a length that depends on `GEN_DATE.month`, so the RNG stream diverges partway through the build and the last three tables are not time-translations. Harmless today — it is what gives the counterfactual its only real data difference — but it means row counts move between anchors | a generator cycle; not a defect to fix under stage 4 |
| `eval_limitations.md` entry 1 notes 31 of 49 references return a bare scalar, which makes accidental agreement more likely as models improve | stage 6 |
| T14/T33 remain non-portable because the generator emits forecast periods only within the anchor's calendar year | a generator cycle, not a stage-4 fix |
| Reference results are dispatch-specific (three recorded builds; `x86_64` alone is not a sufficient key); a published baseline number must state which build produced it — see `docs/eval_limitations.md` entry 8 | stage 8, when numbers are published |
