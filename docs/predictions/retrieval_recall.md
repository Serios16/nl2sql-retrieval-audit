# Plan: retrieval recall, measured on its own

Written and committed before any of the measurements below is taken. Nothing in this file
changes after that. No model is called: every number comes from the saved manifests in
`retrieval/manifests/`, or from the retrieval code run locally (BM25, the dense embedding
model and the cross-encoder, all on CPU).

The script is `reports/retrieval_recall.py`. It writes `reports/retrieval_recall.md` and
`reports/retrieval_recall.json`. Its test is `tests/retrieval_recall.py`.

## Definitions

- **Questions:** the 49 answerable gold questions. The six decline questions have no reference
  query and are left out of every recall figure.
- **Needed tables:** the `reference_tables` recorded for each question in the saved manifests.
  They are the same in every manifest; the script checks that and stops if they differ.
- **Every needed table:** a question counts when all its needed tables are among the retrieved
  chunks.
- **Share of needed tables:** needed tables retrieved, summed over the 49 questions, divided by
  needed tables, summed over the 49 questions. Reported as a count and a percentage.
- **Tokens:** the retriever's own count. Each chunk costs its `gemini_est` (cl100k tokens times
  31755 / 28147, from `retrieval/chunks.py`), and every context starts at the fixed prompt
  overhead of 297. The median is taken over the 49 questions.

## 1a. The saved manifests

Per setup (C1, C2, C4, C4R, C5a, C5b, C5n, C6): questions with every needed table, and the
share of needed tables. Read from the manifests' `chunks` only, not from their
`reference_complete` field, and both are compared.

Expected, as counted by the project lead before this plan: C1 33, C2 36, C4 38, C4R 34,
C5a 34, C5b 38, C5n 38, C6 38; C4 retrieves 57 of 79 needed tables. If the script gives any
other number, the work stops there and is reported.

## 1b. Rerank (C4) at other budgets

C4's selection rule, unchanged:
- candidates: BM25 top 15 union dense top 15, table chunks only;
- order: the cross-encoder score over the windows of each table (maxP), as in
  `configs/rerank_cross_encoder.py`, with fusion rank and then id as tie-breaks;
- `_preamble` and `_register` keep their place when they are in the fused top 5;
- fill: in that order, hard stop at the first chunk that doesn't fit; the first chunk always
  enters.

Budgets: 6,500, 8,000, 10,000, 13,000 and 16,000, and no budget (every candidate, plus the
non-table chunks in the fused top 5).

**Gate.** At 6,500 the rebuilt selection must equal `retrieval/manifests/C4.json` for all 55
questions, entry by entry: every field the manifest records for a question (chunks, token
total, register flag, reference tables, completeness, missed tables, and the top 10 of the
BM25, dense and reranked lists). If any entry differs, the work stops before any other budget
is reported.

Reported per budget: questions with every needed table, share of needed tables, median tokens.

## 1c. Why C4 misses at 6,500

For each question that C4 at 6,500 doesn't retrieve in full, one line per missed table, with
one of three causes:
1. **not a candidate:** the table isn't in the BM25 top 15 or the dense top 15, so the
   cross-encoder never scores it;
2. **ranked below the budget cut:** it is a candidate, it is ranked after the hard stop, and it
   would not fit in the room left at the stop either;
3. **would have fitted but for a larger table above it:** it is a candidate ranked after the
   hard stop, and the room left at the stop is at least its cost. The table that caused the
   stop is named.

The table's rank in the reranked list and its cost are printed beside the cause.

## 1d. The dense model's input limit

First, printed before any variant is run: the dense model's `max_seq_length`, and how many of
the 42 chunks are longer than that in the model's own tokens (its tokenizer, special tokens
included).

**The variant, fixed here.** Only the chunk side of the dense search changes:
- A chunk that fits the limit is embedded as it is, so its embedding equals the published one.
- A longer chunk is split into windows. Each window starts with the table's header lines (the
  lines that begin `## `, `**Grain` and `**Description`), followed by consecutive body lines,
  in order, as many as fit in the limit with the header and the special tokens. A line is never
  split, and windows don't overlap. A body line that is too long on its own gets a window to
  itself, and the model truncates it.
- `_preamble` and `_register` have no table header; their header is their first line.
- A chunk's dense score is the best cosine similarity over its windows. Everything after that is
  unchanged: the question embedding, the ranking by distance with ties by id, reciprocal rank
  fusion with BM25, the union candidates, the cross-encoder and the fill.

Then 1b is repeated with this variant: the same six budgets, the same three figures. For 6,500,
the questions whose result changes against C4 are listed.

The variant lives only in `reports/retrieval_recall.py`, behind an option of that script.
`retrieval/retriever.py`, the configs and every manifest are unchanged.

## What this doesn't measure

No answer is generated or graded. A retrieved table is not a correct answer: the README's
finding is that, at C4, a question with every needed table scored what the full schema scored.
Whether that holds at a larger budget is not tested here.
