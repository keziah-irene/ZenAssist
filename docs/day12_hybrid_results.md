# Day 12 – Hybrid Retrieval Results (vector + BM25, RRF)

**Date:** 2026-12-28  
**hit@4:** 11 of 15 (73.3%); vector-only baseline 14 of 15 (93.3%)  
**Retriever:** `retrieve_chunks_hybrid()` in `app/hybrid_retrieval.py`  
**Fusion:** score(chunk) = sum over rankings of 1 / (60 + rank)  
**Embedding model:** `BAAI/bge-small-en-v1.5`  
**Questions:** `eval/day12_hard_questions.json`

**Hit:** all expected chunks are in the top 4, as in `docs/day12_baseline_results.md`. The abstention threshold is not applied.

## Summary

| Measure | Vector only | Hybrid |
|---|---|---|
| **hit@4 (all expected chunks)** | 14 of 15 (93.3%) | 11 of 15 (73.3%) |
| hit@4, synonym | 5 of 5 (100.0%) | 3 of 5 (60.0%) |
| hit@4, abbreviation | 5 of 5 (100.0%) | 5 of 5 (100.0%) |
| hit@4, multi_part | 4 of 5 (80.0%) | 3 of 5 (60.0%) |
| At least one expected chunk in the top 4 | 15 of 15 (100.0%) | 13 of 15 (86.7%) |
| Expected chunks found | 20 of 21 (95.2%) | 17 of 21 (81.0%) |
| Expected chunks ranked first | 13 of 21 (61.9%) | 9 of 21 (42.9%) |
| Day 11 answerable questions, source in the top 4 | 34 of 34 (100.0%) | 33 of 34 (97.1%) |

## Rank of each expected chunk

| ID | Question | Vector only | Hybrid | Change |
|---|---|---|---|---|
| H1 | I was in bed with flu all week. Do I have to bring a doctor's note? | POL-HR-001#2.1 (1) | POL-HR-001#2.1 (missed) | New miss |
| H2 | Is it okay to keep a present worth Rs 3,000 from a supplier? | POL-HR-003#3.1 (1) | POL-HR-003#3.1 (3) | Hit in both |
| H3 | I moonlight as a freelance designer at weekends. Must I tell the company? | POL-HR-003#2.1 (2) | POL-HR-003#2.1 (missed) | New miss |
| H4 | Can I put a program I found online on my office computer? | POL-IT-001#1.2 (1) | POL-IT-001#1.2 (1) | Hit in both |
| H5 | I disagree with my appraisal score. How long do I have to contest it? | POL-HR-005#3.1 (1) | POL-HR-005#3.1 (3) | Hit in both |
| H6 | How much PTO do I get in a year? | POL-HR-001#1.1 (1) | POL-HR-001#1.1 (1) | Hit in both |
| H7 | Is MFA compulsory for every internal application? | POL-IT-002#1.2 (1) | POL-IT-002#1.2 (4) | Hit in both |
| H8 | What is the WFH limit per week? | POL-HR-002#2.1 (1) | POL-HR-002#2.1 (1) | Hit in both |
| H9 | Do I need a PR before a PO goes out? | POL-FIN-002#1.1 (3) | POL-FIN-002#1.1 (3) | Hit in both |
| H10 | After how many wrong pwd entries does my a/c get locked? | POL-IT-002#1.4 (1) | POL-IT-002#1.4 (1) | Hit in both |
| H11 | I am flying to Chennai for a client visit. Who must approve the ticket, and what is the most I can spend on a room per night? | POL-FIN-001#2.1 (2), POL-FIN-001#3.2 (1) | POL-FIN-001#2.1 (missed), POL-FIN-001#3.2 (1) | New miss |
| H12 | I received a phishing email. Should I delete it, and how soon must I report it? | POL-SEC-001#2.2 (1), POL-SEC-001#2.1 (4) | POL-SEC-001#2.2 (1), POL-SEC-001#2.1 (3) | Hit in both |
| H13 | How long is probation, and will I be rated if I joined two months before the review? | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | Hit in both |
| H14 | We want to buy equipment for Rs 2 lakh from a supplier we have never used. How many quotes do we need, who signs it off, and what must the supplier do first? | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | Miss in both |
| H15 | Can I save Restricted files on my own phone, and who am I allowed to share them with? | POL-IT-004#2.2 (1), POL-IT-003#2.2 (2) | POL-IT-004#2.2 (1), POL-IT-003#2.2 (3) | Hit in both |

