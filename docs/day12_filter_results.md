# Day 12 – Category Filter Results

**Date:** 2026-12-28  
**Filter:** `detect_category()` in `app/category_filter.py`, `filter_category=True`  
**Categories:** Finance (FIN), HR (HR), IT (IT and SEC)  
**Questions:** `eval/day12_hard_questions.json`; hits counted as in the baseline

## Summary

| Retriever | hit@4 | Expected chunks found | Ranked first | Day 11 source in top 4 | Answerable rejected | Unanswerable rejected | Hard questions missed |
|---|---|---|---|---|---|---|---|
| Vector | 14 of 15 (93.3%) | 20 of 21 (95.2%) | 13 of 21 (61.9%) | 34 of 34 (100.0%) | 0 of 49 | 9 of 21 | H14 |
| Vector + filter | 14 of 15 (93.3%) | 20 of 21 (95.2%) | 13 of 21 (61.9%) | 34 of 34 (100.0%) | 0 of 49 | 9 of 21 | H14 |
| Vector + rewrite + filter | 14 of 15 (93.3%) | 20 of 21 (95.2%) | 13 of 21 (61.9%) | 34 of 34 (100.0%) | 0 of 49 | 9 of 21 | H15 |
| Hybrid | 11 of 15 (73.3%) | 17 of 21 (81.0%) | 9 of 21 (42.9%) | 33 of 34 (97.1%) | 2 of 49 | 10 of 21 | H1, H3, H11, H14 |
| Hybrid + filter | 11 of 15 (73.3%) | 17 of 21 (81.0%) | 10 of 21 (47.6%) | 34 of 34 (100.0%) | 2 of 49 | 10 of 21 | H1, H3, H11, H14 |
| Hybrid + rewrite + filter | 12 of 15 (80.0%) | 18 of 21 (85.7%) | 13 of 21 (61.9%) | 34 of 34 (100.0%) | 0 of 49 | 10 of 21 | H2, H11, H15 |
| Re-rank | 13 of 15 (86.7%) | 19 of 21 (90.5%) | 11 of 21 (52.4%) | 32 of 34 (94.1%) | 1 of 49 | 10 of 21 | H3, H14 |
| Re-rank + filter | 13 of 15 (86.7%) | 19 of 21 (90.5%) | 12 of 21 (57.1%) | 33 of 34 (97.1%) | 1 of 49 | 10 of 21 | H3, H14 |
| Re-rank + rewrite + filter | 14 of 15 (93.3%) | 20 of 21 (95.2%) | 13 of 21 (61.9%) | 33 of 34 (97.1%) | 0 of 49 | 10 of 21 | H14 |

Rejected = below the 0.55 abstention threshold. Lower is better for answerable questions, higher for unanswerable ones.

## Was the category right?

- Hard questions: filter applied to 8 of 15, hid an expected chunk in 0
- Day 11 answerable questions: filter applied to 21 of 34, hid an expected chunk in 0

| ID | Question | Category | Expected chunks hidden |
|---|---|---|---|
| H1 | I was in bed with flu all week. Do I have to bring a doctor's note? | no filter | none |
| H2 | Is it okay to keep a present worth Rs 3,000 from a supplier? | no filter | none |
| H3 | I moonlight as a freelance designer at weekends. Must I tell the company? | no filter | none |
| H4 | Can I put a program I found online on my office computer? | no filter | none |
| H5 | I disagree with my appraisal score. How long do I have to contest it? | HR | none |
| H6 | How much PTO do I get in a year? | HR | none |
| H7 | Is MFA compulsory for every internal application? | IT | none |
| H8 | What is the WFH limit per week? | HR | none |
| H9 | Do I need a PR before a PO goes out? | Finance | none |
| H10 | After how many wrong pwd entries does my a/c get locked? | IT | none |
| H11 | I am flying to Chennai for a client visit. Who must approve the ticket, and what is the most I can spend on a room per night? | no filter | none |
| H12 | I received a phishing email. Should I delete it, and how soon must I report it? | IT | none |
| H13 | How long is probation, and will I be rated if I joined two months before the review? | HR | none |
| H14 | We want to buy equipment for Rs 2 lakh from a supplier we have never used. How many quotes do we need, who signs it off, and what must the supplier do first? | no filter | none |
| H15 | Can I save Restricted files on my own phone, and who am I allowed to share them with? | no filter | none |

Day 11 questions where the filter hid an expected chunk:

- None

## Day 11 questions missed

- Hybrid: How do I report harassment anonymously? (expected POL-HR-003#1.2)
- Re-rank: How do I report harassment anonymously? (expected POL-HR-003#1.2)
- Re-rank: I clicked a phishing link, what now? (expected POL-SEC-001#2.1)
- Re-rank + filter: I clicked a phishing link, what now? (expected POL-SEC-001#2.1)
- Re-rank + rewrite + filter: I clicked a phishing link, what now? (expected POL-SEC-001#2.1)

## Limits

- A wrong category hides the right policy completely, so new keywords need care.
- The keywords were written by the same author as the hard questions, so results on those questions are not independent evidence.
