# Day 12 – Re-ranking Results

**Date:** 2026-12-28  
**hit@4:** Vector only 14 of 15 (93.3%); Hybrid 11 of 15 (73.3%); Hybrid + re-rank 13 of 15 (86.7%)  
**Pipeline:** hybrid search, top 10, re-ranker, top 4 (`retrieve_chunks_reranked()` in `app/reranking.py`)  
**Re-ranking model:** `cross-encoder/ms-marco-MiniLM-L6-v2` (local)  
**Embedding model:** `BAAI/bge-small-en-v1.5`  
**Questions:** `eval/day12_hard_questions.json`

**Hit:** all expected chunks are in the top 4, as in `docs/day12_baseline_results.md`. The abstention threshold is not applied.

## Summary

| Measure | Vector only | Hybrid | Hybrid + re-rank |
|---|---|---|---|
| **hit@4 (all expected chunks)** | 14 of 15 (93.3%) | 11 of 15 (73.3%) | 13 of 15 (86.7%) |
| hit@4, synonym | 5 of 5 (100.0%) | 3 of 5 (60.0%) | 4 of 5 (80.0%) |
| hit@4, abbreviation | 5 of 5 (100.0%) | 5 of 5 (100.0%) | 5 of 5 (100.0%) |
| hit@4, multi_part | 4 of 5 (80.0%) | 3 of 5 (60.0%) | 4 of 5 (80.0%) |
| At least one expected chunk in the top 4 | 15 of 15 (100.0%) | 13 of 15 (86.7%) | 14 of 15 (93.3%) |
| Expected chunks found | 20 of 21 (95.2%) | 17 of 21 (81.0%) | 19 of 21 (90.5%) |
| Expected chunks ranked first | 13 of 21 (61.9%) | 9 of 21 (42.9%) | 11 of 21 (52.4%) |
| Day 11 answerable questions, source in the top 4 | 34 of 34 (100.0%) | 33 of 34 (97.1%) | 32 of 34 (94.1%) |
| Average time per question | 60 ms | 81 ms | 159 ms |

## Rank of each expected chunk

| ID | Question | Vector only | Hybrid | Hybrid + re-rank |
|---|---|---|---|---|
| H1 | I was in bed with flu all week. Do I have to bring a doctor's note? | POL-HR-001#2.1 (1) | POL-HR-001#2.1 (missed) | POL-HR-001#2.1 (1) |
| H2 | Is it okay to keep a present worth Rs 3,000 from a supplier? | POL-HR-003#3.1 (1) | POL-HR-003#3.1 (3) | POL-HR-003#3.1 (1) |
| H3 | I moonlight as a freelance designer at weekends. Must I tell the company? | POL-HR-003#2.1 (2) | POL-HR-003#2.1 (missed) | POL-HR-003#2.1 (missed) |
| H4 | Can I put a program I found online on my office computer? | POL-IT-001#1.2 (1) | POL-IT-001#1.2 (1) | POL-IT-001#1.2 (1) |
| H5 | I disagree with my appraisal score. How long do I have to contest it? | POL-HR-005#3.1 (1) | POL-HR-005#3.1 (3) | POL-HR-005#3.1 (1) |
| H6 | How much PTO do I get in a year? | POL-HR-001#1.1 (1) | POL-HR-001#1.1 (1) | POL-HR-001#1.1 (1) |
| H7 | Is MFA compulsory for every internal application? | POL-IT-002#1.2 (1) | POL-IT-002#1.2 (4) | POL-IT-002#1.2 (1) |
| H8 | What is the WFH limit per week? | POL-HR-002#2.1 (1) | POL-HR-002#2.1 (1) | POL-HR-002#2.1 (2) |
| H9 | Do I need a PR before a PO goes out? | POL-FIN-002#1.1 (3) | POL-FIN-002#1.1 (3) | POL-FIN-002#1.1 (4) |
| H10 | After how many wrong pwd entries does my a/c get locked? | POL-IT-002#1.4 (1) | POL-IT-002#1.4 (1) | POL-IT-002#1.4 (1) |
| H11 | I am flying to Chennai for a client visit. Who must approve the ticket, and what is the most I can spend on a room per night? | POL-FIN-001#2.1 (2), POL-FIN-001#3.2 (1) | POL-FIN-001#2.1 (missed), POL-FIN-001#3.2 (1) | POL-FIN-001#2.1 (3), POL-FIN-001#3.2 (1) |
| H12 | I received a phishing email. Should I delete it, and how soon must I report it? | POL-SEC-001#2.2 (1), POL-SEC-001#2.1 (4) | POL-SEC-001#2.2 (1), POL-SEC-001#2.1 (3) | POL-SEC-001#2.2 (3), POL-SEC-001#2.1 (4) |
| H13 | How long is probation, and will I be rated if I joined two months before the review? | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) |
| H14 | We want to buy equipment for Rs 2 lakh from a supplier we have never used. How many quotes do we need, who signs it off, and what must the supplier do first? | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (3), POL-FIN-002#4.1 (missed) |
| H15 | Can I save Restricted files on my own phone, and who am I allowed to share them with? | POL-IT-004#2.2 (1), POL-IT-003#2.2 (2) | POL-IT-004#2.2 (1), POL-IT-003#2.2 (3) | POL-IT-004#2.2 (2), POL-IT-003#2.2 (1) |

