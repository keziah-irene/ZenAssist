# Day 12 – Query Rewriting Results

**Date:** 2026-12-28  
**Rewriting:** `rewrite_query()` in `app/query_rewriting.py`, `rewrite=True`  
**Questions:** `eval/day12_hard_questions.json`; hits counted as in the baseline  
**Questions changed by rewriting:** 12 of 15 hard, 17 of 34 Day 11

## Summary

| Measure | Vector | Vector + rewrite | Hybrid | Hybrid + rewrite | Re-rank | Re-rank + rewrite |
|---|---|---|---|---|---|---|
| **hit@4 (all expected chunks)** | 14 of 15 (93.3%) | 14 of 15 (93.3%) | 11 of 15 (73.3%) | 12 of 15 (80.0%) | 13 of 15 (86.7%) | 14 of 15 (93.3%) |
| hit@4, synonym | 5 of 5 (100.0%) | 5 of 5 (100.0%) | 3 of 5 (60.0%) | 4 of 5 (80.0%) | 4 of 5 (80.0%) | 5 of 5 (100.0%) |
| hit@4, abbreviation | 5 of 5 (100.0%) | 5 of 5 (100.0%) | 5 of 5 (100.0%) | 5 of 5 (100.0%) | 5 of 5 (100.0%) | 5 of 5 (100.0%) |
| hit@4, multi_part | 4 of 5 (80.0%) | 4 of 5 (80.0%) | 3 of 5 (60.0%) | 3 of 5 (60.0%) | 4 of 5 (80.0%) | 4 of 5 (80.0%) |
| At least one expected chunk in the top 4 | 15 of 15 (100.0%) | 15 of 15 (100.0%) | 13 of 15 (86.7%) | 14 of 15 (93.3%) | 14 of 15 (93.3%) | 15 of 15 (100.0%) |
| Expected chunks found | 20 of 21 (95.2%) | 20 of 21 (95.2%) | 17 of 21 (81.0%) | 18 of 21 (85.7%) | 19 of 21 (90.5%) | 20 of 21 (95.2%) |
| Expected chunks ranked first | 13 of 21 (61.9%) | 13 of 21 (61.9%) | 9 of 21 (42.9%) | 13 of 21 (61.9%) | 11 of 21 (52.4%) | 12 of 21 (57.1%) |
| Day 11 answerable questions, source in the top 4 | 34 of 34 (100.0%) | 34 of 34 (100.0%) | 33 of 34 (97.1%) | 33 of 34 (97.1%) | 32 of 34 (94.1%) | 32 of 34 (94.1%) |
| Average time per question | 118 ms | 79 ms | 72 ms | 72 ms | 225 ms | 203 ms |
| Answerable questions rejected by the 0.55 threshold (lower is better) | 0 of 49 | 0 of 49 | 2 of 49 | 0 of 49 | 1 of 49 | 0 of 49 |
| Unanswerable questions rejected by the 0.55 threshold (higher is better) | 9 of 21 | 9 of 21 | 10 of 21 | 10 of 21 | 10 of 21 | 10 of 21 |

## Rewritten queries

| ID | Search query |
|---|---|
| H1 | bed flu all week bring medical certificate OR doctor's note OR sick note |
| H2 | okay keep present worth Rs 3,000 vendor OR supplier |
| H3 | outside employment OR side job OR second job OR moonlighting OR moonlight OR freelance designer weekends tell company |
| H5 | disagree performance review OR appraisal score long appeal OR contest OR dispute |
| H6 | much annual leave OR paid time off OR vacation OR holiday get year |
| H7 | Is multi-factor authentication compulsory for every internal application? |
| H8 | work from home OR remote work OR telework limit per week |
| H9 | Do I need a purchase request before a purchase order goes out? |
| H10 | After many wrong password OR passcode entries account get locked |
| H13 | long probation OR trial period rated joined two months before review |
| H14 | want buy equipment Rs 2 lakh vendor OR supplier never used many quotation OR quote need signs off first |
| H15 | save Restricted files personal device OR own device OR own phone OR own laptop am allowed share |

## Rank of each expected chunk

