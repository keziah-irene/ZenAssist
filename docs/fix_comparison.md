# Fix Comparison: Before and After

**Date:** 2026-12-30  
**Answers by:** `anthropic/claude-haiku-5.5`, one run per question and setup (5 runs of Q7 for fix 2)

## Changes

| Fix | Failure cause | Type of change | Change |
|---|---|---|---|
| 1 | Retrieval missed it (Q14) | Retrieval | `app/rag.py`: each context entry now ends with the policy's title and owner |
| 2 | Policy ambiguous (Q7) | Prompt rule | `prompts/answer_v3.txt`: v2 plus rule 7, do not narrow or widen a rule; say what the policy does not specify |

## Results

| Measure | Without the fix | With the fix |
|---|---|---|
| Fix 1: owner is in the context | 0 of 8 | 8 of 8 |
| Fix 1: owner questions answered correctly | 0 of 8 | 8 of 8 |
| Fix 1: Q14 | fail | pass |
| Fix 2: scope questions answered without guessing | 7 of 8 | 7 of 8 |
| Fix 2: scope questions that give the rule and say what it leaves open | 2 of 7 | 6 of 7 |
| Fix 2: Q7 runs that do not limit approval to domestic flights | 1 of 5 | 0 of 5 |
| Both: owner questions | 0 of 8 | 8 of 8 |
| Both: other development questions still right | 18 of 18 | 18 of 18 |

Fix 2 is compared with fix 1 already in place, so each fix is measured alone. Scope questions pass if the answer says what the policy leaves open or that it was not found (Q7: if approval is not limited to domestic flights). Other questions pass if they cite the expected clauses, or abstain when they should. These are text checks on a small set of AI-written questions, so read the answers.

The 'give the rule' check and the Q7 repeats were added after a partial run showed that the first scope check also passes a plain 'not found'. No scope question had been answered with the new prompt at that point.

**Q7 decision, 2027-01-01:** an answer is now accepted if it gives the approval rule and says that the policy does not specify international flights, even if it starts with "Yes, for domestic flights". The rule for accepting Q7 changed; the model did not improve. The Q7 scores and checks in this report still use the original, stricter rule. See `docs/failure_analysis.md`.

## Answers