## Chunks returned after re-ranking

Best first. h = rank in hybrid search, then the re-ranker score (higher is better).

| ID | Returned |
|---|---|
| H1 | POL-HR-001#2.1 (h9, -11.23), POL-HR-002#2.1 (h1, -11.32), POL-HR-004#2.2 (h5, -11.32), POL-HR-004#2.1 (h6, -11.33) |
| H2 | POL-HR-003#3.1 (h3, -0.77), POL-FIN-002#2.1 (h4, -3.03), POL-FIN-002#3.1 (h1, -4.70), POL-FIN-002#3.2 (h2, -5.09) |
| H3 | POL-IT-004#3.1 (h2, -11.04), POL-IT-001#2.1 (h10, -11.14), POL-IT-003#2.1 (h9, -11.20), POL-IT-001#3.1 (h8, -11.25) |
| H4 | POL-IT-001#1.2 (h1, -9.92), POL-IT-004#1.2 (h6, -10.97), POL-IT-004#1.1 (h5, -11.05), POL-IT-001#2.1 (h3, -11.10) |
| H5 | POL-HR-005#3.1 (h3, -5.64), POL-HR-005#2.2 (h4, -6.68), POL-FIN-001#3.1 (h8, -9.14), POL-HR-003#2.1 (h5, -9.17) |
| H6 | POL-HR-001#1.1 (h1, -7.26), POL-HR-001#2.1 (h2, -8.30), POL-FIN-002#2.1 (h10, -10.08), POL-FIN-001#5.1 (h9, -10.62) |
| H7 | POL-IT-002#1.2 (h4, -10.43), POL-HR-004#2.2 (h7, -10.62), POL-IT-003#1.2 (h1, -10.66), POL-IT-003#1.1 (h3, -11.10) |
| H8 | POL-FIN-001#3.2 (h2, -6.07), POL-HR-002#2.1 (h1, -6.40), POL-HR-001#1.1 (h3, -9.19), POL-HR-004#2.2 (h5, -9.43) |
| H9 | POL-HR-005#2.2 (h7, -10.41), POL-FIN-002#4.1 (h2, -10.51), POL-HR-004#1.1 (h1, -10.52), POL-FIN-002#1.1 (h3, -10.60) |
| H10 | POL-IT-002#1.4 (h1, -3.71), POL-IT-001#4.1 (h3, -10.36), POL-SEC-001#3.1 (h10, -10.62), POL-IT-002#1.1 (h5, -10.67) |
| H11 | POL-FIN-001#3.2 (h1, -3.46), POL-FIN-001#5.1 (h6, -7.39), POL-FIN-001#2.1 (h5, -7.40), POL-FIN-002#3.1 (h8, -8.10) |
| H12 | POL-SEC-001#1.1 (h2, -2.31), POL-IT-001#4.1 (h6, -4.37), POL-SEC-001#2.2 (h1, -4.48), POL-SEC-001#2.1 (h3, -4.62) |
| H13 | POL-HR-005#2.2 (h1, 4.35), POL-HR-004#3.1 (h2, 0.58), POL-HR-005#3.1 (h6, -3.53), POL-HR-004#1.1 (h7, -5.41) |
| H14 | POL-FIN-002#2.1 (h1, -0.87), POL-FIN-002#3.1 (h3, -5.56), POL-FIN-002#3.2 (h2, -5.84), POL-HR-003#3.1 (h4, -6.69) |
| H15 | POL-IT-003#2.2 (h3, -1.91), POL-IT-004#2.2 (h1, -3.30), POL-IT-001#2.1 (h2, -6.13), POL-IT-003#2.1 (h4, -6.97) |

## Day 11 questions missed

- Hybrid: How do I report harassment anonymously? (expected POL-HR-003#1.2)
- Hybrid + re-rank: How do I report harassment anonymously? (expected POL-HR-003#1.2)
- Hybrid + re-rank: I clicked a phishing link, what now? (expected POL-SEC-001#2.1)

## Limits

- The re-ranker only sees the hybrid top 10; a chunk outside it cannot be recovered.
- With 15 hard questions, one question changes hit@4 by 6.7%, so small differences are weak evidence.
- Times are from one run on one computer.
