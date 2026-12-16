# Retrieval recall, measured on its own

Written by `reports/retrieval_recall.py`, following the plan in `docs/predictions/retrieval_recall.md`. No model was called: every figure comes from the saved manifests or from the retrieval code run locally. Needed tables are the `reference_tables` of the manifests; figures are over the 49 answerable questions.

## 1a. The saved manifests

| Setup | Questions with every needed table | Needed tables retrieved |
|---|---|---|
| C1 | 33 of 49 | 49 of 79 (62.0%) |
| C2 | 36 of 49 | 55 of 79 (69.6%) |
| C4 | 38 of 49 | 57 of 79 (72.2%) |
| C4R | 34 of 49 | 50 of 79 (63.3%) |
| C5a | 34 of 49 | 50 of 79 (63.3%) |
| C5b | 38 of 49 | 57 of 79 (72.2%) |
| C5n | 38 of 49 | 57 of 79 (72.2%) |
| C6 | 38 of 49 | 57 of 79 (72.2%) |

## 1b. Rerank (C4) at other budgets

Gate: at 6,500 the rebuilt selection equals `retrieval/manifests/C4.json` for 55 of 55 questions, every field.

| Budget | Questions with every needed table | Needed tables retrieved | Median tokens |
|---|---|---|---|
| 6,500 | 38 of 49 | 57 of 79 (72.2%) | 5,912 |
| 8,000 | 39 of 49 | 63 of 79 (79.7%) | 7,520 |
| 10,000 | 40 of 49 | 67 of 79 (84.8%) | 9,634 |
| 13,000 | 42 of 49 | 70 of 79 (88.6%) | 12,726 |
| 16,000 | 44 of 49 | 73 of 79 (92.4%) | 15,592 |
| no budget | 46 of 49 | 76 of 79 (96.2%) | 18,912 |

## 1c. Why C4 misses at 6,500

One line per missed table. Rank is the table's place in C4's ordered list, where any non-table chunk of the fused top 5 comes first; cost is its tokens.

The plan's three causes don't cover a missed table that is itself the table where the fill stopped: 3 lines are that case, marked below, and counted as ranked below the budget cut.

- T04 `label`: ranked below the budget cut; rank 16, cost 632, room at the stop 273, stop at `account_target_plan` (901)
- T04 `product_sku`: not a candidate; cost 743
- T04 `vintage`: ranked below the budget cut; rank 12, cost 435, room at the stop 273, stop at `account_target_plan` (901)
- T04 `visit_activity`: ranked below the budget cut; rank 7, cost 1,543, room at the stop 273, stop at `account_target_plan` (901)
- T05 `invoice_line`: ranked below the budget cut; rank 8, cost 1,605, room at the stop 309, stop at `rep_quarter_summary` (723)
- T09 `invoice_line`: ranked below the budget cut; rank 7, cost 1,605, room at the stop 1,032 (the fill stopped at this table)
- T09 `portfolio`: would have fitted but for a larger table above it; rank 20, cost 179, room at the stop 1,032, stop at `invoice_line` (1,605)
- T09 `product_sku`: would have fitted but for a larger table above it; rank 11, cost 743, room at the stop 1,032, stop at `invoice_line` (1,605)
- T11 `territory`: would have fitted but for a larger table above it; rank 7, cost 527, room at the stop 588, stop at `channel_target_plan` (1,498)
- T11 `territory_assignment_current`: not a candidate; cost 466
- T16 `order_line`: would have fitted but for a larger table above it; rank 8, cost 567, room at the stop 798, stop at `account_product_performance` (923)
- T16 `sales_order`: would have fitted but for a larger table above it; rank 14, cost 769, room at the stop 798, stop at `account_product_performance` (923)
- T20 `territory_assignment_current`: ranked below the budget cut; rank 8, cost 466, room at the stop 92, stop at `calendar_date` (778)
- T25 `invoice_line`: ranked below the budget cut; rank 4, cost 1,605, room at the stop 1,517 (the fill stopped at this table)
- T25 `label`: would have fitted but for a larger table above it; rank 5, cost 632, room at the stop 1,517, stop at `invoice_line` (1,605)
- T25 `product_sku`: would have fitted but for a larger table above it; rank 11, cost 743, room at the stop 1,517, stop at `invoice_line` (1,605)
- T25 `vintage`: would have fitted but for a larger table above it; rank 7, cost 435, room at the stop 1,517, stop at `invoice_line` (1,605)
- T31 `producer`: ranked below the budget cut; rank 7, cost 238, room at the stop 122, stop at `quarterly_target_plan` (1,670)
- T40 `party_contact_permission`: not a candidate; cost 323
- T40 `trade_party`: ranked below the budget cut; rank 7, cost 1,586, room at the stop 1,019 (the fill stopped at this table)
- R01 `trade_party`: ranked below the budget cut; rank 13, cost 1,586, room at the stop 643, stop at `calendar_date` (778)
- R03 `producer`: would have fitted but for a larger table above it; rank 18, cost 238, room at the stop 1,034, stop at `trade_party` (1,586)

## 1d. The dense model's input limit

`sentence-transformers/all-MiniLM-L6-v2` has `max_seq_length` 256. 39 of the 42 chunks are longer than that in its own tokens (special tokens included); the longest is 2,078 tokens (`_preamble`). The published dense search embeds only the start of each of those chunks.

The variant splits each of them into windows (header lines first) and scores a chunk by its best window: 213 windows in all, 0 of them still over the limit (a single long line).

## 1d. Rerank with the windowed dense variant

| Budget | Questions with every needed table | Needed tables retrieved | Median tokens |
|---|---|---|---|
| 6,500 | 37 of 49 | 53 of 79 (67.1%) | 6,003 |
| 8,000 | 38 of 49 | 62 of 79 (78.5%) | 7,400 |
| 10,000 | 41 of 49 | 68 of 79 (86.1%) | 9,638 |
| 13,000 | 42 of 49 | 71 of 79 (89.9%) | 12,601 |
| 16,000 | 44 of 49 | 74 of 79 (93.7%) | 15,458 |
| no budget | 45 of 49 | 75 of 79 (94.9%) | 19,272 |

At 6,500, against C4: 0 questions gain every needed table, and 1 loses it (T26). 15 of the 49 questions retrieve a different set of chunks: T05, T07, T08, T14, T15, T18, T20, T23, T26, T28, T34, T35, T37, T38, R01.

