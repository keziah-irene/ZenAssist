# Day 12 – Baseline Retrieval Results (vector only)

**Date:** 2026-12-28  
**hit@4:** 14 of 15 (93.3%)  
**Retriever:** `retrieve_chunks()` in `app/rag.py`, top 4, cosine similarity  
**Embedding model:** `BAAI/bge-small-en-v1.5`  
**Questions:** `eval/day12_hard_questions.json`

**Hit:** all expected chunks are in the top 4. The abstention threshold is not applied.

## Summary

| Measure | Result |
|---|---|
| **hit@4 (all expected chunks)** | **14 of 15 (93.3%)** |
| hit@4, synonym | 5 of 5 (100.0%) |
| hit@4, abbreviation | 5 of 5 (100.0%) |
| hit@4, multi_part | 4 of 5 (80.0%) |
| Looser: at least one expected chunk in the top 4 | 15 of 15 (100.0%) |
| Expected chunks found | 20 of 21 (95.2%) |
| Expected chunks ranked 1 to 4 | rank 1: 13, rank 2: 5, rank 3: 1, rank 4: 1 |

## Results

| ID | Question | Expected chunk (rank) | Retrieved, best first (score) | Result |
|---|---|---|---|---|
| H1 | I was in bed with flu all week. Do I have to bring a doctor's note? | POL-HR-001#2.1 (1) | POL-HR-001#2.1 (0.578), POL-FIN-001#2.1 (0.548), POL-FIN-001#3.1 (0.542), POL-SEC-001#2.2 (0.540) | Hit |
| H2 | Is it okay to keep a present worth Rs 3,000 from a supplier? | POL-HR-003#3.1 (1) | POL-HR-003#3.1 (0.709), POL-FIN-002#2.1 (0.672), POL-FIN-002#3.2 (0.638), POL-FIN-002#3.1 (0.628) | Hit |
| H3 | I moonlight as a freelance designer at weekends. Must I tell the company? | POL-HR-003#2.1 (2) | POL-HR-002#2.1 (0.565), POL-HR-003#2.1 (0.562), POL-HR-002#3.1 (0.544), POL-HR-001#4.1 (0.544) | Hit |
| H4 | Can I put a program I found online on my office computer? | POL-IT-001#1.2 (1) | POL-IT-001#1.2 (0.630), POL-IT-001#1.1 (0.557), POL-IT-001#2.1 (0.540), POL-HR-002#2.1 (0.535) | Hit |
| H5 | I disagree with my appraisal score. How long do I have to contest it? | POL-HR-005#3.1 (1) | POL-HR-005#3.1 (0.652), POL-HR-005#2.2 (0.591), POL-HR-003#2.1 (0.583), POL-HR-004#3.1 (0.582) | Hit |
| H6 | How much PTO do I get in a year? | POL-HR-001#1.1 (1) | POL-HR-001#1.1 (0.640), POL-HR-001#2.1 (0.589), POL-FIN-001#3.1 (0.587), POL-HR-001#1.2 (0.584) | Hit |
| H7 | Is MFA compulsory for every internal application? | POL-IT-002#1.2 (1) | POL-IT-002#1.2 (0.674), POL-IT-004#2.1 (0.593), POL-FIN-002#1.1 (0.592), POL-HR-004#2.2 (0.585) | Hit |
| H8 | What is the WFH limit per week? | POL-HR-002#2.1 (1) | POL-HR-002#2.1 (0.600), POL-FIN-001#3.2 (0.590), POL-HR-001#1.1 (0.565), POL-HR-003#2.1 (0.550) | Hit |
| H9 | Do I need a PR before a PO goes out? | POL-FIN-002#1.1 (3) | POL-FIN-002#4.1 (0.611), POL-HR-004#1.1 (0.589), POL-FIN-002#1.1 (0.588), POL-HR-001#4.1 (0.585) | Hit |
| H10 | After how many wrong pwd entries does my a/c get locked? | POL-IT-002#1.4 (1) | POL-IT-002#1.4 (0.650), POL-IT-001#4.1 (0.585), POL-IT-002#1.3 (0.574), POL-IT-002#1.1 (0.570) | Hit |
| H11 | I am flying to Chennai for a client visit. Who must approve the ticket, and what is the most I can spend on a room per night? | POL-FIN-001#2.1 (2), POL-FIN-001#3.2 (1) | POL-FIN-001#3.2 (0.757), POL-FIN-001#2.1 (0.618), POL-FIN-001#5.1 (0.606), POL-FIN-001#3.1 (0.596) | Hit |
| H12 | I received a phishing email. Should I delete it, and how soon must I report it? | POL-SEC-001#2.2 (1), POL-SEC-001#2.1 (4) | POL-SEC-001#2.2 (0.702), POL-SEC-001#1.1 (0.689), POL-IT-001#4.1 (0.650), POL-SEC-001#2.1 (0.640) | Hit |
| H13 | How long is probation, and will I be rated if I joined two months before the review? | POL-HR-004#3.1 (2), POL-HR-005#2.2 (1) | POL-HR-005#2.2 (0.755), POL-HR-004#3.1 (0.712), POL-HR-005#3.1 (0.662), POL-HR-005#1.2 (0.645) | Hit |
| H14 | We want to buy equipment for Rs 2 lakh from a supplier we have never used. How many quotes do we need, who signs it off, and what must the supplier do first? | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | POL-FIN-002#2.1 (0.773), POL-FIN-002#3.2 (0.661), POL-FIN-002#1.1 (0.647), POL-HR-003#3.1 (0.646) | Miss |
| H15 | Can I save Restricted files on my own phone, and who am I allowed to share them with? | POL-IT-004#2.2 (1), POL-IT-003#2.2 (2) | POL-IT-004#2.2 (0.698), POL-IT-003#2.2 (0.674), POL-IT-001#2.1 (0.663), POL-IT-003#2.1 (0.652) | Hit |
