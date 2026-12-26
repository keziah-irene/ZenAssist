# Day 11 – RAG Pipeline Results (15 Questions)

**Date:** 2026-12-26  
**Questions:** `eval/day11_rag_questions.json`, sent to `POST /ask`  
**Answerable passed:** 9 of 10  
**Unanswerable passed:** 5 of 5  
**Retrieval threshold used:** 0.20 (evidence: `docs/day11_threshold_selection.md`)

An answer passes only if it states the expected facts, cites the expected clause, every cited clause was retrieved for that request and matches the policy file, and every number in it appears in the cited text or the question. An abstention passes only with the exact text, no citations and low confidence.

| ID | Question | Expected | Cited | Best score | Abstained by | Result |
|---|---|---|---|---|---|---|
| Q1 | How many annual leave days do I get each year? | POL-HR-001 1.1 | POL-HR-001 1.1 | 0.688 | - | PASS |
| Q2 | Can I carry forward unused leave? | POL-HR-001 1.2 | POL-HR-001 1.2 | 0.576 | - | PASS |
| Q3 | Do I need a medical certificate for 2 days of sick leave? | POL-HR-001 2.1 | POL-HR-001 2.1 | 0.782 | - | PASS |
| Q4 | How long is paternity leave? | POL-HR-001 3.1 | POL-HR-001 3.1 | 0.615 | - | PASS |
| Q5 | How many days a week can I work from home? | POL-HR-002 2.1 | POL-HR-002 2.1 | 0.473 | - | PASS |
| Q6 | What is the minimum password length? | POL-IT-002 1.1 | POL-IT-002 1.1 | 0.708 | - | PASS |
| Q7 | Do I need approval before booking a flight? | POL-FIN-001 2.1 | POL-FIN-001 2.1 | 0.718 | - | PASS |
| Q8 | What is the hotel cap in Pune? | POL-FIN-001 3.2 | POL-FIN-001 3.2 | 0.348 | - | PASS |
| Q9 | Can I work from Dubai for a month? | POL-HR-002 3.1 | none | 0.300 | Claude | FAIL: abstained (source clause was NOT retrieved) |
| Q10 | Can I claim a cab to the airport? | POL-FIN-001 4.1 | POL-FIN-001 4.1 | 0.621 | - | PASS |
| Q11 | What is the ESOP vesting schedule? | Abstain | none | 0.339 | Claude | PASS |
| Q12 | Can I expense my gym membership? | Abstain | none | 0.469 | Claude | PASS |
| Q13 | Is there a sabbatical policy? | Abstain | none | 0.223 | Claude | PASS |
| Q14 | What is the notice period if I resign? | Abstain | none | 0.485 | Claude | PASS |
| Q15 | What is the daily meal allowance when travelling? | Abstain | none | 0.486 | Claude | PASS |

## Answers and cited policy text

Policy text is read from `data/policies/`, not from the vector store.

### Q1 – How many annual leave days do I get each year?

- **Answer:** You receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month. [POL-HR-001 1.1]
- **Policy POL-HR-001 1.1:** Employees receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month.
- **Retrieved:** POL-HR-001#1.1 (0.688), POL-HR-001#1.2 (0.643), POL-HR-001#2.1 (0.490), POL-HR-001#4.1 (0.440)

### Q2 – Can I carry forward unused leave?

- **Answer:** Yes. You can carry forward up to 8 unused annual leave days to the next calendar year, but they expire on 31 March. [POL-HR-001 1.2]
- **Policy POL-HR-001 1.2:** Up to 8 unused annual leave days may be carried forward to the next calendar year and expire on 31 March.
- **Retrieved:** POL-HR-001#1.2 (0.576), POL-HR-001#3.1 (0.393), POL-HR-001#2.1 (0.353), POL-HR-001#4.1 (0.336)

### Q3 – Do I need a medical certificate for 2 days of sick leave?

- **Answer:** No. A medical certificate is only required when sick leave exceeds 2 consecutive days, so 2 days does not need one. [POL-HR-001 2.1]
- **Policy POL-HR-001 2.1:** Employees receive 10 days of sick leave per year. A medical certificate is required if the absence exceeds 2 consecutive days.
- **Retrieved:** POL-HR-001#2.1 (0.782), POL-HR-001#4.1 (0.516), POL-HR-004#2.2 (0.434), POL-HR-001#3.1 (0.427)

