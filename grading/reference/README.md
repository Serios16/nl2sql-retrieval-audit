# Reference queries

49 files, one per answerable question in `core/gold_questions.py`. The six decline questions,
D01 to D06, have none.

- Retrieval never indexes this folder: the indexer takes `warehouse/schema.md` only. The
  retrieval code reads these queries only to record which tables each question needs, which
  doesn't change what is retrieved.
- The few-shot examples are not taken from here (`tests/examples_independence.py`).
- Periods are written over `CURRENT_DATE`, which `grading/dates.py` binds to the build's date.
- T17, T26 and T40 are wrong and kept as published; corrected versions are in
  `grading/reference_corrected/`.
