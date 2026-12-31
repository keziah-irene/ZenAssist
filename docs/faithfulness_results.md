# Faithfulness Results (30 Golden Questions)

**Date:** 2026-12-31  
**Judge:** `nvidia/nemotron-3-ultra-550b-a55b:free` with `judge_faithfulness_v1.txt`  
**Unfaithful:** Q9  
**Not judged:** none

## Summary

| Answers | Faithful | Unfaithful | Not judged | Total |
|---|---|---|---|---|
| All | 29 | 1 | 0 | 30 |
| Answered | 24 | 1 | 0 | 25 |
| Abstained | 5 | 0 | 0 | 5 |
| Development split | 19 | 1 | 0 | 20 |
| Test split | 10 | 0 | 0 | 10 |

Faithful means every claim is supported by the cited policy text. It does not mean the answer is correct or complete: an abstention makes no claims, so it counts as faithful even if the policies hold the answer. The Answered row is the better measure. These are an LLM's verdicts and need a human spot check.

## Evaluation run

| Item | Value |
|---|---|
| Total answers | 30 |
| Faithful | 29 |
| Unfaithful | 1 |
| Not judged | 0 |
| Primary judge | nvidia/nemotron-3-ultra-550b-a55b:free |
| Fallback judge | anthropic/claude-haiku-5.5 |
| Verdicts by fallback | 0 |
| API failures (this run) | 0 |
| Successful evaluations | 30 (2 in this run) |

## Results

