# Day 8 – Structured Output Results

**Run date:** 2026-12-23  
**Model:** `anthropic/claude-haiku-5.5` (CLAUDE_MODEL, via OpenRouter)  
**Settings:** temperature 0, max_tokens 500 (doubled on a retry after truncation), at most 2 attempts  
**Script:** `experiments/day8_structured_test.py` → `app/structured_output.py` (`get_structured_answer`)  
**Validation:** every reply parsed with `json.loads` and validated with `Answer.model_validate`; the fallback is a validated abstained `Answer`.

Questions Q1–Q13 are from Appendix B of the capstone guide (Q14 is a tool lookup and is not part of this test). Q15–Q21 are extra answerable questions. Context is read word for word from `data/policies`. Unanswerable questions get a related section that does not contain the answer.

## Summary

| Category | Count | Share |
|---|---|---|
| Valid first try | 20 | 100% |
| Valid after retry | 0 | 0% |
| Failed (fallback used) | 0 | 0% |
| **Total** | **20** | |

- **Schema-valid first try:** 20/20 (100%)
- **Schema-valid after retry:** 20/20 (100%)
- **Fallback used:** 0

## Results

| ID | Type | Question | Result | Fallback used | Failure logged | Abstained | Confidence | Citations | Expected citation | Expected cited | Answer |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Q1 | Answerable | How many annual leave days do I get each year? | Valid first try | no | none | false | high | POL-HR-001 1.1 | POL-HR-001 1.1 | yes | You receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month. |
| Q2 | Answerable | Can I carry forward unused leave? | Valid first try | no | none | false | high | POL-HR-001 1.2 | POL-HR-001 1.2 | yes | Yes. Up to 8 unused annual leave days can be carried forward to the next calendar year. Any carried-forward days expire on 31 March. |
| Q3 | Answerable | Do I need a medical certificate for 2 days of sick leave? | Valid first try | no | none | false | high | POL-HR-001 2.1 | POL-HR-001 2.1 | yes | No. Under policy POL-HR-001, a medical certificate is only required when sick leave exceeds 2 consecutive days. Two days is not more than 2, so you would not need one for that absence. |
| Q4 | Answerable | How long is paternity leave? | Valid first try | no | none | false | high | POL-HR-001 3.1 | POL-HR-001 3.1 | yes | Paternity leave is 10 working days. |
| Q5 | Answerable | How many days a week can I work from home? | Valid first try | no | none | false | high | POL-HR-002 2.1 | POL-HR-002 2.1 | yes | You can work from home up to 2 days per week, with your manager's approval. |
| Q6 | Answerable | What is the minimum password length? | Valid first try | no | none | false | high | POL-IT-002 1.1 | POL-IT-002 1.1 | yes | The minimum password length is 14 characters. |
| Q7 | Answerable | Do I need approval before booking a flight? | Valid first try | no | none | false | high | POL-FIN-001 2.1 | POL-FIN-001 2.1 | yes | Yes. Manager approval is required before you book a domestic flight. Domestic flights are also economy class. |
| Q8 | Multi-step | What is the hotel cap in Pune? | Valid first try | no | none | false | high | POL-FIN-001 3.2 | POL-FIN-001 3.2 | yes | The hotel cap in Pune is Rs 4,500 per night. Pune is not one of the listed metro cities, so the lower limit for all other cities applies. |
| Q9 | Multi-step | Can I work from Dubai for a month? | Valid first try | no | none | false | high | POL-HR-002 3.1 | POL-HR-002 3.1 | yes | Working from outside India is not permitted without prior written approval from HR. Dubai is outside India, so you would need to get written approval from HR before working there for a month. |
| Q10 | Multi-step | Can I claim a cab to the airport? | Valid first try | no | none | false | high | POL-FIN-001 4.1 | POL-FIN-001 4.1 | yes | Yes. Ground transportation such as a taxi, cab or auto to and from the airport or station is reimbursable, but you need to include a receipt. |
| Q11 | Unanswerable | What is the ESOP vesting schedule? | Valid first try | no | none | true | low | [] | none | n/a | I could not find this in the current policies. |
| Q12 | Unanswerable | Can I expense my gym membership? | Valid first try | no | none | true | low | [] | none | n/a | I could not find this in the current policies. |
| Q13 | Unanswerable | Is there a sabbatical policy? | Valid first try | no | none | true | low | [] | none | n/a | I could not find this in the current policies. |
| Q15 | Answerable | Who approves a purchase of Rs 30,000? | Valid first try | no | none | false | high | POL-FIN-002 3.1 | POL-FIN-002 3.1 | yes | A purchase of Rs 30,000 is approved by the department manager, since purchases up to Rs 50,000 fall under that approval level. |
| Q16 | Answerable | Do I have to declare a gift worth Rs 3,000 from a vendor? | Valid first try | no | none | false | high | POL-HR-003 3.1 | POL-HR-003 3.1 | yes | Yes. Gifts from vendors or clients worth more than Rs 2,000 must be declared to HR, and they may not be accepted without written approval. Since your gift is Rs 3,000, it falls above that limit. |
| Q17 | Answerable | How long is the probation period? | Valid first try | no | none | false | high | POL-HR-004 3.1 | POL-HR-004 3.1 | yes | The probation period is 6 months. Your manager confirms or extends probation within 10 working days of its end. |
| Q18 | Answerable | When are performance reviews held? | Valid first try | no | none | false | high | POL-HR-005 1.1 | POL-HR-005 1.1 | yes | Performance reviews are held twice a year, in April and October. |
| Q19 | Answerable | How many failed sign-in attempts lock my account? | Valid first try | no | none | false | high | POL-IT-002 1.4 | POL-IT-002 1.4 | yes | Your account is locked after 5 failed sign-in attempts. |
| Q20 | Answerable | How is data without a label classified? | Valid first try | no | none | false | high | POL-IT-003 1.2 | POL-IT-003 1.2 | yes | Data without a label is treated as Internal by default. |
| Q21 | Multi-step | How quickly must I report a phishing email? | Valid first try | no | none | false | high | POL-SEC-001 1.1, POL-SEC-001 2.1 | POL-SEC-001 2.1 | yes | You must report a phishing email to Information Security within 1 hour of discovering it. You can report it through the security portal or the security hotline. |

**Columns:** *Result* comes from what `get_structured_answer` logged (retry warning / fallback error). *Failure logged* is the failure type of each failed attempt; raw model output is never logged or shown. *Expected cited* checks whether the citations include the expected policy section; it is a quality note, not part of the schema result.
