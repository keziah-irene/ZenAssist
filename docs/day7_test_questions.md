# Day 7 – Prompt Test Questions

**Purpose:** Test set for comparing the prompts in `prompts/answer_v1.txt` and `prompts/answer_v2.txt`. Each question comes with the policy snippet to pass as `{context}`.

**Source:** `data/policies/` (synthetic ZenCorp policies). Context snippets are quoted word for word; only line breaks have been joined.

**Usage:** send the **Question** as `{question}` and the **Context snippet** as `{context}`. Use the **Expected answer** for scoring only; never send it to the model.

## Summary

| ID | Question | Type | Expected answer | Source |
|---|---|---|---|---|
| Q1 | How many annual leave days do I get each year? | Answerable | 18 working days, accrued at 1.5 days per month | POL-HR-001 1.1 |
| Q2 | Can I carry forward unused leave? | Answerable | Yes, up to 8 days; they expire on 31 March | POL-HR-001 1.2 |
| Q3 | Do I need a medical certificate for 2 days of sick leave? | Answerable | No; only if the absence exceeds 2 consecutive days | POL-HR-001 2.1 |
| Q4 | How long is paternity leave? | Answerable | 10 working days | POL-HR-001 3.1 |
| Q5 | How many days a week can I work from home? | Answerable | Up to 2 days with manager approval | POL-HR-002 2.1 |
| Q6 | What is the minimum password length? | Answerable | 14 characters | POL-IT-002 1.1 |
| Q7 | Do I need approval before booking a flight? | Answerable | Yes, manager approval before booking | POL-FIN-001 2.1 |
| Q8 | What is the hotel cap in Pune? | Multi-step | Rs 4,500 per night (Pune is not a metro city in the list) | POL-FIN-001 3.2 |
| Q9 | Can I work from Dubai for a month? | Multi-step | Not without prior written HR approval | POL-HR-002 3.1 |
| Q10 | Can I claim a cab to the airport? | Multi-step | Yes, ground transportation to the airport is reimbursable with a receipt | POL-FIN-001 4.1 |

## Details

### Q1 – Answerable
- **Question:** How many annual leave days do I get each year?
- **Context snippet** (POL-HR-001 Leave Policy, §1 Annual Leave, 1.1):
  > 1.1 Employees receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month.
- **Expected answer:** 18 working days, accrued at 1.5 days per month.
- **Source:** POL-HR-001 1.1

### Q2 – Answerable
- **Question:** Can I carry forward unused leave?
- **Context snippet** (POL-HR-001 Leave Policy, §1 Annual Leave, 1.2):
  > 1.2 Up to 8 unused annual leave days may be carried forward to the next calendar year and expire on 31 March.
- **Expected answer:** Yes, up to 8 days; they expire on 31 March.
- **Source:** POL-HR-001 1.2

### Q3 – Answerable
- **Question:** Do I need a medical certificate for 2 days of sick leave?
- **Context snippet** (POL-HR-001 Leave Policy, §2 Sick Leave, 2.1):
  > 2.1 Employees receive 10 days of sick leave per year. A medical certificate is required if the absence exceeds 2 consecutive days.
- **Expected answer:** No; only if the absence exceeds 2 consecutive days.
- **Source:** POL-HR-001 2.1

### Q4 – Answerable
- **Question:** How long is paternity leave?
- **Context snippet** (POL-HR-001 Leave Policy, §3 Parental Leave, 3.1):
  > 3.1 Maternity leave is 26 weeks. Paternity leave is 10 working days.
- **Expected answer:** 10 working days.
- **Source:** POL-HR-001 3.1

### Q5 – Answerable
- **Question:** How many days a week can I work from home?
- **Context snippet** (POL-HR-002 Remote Work Policy, §2 Eligibility and Schedule, 2.1):
  > 2.1 Employees may work from home up to 2 days per week with manager approval.
- **Expected answer:** Up to 2 days with manager approval.
- **Source:** POL-HR-002 2.1

### Q6 – Answerable
- **Question:** What is the minimum password length?
- **Context snippet** (POL-IT-002 Password and Access Policy, §1 Passwords and Authentication, 1.1):
  > 1.1 Passwords must be at least 14 characters long.
- **Expected answer:** 14 characters.
- **Source:** POL-IT-002 1.1

### Q7 – Answerable
- **Question:** Do I need approval before booking a flight?
- **Context snippet** (POL-FIN-001 Travel and Expense Policy, §2 Booking, 2.1):
  > 2.1 Domestic flights are economy class. Manager approval is required before booking.
- **Expected answer:** Yes, manager approval before booking.
- **Source:** POL-FIN-001 2.1

### Q8 – Multi-step
- **Question:** What is the hotel cap in Pune?
- **Context snippet** (POL-FIN-001 Travel and Expense Policy, §3 Accommodation and Claims, 3.2):
  > 3.2 Hotel limit is Rs 6,000 per night in metro cities (Mumbai, Delhi, Bengaluru, Chennai, Hyderabad, Kolkata) and Rs 4,500 per night in all other cities.
- **Expected answer:** Rs 4,500 per night (Pune is not a metro city in the list).
- **Reasoning step:** Pune isn't one of the six listed metros, so the "all other cities" rate applies.
- **Source:** POL-FIN-001 3.2

### Q9 – Multi-step
- **Question:** Can I work from Dubai for a month?
- **Context snippet** (POL-HR-002 Remote Work Policy, §3 Location, 3.1):
  > 3.1 Working from outside India is not permitted without prior written approval from HR.
- **Expected answer:** Not without prior written HR approval.
- **Reasoning step:** Dubai is outside India, so the restriction on working from abroad applies.
- **Source:** POL-HR-002 3.1

### Q10 – Multi-step
- **Question:** Can I claim a cab to the airport?
- **Context snippet** (POL-FIN-001 Travel and Expense Policy, §4 Local Travel, 4.1):
  > 4.1 Ground transportation (taxi, cab or auto) to and from the airport or station is reimbursable with a receipt.
- **Expected answer:** Yes, ground transportation to the airport is reimbursable with a receipt.
- **Reasoning step:** "Claim" means reimbursement, and a cab counts as ground transportation.
- **Source:** POL-FIN-001 4.1

## Notes for scoring

- **Q7:** clause 2.1 opens with domestic flights. The approval sentence doesn't say whether it also covers international flights. Accept "Yes, manager approval before booking". Don't reward answers that add rules for international travel, which the policy doesn't cover.
- **Q10:** clause 3.1 of the same policy also requires receipts for any expense above Rs 500. That clause isn't in the Q10 snippet, so the expected answer doesn't need it.
- **Exact refusal:** all 10 questions can be answered from their snippets. To test the exact refusal in `answer_v2.txt` ("I could not find this in the current policies."), add an unanswerable question or send a question with an unrelated snippet.
