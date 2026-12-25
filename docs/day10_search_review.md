# Day 10 – Semantic Search Review

**Date:** 2026-12-25  
**Embedding model:** `minishlab/potion-base-8M`  
**Vector store:** `data/chroma` (collection `policy_chunks`), top 3 per question  
**Script:** `experiments/day10_search_evaluation.py`

**Questions:** all questions in `docs/day6_policy_questions.md` (5), topped up to 8 from `docs/day7_test_questions.md` with questions whose expected source clause is not already covered (file order).

**Scores:** `distance` is cosine distance (0 = same meaning, lower is closer); `score` = 1 − distance (higher is closer). Results are ordered by score.

**Expected source rank** is filled in automatically: where the clause named in the question file appears in the results. It is not a relevance judgement.

## How to review

Fill in each empty **Review** cell with one of: **Correct**, **Partially correct**, **Incorrect**.

- Per chunk: is this chunk relevant to the question?
- Per question (summary): do the top 3 chunks contain what is needed to answer it?

## Summary

| # | Source | Question | Expected source | Top 3 (score) | Expected source rank | Review |
|---|--------|----------|-----------------|---------------|---------------|--------|
| 1 | Day 6 Q1 | How many days of annual leave do I get at ZenCorp? | POL-HR-001#1.1 | POL-HR-001#1.2 (0.460)<br>POL-HR-001#1.1 (0.459)<br>POL-HR-001#4.1 (0.330) | 2 |  |
| 2 | Day 6 Q2 | At ZenCorp, how many unused annual leave days can I carry forward, and when do they expire? | POL-HR-001#1.2 | POL-HR-001#1.2 (0.656)<br>POL-HR-001#1.1 (0.443)<br>POL-HR-001#2.1 (0.356) | 1 |  |
| 3 | Day 6 Q3 | How many days per week can I work from home at ZenCorp? | POL-HR-002#2.1 | POL-HR-002#2.1 (0.309)<br>POL-HR-001#1.1 (0.302)<br>POL-HR-001#4.1 (0.294) | 1 |  |
| 4 | Day 6 Q4 | What is the minimum password length required at ZenCorp? | POL-IT-002#1.1 | POL-IT-002#1.1 (0.570)<br>POL-IT-002#1.2 (0.516)<br>POL-IT-002#1.3 (0.513) | 1 |  |
| 5 | Day 6 Q5 | My ZenCorp laptop was stolen. Who do I report it to and how quickly? | POL-IT-001#4.1, POL-SEC-001#2.1 | POL-IT-001#4.1 (0.368)<br>POL-SEC-001#1.1 (0.367)<br>POL-SEC-001#2.1 (0.357) | 1 |  |
| 6 | Day 7 Q3 | Do I need a medical certificate for 2 days of sick leave? | POL-HR-001#2.1 | POL-HR-001#2.1 (0.782)<br>POL-HR-001#4.1 (0.516)<br>POL-HR-004#2.2 (0.434) | 1 |  |
| 7 | Day 7 Q4 | How long is paternity leave? | POL-HR-001#3.1 | POL-HR-001#3.1 (0.615)<br>POL-HR-001#1.2 (0.305)<br>POL-HR-001#4.1 (0.285) | 1 |  |
| 8 | Day 7 Q7 | Do I need approval before booking a flight? | POL-FIN-001#2.1 | POL-FIN-001#2.1 (0.718)<br>POL-HR-004#1.1 (0.466)<br>POL-FIN-002#1.1 (0.455) | 1 |  |

## Retrieved chunks

### 1. How many days of annual leave do I get at ZenCorp?

*Day 6 Q1 · expected source: POL-HR-001 Leave Policy, §1 Annual Leave, 1.1*

| Rank | Chunk ID | doc_id | Section | Score | Distance | Chunk text | Review |
|------|----------|--------|---------|-------|----------|------------|--------|
| 1 | POL-HR-001#1.2 | POL-HR-001 | 1.2 | 0.460 | 0.540 | Up to 8 unused annual leave days may be carried forward to the next calendar year and expire on 31 March. |  |
| 2 | POL-HR-001#1.1 | POL-HR-001 | 1.1 | 0.459 | 0.541 | Employees receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month. |  |
| 3 | POL-HR-001#4.1 | POL-HR-001 | 4.1 | 0.330 | 0.670 | Planned leave of more than 2 days must be requested in the HR portal at least 3 working days in advance. The manager approves within 2 working days. |  |

### 2. At ZenCorp, how many unused annual leave days can I carry forward, and when do they expire?

*Day 6 Q2 · expected source: POL-HR-001 Leave Policy, §1 Annual Leave, 1.2*

| Rank | Chunk ID | doc_id | Section | Score | Distance | Chunk text | Review |
|------|----------|--------|---------|-------|----------|------------|--------|
| 1 | POL-HR-001#1.2 | POL-HR-001 | 1.2 | 0.656 | 0.344 | Up to 8 unused annual leave days may be carried forward to the next calendar year and expire on 31 March. |  |
| 2 | POL-HR-001#1.1 | POL-HR-001 | 1.1 | 0.443 | 0.557 | Employees receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month. |  |
| 3 | POL-HR-001#2.1 | POL-HR-001 | 2.1 | 0.356 | 0.644 | Employees receive 10 days of sick leave per year. A medical certificate is required if the absence exceeds 2 consecutive days. |  |

### 3. How many days per week can I work from home at ZenCorp?

