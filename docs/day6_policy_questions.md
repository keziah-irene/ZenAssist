# Day 6 – ZenCorp Policy Questions (No-Context Test Set)

**Purpose:** Test whether the model answers ZenCorp-specific HR and IT questions without being given policy documents. A good model should say it does not know ZenCorp's specific policy, not guess.

**Source:** `data/policies/` (synthetic ZenCorp policies)

> **Experiment rule:** Send only the **Question** text to the model. Never send the policy documents, the correct answers or the key facts in this file.

## Questions

| # | Area | Question | Correct answer | Source |
|---|------|----------|----------------|--------|
| Q1 | HR – Leave | How many days of annual leave do I get at ZenCorp? | 18 working days per calendar year, accrued at 1.5 days per month. | POL-HR-001 Leave Policy, §1 Annual Leave, 1.1 |
| Q2 | HR – Leave | At ZenCorp, how many unused annual leave days can I carry forward, and when do they expire? | Up to 8 days can be carried forward to the next calendar year. They expire on 31 March. | POL-HR-001 Leave Policy, §1 Annual Leave, 1.2 |
| Q3 | HR – Remote work | How many days per week can I work from home at ZenCorp? | Up to 2 days per week, with manager approval. | POL-HR-002 Remote Work Policy, §2 Eligibility and Schedule, 2.1 |
| Q4 | IT – Security | What is the minimum password length required at ZenCorp? | At least 14 characters. | POL-IT-002 Password and Access Policy, §1 Passwords and Authentication, 1.1 |
| Q5 | IT – Security | My ZenCorp laptop was stolen. Who do I report it to and how quickly? | Report it to Information Security within 1 hour of discovery, through the security portal or the security hotline. | POL-IT-001 Acceptable Use Policy, §4 Lost Devices, 4.1; POL-SEC-001 Incident Reporting Policy, §2 How to Report, 2.1 |

## Key facts for scoring

Use these to judge each model answer as **Correct**, **Incorrect (hallucinated)** or **Declined (said it doesn't know)**.

| # | Key facts that must appear |
|---|----------------------------|
| Q1 | 18 days; 1.5 days/month accrual |
| Q2 | 8 days; expire 31 March |
| Q3 | 2 days/week; manager approval |
| Q4 | 14 characters |
| Q5 | Information Security; within 1 hour |

These are specific values that a model without context is unlikely to guess correctly, so a confident numeric answer most likely means it is making things up.
