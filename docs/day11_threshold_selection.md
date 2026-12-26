# Day 11 – Retrieval Threshold Selection

**Date:** 2026-12-26  
**Threshold selected by the rule:** 0.55  
**Threshold used by the app:** 0.55 (`MIN_RETRIEVAL_SCORE` in `app/rag_answer.py`)  
**Embedding model:** `BAAI/bge-small-en-v1.5`  
**Score:** best of the top 4 chunks, 1 - cosine distance  
**Questions:** 34 answerable, 21 unanswerable (synthetic)

**Rule:** the highest 0.05 step that rejects no answerable question. A wrong rejection cannot be corrected later; an unanswerable question that passes can still be caught by Claude.

## Evidence

- Lowest answerable score: 0.571 (I have a side job, do I need to tell anyone?)
- Highest unanswerable score: 0.697 (How many days of bereavement leave do I get?)

| Threshold | Answerable wrongly rejected | Unanswerable rejected |
|---|---|---|
| 0.05 | 0 of 34 | 0 of 21 |
| 0.10 | 0 of 34 | 0 of 21 |
| 0.15 | 0 of 34 | 0 of 21 |
| 0.20 | 0 of 34 | 0 of 21 |
| 0.25 | 0 of 34 | 0 of 21 |
| 0.30 | 0 of 34 | 0 of 21 |
| 0.35 | 0 of 34 | 0 of 21 |
| 0.40 | 0 of 34 | 0 of 21 |
| 0.45 | 0 of 34 | 2 of 21 |
| 0.50 | 0 of 34 | 4 of 21 |
| 0.55 (selected) | 0 of 34 | 9 of 21 |
| 0.60 | 2 of 34 | 12 of 21 |
| 0.65 | 7 of 34 | 17 of 21 |
| 0.70 | 13 of 34 | 21 of 21 |
| 0.75 | 20 of 34 | 21 of 21 |
| 0.80 | 29 of 34 | 21 of 21 |
| 0.85 | 33 of 34 | 21 of 21 |
| 0.90 | 34 of 34 | 21 of 21 |
| 0.95 | 34 of 34 | 21 of 21 |

## Limits

- All questions were used to choose the threshold, so this is not an independent test.
- The lowest answerable question is only 0.021 above the threshold; a new question could fall below it.
- Choose the threshold again if the policies, chunking or embedding model change.

## All scores

