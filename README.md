# Does retrieval help text-to-SQL? An audit of my own RAG pipeline

**On this benchmark, retrieval didn't improve accuracy.** It cut the prompt about 5×, and lost 9 points. The reason is measurable.

I built a natural-language-to-SQL system over a synthetic 40-table wine-distribution warehouse, with a standard retrieval pipeline:
- hybrid search: BM25 plus dense embeddings, merged by reciprocal rank fusion;
- cross-encoder reranking;
- few-shot examples and sample column values.

Then I turned it into an instrument. Each part can be switched on or off, and every answer is graded by running its SQL against the database, not by asking a model whether it looks right.

| | Pass rate, 49 questions | Prompt size per question |
|---|---|---|
| Full schema in the prompt, no retrieval | **48.6%** | ~32,000 tokens |
| Best retrieval setup (hybrid search + cross-encoder rerank) | **39.6%** | ~5,900 tokens |

I changed the wording of 22 of the 49 questions while developing the system. On the other 27, whose wording never changed, the full schema scored **51.9%**. Every retrieval setup scored between **37.0% and 47.4%**. That lead is thin: 6 answers out of 135 over the best retrieval setup, about one question. The result on all 49 questions is the solid one.

**Why it happens.** On 38 of the 49 questions, the best retrieval setup retrieved every table the correct answer reads. On those 38 it scored exactly what the full schema scored: **51.1%**. On the other 11, at least one needed table was missing, and it got **none** right. The whole gap comes from those 11 questions: it is a retrieval-recall problem, not a reasoning problem.

**Why you can trust the numbers.**
- I wrote the predictions and the stopping rules down before the measurements ran. The ones that turned out wrong are reported as wrong.
- Every answer is graded by execution. The reference SQL was rewritten from scratch by two separate AI sessions that never saw the originals, and every disagreement was traced to the side that was wrong. That didn't make the references clean: a second blind check later found three still wrong (T17, T26, T40). They are kept and reported.
- Every result is saved in one file. One script recomputes all of them from a fresh copy of the repository and compares. In the clean-room run of the published version:
  - 9,153 of the 10,312 saved values come out exactly the same, with 0 unexpected differences. 24 values differ by a declared fix, each one listed.
  - Every value it can't recompute is listed, with the reason.

---

## A way to picture it

Think of the tables as books, the prompt as a backpack of fixed size, and the model as a student who has to write the answer. Each setup is a different way of packing the backpack. The full-schema baseline skips the backpack and hands over the whole library. A retrieval miss is a book left behind, and the student can't answer from a book that isn't there.

## The setups

Each pass rate is the mean of 5 runs over the 49 answerable questions, with `gemini-3.5-flash-lite`.

| Code | Setup | What goes in the prompt | Pass rate |
|---|---|---|---|
| C0 | Full schema | The whole schema document, all 40 tables. No retrieval | **48.6%** |
| C0R | Full schema − register | The whole schema, without its ambiguity register (the section listing known pitfalls) | 51.8% ¹ |
| C1 | Top-5 | Hybrid search (BM25 + dense embeddings, reciprocal rank fusion); the top 5 tables, whole | 33.1% |
| C2 | Top-10 Narrow | The same search; the top 10 tables, with columns pruned by lexical match to the question | 34.7% |
| C3 | Linked tables | C1's tables, plus tables reached through foreign-key joins | stopped at $0 ² |
| C4 | Rerank | Up to 30 candidates from the hybrid search, rescored by a cross-encoder; whole tables until the token budget is full | **39.6%** |
| C4R | Rerank + register | C4, with the ambiguity register always included, in the same budget | 33.9% |
| C5a | Rerank + examples (squeezed) | C4, plus six few-shot examples (question and SQL), in the same budget | 33.9% |
| C5b | Rerank + examples | C4, plus the same examples, with the budget enlarged by exactly their size | 32.7% |
| C5n | Rerank + filler | The control for C5b: the same enlarged budget, filled with neutral prose about the wine trade | 35.9% |
| C6 | Rerank + values | C4, plus the actual values of each text column that has at most 12 distinct values | 38.0% |

¹ Not distinguishable from C0 with 49 questions. Treat it as a direction, not a finding.
² Two free dry runs, with no model calls. The rule, set in advance: continue only if at least 3 more questions came out with every table. The first version fixed 0 of 16; the redesign gained 1. So it stopped.

Two other models were given the full schema, one run each: a reasoning Gemini model and GLM-4.7 from another lab. They scored about the same (49–51%). GLM-4.7 also ran Rerank (C4) and Rerank + examples (C5b), one run each: 21 and 20 of 49 right, against 25 on the full schema.

## What surprised me

- **Few-shot examples most likely made it worse.** I expected examples to help the most. They were the worst addition. On the 38 questions where C4 retrieved every needed table, out of 190 attempts:
  - C4 got 97 right.
  - The same-size filler control got 88.
  - The examples got 79.

  One of my two interval methods says this is clearly worse; the other can't rule out no effect. I tested one explanation, that the model copies the examples' shape, and it failed its own control, so I withdrew it. The cause is still open.
- **Both additions that had to fit in the same token budget pushed needed tables out.** With the ambiguity register or the examples included, the questions with every needed table fell from 38 to 34.
- **Most "no difference" results are too small to call.** With 49 questions, the smallest difference I could reliably detect is about 20 points, so I report the size of each interval, not just whether it crosses zero.

## How it fits together

