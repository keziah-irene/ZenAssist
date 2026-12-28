# Day 13 – Manual Check of the Retrieval Metrics

**Date:** 2026-12-28  
**Script checked:** `eval/retrieval_eval.py`, which `eval/retrieval_comparison.py` also uses  
**Result:** manual and automatic numbers agree for all 5 test questions, in both retrieval versions.

**Method:** the top 4 chunks were retrieved without the evaluation script, each chunk was compared with the policy text, and the scores were worked out before the script's scores for these questions were compared. Claude did this check, and a person then confirmed it.

**Questions:** Q21, Q24 and Q26 have one right chunk. Q27 and Q28 are the only test questions with two.

## Baseline (Day 11 vector search)

Right chunks are in bold.

| ID | Rank 1 | Rank 2 | Rank 3 | Rank 4 | Hit | Precision | 1 / rank | Script | Agree |
|---|---|---|---|---|---|---|---|---|---|
| Q21 | **POL-FIN-002#2.1** | POL-FIN-002#3.2 | POL-FIN-002#3.1 | POL-FIN-001#5.1 | 1 | 1/4 = 0.25 | 1/1 = 1 | 1, 0.25, 1 | Yes |
| Q24 | **POL-IT-002#1.3** | POL-IT-002#1.1 | POL-IT-002#1.4 | POL-IT-002#1.2 | 1 | 1/4 = 0.25 | 1/1 = 1 | 1, 0.25, 1 | Yes |
| Q26 | **POL-SEC-001#3.1** | POL-SEC-001#2.1 | POL-SEC-001#3.2 | POL-IT-001#4.1 | 1 | 1/4 = 0.25 | 1/1 = 1 | 1, 0.25, 1 | Yes |
| Q27 | **POL-IT-001#4.1** | POL-SEC-001#1.1 | **POL-SEC-001#2.1** | POL-IT-001#1.1 | 1 | 2/4 = 0.50 | 1/1 = 1 | 1, 0.50, 1 | Yes |
| Q28 | **POL-FIN-001#3.1** | **POL-FIN-001#5.1** | POL-FIN-001#2.1 | POL-HR-002#3.1 | 1 | 2/4 = 0.50 | 1/1 = 1 | 1, 0.50, 1 | Yes |

## Improved (Day 12 hybrid + re-ranking)

| ID | Rank 1 | Rank 2 | Rank 3 | Rank 4 | Hit | Precision | 1 / rank | Script | Agree |
|---|---|---|---|---|---|---|---|---|---|
| Q21 | **POL-FIN-002#2.1** | POL-FIN-002#3.2 | POL-FIN-002#3.1 | POL-FIN-001#5.1 | 1 | 1/4 = 0.25 | 1/1 = 1 | 1, 0.25, 1 | Yes |
| Q24 | **POL-IT-002#1.3** | POL-IT-002#1.1 | POL-IT-002#1.4 | POL-HR-004#2.2 | 1 | 1/4 = 0.25 | 1/1 = 1 | 1, 0.25, 1 | Yes |
| Q26 | **POL-SEC-001#3.1** | POL-SEC-001#2.1 | POL-IT-001#4.1 | POL-SEC-001#3.2 | 1 | 1/4 = 0.25 | 1/1 = 1 | 1, 0.25, 1 | Yes |
| Q27 | **POL-IT-001#4.1** | **POL-SEC-001#2.1** | POL-SEC-001#1.1 | POL-IT-004#1.2 | 1 | 2/4 = 0.50 | 1/1 = 1 | 1, 0.50, 1 | Yes |
| Q28 | **POL-FIN-001#5.1** | **POL-FIN-001#3.1** | POL-FIN-001#3.2 | POL-FIN-002#3.1 | 1 | 2/4 = 0.50 | 1/1 = 1 | 1, 0.50, 1 | Yes |

## Averages over the 5 questions

The working is the same for both versions.

| Metric | Manual calculation | Manual | Script | Agree |
|---|---|---:|---:|---|
| hit@4 | (1 + 1 + 1 + 1 + 1) / 5 | 1.00 | 1.00 | Yes |
| precision@4 | (0.25 + 0.25 + 0.25 + 0.50 + 0.50) / 5 = 1.75 / 5 | 0.35 | 0.35 | Yes |
| MRR | (1 + 1 + 1 + 1 + 1) / 5 | 1.00 | 1.00 | Yes |

precision@4 is 0.31 in the full test report because that covers 8 questions: (6 × 0.25 + 2 × 0.50) / 8 = 0.3125.

## Extra check: imperfect results

The 5 test questions all have perfect hits, so they cannot show whether the script scores misses correctly. These three cases from outside the test split do. Manual scores are based on the ranks in the earlier reports.

| Case | Retriever | What was retrieved | Manual hit, precision, 1 / rank | Script | Agree |
|---|---|---|---|---|---|
| Q9 (development) | Vector | Right chunk 2nd | 1, 0.25, 0.50 | 1, 0.25, 0.50 | Yes |
| H14 (Day 12 hard) | Vector | 2 of 3 right chunks, 1st and 2nd | 0, 0.50, 1 | 0, 0.50, 1 | Yes |
| H1 (Day 12 hard) | Hybrid | Right chunk missed | 0, 0, 0 | 0, 0, 0 | Yes |

## Limits

- This checks the calculations. It does not prove that the expected clauses in `eval/golden.csv` are right; those for Q15–Q30 were written by AI and have been checked by a person.
- A question with two right chunks is a hit only if both are found. Counting either one as a hit would give the same result for these 5 questions.