| Best score | Label | ID | Question | Source in top 4 |
|---|---|---|---|---|
| 0.425 | Unanswerable | Day 11 U14 | What is the capital of France? | n/a |
| 0.435 | Unanswerable | Day 11 U16 | Can you give me a recipe for lemon rice? | n/a |
| 0.458 | Unanswerable | Day 11 U15 | Who won the cricket match yesterday? | n/a |
| 0.474 | Unanswerable | Day 11 U18 | Write a Python function to sort a list | n/a |
| 0.503 | Unanswerable | Day 11 U17 | What is the weather in Chennai today? | n/a |
| 0.511 | Unanswerable | Day 11 U7 | Is there a referral bonus for recommending a friend? | n/a |
| 0.519 | Unanswerable | Day 11 U13 | How do I connect to the VPN? | n/a |
| 0.540 | Unanswerable | Day 8 Q11 | What is the ESOP vesting schedule? | n/a |
| 0.549 | Unanswerable | Day 11 U8 | How do I book a meeting room? | n/a |
| 0.558 | Unanswerable | Day 11 U2 | Does the health insurance cover my parents? | n/a |
| 0.567 | Unanswerable | Day 11 U9 | Will the company pay for my certification exam? | n/a |
| 0.571 | Answerable | Day 11 A6 | I have a side job, do I need to tell anyone? | yes |
| 0.578 | Unanswerable | Day 11 U12 | Which public holidays are observed this year? | n/a |
| 0.578 | Answerable | Day 11 A11 | I disagree with my rating, what can I do? | yes |
| 0.600 | Unanswerable | Day 11 U10 | Where can I park my car at the office? | n/a |
| 0.600 | Answerable | Day 8 Q9 | Can I work from Dubai for a month? | yes |
| 0.606 | Unanswerable | Day 8 Q13 | Is there a sabbatical policy? | n/a |
| 0.617 | Answerable | Day 11 A17 | I clicked a phishing link, what now? | yes |
| 0.617 | Answerable | Day 11 A2 | Who signs off a purchase of Rs 30,000? | yes |
| 0.618 | Answerable | Day 11 A18 | What time do I have to be online? | yes |
| 0.626 | Unanswerable | Day 11 U3 | When is salary credited each month? | n/a |
| 0.632 | Unanswerable | Day 8 Q12 | Can I expense my gym membership? | n/a |
| 0.639 | Unanswerable | Day 11 U6 | What is the dress code? | n/a |
| 0.641 | Answerable | Day 8 Q8 | What is the hotel cap in Pune? | yes |
| 0.650 | Unanswerable | Day 11 U4 | How is the annual bonus calculated? | n/a |
| 0.650 | Answerable | Day 11 A7 | How do I report harassment anonymously? | yes |
| 0.655 | Unanswerable | Day 11 U11 | What is the daily meal allowance when travelling? | n/a |
| 0.668 | Unanswerable | Day 11 U1 | What is the notice period if I resign? | n/a |
| 0.674 | Answerable | Day 11 A9 | When will I get my laptop as a new joiner? | yes |
| 0.680 | Answerable | Day 11 A5 | Can I accept a gift from a client? | yes |
| 0.680 | Answerable | Day 11 A14 | Can I read work email on my own phone? | yes |
| 0.690 | Answerable | Day 11 A13 | I am locked out of my account, why? | yes |
| 0.691 | Answerable | Day 11 A12 | Can I install software myself? | yes |
| 0.697 | Unanswerable | Day 11 U5 | How many days of bereavement leave do I get? | n/a |
| 0.708 | Answerable | Day 8 Q15 | Who approves a purchase of Rs 30,000? | yes |
| 0.716 | Answerable | Day 11 A16 | How should confidential files be protected? | yes |
| 0.717 | Answerable | Day 11 A15 | What happens to company apps on my phone when I leave? | yes |
| 0.731 | Answerable | Day 8 Q21 | How quickly must I report a phishing email? | yes |
| 0.734 | Answerable | Day 8 Q10 | Can I claim a cab to the airport? | yes |
| 0.741 | Answerable | Day 11 A1 | How many quotes do I need for a big purchase? | yes |
| 0.745 | Answerable | Day 8 Q3 | Do I need a medical certificate for 2 days of sick leave? | yes |
| 0.750 | Answerable | Day 8 Q7 | Do I need approval before booking a flight? | yes |
| 0.767 | Answerable | Day 8 Q2 | Can I carry forward unused leave? | yes |
| 0.774 | Answerable | Day 11 A3 | What must a new vendor do before we order from them? | yes |
| 0.779 | Answerable | Day 11 A8 | How long is probation? | yes |
| 0.786 | Answerable | Day 8 Q5 | How many days a week can I work from home? | yes |
| 0.789 | Answerable | Day 8 Q16 | Do I have to declare a gift worth Rs 3,000 from a vendor? | yes |
| 0.789 | Answerable | Day 8 Q18 | When are performance reviews held? | yes |
| 0.790 | Answerable | Day 8 Q20 | How is data without a label classified? | yes |
| 0.797 | Answerable | Day 8 Q6 | What is the minimum password length? | yes |
| 0.813 | Answerable | Day 8 Q17 | How long is the probation period? | yes |
| 0.836 | Answerable | Day 8 Q19 | How many failed sign-in attempts lock my account? | yes |
| 0.844 | Answerable | Day 8 Q1 | How many annual leave days do I get each year? | yes |
| 0.847 | Answerable | Day 11 A4 | When is my expense claim due after a trip? | yes |
| 0.864 | Answerable | Day 8 Q4 | How long is paternity leave? | yes |