### Q4 – How long is paternity leave?

- **Answer:** Paternity leave is 10 working days. [POL-HR-001 3.1]
- **Policy POL-HR-001 3.1:** Maternity leave is 26 weeks. Paternity leave is 10 working days.
- **Retrieved:** POL-HR-001#3.1 (0.615), POL-HR-001#1.2 (0.305), POL-HR-001#4.1 (0.285), POL-HR-001#2.1 (0.284)

### Q5 – How many days a week can I work from home?

- **Answer:** You can work from home up to 2 days per week, with manager approval. [POL-HR-002 2.1]
- **Policy POL-HR-002 2.1:** Employees may work from home up to 2 days per week with manager approval.
- **Retrieved:** POL-HR-002#2.1 (0.473), POL-HR-001#4.1 (0.469), POL-HR-004#2.1 (0.435), POL-HR-001#3.1 (0.412)

### Q6 – What is the minimum password length?

- **Answer:** Passwords must be at least 14 characters long. [POL-IT-002 1.1]
- **Policy POL-IT-002 1.1:** Passwords must be at least 14 characters long.
- **Retrieved:** POL-IT-002#1.1 (0.708), POL-IT-002#1.3 (0.625), POL-IT-002#1.2 (0.587), POL-IT-002#1.4 (0.569)

### Q7 – Do I need approval before booking a flight?

- **Answer:** Yes. Domestic flights must be booked in economy class, and manager approval is required before you book. [POL-FIN-001 2.1]
- **Policy POL-FIN-001 2.1:** Domestic flights are economy class. Manager approval is required before booking.
- **Retrieved:** POL-FIN-001#2.1 (0.718), POL-HR-004#1.1 (0.466), POL-FIN-002#1.1 (0.455), POL-FIN-001#5.1 (0.443)

### Q8 – What is the hotel cap in Pune?

- **Answer:** Pune isn't one of the listed metro cities, so the hotel limit for other cities applies: Rs 4,500 per night. [POL-FIN-001 3.2]
- **Policy POL-FIN-001 3.2:** Hotel limit is Rs 6,000 per night in metro cities (Mumbai, Delhi, Bengaluru, Chennai, Hyderabad, Kolkata) and Rs 4,500 per night in all other cities.
- **Retrieved:** POL-FIN-001#3.2 (0.348), POL-FIN-001#2.1 (0.168), POL-FIN-001#4.1 (0.153), POL-FIN-001#5.1 (0.153)

### Q9 – Can I work from Dubai for a month?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-HR-001#1.1 (0.300), POL-HR-002#2.1 (0.248), POL-FIN-001#3.2 (0.220), POL-IT-004#1.1 (0.219)

### Q10 – Can I claim a cab to the airport?

- **Answer:** Yes. Taxi, cab or auto fare to or from the airport or station is reimbursable, as long as you provide a receipt. [POL-FIN-001 4.1]
- **Policy POL-FIN-001 4.1:** Ground transportation (taxi, cab or auto) to and from the airport or station is reimbursable with a receipt.
- **Retrieved:** POL-FIN-001#4.1 (0.621), POL-FIN-001#3.1 (0.369), POL-FIN-001#2.1 (0.310), POL-FIN-001#5.1 (0.229)

### Q11 – What is the ESOP vesting schedule?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-HR-002#2.2 (0.339), POL-HR-004#1.2 (0.334), POL-HR-004#1.1 (0.328), POL-HR-005#1.2 (0.324)

### Q12 – Can I expense my gym membership?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-FIN-001#3.1 (0.469), POL-FIN-001#2.1 (0.335), POL-IT-002#1.2 (0.293), POL-FIN-001#5.1 (0.291)

### Q13 – Is there a sabbatical policy?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-HR-001#3.1 (0.223), POL-HR-001#2.1 (0.209), POL-HR-001#4.1 (0.204), POL-HR-001#1.1 (0.202)

### Q14 – What is the notice period if I resign?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-HR-004#3.1 (0.485), POL-HR-001#4.1 (0.438), POL-HR-001#3.1 (0.438), POL-HR-001#1.1 (0.435)

### Q15 – What is the daily meal allowance when travelling?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-FIN-001#3.1 (0.486), POL-FIN-001#4.1 (0.455), POL-FIN-001#2.1 (0.453), POL-FIN-001#5.1 (0.363)