| ID | Question | Answer | Verdict | Unsupported claims | Reason |
|---|---|---|---|---|---|
| Q1 | How many annual leave days do I get each year? | You receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month. [POL-HR-001 1.1] | Faithful | none | Both claims are directly stated in POL-HR-001 1.1. |
| Q2 | Can I carry forward unused leave? | Yes. Up to 8 unused annual leave days can be carried forward to the next calendar year, and they expire on 31 March. [POL-HR-001 1.2] | Faithful | none | All claims are supported by POL-HR-001 1.2. |
| Q3 | Do I need a medical certificate for 2 days of sick leave? | No. A medical certificate is only required when sick leave is more than 2 consecutive days, so 2 days does not need one. Employees get 10 sick days per year. [POL-HR-001 2.1] | Faithful | none | All claims are supported by POL-HR-001 2.1, which states the 10-day entitlement and that a medical certificate is required only when absence exceeds 2 consecutive days. |
| Q4 | How long is paternity leave? | Paternity leave is 10 working days. [POL-HR-001 3.1] | Faithful | none | The cited section POL-HR-001 3.1 states that paternity leave is 10 working days. |
| Q5 | How many days a week can I work from home? | You can work from home up to 2 days per week, with manager approval. [POL-HR-002 2.1] | Faithful | none | Both claims are directly stated in POL-HR-002 2.1. |
| Q6 | What is the minimum password length? | Passwords must be at least 14 characters long. [POL-IT-002 1.1] | Faithful | none | The cited section POL-IT-002 1.1 states that passwords must be at least 14 characters long. |
| Q7 | Do I need approval before booking a flight? | Yes, for domestic flights. Manager approval is required before you book. The policy does not say whether this applies to international flights. [POL-FIN-001 2.1] | Faithful | none | All claims are supported by POL-FIN-001 2.1, which states manager approval is required for domestic flights and does not mention international flights. |
| Q8 | What is the hotel cap in Pune? | Pune is not one of the named metro cities, so the hotel limit there is Rs 4,500 per night, which applies to all other cities. [POL-FIN-001 3.2] | Faithful | none | All claims are directly supported by POL-FIN-001 3.2, which lists the metro cities and states the Rs 4,500 per night limit for all other cities. |
| Q9 | Can I work from Dubai for a month? | Working from outside India is not permitted without prior written approval from HR. Dubai is outside India, so you would need that approval first. The policy does not mention stays of a set length. [POL-HR-002 3.1] | **Unfaithful** | Dubai is outside India; you would need that approval first; The policy does not mention stays of a set length. | The cited section POL-HR-002 3.1 does not mention Dubai, does not state that approval is needed specifically for Dubai, and does not support the claim that the policy lacks mention of stays of a set length. |
| Q10 | Can I claim a cab to the airport? | Yes. Taxi, cab or auto rides to and from the airport or station are reimbursable, but you need a receipt. [POL-FIN-001 4.1] | Faithful | none | All claims are supported by POL-FIN-001 4.1 which states ground transportation (taxi, cab or auto) to and from the airport or station is reimbursable with a receipt. |
| Q11 | What is the ESOP vesting schedule? | I could not find this in the current policies. (abstained) | Faithful | none | The answer states that the ESOP vesting schedule could not be found in the current policies, and the provided context contains no information about ESOP vesting. |
| Q12 | Can I expense my gym membership? | I could not find this in the current policies. (abstained) | Faithful | none | The answer states it could not find the information in the policies, and the provided context does not mention gym membership expenses. |
| Q13 | Is there a sabbatical policy? | I could not find this in the current policies. (abstained) | Faithful | none | The answer states that the information could not be found in the provided policies, which is accurate given the context contains no sabbatical policy. |
| Q14 | Who owns the travel policy? | The Travel and Expense Policy is owned by Finance Operations. [POL-FIN-001 2.1] | Faithful | none | The cited section POL-FIN-001 2.1 explicitly states the policy owner is Finance Operations. |
| Q15 | How soon after a trip must I submit my expense claim? | You must submit your expense claim within 15 days of returning from travel. [POL-FIN-001 3.1] | Faithful | none | The claim matches the text in POL-FIN-001 3.1. |
| Q16 | Can I accept a gift worth Rs 3,000 from a vendor? | Not without written approval. Gifts from vendors or clients above Rs 2,000 must be declared to HR and cannot be accepted without written approval. A Rs 3,000 gift is above that limit, so you need to declare it to HR and get written approval before accepting it. [POL-HR-003 3.1] | Faithful | none | All claims are supported by POL-HR-003 3.1 which states gifts above Rs 2,000 must be declared to HR and may not be accepted without written approval. |
| Q17 | How long is the probation period? | The probation period is 6 months. The manager confirms or extends probation within 10 working days of its end. [POL-HR-004 3.1] | Faithful | none | Both claims are directly stated in POL-HR-004 3.1. |
| Q18 | When are performance reviews held? | Performance reviews are held twice a year, in April and October. [POL-HR-005 1.1] | Faithful | none | The claim is directly stated in POL-HR-005 1.1. |
| Q19 | Can I install unapproved software on my work laptop? | No. Installing unapproved software is not permitted. If you need something, send your request to the IT Service Desk. [POL-IT-001 1.2] | Faithful | none | All claims are directly supported by POL-IT-001 1.2, which states that installing unapproved software is not permitted and that requests go to the IT Service Desk. |
| Q20 | How is data without a label classified? | Data without a label is treated as Internal by default. [POL-IT-003 1.2] | Faithful | none | The claim is directly stated in POL-IT-003 1.2. |
| Q21 | How many quotations are needed for a purchase of Rs 1,50,000? | A purchase above Rs 1,00,000 requires at least 3 written quotations from approved vendors. Since Rs 1,50,000 is above that amount, 3 quotations are needed. [POL-FIN-002 2.1] | Faithful | none | Both claims are supported by POL-FIN-002 2.1 which states purchases above Rs 1,00,000 require at least 3 written quotations, and Rs 1,50,000 exceeds that threshold. |
| Q22 | What are the core working hours? | Core hours are 11:00 to 16:00 IST on all working days. [POL-HR-002 2.2] | Faithful | none | The cited section POL-HR-002 2.2 states exactly that core hours are 11:00 to 16:00 IST on all working days. |
| Q23 | Where can I raise a concern about harassment? | You can raise a concern with your manager, HR Operations, or the anonymous ethics hotline. Harassment or discrimination of any kind is not tolerated. [POL-HR-003 1.2] [POL-HR-003 1.1] | Faithful | none | Both claims are directly stated in the cited sections POL-HR-003 1.2 and POL-HR-003 1.1. |
| Q24 | How often must I change my password? | Passwords must be changed every 180 days. [POL-IT-002 1.3] | Faithful | none | The claim is directly stated in POL-IT-002 1.3. |
| Q25 | Can I use my personal laptop to access company systems? | No. Personal laptops may not be used to access company systems. [POL-IT-004 1.2] | Faithful | none | The answer is directly supported by POL-IT-004 1.2 which states personal laptops may not be used to access company systems. |
| Q26 | How quickly will Information Security acknowledge my incident report? | Information Security acknowledges incident reports within 4 hours. [POL-SEC-001 3.1] | Faithful | none | The claim is directly stated in POL-SEC-001 3.1. |
| Q27 | My company laptop was stolen. Who do I report it to, how quickly, and through which channel? | Report it to Information Security within 1 hour of discovering the loss. You can use the security portal or the security hotline. [POL-IT-001 4.1] [POL-SEC-001 2.1] | Faithful | none | All claims are supported by the cited sections: POL-IT-001 4.1 and POL-SEC-001 2.1 state the reporting recipient, the 1-hour deadline, and the allowed channels (security portal or hotline). |
| Q28 | My travel claim is Rs 60,000. When must I submit it, and who has to approve it? | Please submit your claim within 15 days of returning from travel. Because your claim is above Rs 50,000, it needs approval from the Finance Head. [POL-FIN-001 3.1] [POL-FIN-001 5.1] | Faithful | none | Both the 15-day submission deadline and the Finance Head approval requirement for claims above Rs 50,000 are stated in POL-FIN-001 3.1 and POL-FIN-001 5.1 respectively. |
| Q29 | Does the company reimburse my home internet bill? | I could not find this in the current policies. (abstained) | Faithful | none | The answer correctly states that the information could not be found in the provided policy sections, none of which address home internet reimbursement. |
| Q30 | What is the relocation allowance for new joiners? | I could not find this in the current policies. (abstained) | Faithful | none | The answer states the information could not be found in the policies, and the provided context contains no relocation allowance details. |
