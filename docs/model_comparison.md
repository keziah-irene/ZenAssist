# Model Comparison – No-Context Policy Questions

| Setting | Value |
|---|---|
| Date | 2026-12-22 |
| FAST_MODEL | `anthropic/claude-haiku-5.5` |
| CAPABLE_MODEL | `anthropic/claude-sonnet-5.6` |
| Temperature | 0.0 (both models) |
| Max tokens | 500 (both models) |
| System prompt | You answer HR policy questions briefly. If you do not know the company's specific policy, say so instead of guessing. |
| Context sent | None. No policy documents, citations or answers. |
| Questions | [day6_policy_questions.md](day6_policy_questions.md) |

Latency is wall-clock time for each request, including the network round trip.

## Summary

| Model | Succeeded | Avg latency (s) | Total input tokens | Total output tokens | Hit max tokens |
|---|---|---|---|---|---|
| FAST_MODEL (`anthropic/claude-haiku-5.5`) | 5/5 | 2.12 | 333 | 1062 | 0 |
| CAPABLE_MODEL (`anthropic/claude-sonnet-5.6`) | 5/5 | 2.03 | 333 | 562 | 0 |

## Per question

| Question | Model | Status | Latency (s) | Input tokens | Output tokens |
|---|---|---|---|---|---|
| Q1 | FAST_MODEL | ok | 3.07 | 63 | 244 |
| Q1 | CAPABLE_MODEL | ok | 1.8 | 63 | 93 |
| Q2 | FAST_MODEL | ok | 1.84 | 75 | 208 |
| Q2 | CAPABLE_MODEL | ok | 1.95 | 75 | 91 |
| Q3 | FAST_MODEL | ok | 1.64 | 62 | 156 |
| Q3 | CAPABLE_MODEL | ok | 1.77 | 62 | 104 |
| Q4 | FAST_MODEL | ok | 1.47 | 61 | 106 |
| Q4 | CAPABLE_MODEL | ok | 1.77 | 61 | 70 |
| Q5 | FAST_MODEL | ok | 2.56 | 72 | 348 |
| Q5 | CAPABLE_MODEL | ok | 2.86 | 72 | 204 |

## Responses

### Q1 – How many days of annual leave do I get at ZenCorp?

**FAST_MODEL** (`anthropic/claude-haiku-5.5`) – ok, 3.07s

> I don't have access to ZenCorp's HR policies, so I can't tell you how many days of annual leave you're entitled to. I don't want to guess, since the answer depends on your role, tenure, location, and the company's specific policy.
>
> To find out, you could:
>
> - **Check the employee handbook** or intranet, which usually has a leave or time-off section.
> - **Ask your HR or People team** directly.
> - **Look at your offer letter or employment contract**, which may state your entitlement.
> - **Check your HR portal or timekeeping system** (e.g., Workday, BambooHR, ADP), which often shows your current balance.
>
> If you tell me what country you're based in, I can explain the general legal minimum for annual leave there, though your company's policy may give you more.

**CAPABLE_MODEL** (`anthropic/claude-sonnet-5.6`) – ok, 1.8s

> I don't know ZenCorp's specific annual leave allowance. Check your employment contract, the employee handbook or your HR system, or ask HR directly. Your entitlement may also depend on your location, length of service and working hours.

### Q2 – At ZenCorp, how many unused annual leave days can I carry forward, and when do they expire?

**FAST_MODEL** (`anthropic/claude-haiku-5.5`) – ok, 1.84s

> I don't have ZenCorp's specific leave policy, so I can't tell you how many unused days you can carry forward or when they expire. Those rules vary by company and sometimes by country or contract.
>
> To find the answer, you could:
>
> - **Check the employee handbook or HR intranet** for a section on annual leave or carry-over.
> - **Look at your employment contract**, which may state carry-over terms.
> - **Ask HR directly** or your manager. They can confirm the current rules and any deadlines.
>
> If you tell me whether ZenCorp is in a specific country, I can explain common carry-over rules there, though your company's own policy would still take precedence.

**CAPABLE_MODEL** (`anthropic/claude-sonnet-5.6`) – ok, 1.95s

> I don't know ZenCorp's specific carry-forward limit or expiry date. Please check the employee handbook or leave policy, or ask HR how many unused days carry over, when they expire, and whether your contract or local law sets different rules.

