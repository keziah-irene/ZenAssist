# Faithfulness Results (30 Golden Questions)

**Date:** 2026-12-29  
**Judge:** `anthropic/claude-haiku-5.5` with `judge_faithfulness_v1.txt`  
**Unfaithful:** none  
**Not judged:** none

## Summary

| Answers | Faithful | Unfaithful | Not judged | Total |
|---|---|---|---|---|
| All | 30 | 0 | 0 | 30 |
| Answered | 24 | 0 | 0 | 24 |
| Abstained | 6 | 0 | 0 | 6 |
| Development split | 20 | 0 | 0 | 20 |
| Test split | 10 | 0 | 0 | 10 |

Faithful means every claim is supported by the cited policy text. It does not mean the answer is correct or complete: an abstention makes no claims, so it counts as faithful even if the policies hold the answer. The Answered row is the better measure. These are an LLM's verdicts and need a human spot check.

## Results

| ID | Question | Answer | Verdict | Unsupported claims | Reason |
|---|---|---|---|---|---|
| Q1 | How many annual leave days do I get each year? | You get 18 working days of annual leave per calendar year, accrued at 1.5 days per month. [POL-HR-001 1.1] | Faithful | none | Both claims about 18 working days per calendar year and accrual at 1.5 days per month are stated in POL-HR-001 1.1. |
| Q2 | Can I carry forward unused leave? | Yes. You can carry forward up to 8 unused annual leave days to the next calendar year, but they expire on 31 March. [POL-HR-001 1.2] | Faithful | none | All claims about carrying forward up to 8 unused annual leave days and their 31 March expiry are stated in POL-HR-001 1.2. |
| Q3 | Do I need a medical certificate for 2 days of sick leave? | No. A medical certificate is only required when sick leave exceeds 2 consecutive days, so 2 days does not need one. [POL-HR-001 2.1] | Faithful | none | POL-HR-001 2.1 states a medical certificate is required only if the absence exceeds 2 consecutive days, so a 2-day absence does not need one. |
| Q4 | How long is paternity leave? | Paternity leave is 10 working days. [POL-HR-001 3.1] | Faithful | none | POL-HR-001 3.1 states that paternity leave is 10 working days, which matches the answer. |
| Q5 | How many days a week can I work from home? | You can work from home up to 2 days per week, but you need your manager's approval. [POL-HR-002 2.1] | Faithful | none | POL-HR-002 2.1 states employees may work from home up to 2 days per week with manager approval, which matches both claims. |
| Q6 | What is the minimum password length? | Passwords must be at least 14 characters long. [POL-IT-002 1.1] | Faithful | none | POL-IT-002 1.1 states that passwords must be at least 14 characters long, which matches the answer exactly. |
| Q7 | Do I need approval before booking a flight? | Yes. Manager approval is required before you book a domestic flight, and domestic flights are economy class. [POL-FIN-001 2.1] | Faithful | none | POL-FIN-001 2.1 states that manager approval is required before booking and that domestic flights are economy class, which supports the answer's claims. |
| Q8 | What is the hotel cap in Pune? | The hotel cap in Pune is Rs 4,500 per night. Pune is not one of the listed metro cities, so the rate for all other cities applies. [POL-FIN-001 3.2] | Faithful | none | POL-FIN-001 3.2 sets Rs 4,500 per night for all cities not listed as metro cities, and Pune is not listed, so the answer follows directly from the cited section. |
| Q9 | Can I work from Dubai for a month? | Not without prior written approval from HR. Working from outside India is not permitted unless HR has approved it in writing first, and that applies to Dubai too. [POL-HR-002 3.1] | Faithful | none | POL-HR-002 3.1 states that working from outside India is not permitted without prior written approval from HR, and the answer's claims follow directly from that rule. |
| Q10 | Can I claim a cab to the airport? | Yes. Ground transport such as a taxi, cab or auto to or from the airport or station is reimbursable, as long as you have a receipt. [POL-FIN-001 4.1] | Faithful | none | POL-FIN-001 4.1 states that taxi, cab or auto travel to and from the airport or station is reimbursable with a receipt, which matches the answer. |
| Q11 | What is the ESOP vesting schedule? | I could not find this in the current policies. (abstained) | Faithful | none | The answer only states that the information could not be found in the policies and makes no policy claims. None of the cited or provided sections are relied on. |
| Q12 | Can I expense my gym membership? | I could not find this in the current policies. (abstained) | Faithful | none | The answer only states that the information could not be found in the policies, so it makes no policy claims to check against the context. |
| Q13 | Is there a sabbatical policy? | I could not find this in the current policies. (abstained) | Faithful | none | The answer only states that the information could not be found in the policies, so it makes no policy claims to check against the context. |
| Q14 | Who owns the travel policy? | I could not find this in the current policies. (abstained) | Faithful | none | The answer only states that the information could not be found in the policies, so it makes no policy claims to check against POL-FIN-001. |
| Q15 | How soon after a trip must I submit my expense claim? | You should submit your expense claim within 15 days of returning from travel. [POL-FIN-001 3.1] | Faithful | none | The 15-day submission deadline after returning from travel is stated in POL-FIN-001 3.1. |
| Q16 | Can I accept a gift worth Rs 3,000 from a vendor? | Not without written approval. Gifts from vendors or clients above Rs 2,000 must be declared to HR and may not be accepted without written approval. [POL-HR-003 3.1] | Faithful | none | POL-HR-003 3.1 states that vendor gifts above Rs 2,000 must be declared to HR and may not be accepted without written approval, which supports every claim in the answer. |
| Q17 | How long is the probation period? | The probation period is 6 months. [POL-HR-004 3.1] | Faithful | none | POL-HR-004 3.1 states that the probation period is 6 months, which matches the answer. |
| Q18 | When are performance reviews held? | Performance reviews are held twice a year, in April and October. [POL-HR-005 1.1] | Faithful | none | Both the twice-yearly frequency and the April and October timing are stated in POL-HR-005 1.1. |
| Q19 | Can I install unapproved software on my work laptop? | No. Installing unapproved software is not permitted. If you need something, send a request to the IT Service Desk. [POL-IT-001 1.2] | Faithful | none | POL-IT-001 1.2 states that installing unapproved software is not permitted and that requests go to the IT Service Desk, which supports every claim in the answer. |
| Q20 | How is data without a label classified? | Data without a label is treated as Internal by default. [POL-IT-003 1.2] | Faithful | none | The single claim matches POL-IT-003 1.2 word for word. |
| Q21 | How many quotations are needed for a purchase of Rs 1,50,000? | At least 3 written quotations from approved vendors are needed for purchases above Rs 1,00,000, so a Rs 1,50,000 purchase needs 3. [POL-FIN-002 2.1] | Faithful | none | POL-FIN-002 2.1 states that purchases above Rs 1,00,000 require at least 3 written quotations from approved vendors, and Rs 1,50,000 falls under that rule. |
| Q22 | What are the core working hours? | Core hours are 11:00 to 16:00 IST on all working days. [POL-HR-002 2.2] | Faithful | none | The core hours and the all-working-days scope are both stated in POL-HR-002 2.2. |
| Q23 | Where can I raise a concern about harassment? | You can raise a concern with your manager, HR Operations, or the anonymous ethics hotline. Harassment or discrimination of any kind is not tolerated. [POL-HR-003 1.2] [POL-HR-003 1.1] | Faithful | none | The reporting channels are stated in POL-HR-003 1.2 and the non-tolerance statement is stated in POL-HR-003 1.1. |
| Q24 | How often must I change my password? | Passwords must be changed every 180 days. [POL-IT-002 1.3] | Faithful | none | The 180-day change requirement is stated verbatim in POL-IT-002 1.3. |
| Q25 | Can I use my personal laptop to access company systems? | No. Personal laptops may not be used to access company systems. [POL-IT-004 1.2] | Faithful | none | POL-IT-004 1.2 states directly that personal laptops may not be used to access company systems, which supports the 'No' answer and its restatement. |
| Q26 | How quickly will Information Security acknowledge my incident report? | Information Security acknowledges incident reports within 4 hours. [POL-SEC-001 3.1] | Faithful | none | POL-SEC-001 3.1 states that Information Security acknowledges reports within 4 hours, which matches the answer. |
| Q27 | My company laptop was stolen. Who do I report it to, how quickly, and through which channel? | Report it to Information Security within 1 hour of discovery. You can use the security portal or the security hotline. [POL-IT-001 4.1] [POL-SEC-001 2.1] | Faithful | none | POL-IT-001 4.1 requires reporting lost or stolen devices to Information Security, and POL-SEC-001 2.1 sets the 1-hour deadline from discovery and the portal or hotline channels. |
| Q28 | My travel claim is Rs 60,000. When must I submit it, and who has to approve it? | Submit your claim within 15 days of returning from travel. Because it is above Rs 50,000, it needs Finance Head approval. [POL-FIN-001 3.1] [POL-FIN-001 5.1] | Faithful | none | POL-FIN-001 3.1 states the 15-day submission deadline, and POL-FIN-001 5.1 states that claims above Rs 50,000 require Finance Head approval, which applies to the Rs 60,000 claim. |
| Q29 | Does the company reimburse my home internet bill? | I could not find this in the current policies. (abstained) | Faithful | none | The answer only states that the information could not be found in the policies, so it makes no policy claims to verify. |
| Q30 | What is the relocation allowance for new joiners? | I could not find this in the current policies. (abstained) | Faithful | none | The answer only states that the information could not be found in the policies, so it makes no policy claims to check against the context. |
