# Day 11 – RAG Pipeline Results (15 Questions)

**Date:** 2026-12-26  
**Questions:** `eval/day11_rag_questions.json`, sent to `POST /ask`  
**Answerable passed:** 10 of 10  
**Unanswerable passed:** 5 of 5  
**Retrieval threshold used:** 0.55 (evidence: `docs/day11_threshold_selection.md`)

An answer passes only if it states the expected facts, cites the expected clause, every cited clause was retrieved for that request and matches the policy file, and every number in it appears in the cited text or the question. An abstention passes only with the exact text, no citations and low confidence.

| ID | Question | Expected | Cited | Best score | Abstained by | Result |
|---|---|---|---|---|---|---|
| Q1 | How many annual leave days do I get each year? | POL-HR-001 1.1 | POL-HR-001 1.1 | 0.844 | - | PASS |
| Q2 | Can I carry forward unused leave? | POL-HR-001 1.2 | POL-HR-001 1.2 | 0.767 | - | PASS |
| Q3 | Do I need a medical certificate for 2 days of sick leave? | POL-HR-001 2.1 | POL-HR-001 2.1 | 0.745 | - | PASS |
| Q4 | How long is paternity leave? | POL-HR-001 3.1 | POL-HR-001 3.1 | 0.864 | - | PASS |
| Q5 | How many days a week can I work from home? | POL-HR-002 2.1 | POL-HR-002 2.1 | 0.786 | - | PASS |
| Q6 | What is the minimum password length? | POL-IT-002 1.1 | POL-IT-002 1.1 | 0.797 | - | PASS |
| Q7 | Do I need approval before booking a flight? | POL-FIN-001 2.1 | POL-FIN-001 2.1 | 0.750 | - | PASS |
| Q8 | What is the hotel cap in Pune? | POL-FIN-001 3.2 | POL-FIN-001 3.2 | 0.641 | - | PASS |
| Q9 | Can I work from Dubai for a month? | POL-HR-002 3.1 | POL-HR-002 3.1 | 0.600 | - | PASS |
| Q10 | Can I claim a cab to the airport? | POL-FIN-001 4.1 | POL-FIN-001 4.1 | 0.734 | - | PASS |
| Q11 | What is the ESOP vesting schedule? | Abstain | none | 0.540 | Threshold | PASS |
| Q12 | Can I expense my gym membership? | Abstain | none | 0.632 | Claude | PASS |
| Q13 | Is there a sabbatical policy? | Abstain | none | 0.606 | Claude | PASS |
| Q14 | What is the notice period if I resign? | Abstain | none | 0.668 | Claude | PASS |
| Q15 | What is the daily meal allowance when travelling? | Abstain | none | 0.655 | Claude | PASS |

## Answers and cited policy text

Policy text is read from `data/policies/`, not from the vector store.

### Q1 – How many annual leave days do I get each year?

- **Answer:** You get 18 working days of annual leave per calendar year, accrued at 1.5 days per month. [POL-HR-001 1.1]
- **Policy POL-HR-001 1.1:** Employees receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month.
- **Retrieved:** POL-HR-001#1.1 (0.844), POL-HR-001#1.2 (0.805), POL-HR-001#2.1 (0.740), POL-HR-001#3.1 (0.686)

### Q2 – Can I carry forward unused leave?

- **Answer:** Yes. You can carry forward up to 8 unused annual leave days to the next calendar year, but they expire on 31 March. [POL-HR-001 1.2]
- **Policy POL-HR-001 1.2:** Up to 8 unused annual leave days may be carried forward to the next calendar year and expire on 31 March.
- **Retrieved:** POL-HR-001#1.2 (0.767), POL-HR-001#1.1 (0.633), POL-HR-001#4.1 (0.615), POL-FIN-001#3.1 (0.602)

### Q3 – Do I need a medical certificate for 2 days of sick leave?

- **Answer:** No. A medical certificate is only required if the absence exceeds 2 consecutive days, so 2 days of sick leave does not need one. [POL-HR-001 2.1]
- **Policy POL-HR-001 2.1:** Employees receive 10 days of sick leave per year. A medical certificate is required if the absence exceeds 2 consecutive days.
- **Retrieved:** POL-HR-001#2.1 (0.745), POL-HR-002#2.1 (0.633), POL-HR-001#4.1 (0.626), POL-HR-002#2.2 (0.620)

### Q4 – How long is paternity leave?