| ID | Vector | Vector + rewrite | Hybrid | Hybrid + rewrite | Re-rank | Re-rank + rewrite |
|---|---|---|---|---|---|---|
| H1 | POL-HR-001#2.1 (1) | POL-HR-001#2.1 (1) | POL-HR-001#2.1 (missed) | POL-HR-001#2.1 (1) | POL-HR-001#2.1 (1) | POL-HR-001#2.1 (1) |
| H2 | POL-HR-003#3.1 (1) | POL-HR-003#3.1 (2) | POL-HR-003#3.1 (3) | POL-HR-003#3.1 (missed) | POL-HR-003#3.1 (1) | POL-HR-003#3.1 (1) |
| H3 | POL-HR-003#2.1 (2) | POL-HR-003#2.1 (2) | POL-HR-003#2.1 (missed) | POL-HR-003#2.1 (1) | POL-HR-003#2.1 (missed) | POL-HR-003#2.1 (1) |
| H4 | POL-IT-001#1.2 (1) | POL-IT-001#1.2 (1) | POL-IT-001#1.2 (1) | POL-IT-001#1.2 (1) | POL-IT-001#1.2 (1) | POL-IT-001#1.2 (1) |
| H5 | POL-HR-005#3.1 (1) | POL-HR-005#3.1 (1) | POL-HR-005#3.1 (3) | POL-HR-005#3.1 (1) | POL-HR-005#3.1 (1) | POL-HR-005#3.1 (1) |
| H6 | POL-HR-001#1.1 (1) | POL-HR-001#1.1 (1) | POL-HR-001#1.1 (1) | POL-HR-001#1.1 (1) | POL-HR-001#1.1 (1) | POL-HR-001#1.1 (1) |
| H7 | POL-IT-002#1.2 (1) | POL-IT-002#1.2 (1) | POL-IT-002#1.2 (4) | POL-IT-002#1.2 (1) | POL-IT-002#1.2 (1) | POL-IT-002#1.2 (1) |
| H8 | POL-HR-002#2.1 (1) | POL-HR-002#2.1 (1) | POL-HR-002#2.1 (1) | POL-HR-002#2.1 (1) | POL-HR-002#2.1 (2) | POL-HR-002#2.1 (2) |
| H9 | POL-FIN-002#1.1 (3) | POL-FIN-002#1.1 (1) | POL-FIN-002#1.1 (3) | POL-FIN-002#1.1 (1) | POL-FIN-002#1.1 (4) | POL-FIN-002#1.1 (4) |
| H10 | POL-IT-002#1.4 (1) | POL-IT-002#1.4 (1) | POL-IT-002#1.4 (1) | POL-IT-002#1.4 (1) | POL-IT-002#1.4 (1) | POL-IT-002#1.4 (1) |
| H11 | POL-FIN-001#2.1 (2), POL-FIN-001#3.2 (1) | POL-FIN-001#2.1 (2), POL-FIN-001#3.2 (1) | POL-FIN-001#2.1 (missed), POL-FIN-001#3.2 (1) | POL-FIN-001#2.1 (missed), POL-FIN-001#3.2 (1) | POL-FIN-001#2.1 (3), POL-FIN-001#3.2 (1) | POL-FIN-001#2.1 (3), POL-FIN-001#3.2 (1) |
| H12 | POL-SEC-001#2.2 (1), POL-SEC-001#2.1 (4) | POL-SEC-001#2.2 (1), POL-SEC-001#2.1 (4) | POL-SEC-001#2.2 (1), POL-SEC-001#2.1 (3) | POL-SEC-001#2.2 (1), POL-SEC-001#2.1 (3) | POL-SEC-001#2.2 (3), POL-SEC-001#2.1 (4) | POL-SEC-001#2.2 (3), POL-SEC-001#2.1 (4) |
| H13 | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) |
| H14 | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (4), POL-FIN-002#4.1 (2) | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (3), POL-FIN-002#4.1 (2) | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (3), POL-FIN-002#4.1 (missed) | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (3), POL-FIN-002#4.1 (missed) |
| H15 | POL-IT-004#2.2 (1), POL-IT-003#2.2 (2) | POL-IT-004#2.2 (1), POL-IT-003#2.2 (missed) | POL-IT-004#2.2 (1), POL-IT-003#2.2 (3) | POL-IT-004#2.2 (2), POL-IT-003#2.2 (missed) | POL-IT-004#2.2 (2), POL-IT-003#2.2 (1) | POL-IT-004#2.2 (2), POL-IT-003#2.2 (1) |

## Day 11 questions missed

- Hybrid: How do I report harassment anonymously? (expected POL-HR-003#1.2)
- Hybrid + rewrite: How do I report harassment anonymously? (expected POL-HR-003#1.2)
- Re-rank: How do I report harassment anonymously? (expected POL-HR-003#1.2)
- Re-rank: I clicked a phishing link, what now? (expected POL-SEC-001#2.1)
- Re-rank + rewrite: How do I report harassment anonymously? (expected POL-HR-003#1.2)
- Re-rank + rewrite: I clicked a phishing link, what now? (expected POL-SEC-001#2.1)

## Limits

- The rules were written by the same author as the hard questions, so a gain on those questions is not independent evidence.
- Rewriting only helps with terms in the rule lists, which must be maintained.
- Some rules are ambiguous: PR can also mean public relations or performance review.
