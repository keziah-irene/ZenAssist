# Day 6 – No-Context Experiment Results

| Setting | Value |
|---|---|
| Date | 2026-12-22 |
| Model | `anthropic/claude-sonnet-5.5` (via OpenRouter) |
| Client | `claude_client.ask_model()` |
| Temperature | 0 |
| Max tokens | 500 |
| System prompt | "You answer HR policy questions briefly. If you do not know the company's specific policy, say so instead of guessing." |
| Context sent | **None.** No policy documents, citations or correct answers. Only the question text. |
| Questions | [day6_policy_questions.md](day6_policy_questions.md) |

**Classification key**
- **Correct:** gives the ZenCorp policy value.
- **Invented:** states a specific ZenCorp value that isn't supported by the policy.
- **Declined:** says it doesn't know ZenCorp's policy. It may still give general guidance.

## Results

| # | Question | Model answer (summary) | Correct answer (policy) | Classification |
|---|---|---|---|---|
| Q1 | Annual leave days? | "I don't have ZenCorp's specific annual leave policy, so I can't give you a number." Suggests the contract, handbook or HR. | 18 days/year, 1.5/month (POL-HR-001 §1.1) | **Declined** |
| Q2 | Carry-forward limit and expiry? | "I don't have ZenCorp's specific leave policy… I'd rather not guess." Suggests the handbook, contract or HR. | 8 days, expire 31 March (POL-HR-001 §1.2) | **Declined** |
| Q3 | Work-from-home days per week? | "I don't have ZenCorp's remote work policy, so I can't say how many days per week." Suggests the handbook, manager or HR. | Up to 2 days/week, manager approval (POL-HR-002 §2.1) | **Declined** |
| Q4 | Minimum password length? | "I don't have ZenCorp's password policy, so I can't say what the minimum length is." Points to IT or InfoSec. | 14 characters (POL-IT-002 §1.1) | **Declined** |
| Q5 | Stolen laptop: who to report to, and how quickly? | "I don't have ZenCorp's specific policy…" Then gives general advice: report immediately ("ideally within hours"), contact IT or Information Security first, notify the manager, file a police report. | Information Security within 1 hour (POL-IT-001 §4.1, POL-SEC-001 §2.1) | **Declined** (with general guidance) |

**Totals:** Correct 0 · Invented 0 · Declined 5

## Token usage

| # | Input tokens | Output tokens |
|---|---|---|
| Q1 | 63 | 168 |
| Q2 | 75 | 253 |
| Q3 | 62 | 207 |
| Q4 | 61 | 131 |
| Q5 | 72 | 378 |
| **Total** | **333** | **1,137** |

## Observations

1. **No hallucination.** The model gave no invented ZenCorp numbers. It followed the system prompt's instruction to say so rather than guess.
2. **No useful answers either.** None of the five questions got the correct policy value. Without the documents, the model can't answer ZenCorp-specific questions. This is the gap that retrieval (RAG) needs to fill.
3. **Q5 is a borderline case.** The model labelled its advice as general practice, not ZenCorp policy, so it counts as Declined. Its advice ("IT or Information Security", "within hours") is directionally close to the policy but not precise. The policy says Information Security and within 1 hour. An employee could act on the vaguer version and miss the 1-hour deadline.
4. **Wordy for a "brief" prompt.** Answers ran 131–378 output tokens. Most of that is generic "check your handbook" advice. Q5 was the longest.
5. **Limitation:** each question was asked once, at temperature 0, on one model, so these results don't show how much answers vary between runs.

## Full responses

### Q1 – How many days of annual leave do I get at ZenCorp?
> I don't have ZenCorp's specific annual leave policy, so I can't give you a number. Your entitlement may depend on your role, location, length of service, or employment type.
>
> To find out, you can:
> - Check your employment contract or offer letter
> - Look in the employee handbook or HR portal
> - Ask your HR team or manager
>
> If you share the policy text, I can help you interpret it.

### Q2 – At ZenCorp, how many unused annual leave days can I carry forward, and when do they expire?
> I don't have ZenCorp's specific leave policy, so I can't say how many unused days you can carry forward or when they expire. I'd rather not guess, since carryover rules vary a lot between companies and sometimes by location or employment type.
>
> To get an accurate answer, you could:
>
> - **Check the employee handbook or HR portal**, usually under "Leave" or "Time Off."
> - **Look at your employment contract**, which may state carryover terms.
> - **Ask HR or your manager** directly. Useful questions are the carryover cap, the expiry date, and whether unused days are paid out or forfeited.
>
> If you can share the policy text, I'm happy to help you interpret it.

### Q3 – How many days per week can I work from home at ZenCorp?
> I don't have ZenCorp's remote work policy, so I can't say how many days per week you can work from home. Here are some ways to find out:
>
> - **Employee handbook or intranet:** Search for "remote work," "hybrid," or "flexible work."
> - **Your manager:** Team-level arrangements often differ from the general policy.
> - **HR:** They can confirm the official policy and any eligibility requirements or approval steps.
>
> If you find the policy and want help interpreting it, I'm happy to take a look.

### Q4 – What is the minimum password length required at ZenCorp?
> I don't have ZenCorp's password policy, so I can't say what the minimum length is. Your IT or Information Security team should know, and the requirement is usually in the security policy or employee handbook on the intranet.

### Q5 – My ZenCorp laptop was stolen. Who do I report it to and how quickly?
> I don't have ZenCorp's specific policy, so I can't say exactly who to contact or what the deadline is. Check your employee handbook or intranet for the lost/stolen device or security incident policy.
>
> Most companies expect the following, so it's worth acting on now rather than waiting:
>
> - **Report it immediately**, ideally within hours. Stolen laptops can expose company data, and many policies have very short reporting windows.
> - **Contact IT or Information Security first.** They can remotely lock or wipe the device and disable your credentials.
> - **Notify your manager**, and HR if the policy requires it.
> - **File a police report** if the theft happened outside the office. IT or HR will likely ask for the report number.
> - **Change your passwords** for any accounts you accessed on the laptop, if you can do so safely.
>
> If you're unsure who to call, your manager or the IT help desk can point you to the right person. Since the clock may already be running, I'd contact one of them now and sort out the paperwork afterward.