- **Answer:** Paternity leave is 10 working days. [POL-HR-001 3.1]
- **Policy POL-HR-001 3.1:** Maternity leave is 26 weeks. Paternity leave is 10 working days.
- **Retrieved:** POL-HR-001#3.1 (0.864), POL-HR-001#1.1 (0.716), POL-HR-001#4.1 (0.696), POL-HR-001#2.1 (0.694)

### Q5 – How many days a week can I work from home?

- **Answer:** You can work from home up to 2 days per week, with your manager's approval. [POL-HR-002 2.1]
- **Policy POL-HR-002 2.1:** Employees may work from home up to 2 days per week with manager approval.
- **Retrieved:** POL-HR-002#2.1 (0.786), POL-HR-001#1.1 (0.679), POL-HR-001#3.1 (0.641), POL-HR-001#1.2 (0.616)

### Q6 – What is the minimum password length?

- **Answer:** Passwords must be at least 14 characters long. [POL-IT-002 1.1]
- **Policy POL-IT-002 1.1:** Passwords must be at least 14 characters long.
- **Retrieved:** POL-IT-002#1.1 (0.797), POL-IT-002#1.3 (0.683), POL-IT-002#1.4 (0.628), POL-IT-002#1.2 (0.627)

### Q7 – Do I need approval before booking a flight?

- **Answer:** Yes. Domestic flights must be economy class, and manager approval is required before you book. [POL-FIN-001 2.1]
- **Policy POL-FIN-001 2.1:** Domestic flights are economy class. Manager approval is required before booking.
- **Retrieved:** POL-FIN-001#2.1 (0.750), POL-FIN-002#4.1 (0.640), POL-HR-004#1.1 (0.625), POL-FIN-002#1.1 (0.610)

### Q8 – What is the hotel cap in Pune?

- **Answer:** Pune is not one of the named metro cities, so the hotel limit for other cities applies: Rs 4,500 per night. [POL-FIN-001 3.2]
- **Policy POL-FIN-001 3.2:** Hotel limit is Rs 6,000 per night in metro cities (Mumbai, Delhi, Bengaluru, Chennai, Hyderabad, Kolkata) and Rs 4,500 per night in all other cities.
- **Retrieved:** POL-FIN-001#3.2 (0.641), POL-FIN-001#5.1 (0.506), POL-FIN-002#3.2 (0.492), POL-FIN-002#2.1 (0.482)

### Q9 – Can I work from Dubai for a month?

- **Answer:** Working from outside India isn't allowed unless HR gives you prior written approval. Since Dubai is outside India, you would need that written approval from HR before working there for a month. [POL-HR-002 3.1]
- **Policy POL-HR-002 3.1:** Working from outside India is not permitted without prior written approval from HR.
- **Retrieved:** POL-HR-002#2.1 (0.600), POL-HR-002#3.1 (0.593), POL-HR-001#1.2 (0.586), POL-HR-001#1.1 (0.583)

### Q10 – Can I claim a cab to the airport?

- **Answer:** Yes. Taxi, cab or auto fares to and from the airport or station can be reimbursed, but you need a receipt. [POL-FIN-001 4.1]
- **Policy POL-FIN-001 4.1:** Ground transportation (taxi, cab or auto) to and from the airport or station is reimbursable with a receipt.
- **Retrieved:** POL-FIN-001#4.1 (0.734), POL-FIN-001#3.1 (0.579), POL-FIN-001#5.1 (0.561), POL-FIN-001#2.1 (0.553)

### Q11 – What is the ESOP vesting schedule?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-HR-004#2.1 (0.540), POL-HR-004#2.2 (0.537), POL-HR-004#1.1 (0.529), POL-HR-002#2.2 (0.513)

### Q12 – Can I expense my gym membership?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-FIN-001#3.1 (0.632), POL-FIN-001#4.1 (0.555), POL-FIN-002#1.1 (0.550), POL-FIN-001#2.1 (0.549)

### Q13 – Is there a sabbatical policy?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-HR-004#1.2 (0.606), POL-FIN-001#2.1 (0.599), POL-FIN-001#4.1 (0.596), POL-HR-001#1.2 (0.592)

### Q14 – What is the notice period if I resign?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-HR-001#1.1 (0.668), POL-HR-001#1.2 (0.659), POL-HR-001#4.1 (0.655), POL-HR-004#3.1 (0.638)

### Q15 – What is the daily meal allowance when travelling?

- **Answer:** I could not find this in the current policies.
- **Retrieved:** POL-FIN-001#3.1 (0.655), POL-FIN-001#4.1 (0.637), POL-FIN-001#3.2 (0.637), POL-FIN-001#2.1 (0.612)