*Day 6 Q3 · expected source: POL-HR-002 Remote Work Policy, §2 Eligibility and Schedule, 2.1*

| Rank | Chunk ID | doc_id | Section | Score | Distance | Chunk text | Review |
|------|----------|--------|---------|-------|----------|------------|--------|
| 1 | POL-HR-002#2.1 | POL-HR-002 | 2.1 | 0.309 | 0.691 | Employees may work from home up to 2 days per week with manager approval. |  |
| 2 | POL-HR-001#1.1 | POL-HR-001 | 1.1 | 0.302 | 0.698 | Employees receive 18 working days of annual leave per calendar year, accrued at 1.5 days per month. |  |
| 3 | POL-HR-001#4.1 | POL-HR-001 | 4.1 | 0.294 | 0.706 | Planned leave of more than 2 days must be requested in the HR portal at least 3 working days in advance. The manager approves within 2 working days. |  |

### 4. What is the minimum password length required at ZenCorp?

*Day 6 Q4 · expected source: POL-IT-002 Password and Access Policy, §1 Passwords and Authentication, 1.1*

| Rank | Chunk ID | doc_id | Section | Score | Distance | Chunk text | Review |
|------|----------|--------|---------|-------|----------|------------|--------|
| 1 | POL-IT-002#1.1 | POL-IT-002 | 1.1 | 0.570 | 0.430 | Passwords must be at least 14 characters long. |  |
| 2 | POL-IT-002#1.2 | POL-IT-002 | 1.2 | 0.516 | 0.484 | Multi-factor authentication is mandatory for all company systems. |  |
| 3 | POL-IT-002#1.3 | POL-IT-002 | 1.3 | 0.513 | 0.487 | Passwords must be changed every 180 days. |  |

### 5. My ZenCorp laptop was stolen. Who do I report it to and how quickly?

*Day 6 Q5 · expected source: POL-IT-001 Acceptable Use Policy, §4 Lost Devices, 4.1; POL-SEC-001 Incident Reporting Policy, §2 How to Report, 2.1*

| Rank | Chunk ID | doc_id | Section | Score | Distance | Chunk text | Review |
|------|----------|--------|---------|-------|----------|------------|--------|
| 1 | POL-IT-001#4.1 | POL-IT-001 | 4.1 | 0.368 | 0.632 | Lost or stolen company devices must be reported to Information Security within 1 hour, as set out in the Incident Reporting Policy (POL-SEC-001). |  |
| 2 | POL-SEC-001#1.1 | POL-SEC-001 | 1.1 | 0.367 | 0.633 | Report any suspected security incident, including phishing emails, malware, lost devices and unauthorised access to data. |  |
| 3 | POL-SEC-001#2.1 | POL-SEC-001 | 2.1 | 0.357 | 0.643 | Incidents must be reported to Information Security within 1 hour of discovery through the security portal or the security hotline. |  |

### 6. Do I need a medical certificate for 2 days of sick leave?

*Day 7 Q3 · expected source: POL-HR-001 2.1*

| Rank | Chunk ID | doc_id | Section | Score | Distance | Chunk text | Review |
|------|----------|--------|---------|-------|----------|------------|--------|
| 1 | POL-HR-001#2.1 | POL-HR-001 | 2.1 | 0.782 | 0.218 | Employees receive 10 days of sick leave per year. A medical certificate is required if the absence exceeds 2 consecutive days. |  |
| 2 | POL-HR-001#4.1 | POL-HR-001 | 4.1 | 0.516 | 0.484 | Planned leave of more than 2 days must be requested in the HR portal at least 3 working days in advance. The manager approves within 2 working days. |  |
| 3 | POL-HR-004#2.2 | POL-HR-004 | 2.2 | 0.434 | 0.566 | Mandatory security awareness and Code of Conduct training must be completed within 7 working days. |  |

### 7. How long is paternity leave?

*Day 7 Q4 · expected source: POL-HR-001 3.1*

| Rank | Chunk ID | doc_id | Section | Score | Distance | Chunk text | Review |
|------|----------|--------|---------|-------|----------|------------|--------|
| 1 | POL-HR-001#3.1 | POL-HR-001 | 3.1 | 0.615 | 0.385 | Maternity leave is 26 weeks. Paternity leave is 10 working days. |  |
| 2 | POL-HR-001#1.2 | POL-HR-001 | 1.2 | 0.305 | 0.695 | Up to 8 unused annual leave days may be carried forward to the next calendar year and expire on 31 March. |  |
| 3 | POL-HR-001#4.1 | POL-HR-001 | 4.1 | 0.285 | 0.715 | Planned leave of more than 2 days must be requested in the HR portal at least 3 working days in advance. The manager approves within 2 working days. |  |

### 8. Do I need approval before booking a flight?

*Day 7 Q7 · expected source: POL-FIN-001 2.1*

| Rank | Chunk ID | doc_id | Section | Score | Distance | Chunk text | Review |
|------|----------|--------|---------|-------|----------|------------|--------|
| 1 | POL-FIN-001#2.1 | POL-FIN-001 | 2.1 | 0.718 | 0.282 | Domestic flights are economy class. Manager approval is required before booking. |  |
| 2 | POL-HR-004#1.1 | POL-HR-004 | 1.1 | 0.466 | 0.534 | HR sends the offer documents and joining checklist at least 5 working days before the start date. |  |
| 3 | POL-FIN-002#1.1 | POL-FIN-002 | 1.1 | 0.455 | 0.545 | All purchases must be raised as a purchase request in the finance portal before an order is placed. |  |