## Chunks retrieved by the hybrid retriever

Best first. v = rank in vector search, b = rank in BM25, b- = shares no word with the question.

| ID | Retrieved |
|---|---|
| H1 | POL-HR-002#2.1 (v7, b2), POL-FIN-002#1.1 (v10, b6), POL-HR-002#2.2 (v19, b7), POL-IT-002#1.2 (v26, b4) |
| H2 | POL-FIN-002#3.1 (v4, b2), POL-FIN-002#3.2 (v3, b3), POL-HR-003#3.1 (v1, b6), POL-FIN-002#2.1 (v2, b5) |
| H3 | POL-IT-001#1.1 (v11, b2), POL-IT-004#3.1 (v21, b1), POL-IT-001#4.1 (v15, b11), POL-IT-004#1.1 (v18, b10) |
| H4 | POL-IT-001#1.2 (v1, b-), POL-IT-001#1.1 (v2, b-), POL-IT-001#2.1 (v3, b-), POL-HR-002#2.1 (v4, b-) |
| H5 | POL-IT-002#1.1 (v27, b1), POL-IT-003#3.1 (v33, b2), POL-HR-005#3.1 (v1, b-), POL-HR-005#2.2 (v2, b-) |
| H6 | POL-HR-001#1.1 (v1, b3), POL-HR-001#2.1 (v2, b4), POL-HR-001#1.2 (v4, b2), POL-HR-005#1.1 (v13, b1) |
| H7 | POL-IT-003#1.2 (v11, b2), POL-IT-002#1.3 (v16, b1), POL-IT-003#1.1 (v18, b3), POL-IT-002#1.2 (v1, b-) |
| H8 | POL-HR-002#2.1 (v1, b2), POL-FIN-001#3.2 (v2, b1), POL-HR-001#1.1 (v3, b3), POL-HR-001#2.1 (v6, b6) |
| H9 | POL-HR-004#1.1 (v2, b3), POL-FIN-002#4.1 (v1, b5), POL-FIN-002#1.1 (v3, b6), POL-FIN-001#2.1 (v6, b4) |
| H10 | POL-IT-002#1.4 (v1, b1), POL-IT-004#1.1 (v53, b2), POL-IT-001#4.1 (v2, b-), POL-IT-002#1.3 (v3, b-) |
| H11 | POL-FIN-001#3.2 (v1, b1), POL-HR-002#2.1 (v20, b3), POL-HR-001#1.1 (v47, b2), POL-HR-001#2.1 (v56, b4) |
| H12 | POL-SEC-001#2.2 (v1, b2), POL-SEC-001#1.1 (v2, b1), POL-SEC-001#2.1 (v4, b5), POL-IT-001#1.1 (v30, b4) |
| H13 | POL-HR-005#2.2 (v1, b1), POL-HR-004#3.1 (v2, b2), POL-HR-005#2.1 (v6, b3), POL-HR-005#1.2 (v4, b6) |
| H14 | POL-FIN-002#2.1 (v1, b5), POL-FIN-002#3.2 (v2, b8), POL-FIN-002#3.1 (v6, b7), POL-HR-003#3.1 (v4, b10) |
| H15 | POL-IT-004#2.2 (v1, b3), POL-IT-001#2.1 (v3, b1), POL-IT-003#2.2 (v2, b6), POL-IT-003#2.1 (v4, b4) |

## Limits

- The hard questions deliberately avoid the policies' wording, which is the weakest case for keyword search. Exact terms such as policy IDs are not tested.
- With 15 questions, one question changes hit@4 by 6.7%.