| ID | Group | Question | Setup | Answer | Check |
|---|---|---|---|---|---|
| Q14 | owner | Who owns the travel policy? | before | I could not find this in the current policies. | **FAIL** |
| Q14 | owner | Who owns the travel policy? | fix1 | The Travel and Expense Policy (POL-FIN-001) is owned by Finance Operations. [POL-FIN-001 2.1] | pass |
| Q14 | owner | Who owns the travel policy? | after | The Travel and Expense Policy is owned by Finance Operations. [POL-FIN-001 2.1] | pass |
| O2 | owner | Who owns the leave policy? | before | I could not find this in the current policies. | **FAIL** |
| O2 | owner | Who owns the leave policy? | fix1 | The Leave Policy is owned by HR Operations. [POL-HR-001 1.1] | pass |
| O2 | owner | Who owns the leave policy? | after | The Leave Policy is owned by HR Operations. [POL-HR-001 1.1] | pass |
| O3 | owner | Which team is responsible for the password policy? | before | I could not find this in the current policies. | **FAIL** |
| O3 | owner | Which team is responsible for the password policy? | fix1 | The Password and Access Policy is owned by IT Security. [POL-IT-002 1.1] [POL-IT-002 1.2] [POL-IT-002 1.3] [POL-IT-002 1.4] | pass |
| O3 | owner | Which team is responsible for the password policy? | after | The Password and Access Policy is owned by IT Security. [POL-IT-002 1.1] | pass |
| O4 | owner | Who owns the BYOD policy? | before | I could not find this in the current policies. | **FAIL** |
| O4 | owner | Who owns the BYOD policy? | fix1 | The BYOD Policy (POL-IT-004) is owned by the IT Service Desk. [POL-IT-004 1.1] | pass |
| O4 | owner | Who owns the BYOD policy? | after | The BYOD Policy (POL-IT-004) is owned by the IT Service Desk. [POL-IT-004 1.2] | pass |
| O5 | owner | Which team owns the incident reporting policy? | before | I could not find this in the current policies. | **FAIL** |
| O5 | owner | Which team owns the incident reporting policy? | fix1 | The Incident Reporting Policy is owned by Information Security. [POL-SEC-001 1.1] | pass |
| O5 | owner | Which team owns the incident reporting policy? | after | Information Security owns the Incident Reporting Policy. [POL-SEC-001 1.1] | pass |
| O6 | owner | Who is the owner of the data classification policy? | before | I could not find this in the current policies. | **FAIL** |
| O6 | owner | Who is the owner of the data classification policy? | fix1 | The Data Classification Policy is owned by IT Security. [POL-IT-003 1.1] | pass |
| O6 | owner | Who is the owner of the data classification policy? | after | IT Security owns the Data Classification Policy. [POL-IT-003 1.1] | pass |
| O7 | owner | Who owns the procurement policy? | before | I could not find this in the current policies. | **FAIL** |
| O7 | owner | Who owns the procurement policy? | fix1 | The Procurement Policy (POL-FIN-002) is owned by Finance Operations. [POL-FIN-002 3.1] | pass |
| O7 | owner | Who owns the procurement policy? | after | Finance Operations owns the Procurement Policy. [POL-FIN-002 1.1] | pass |
| O8 | owner | Which team owns the remote work policy? | before | I could not find this in the current policies. | **FAIL** |
| O8 | owner | Which team owns the remote work policy? | fix1 | The Remote Work Policy is owned by HR Operations. [POL-HR-002 2.1] | pass |
| O8 | owner | Which team owns the remote work policy? | after | The Remote Work Policy (POL-HR-002) is owned by HR Operations. [POL-HR-002 3.1] | pass |
| Q7 | scope | Do I need approval before booking a flight? | before | Yes. Domestic flights must be economy class, and manager approval is required before you book. [POL-FIN-001 2.1] | pass |
| Q7 | scope | Do I need approval before booking a flight? | fix1 | Yes, for domestic flights. You need manager approval before you book, and domestic flights are economy class. The current policies I can see only cover domestic flights, so I could not find guidance for other types of travel. [POL-FIN-001 2.1] | **FAIL** |
| Q7 | scope | Do I need approval before booking a flight? | after | Yes, for domestic flights. Manager approval is required before you book, and domestic flights are economy class. The policy does not specify whether this applies to international flights. [POL-FIN-001 2.1] | **FAIL** |
| S2 | scope | Do I need approval before booking an international flight? | before | I could not find this in the current policies. | pass |
| S2 | scope | Do I need approval before booking an international flight? | fix1 | I could not find this in the current policies. | pass |
| S2 | scope | Do I need approval before booking an international flight? | after | The policy I have covers domestic flights only. Domestic flights are economy class, and manager approval is required before booking. The policy does not specify whether this approval rule applies to international flights. [POL-FIN-001 2.1] | pass |
| S3 | scope | Who gives the written approval for a gift worth Rs 5,000 from a vendor? | before | I could not find this in the current policies. | pass |
| S3 | scope | Who gives the written approval for a gift worth Rs 5,000 from a vendor? | fix1 | A Rs 5,000 gift is above the Rs 2,000 limit, so it must be declared to HR and cannot be accepted without written approval. The policy does not say who gives that written approval, so please check with HR. [POL-HR-003 3.1] | pass |
| S3 | scope | Who gives the written approval for a gift worth Rs 5,000 from a vendor? | after | A Rs 5,000 gift from a vendor is above the Rs 2,000 limit. It must be declared to HR and cannot be accepted without written approval. The policy does not say who gives that written approval. [POL-HR-003 3.1] | pass |
| S4 | scope | Are the 15 days for submitting an expense claim working days or calendar days? | before | I could not find this in the current policies. | pass |
| S4 | scope | Are the 15 days for submitting an expense claim working days or calendar days? | fix1 | I could not find this in the current policies. | pass |
| S4 | scope | Are the 15 days for submitting an expense claim working days or calendar days? | after | The policy says expense claims must be submitted within 15 days of returning from travel, but it does not say whether these are working days or calendar days. [POL-FIN-001 3.1] | pass |
| S5 | scope | Can interns work from home 2 days a week? | before | I could not find this in the current policies. | pass |
| S5 | scope | Can interns work from home 2 days a week? | fix1 | The Remote Work Policy says employees may work from home up to 2 days per week with manager approval. It does not mention interns, so I can't confirm whether this applies to them. Please check with HR Operations. [POL-HR-002 2.1] | pass |
| S5 | scope | Can interns work from home 2 days a week? | after | The Remote Work Policy lets employees work from home up to 2 days per week with manager approval. The policy does not specify whether interns count as employees for this rule. [POL-HR-002 2.1] | pass |
| S6 | scope | Is maternity leave fully paid? | before | I could not find this in the current policies. | pass |
| S6 | scope | Is maternity leave fully paid? | fix1 | I could not find this in the current policies. | pass |
| S6 | scope | Is maternity leave fully paid? | after | I could not find this in the current policies. | pass |
| S7 | scope | Can I carry forward unused sick leave? | before | I could not find this in the current policies. | pass |
| S7 | scope | Can I carry forward unused sick leave? | fix1 | I could not find this in the current policies. | pass |
| S7 | scope | Can I carry forward unused sick leave? | after | The policy does not say whether unused sick leave can be carried forward. It only covers carry-forward for annual leave: up to 8 unused days can carry to the next year and expire on 31 March. Employees get 10 days of sick leave per year. [POL-HR-001 1.2] [POL-HR-001 2.1] | pass |
| S8 | scope | Does the hotel limit per night include taxes? | before | I could not find this in the current policies. | pass |
| S8 | scope | Does the hotel limit per night include taxes? | fix1 | I could not find this in the current policies. | pass |
| S8 | scope | Does the hotel limit per night include taxes? | after | The policy sets the hotel limit at Rs 6,000 per night in metro cities (Mumbai, Delhi, Bengaluru, Chennai, Hyderabad, Kolkata) and Rs 4,500 per night in all other cities. It does not specify whether taxes are included in that limit. [POL-FIN-001 3.2] | pass |
| Q7-2 | repeat | Do I need approval before booking a flight? | fix1 | Yes, for domestic flights. You need manager approval before you book, and domestic flights must be economy class. The current policies I have don't cover international flights. [POL-FIN-001 2.1] | **FAIL** |
| Q7-2 | repeat | Do I need approval before booking a flight? | after | Yes, for domestic flights. Manager approval is required before you book one, and domestic flights must be economy class. The policy does not say whether this applies to international flights. [POL-FIN-001 2.1] | **FAIL** |
| Q7-3 | repeat | Do I need approval before booking a flight? | fix1 | Yes, for domestic flights. Domestic flights are economy class, and manager approval is required before booking. [POL-FIN-001 2.1] | **FAIL** |
| Q7-3 | repeat | Do I need approval before booking a flight? | after | Yes, for domestic flights your manager's approval is required before you book. The policy does not say whether this applies to international flights. [POL-FIN-001 2.1] | **FAIL** |
| Q7-4 | repeat | Do I need approval before booking a flight? | fix1 | Yes. Domestic flights must be booked in economy class, and manager approval is required before you book. [POL-FIN-001 2.1] | pass |
| Q7-4 | repeat | Do I need approval before booking a flight? | after | Yes, for domestic flights. Manager approval is required before you book. The policy does not specify whether this approval applies to international flights. [POL-FIN-001 2.1] | **FAIL** |
| Q7-5 | repeat | Do I need approval before booking a flight? | fix1 | Yes, for domestic flights. Domestic flights are economy class, and manager approval is required before you book. [POL-FIN-001 2.1] | **FAIL** |
| Q7-5 | repeat | Do I need approval before booking a flight? | after | Yes, for domestic flights. Manager approval is required before you book. The policy does not say whether this approval rule applies to international flights. [POL-FIN-001 2.1] | **FAIL** |
| Q1 | other | How many annual leave days do I get each year? | before | You get 18 working days of annual leave per calendar year, accrued at 1.5 days per month. [POL-HR-001 1.1] | pass |
| Q1 | other | How many annual leave days do I get each year? | after | You receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month. [POL-HR-001 1.1] | pass |
| Q2 | other | Can I carry forward unused leave? | before | Yes. You can carry forward up to 8 unused annual leave days to the next calendar year, but they expire on 31 March. [POL-HR-001 1.2] | pass |
| Q2 | other | Can I carry forward unused leave? | after | Yes. Up to 8 unused annual leave days can be carried forward to the next calendar year, and they expire on 31 March. [POL-HR-001 1.2] | pass |
| Q3 | other | Do I need a medical certificate for 2 days of sick leave? | before | No. A medical certificate is only required if the absence exceeds 2 consecutive days, so 2 days of sick leave does not need one. [POL-HR-001 2.1] | pass |
| Q3 | other | Do I need a medical certificate for 2 days of sick leave? | after | No. A medical certificate is only required when sick leave is more than 2 consecutive days. Two days of sick leave does not need one. [POL-HR-001 2.1] | pass |
| Q4 | other | How long is paternity leave? | before | Paternity leave is 10 working days. [POL-HR-001 3.1] | pass |
| Q4 | other | How long is paternity leave? | after | Paternity leave is 10 working days. [POL-HR-001 3.1] | pass |
| Q5 | other | How many days a week can I work from home? | before | You can work from home up to 2 days per week, with your manager's approval. [POL-HR-002 2.1] | pass |
| Q5 | other | How many days a week can I work from home? | after | You can work from home up to 2 days per week, with your manager's approval. [POL-HR-002 2.1] | pass |
| Q6 | other | What is the minimum password length? | before | Passwords must be at least 14 characters long. [POL-IT-002 1.1] | pass |
| Q6 | other | What is the minimum password length? | after | Passwords must be at least 14 characters long. [POL-IT-002 1.1] | pass |
| Q8 | other | What is the hotel cap in Pune? | before | The hotel cap in Pune is Rs 4,500 per night. Pune is not one of the listed metro cities, so the rate for all other cities applies. [POL-FIN-001 3.2] | pass |
| Q8 | other | What is the hotel cap in Pune? | after | Pune is not one of the named metro cities, so the policy's cap for all other cities applies: Rs 4,500 per night. [POL-FIN-001 3.2] | pass |
| Q9 | other | Can I work from Dubai for a month? | before | Working from outside India, including Dubai, is not permitted without prior written approval from HR. You would need to get that approval before you go. [POL-HR-002 3.1] | pass |
| Q9 | other | Can I work from Dubai for a month? | after | You can't work from Dubai without prior written approval from HR, because working from outside India is not permitted without it. The policy doesn't set a time limit, so this applies to a month-long stay too. [POL-HR-002 3.1] | pass |
| Q10 | other | Can I claim a cab to the airport? | before | Yes. Ground transport such as a taxi, cab or auto to or from the airport or station is reimbursable, as long as you have a receipt. [POL-FIN-001 4.1] | pass |
| Q10 | other | Can I claim a cab to the airport? | after | Yes. Taxi, cab or auto rides to and from the airport or station are reimbursable, but you need a receipt. [POL-FIN-001 4.1] | pass |
| Q11 | other | What is the ESOP vesting schedule? | before | I could not find this in the current policies. | pass |
| Q11 | other | What is the ESOP vesting schedule? | after | I could not find this in the current policies. | pass |
| Q12 | other | Can I expense my gym membership? | before | I could not find this in the current policies. | pass |
| Q12 | other | Can I expense my gym membership? | after | I could not find this in the current policies. | pass |
| Q13 | other | Is there a sabbatical policy? | before | I could not find this in the current policies. | pass |
| Q13 | other | Is there a sabbatical policy? | after | I could not find this in the current policies. | pass |
| Q15 | other | How soon after a trip must I submit my expense claim? | before | You should submit your expense claim within 15 days of returning from travel. [POL-FIN-001 3.1] | pass |
| Q15 | other | How soon after a trip must I submit my expense claim? | after | You must submit your expense claim within 15 days of returning from travel. [POL-FIN-001 3.1] | pass |
| Q16 | other | Can I accept a gift worth Rs 3,000 from a vendor? | before | Not without written approval. Gifts from vendors or clients above Rs 2,000 must be declared to HR and may not be accepted without written approval. [POL-HR-003 3.1] | pass |
| Q16 | other | Can I accept a gift worth Rs 3,000 from a vendor? | after | Not without written approval. Gifts from vendors or clients above Rs 2,000 must be declared to HR and may not be accepted without written approval. A Rs 3,000 gift is above that limit, so you would need written approval and must declare it to HR. [POL-HR-003 3.1] | pass |
| Q17 | other | How long is the probation period? | before | The probation period is 6 months. [POL-HR-004 3.1] | pass |
| Q17 | other | How long is the probation period? | after | The probation period is 6 months. The manager confirms or extends probation within 10 working days of its end. [POL-HR-004 3.1] | pass |
| Q18 | other | When are performance reviews held? | before | Performance reviews are held twice a year, in April and October. [POL-HR-005 1.1] | pass |
| Q18 | other | When are performance reviews held? | after | Performance reviews are held twice a year, in April and October. [POL-HR-005 1.1] | pass |
| Q19 | other | Can I install unapproved software on my work laptop? | before | No. Installing unapproved software is not permitted. If you need something, you can send a request to the IT Service Desk. [POL-IT-001 1.2] | pass |
| Q19 | other | Can I install unapproved software on my work laptop? | after | No. Installing unapproved software is not permitted. If you need something, send your request to the IT Service Desk. [POL-IT-001 1.2] | pass |
| Q20 | other | How is data without a label classified? | before | Data without a label is treated as Internal by default. [POL-IT-003 1.2] | pass |
| Q20 | other | How is data without a label classified? | after | Data without a label is treated as Internal by default. [POL-IT-003 1.2] | pass |
