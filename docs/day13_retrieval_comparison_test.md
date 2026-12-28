# Day 13 – Baseline vs Improved Retrieval

**Date:** 2026-12-28  
**Baseline:** Day 11 vector search (`vector`)  
**Improved:** Day 12 hybrid search + re-ranking (`rerank`)

Retrieval eval (test split, n=10, 8 scored)

| Metric | Baseline | Improved |
|---|---:|---:|
| hit@4 | 1.00 | 1.00 |
| MRR | 1.00 | 1.00 |
| precision@4 | 0.31 | 0.31 |

- **n:** 10 questions, 8 scored. The other 2 have no policy clause to retrieve.
- **hit@4:** share of questions with every right chunk in the top 4.
- **MRR:** average of 1 / rank of the first right chunk; 0 if not in the top 4.
- **precision@4:** right chunks in the top 4 / 4. Best possible here: 0.31, because most questions have one right chunk.
- One question changes hit@4 by 0.12.

## Results by question

| ID | Question | Baseline rank | Hit | 1 / rank | Precision | Improved rank | Hit | 1 / rank | Precision |
|---|---|---|---|---|---|---|---|---|---|
| Q21 | How many quotations are needed for a purchase of Rs 1,50,000? | POL-FIN-002 2.1: 1 | Yes | 1.00 | 0.25 | POL-FIN-002 2.1: 1 | Yes | 1.00 | 0.25 |
| Q22 | What are the core working hours? | POL-HR-002 2.2: 1 | Yes | 1.00 | 0.25 | POL-HR-002 2.2: 1 | Yes | 1.00 | 0.25 |
| Q23 | Where can I raise a concern about harassment? | POL-HR-003 1.2: 1 | Yes | 1.00 | 0.25 | POL-HR-003 1.2: 1 | Yes | 1.00 | 0.25 |
| Q24 | How often must I change my password? | POL-IT-002 1.3: 1 | Yes | 1.00 | 0.25 | POL-IT-002 1.3: 1 | Yes | 1.00 | 0.25 |
| Q25 | Can I use my personal laptop to access company systems? | POL-IT-004 1.2: 1 | Yes | 1.00 | 0.25 | POL-IT-004 1.2: 1 | Yes | 1.00 | 0.25 |
| Q26 | How quickly will Information Security acknowledge my incident report? | POL-SEC-001 3.1: 1 | Yes | 1.00 | 0.25 | POL-SEC-001 3.1: 1 | Yes | 1.00 | 0.25 |
| Q27 | My company laptop was stolen. Who do I report it to, how quickly, and through which channel? | POL-IT-001 4.1: 1, POL-SEC-001 2.1: 3 | Yes | 1.00 | 0.50 | POL-IT-001 4.1: 1, POL-SEC-001 2.1: 2 | Yes | 1.00 | 0.50 |
| Q28 | My travel claim is Rs 60,000. When must I submit it, and who has to approve it? | POL-FIN-001 3.1: 1, POL-FIN-001 5.1: 2 | Yes | 1.00 | 0.50 | POL-FIN-001 3.1: 2, POL-FIN-001 5.1: 1 | Yes | 1.00 | 0.50 |