| Folder | What lives there |
|---|---|
| `warehouse/` | the database: generator, schema, 86 data checks |
| `core/` | the 55 gold questions |
| `grading/` | the grader, the 49 reference queries, the answer key of traps |
| `generation/` | prompt construction and model calls |
| `retrieval/` | the shared hybrid search, and the saved retrieval result of every setup |
| `configs/` | one file family per setup |
| `declined/` | Linked tables (C3), closed with its evidence |
| `reports/` | pass rates, comparisons, the held-out split, costs |
| `runs/generation/` | every saved model answer |
| `freeze/` | the saved results and the script that recomputes them |
| `tests/` | the test suite |

The one rule behind the layout: generation and grading are separate. Model answers are saved once, and every number is recomputed from those saved answers. That's what lets anyone re-check the results without calling a model.

The code was reorganised before publication: files were renamed and moved into the folders above. The full check still compares against results saved before that, so `freeze/` carries a map from the old file names to the new ones, and a few pinned documents keep old names inside.

How it works, component by component: [docs/how_it_works.md](docs/how_it_works.md).

## Reproduce it

You need a git clone of this repository (not a zip download), Python 3.10, and the pinned versions in `requirements.txt` and `requirements-stage5.txt`. Create your virtual environment outside the clone: the full check starts with a command that deletes every ignored file in it.

**Quick check, about a minute.** Build the database and verify it:

```bash
python3 warehouse/build.py --as-of 2026-07-24    # build the database (~25 s)
python3 warehouse/verify.py                       # 86 data checks + fingerprint
```

`verify.py` knows the data fingerprint for ARM (aarch64) and for x86-64 with AVX2 or AVX-512. On other CPUs it reports that no fingerprint is recorded.

**Full check, about 25 minutes.** Recompute every saved result and compare:

```bash
git clean -fdX                                                  # removes every generated file, including the database
python3 freeze/tools/acceptance.py --scratch /tmp/acceptance
```

The full check refuses to start if generated files are present, which is why it begins with `git clean`. That command deletes every file git ignores, not only generated ones: a `.venv/` or `venv/` folder and any `.env` file inside the clone are deleted too. It builds the database itself. It runs offline, so three things must be downloaded once beforehand: the two sentence-transformers models, and the `cl100k_base` encoding that `tiktoken` uses to count tokens.

```bash
hf download sentence-transformers/all-MiniLM-L6-v2 && hf download cross-encoder/ms-marco-MiniLM-L-6-v2
python3 -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"
```

It has been verified on ARM Linux only.

No API key is needed: all of this re-grades the saved answers in `runs/generation/`.

## Does it hold on a second database?

Yes, by a rule I committed before that database existed: [docs/predictions/new_seed_replication.md](docs/predictions/new_seed_replication.md).

I generated a second database from the same generator with a different seed, and re-graded every saved answer against it. No model was called again.

| | Original database | Second database |
|---|---|---|
| Full schema, 49 questions | 119/245 (48.6%) | 117/245 (47.8%) |
| Best retrieval setup (Rerank), 49 questions | 97/245 (39.6%) | 97/245 (39.6%) |
| Full schema, 27 held-out questions | 70/135 (51.9%) | 70/135 (51.9%) |
| Best retrieval setup (Rerank), 27 held-out questions | 64/135 (47.4%) | 64/135 (47.4%) |

The full schema stayed ahead of all eight retrieval setups on both question sets. Only 40 of the 3,817 saved answers changed verdict, all on three questions.

**What this does and doesn't show:**
- **It's the same generator, not independent data.** The seed is the first of 50 candidates to pass the acceptance rule. The 44 before it failed; running `freeze/tools/seed_search.py` rebuilds each seed and prints the checks it failed. In 42 of the 44, the reference queries of T14 and T33, the two questions that ask for the forecast of one named product, returned only empty values.
- **It's a re-grade, not a re-run.** The model answers are the saved ones.
- **The held-out lead is thin on both databases.** Without the three held-out questions whose wording is ambiguous, one retrieval setup comes out ahead on the second database, 61 answers to 60.
- **24 of the 40 changed verdicts are one question,** where answers differ only by repeated rows. Whether that counts as a data effect or a grading artifact is a judgement call; the ranking holds either way.
- **A fresh blind check found three reference answers wrong** (T17, T26, T40), on both databases. The figures above include them, and the ranking holds without them.
- **One deviation from the written plan:** it named an earlier blind check, and the fresh one was used.

The full result: [reports/new_seed_result.md](reports/new_seed_result.md).

## Limitations, in short

- One synthetic schema, one domain, 49 answerable questions.
- The full check is verified on ARM Linux only.
- Some reference answers rest on schema text with known errors, and a blind check found three wrong.
- The held-out lead is thin: 6 answers out of 135, about one question.
- Generation and execution use the same SQL dialect, so translating between dialects isn't tested.

The full list, with what each item affects and what is and isn't proven: [docs/limitations.md](docs/limitations.md).

## How this was built

I designed the experiment, the checks, and the rules for what counts as evidence. The code was written by AI coding sessions (Claude Code) under a builder/validator split:
- one session builds;
- a separate session, with read-only access, verifies;
- a separate user with no access to the build history re-runs the full check.

## Licence

The code and the documentation are under the MIT licence: see [LICENSE](LICENSE). The saved model answers in `runs/generation/` are outputs of third-party models, included as research data: see [runs/NOTICE.md](runs/NOTICE.md).
