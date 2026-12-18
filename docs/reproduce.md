# Reproduce it

No API key is needed. Everything here re-grades the saved model answers in `runs/`; no model is called.

You need a git clone of this repository (not a zip download), Python 3.10, and the pinned versions in two files: `requirements.txt` for the database and the grader, and `requirements-stage5.txt` for retrieval. The second file's name is historical.

Create your virtual environment **outside** the clone. The full check starts with a command that deletes every ignored file inside it.

```bash
pip install -r requirements.txt                               # the database and the grader
pip install -r requirements-stage5.txt -c requirements.txt    # retrieval, for the full check
```

## Quick check, about a minute

```bash
python3 warehouse/build.py --as-of 2026-07-24    # build the database (~25 s)
python3 warehouse/verify.py                       # 86 data checks and the fingerprint
```

`verify.py` compares the data fingerprint with the one recorded for your processor type: ARM (aarch64), or x86-64 with AVX2 or AVX-512. On any other processor the 86 checks still run, and the fingerprint step fails and prints the value to record. The automated build on GitHub runs this check on x86-64.

## Full check, about 25 minutes

```bash
git clean -fdX                                                  # removes every generated file, including the database
python3 freeze/tools/acceptance.py --scratch /tmp/acceptance
```

- **It refuses to start if generated files are present,** which is why it begins with `git clean`. That command deletes every file git ignores, not only generated ones: a `.venv/` folder or a `.env` file inside the clone is deleted too.
- **It builds the database itself.**
- **It runs offline,** so three things must be downloaded once beforehand: the two retrieval models, and the encoding `tiktoken` uses to count tokens.

```bash
hf download sentence-transformers/all-MiniLM-L6-v2 && hf download cross-encoder/ms-marco-MiniLM-L-6-v2
python3 -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"
```

The full check compares outputs byte for byte. It has been verified on ARM Linux only.

## What the full check reports

It puts each of the 10,312 saved values in one column:

| Column | Published run | Meaning |
|---|---|---|
| proven | 9,153 | recomputed and identical |
| masked | 15 | dates and timings, which can never match |
| unproven | 1,120 | can't be recomputed from this repository; each is listed with the reason |
| declared | 24 | differs because of a fix made after the results were saved; each is listed |
| mismatch | 0 | differs with no declared reason |

The published run was a **clean-room run**: a separate system user, with no access to the build history, cloned the repository and ran the check.

**What "unproven" covers:**
- **About 430 values** come from four analysis scripts that are not in this repository: a withdrawn explanation of why examples hurt, the test that refuted it, a self-consistency count with a known miscount, and an old review script that no longer matches the code.
- **Labels and descriptive text** that aren't results.
- **Lines printed from fixed text.** Matching them only proves the script reached that line, so they aren't counted as evidence.
- **A handful of details about the original machine,** such as its commit id.

**What "declared" covers:** corrected messages, and one token total that is printed in several places. Each change is listed in `freeze/tools/declared_changes.tsv`.

**Not part of the full check:** five generated files were added after the first run's results were saved. Each has its own test and can be regenerated from the saved answers or from the database.
- `reports/retrieval_recall.py`: retrieval coverage. It first proves that it rebuilds the saved Rerank result for all 55 questions.
- `reports/corrected_grading.py`: the first run under the corrected answer key.
- `reports/second_run_result.py`: the second run, from the answers in `runs/second_run/`.
- `reports/second_run_dry_run.py`: the rehearsal of the second run's analysis on first-run answers, made before any call.
- `warehouse/documentation_errors.py`: the table of places where the schema document contradicts the data.

`make test-additions` runs their tests. It needs the database built on ARM, the retrieval packages and the dense model on disk; of the six test files only `tests/retrieval_recall.py` runs anywhere, and it is the one the automated build runs.

Of the files added after the first run only `warehouse/reference_build.json` is frozen by hash; the two later plans in `docs/predictions/` with their addenda can't be, because the check refuses a frozen file that contains one of the new file names, so they, the corrected reference queries, the three new retrieval results and the second run's answers are protected by the git history alone.

## Fixed after the results were saved

Each fix had its own full check run. No result changed. The only changed figure is a printed token total.
1. Exact dense search instead of an approximate index.
2. The data seed became a setting; the default build is unchanged.
3. `make clean` no longer deletes the saved model answers.
4. Four scripts print in a stable order.
5. A hard-coded prompt-token total for the full schema (8,811,550) replaced by the value computed from the log (8,814,755).
6. Messages that named the wrong file corrected.
7. Internal names updated to match the file names.
8. Constants moved out of test files into the modules that use them.
9. The test that guards the list of traps now points at the folder that holds it.

## The old file names

The code was reorganised before publication: files were renamed and moved. The full check still compares against results saved before that, so `freeze/` carries a map from the old names to the new ones. The input files that results depend on are frozen: the check records a hash of each and refuses to run if one has changed. A few of them keep old names inside.
