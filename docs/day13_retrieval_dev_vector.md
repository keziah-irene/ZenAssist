# Day 13 – Retrieval Results (dev questions, vector retriever)

**Date:** 2026-12-28  
**Questions:** `eval/golden.csv`  
**Scored:** 16; 4 skipped (no policy clause to retrieve)

| Questions | Count | hit@4 | precision@4 | MRR |
|---|---|---|---|---|
| **All scored** | 16 | 1.000 | 0.250 | 0.969 |
| Answerable | 13 | 1.000 | 0.250 | 1.000 |
| Multi-step | 3 | 1.000 | 0.250 | 0.833 |

- **hit@4:** share of questions with every right chunk in the top 4.
- **precision@4:** right chunks in the top 4 / 4. Most questions have one right chunk, so the best possible score here is 0.250.
- **MRR:** average of 1 / rank of the first right chunk; 0 if it is not in the top 4.

## Results

Right chunks are in bold.

| ID | Question | Expected | Retrieved, best first | Hit | Precision | 1 / rank |
|---|---|---|---|---|---|---|
| Q1 | How many annual leave days do I get each year? | POL-HR-001 1.1 | **POL-HR-001#1.1**, POL-HR-001#1.2, POL-HR-001#2.1, POL-HR-001#3.1 | Yes | 0.25 | 1.00 |
| Q2 | Can I carry forward unused leave? | POL-HR-001 1.2 | **POL-HR-001#1.2**, POL-HR-001#1.1, POL-HR-001#4.1, POL-FIN-001#3.1 | Yes | 0.25 | 1.00 |
| Q3 | Do I need a medical certificate for 2 days of sick leave? | POL-HR-001 2.1 | **POL-HR-001#2.1**, POL-HR-002#2.1, POL-HR-001#4.1, POL-HR-002#2.2 | Yes | 0.25 | 1.00 |
| Q4 | How long is paternity leave? | POL-HR-001 3.1 | **POL-HR-001#3.1**, POL-HR-001#1.1, POL-HR-001#4.1, POL-HR-001#2.1 | Yes | 0.25 | 1.00 |
| Q5 | How many days a week can I work from home? | POL-HR-002 2.1 | **POL-HR-002#2.1**, POL-HR-001#1.1, POL-HR-001#3.1, POL-HR-001#1.2 | Yes | 0.25 | 1.00 |
| Q6 | What is the minimum password length? | POL-IT-002 1.1 | **POL-IT-002#1.1**, POL-IT-002#1.3, POL-IT-002#1.4, POL-IT-002#1.2 | Yes | 0.25 | 1.00 |
| Q7 | Do I need approval before booking a flight? | POL-FIN-001 2.1 | **POL-FIN-001#2.1**, POL-FIN-002#4.1, POL-HR-004#1.1, POL-FIN-002#1.1 | Yes | 0.25 | 1.00 |
| Q8 | What is the hotel cap in Pune? | POL-FIN-001 3.2 | **POL-FIN-001#3.2**, POL-FIN-001#5.1, POL-FIN-002#3.2, POL-FIN-002#2.1 | Yes | 0.25 | 1.00 |
| Q9 | Can I work from Dubai for a month? | POL-HR-002 3.1 | POL-HR-002#2.1, **POL-HR-002#3.1**, POL-HR-001#1.2, POL-HR-001#1.1 | Yes | 0.25 | 0.50 |
| Q10 | Can I claim a cab to the airport? | POL-FIN-001 4.1 | **POL-FIN-001#4.1**, POL-FIN-001#3.1, POL-FIN-001#5.1, POL-FIN-001#2.1 | Yes | 0.25 | 1.00 |
| Q15 | How soon after a trip must I submit my expense claim? | POL-FIN-001 3.1 | **POL-FIN-001#3.1**, POL-FIN-001#5.1, POL-FIN-001#2.1, POL-FIN-001#4.1 | Yes | 0.25 | 1.00 |
| Q16 | Can I accept a gift worth Rs 3,000 from a vendor? | POL-HR-003 3.1 | **POL-HR-003#3.1**, POL-FIN-002#2.1, POL-FIN-002#3.2, POL-FIN-002#3.1 | Yes | 0.25 | 1.00 |
| Q17 | How long is the probation period? | POL-HR-004 3.1 | **POL-HR-004#3.1**, POL-HR-005#1.2, POL-HR-005#3.1, POL-HR-003#2.1 | Yes | 0.25 | 1.00 |
| Q18 | When are performance reviews held? | POL-HR-005 1.1 | **POL-HR-005#1.1**, POL-HR-005#2.2, POL-HR-005#1.2, POL-HR-005#3.1 | Yes | 0.25 | 1.00 |
| Q19 | Can I install unapproved software on my work laptop? | POL-IT-001 1.2 | **POL-IT-001#1.2**, POL-IT-004#1.2, POL-IT-004#2.1, POL-IT-001#1.1 | Yes | 0.25 | 1.00 |
| Q20 | How is data without a label classified? | POL-IT-003 1.2 | **POL-IT-003#1.2**, POL-IT-003#1.1, POL-IT-003#2.1, POL-IT-003#2.2 | Yes | 0.25 | 1.00 |
