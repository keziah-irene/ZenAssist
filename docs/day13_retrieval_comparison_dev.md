# Day 13 – Baseline vs Improved Retrieval

**Date:** 2026-12-28  
**Baseline:** Day 11 vector search (`vector`)  
**Improved:** Day 12 hybrid search + re-ranking (`rerank`)

Retrieval eval (dev split, n=20, 16 scored)

| Metric | Baseline | Improved |
|---|---:|---:|
| hit@4 | 1.00 | 1.00 |
| MRR | 0.97 | 1.00 |
| precision@4 | 0.25 | 0.25 |

- **n:** 20 questions, 16 scored. The other 4 have no policy clause to retrieve.
- **hit@4:** share of questions with every right chunk in the top 4.
- **MRR:** average of 1 / rank of the first right chunk; 0 if not in the top 4.
- **precision@4:** right chunks in the top 4 / 4. Best possible here: 0.25, because most questions have one right chunk.
- One question changes hit@4 by 0.06.

## Results by question

| ID | Question | Baseline rank | Hit | 1 / rank | Precision | Improved rank | Hit | 1 / rank | Precision |
|---|---|---|---|---|---|---|---|---|---|
| Q1 | How many annual leave days do I get each year? | POL-HR-001 1.1: 1 | Yes | 1.00 | 0.25 | POL-HR-001 1.1: 1 | Yes | 1.00 | 0.25 |
| Q2 | Can I carry forward unused leave? | POL-HR-001 1.2: 1 | Yes | 1.00 | 0.25 | POL-HR-001 1.2: 1 | Yes | 1.00 | 0.25 |
| Q3 | Do I need a medical certificate for 2 days of sick leave? | POL-HR-001 2.1: 1 | Yes | 1.00 | 0.25 | POL-HR-001 2.1: 1 | Yes | 1.00 | 0.25 |
| Q4 | How long is paternity leave? | POL-HR-001 3.1: 1 | Yes | 1.00 | 0.25 | POL-HR-001 3.1: 1 | Yes | 1.00 | 0.25 |
| Q5 | How many days a week can I work from home? | POL-HR-002 2.1: 1 | Yes | 1.00 | 0.25 | POL-HR-002 2.1: 1 | Yes | 1.00 | 0.25 |
| Q6 | What is the minimum password length? | POL-IT-002 1.1: 1 | Yes | 1.00 | 0.25 | POL-IT-002 1.1: 1 | Yes | 1.00 | 0.25 |
| Q7 | Do I need approval before booking a flight? | POL-FIN-001 2.1: 1 | Yes | 1.00 | 0.25 | POL-FIN-001 2.1: 1 | Yes | 1.00 | 0.25 |
| Q8 | What is the hotel cap in Pune? | POL-FIN-001 3.2: 1 | Yes | 1.00 | 0.25 | POL-FIN-001 3.2: 1 | Yes | 1.00 | 0.25 |
| Q9 | Can I work from Dubai for a month? | POL-HR-002 3.1: 2 | Yes | 0.50 | 0.25 | POL-HR-002 3.1: 1 | Yes | 1.00 | 0.25 |
| Q10 | Can I claim a cab to the airport? | POL-FIN-001 4.1: 1 | Yes | 1.00 | 0.25 | POL-FIN-001 4.1: 1 | Yes | 1.00 | 0.25 |
| Q15 | How soon after a trip must I submit my expense claim? | POL-FIN-001 3.1: 1 | Yes | 1.00 | 0.25 | POL-FIN-001 3.1: 1 | Yes | 1.00 | 0.25 |
| Q16 | Can I accept a gift worth Rs 3,000 from a vendor? | POL-HR-003 3.1: 1 | Yes | 1.00 | 0.25 | POL-HR-003 3.1: 1 | Yes | 1.00 | 0.25 |
| Q17 | How long is the probation period? | POL-HR-004 3.1: 1 | Yes | 1.00 | 0.25 | POL-HR-004 3.1: 1 | Yes | 1.00 | 0.25 |
| Q18 | When are performance reviews held? | POL-HR-005 1.1: 1 | Yes | 1.00 | 0.25 | POL-HR-005 1.1: 1 | Yes | 1.00 | 0.25 |
| Q19 | Can I install unapproved software on my work laptop? | POL-IT-001 1.2: 1 | Yes | 1.00 | 0.25 | POL-IT-001 1.2: 1 | Yes | 1.00 | 0.25 |
| Q20 | How is data without a label classified? | POL-IT-003 1.2: 1 | Yes | 1.00 | 0.25 | POL-IT-003 1.2: 1 | Yes | 1.00 | 0.25 |
