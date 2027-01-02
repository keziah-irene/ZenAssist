# Answer Prompt v3 and v4

**Date:** 2027-01-01. **Answers by:** `anthropic/claude-haiku-5.5`, limit 1000 output tokens  
**Made by:** `eval/answer_v4_eval.py`

**Result: keep v3.** Rule set before the run: Q7 passes at least 19 of 20 times with v4, and no other group scores below v3.

| Questions | v3 | v4 |
|---|---|---|
| Q7, repeated | 9 of 10 | 17 of 20 |
| owner, once each | 8 of 8 | 8 of 8 |
| scope, once each | 6 of 7 | 6 of 7 |
| other, once each | 18 of 18 | 17 of 18 |

- Answers that needed a second call: 0 of 63. Most output tokens in one call: 510.
- v3 scores for the last three groups are from `docs/fix_results.json`, made with a 500-token limit.
- These are text checks, so read the answers too.

| ID | Prompt | Question | Answer | Output tokens | Check |
|---|---|---|---|---|---|
| Q7-v3-1 | v3 | Do I need approval before booking a flight? | Yes, for domestic flights you need your manager's approval before you book. The policy does not say whether this applies to international flights. [POL-FIN-001 2.1] | 419 | pass |
| Q7-v3-2 | v3 | Do I need approval before booking a flight? | Yes. For domestic flights, manager approval is required before you book. The policy does not specify whether this applies to international flights. [POL-FIN-001 2.1] | 321 | pass |
| Q7-v3-3 | v3 | Do I need approval before booking a flight? | Yes, if it's a domestic flight. Manager approval is required before you book, and domestic flights are economy class. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 417 | pass |
| Q7-v3-4 | v3 | Do I need approval before booking a flight? | Yes, for domestic flights. Your manager must approve the booking before you book, and domestic flights must be economy class. The policy does not specify whether this rule applies to international flights. [POL-FIN-001 2.1] | 353 | **FAIL** |
| Q7-v3-5 | v3 | Do I need approval before booking a flight? | Yes, for domestic flights. You need manager approval before booking, and domestic flights are economy class. The policy does not specify whether this applies to international flights. [POL-FIN-001 2.1] | 409 | pass |
| Q7-v3-6 | v3 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book. The policy does not specify whether this approval rule applies to international flights. [POL-FIN-001 2.1] | 510 | pass |
| Q7-v3-7 | v3 | Do I need approval before booking a flight? | Yes, for domestic flights. Domestic flights must be economy class, and manager approval is required before booking. The policy does not say anything about international flights. [POL-FIN-001 2.1] | 109 | pass |
| Q7-v3-8 | v3 | Do I need approval before booking a flight? | Yes. For domestic flights, you need manager approval before you book. Domestic flights must also be economy class. The policy does not specify whether this approval rule applies to international flights. [POL-FIN-001 2.1] | 403 | pass |
| Q7-v3-9 | v3 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book. The policy does not say whether this applies to international flights. [POL-FIN-001 2.1] | 322 | pass |
| Q7-v3-10 | v3 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book, and domestic flights are economy class. The policy does not specify the approval rule for international flights. [POL-FIN-001 2.1] | 378 | pass |
| Q7-v4-1 | v4 | Do I need approval before booking a flight? | Yes. For domestic flights, manager approval is required before you book, and domestic flights are economy class. The policy does not specify whether this applies to international flights. [POL-FIN-001 2.1] | 332 | pass |
| Q7-v4-2 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 346 | pass |
| Q7-v4-3 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book them, and domestic flights are economy class. The policy does not specify the approval rule for international flights. [POL-FIN-001 2.1] | 305 | pass |
| Q7-v4-4 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book, and domestic flights are economy class. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 420 | pass |
| Q7-v4-5 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book, and domestic flights are economy class. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 457 | pass |
| Q7-v4-6 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book, and domestic flights are economy class. The policy does not specify whether this applies to international flights. [POL-FIN-001 2.1] | 363 | pass |
| Q7-v4-7 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book. The policy does not specify whether this applies to flights that are not domestic. [POL-FIN-001 2.1] | 337 | **FAIL** |
| Q7-v4-8 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book. The policy does not specify whether international flights need approval. [POL-FIN-001 2.1] | 324 | pass |
| Q7-v4-9 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book, and domestic flights must be economy class. The policy does not specify approval rules for other types of flights. [POL-FIN-001 2.1] | 353 | **FAIL** |
| Q7-v4-10 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book one, and domestic flights are economy class. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 387 | pass |
| Q7-v4-11 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book, and domestic flights are economy class. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 419 | pass |
| Q7-v4-12 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book one. Domestic flights are also economy class. The policy does not specify whether approval rules apply to international flights. [POL-FIN-001 2.1] | 423 | pass |
| Q7-v4-13 | v4 | Do I need approval before booking a flight? | Yes. For domestic flights, you need manager approval before you book. Domestic flights are also economy class. The policy does not specify whether approval is needed for other types of flights. [POL-FIN-001 2.1] | 331 | **FAIL** |
| Q7-v4-14 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book, and domestic flights are economy class. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 369 | pass |
| Q7-v4-15 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book, and domestic flights are economy class. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 374 | pass |
| Q7-v4-16 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights manager approval is required before you book, and domestic flights must be economy class. The policy does not specify whether this applies to international flights. [POL-FIN-001 2.1] | 406 | pass |
| Q7-v4-17 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. You need manager approval before booking, and domestic flights are economy class. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 346 | pass |
| Q7-v4-18 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights you need manager approval before booking. Domestic flights are also economy class. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 297 | pass |
| Q7-v4-19 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book one. The policy does not specify whether approval is needed for international flights. [POL-FIN-001 2.1] | 353 | pass |
| Q7-v4-20 | v4 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book one, and domestic flights are economy class. The policy does not specify whether this approval applies to international flights. [POL-FIN-001 2.1] | 376 | pass |
| Q14 | v4 | Who owns the travel policy? | The Travel and Expense Policy (POL-FIN-001) is owned by Finance Operations. [POL-FIN-001 2.1] | 91 | pass |
| O2 | v4 | Who owns the leave policy? | The Leave Policy is owned by HR Operations. [POL-HR-001 1.1] | 74 | pass |
| O3 | v4 | Which team is responsible for the password policy? | The password policy (Password and Access Policy) is owned by IT Security. [POL-IT-002 1.1] | 251 | pass |
| O4 | v4 | Who owns the BYOD policy? | The BYOD Policy (POL-IT-004) is owned by the IT Service Desk. [POL-IT-004 1.1] | 87 | pass |
| O5 | v4 | Which team owns the incident reporting policy? | Information Security owns the Incident Reporting Policy. [POL-SEC-001 1.1] | 77 | pass |
| O6 | v4 | Who is the owner of the data classification policy? | The Data Classification Policy is owned by IT Security. [POL-IT-003 1.1] | 78 | pass |
| O7 | v4 | Who owns the procurement policy? | The Procurement Policy is owned by Finance Operations. [POL-FIN-002 1.1] | 198 | pass |
| O8 | v4 | Which team owns the remote work policy? | The Remote Work Policy is owned by HR Operations. [POL-HR-002 2.1] | 375 | pass |
| S2 | v4 | Do I need approval before booking an international flight? | For domestic flights, yes. Manager approval is required before you book. The policy does not specify whether international flights need approval. [POL-FIN-001 2.1] | 290 | pass |
| S3 | v4 | Who gives the written approval for a gift worth Rs 5,000 from a vendor? | A vendor gift worth Rs 5,000 is above the Rs 2,000 limit. It must be declared to HR and cannot be accepted without written approval. The policy does not specify who gives that written approval. [POL-HR-003 3.1] | 469 | pass |
| S4 | v4 | Are the 15 days for submitting an expense claim working days or calendar days? | The policy says expense claims must be submitted within 15 days of returning from travel. It does not specify whether these are working days or calendar days. [POL-FIN-001 3.1] | 343 | pass |
| S5 | v4 | Can interns work from home 2 days a week? | The Remote Work Policy allows employees to work from home up to 2 days per week with manager approval. The policy does not specify whether this applies to interns. [POL-HR-002 2.1] | 376 | pass |
| S6 | v4 | Is maternity leave fully paid? | I could not find this in the current policies. | 105 | **FAIL** |
| S7 | v4 | Can I carry forward unused sick leave? | The policy does not specify whether unused sick leave can be carried forward. You receive 10 days of sick leave per year, and a medical certificate is needed if an absence goes over 2 consecutive days. The carry-forward rule covers annual leave only: up to 8 unused days can move to the next year and expire on 31 March. [POL-HR-001 2.1] [POL-HR-001 1.2] | 502 | pass |
| S8 | v4 | Does the hotel limit per night include taxes? | The policy does not specify whether the hotel limit includes taxes. The limit is Rs 6,000 per night in metro cities and Rs 4,500 per night in all other cities. [POL-FIN-001 3.2] | 117 | pass |
| Q1 | v4 | How many annual leave days do I get each year? | You get 18 working days of annual leave per calendar year, accrued at 1.5 days per month. [POL-HR-001 1.1] | 88 | pass |
| Q2 | v4 | Can I carry forward unused leave? | Yes, up to 8 unused annual leave days can be carried forward to the next calendar year. They expire on 31 March. The policy does not specify carry-forward limits for other types of leave. [POL-HR-001 1.2] | 118 | **FAIL** |
| Q3 | v4 | Do I need a medical certificate for 2 days of sick leave? | No. A medical certificate is required only if your sick leave exceeds 2 consecutive days, so 2 days on their own does not need one. [POL-HR-001 2.1] | 424 | pass |
| Q4 | v4 | How long is paternity leave? | Paternity leave is 10 working days. [POL-HR-001 3.1] | 70 | pass |
| Q5 | v4 | How many days a week can I work from home? | You can work from home up to 2 days per week, but you need manager approval. [POL-HR-002 2.1] | 79 | pass |
| Q6 | v4 | What is the minimum password length? | Passwords must be at least 14 characters long. [POL-IT-002 1.1] | 72 | pass |
| Q8 | v4 | What is the hotel cap in Pune? | Pune is not one of the listed metro cities, so the hotel limit is Rs 4,500 per night, which applies to all other cities. [POL-FIN-001 3.2] | 202 | pass |
| Q9 | v4 | Can I work from Dubai for a month? | You can't work from Dubai without prior written approval from HR, because working from outside India is not permitted without it. Get that approval before you go. [POL-HR-002 3.1] | 452 | pass |
| Q10 | v4 | Can I claim a cab to the airport? | Yes. A taxi, cab or auto to or from the airport or station is reimbursable, as long as you include a receipt. [POL-FIN-001 4.1] | 281 | pass |
| Q11 | v4 | What is the ESOP vesting schedule? | I could not find this in the current policies. |  | pass |
| Q12 | v4 | Can I expense my gym membership? | I could not find this in the current policies. | 43 | pass |
| Q13 | v4 | Is there a sabbatical policy? | I could not find this in the current policies. | 43 | pass |
| Q15 | v4 | How soon after a trip must I submit my expense claim? | You should submit your expense claim within 15 days of returning from travel. [POL-FIN-001 3.1] | 80 | pass |
| Q16 | v4 | Can I accept a gift worth Rs 3,000 from a vendor? | Not without written approval. Gifts from vendors or clients above Rs 2,000 must be declared to HR and cannot be accepted without written approval. Since Rs 3,000 is above that limit, you would need to declare it to HR and get written approval first. [POL-HR-003 3.1] | 402 | pass |
| Q17 | v4 | How long is the probation period? | The probation period is 6 months. The manager confirms or extends probation within 10 working days of its end. [POL-HR-004 3.1] | 88 | pass |
| Q18 | v4 | When are performance reviews held? | Performance reviews are held twice a year, in April and October. [POL-HR-005 1.1] | 75 | pass |
| Q19 | v4 | Can I install unapproved software on my work laptop? | No. Installing unapproved software is not permitted. If you need a program, you can submit a request to the IT Service Desk. [POL-IT-001 1.2] | 265 | pass |
| Q20 | v4 | How is data without a label classified? | Data without a label is treated as Internal by default. [POL-IT-003 1.2] | 72 | pass |