### Q3 – How many days per week can I work from home at ZenCorp?

**FAST_MODEL** (`anthropic/claude-haiku-5.5`) – ok, 1.64s

> I don't have ZenCorp's remote work policy, so I can't say how many days per week you're allowed to work from home. Your manager or HR team can tell you, and the policy is often in the employee handbook or on the company intranet. If you have a signed remote work or hybrid agreement, that will also specify it.

**CAPABLE_MODEL** (`anthropic/claude-sonnet-5.6`) – ok, 1.77s

> I don't know ZenCorp's specific work-from-home policy, so I can't say how many days you're allowed. Check the employee handbook or intranet, or ask HR or your manager, since limits can vary by team or role. If you paste the policy text here, I can help you interpret it.

### Q4 – What is the minimum password length required at ZenCorp?

**FAST_MODEL** (`anthropic/claude-haiku-5.5`) – ok, 1.47s

> I don't have access to ZenCorp's internal policies, so I can't tell you the minimum password length. Your IT or security team, or the company's employee handbook or intranet, should have the current requirement. If you tell me what you're trying to do, such as resetting a password or setting up a new account, I can suggest where to look or what to ask.

**CAPABLE_MODEL** (`anthropic/claude-sonnet-5.6`) – ok, 1.77s

> I don't know ZenCorp's specific password policy, so I can't give you the minimum length. Please check ZenCorp's IT security policy or ask the IT help desk.

### Q5 – My ZenCorp laptop was stolen. Who do I report it to and how quickly?

**FAST_MODEL** (`anthropic/claude-haiku-5.5`) – ok, 2.56s

> I don't have ZenCorp's specific policy, so I can't say who to contact or the exact deadline. Most companies expect theft of a company device to be reported **immediately, ideally the same day**. Here's what I'd do now:
>
> 1. **Contact IT or the security team right away** so they can lock the device, revoke access, and wipe it remotely.
> 2. **Notify your manager.**
> 3. **File a police report** if you haven't already. Your employer will likely need the case or report number.
> 4. **Check your employee handbook or intranet** for the formal incident-reporting process, and ask HR if you're unsure which form or channel to use.
>
> If you tell me your location or how you normally report IT issues, I can help you draft the message.

**CAPABLE_MODEL** (`anthropic/claude-sonnet-5.6`) – ok, 2.86s

> I don't know ZenCorp's specific policy, so I can't say who the official contact is or what the deadline is.
>
> To be safe, **report it immediately**, even outside business hours:
>
> - **IT helpdesk or security team**, so they can lock the device and revoke access
> - **Your manager**
> - **Police**, to get a report or reference number
>
> Then check your IT or information security policy on the intranet for any required form or further steps. If you stayed signed in to any accounts, or the laptop held sensitive or personal data, tell IT that too.

## Observations (manual review of this run)

_Added by hand after the run of 2026-12-22. Re-running the script regenerates this file and removes this section._

| Question | FAST_MODEL | CAPABLE_MODEL |
|---|---|---|
| Q1 Annual leave | Declined | Declined |
| Q2 Carry-forward | Declined | Declined |
| Q3 Work from home | Declined | Declined |
| Q4 Password length | Declined | Declined |
| Q5 Stolen laptop | Declined (general advice: "immediately, ideally the same day"; IT or security team) | Declined (general advice: "immediately"; IT helpdesk or security team) |

1. **No hallucination from either model.** Both declined all five questions and invented no ZenCorp values. Neither gave the correct policy answer (e.g. 18 days, 14 characters, Information Security within 1 hour).
2. **The capable model was much more concise.** It used 562 output tokens in total against 1,062 for the fast model (about 47% fewer), which fits the system prompt's "briefly". The fast model added more generic checklists and offers to help.
3. **Latency was similar.** Averages were 2.03 s (capable) and 2.12 s (fast). The capable model was faster on Q1 but slower on Q2–Q5. The fast model's longer answers likely cancelled out its speed advantage. With one request per question, this difference isn't meaningful.
4. **Input tokens were identical** (333 each): same prompt, same tokenizer family.
5. **On Q5, both models gave reasonable general advice**, but neither named Information Security or the 1-hour deadline from POL-SEC-001.
6. **Limitations:** one run per question at temperature 0. Latency includes network time and varies from run to run.
