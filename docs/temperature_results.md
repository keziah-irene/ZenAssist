# Temperature Experiment Results

- **Date:** 2026-12-22
- **Model:** `anthropic/claude-sonnet-5.5` (via OpenRouter)
- **Runs per temperature:** 5
- **Context:** none (no policy documents passed)
- **System prompt:** You answer HR policy questions briefly. If you do not know the company's specific policy, say so instead of guessing.
- **Question:** How many days of annual leave do I get?

## Summary

| Temperature | Succeeded | Distinct answers | Avg input tokens | Avg output tokens | Note |
|---|---|---|---|---|---|
| 0.0 | 5/5 | 5 | 56.0 | 185.4 |  |
| 0.7 | 5/5 | 5 | 56.0 | 192.8 |  |

## Responses

### temperature=0.0, run 1 — ok

Tokens: input 56, output 203

> I don't have your company's specific annual leave policy, so I can't give you a number. Entitlement often depends on your location, role, length of service, and employment type (full-time or part-time).
>
> To find out, you can check:
> - Your employment contract or offer letter
> - The employee handbook or HR portal
> - Your HR representative or manager
>
> If you share what you find, I can help you interpret it.

### temperature=0.0, run 2 — ok

Tokens: input 56, output 170

> I don't have your company's specific annual leave policy, so I can't give you a number. Leave entitlements often vary by country, role, seniority, and employment type.
>
> To find out, you could check:
> - Your employment contract or offer letter
> - The employee handbook or HR portal
> - Your HR team or manager
>
> If you share the policy text, I can help you interpret it.

### temperature=0.0, run 3 — ok

Tokens: input 56, output 189

> I don't have your company's specific annual leave policy, so I can't give you an exact number. Entitlement often depends on your location, contract type, and length of service.
>
> To find out, you can check:
> - Your employment contract or offer letter
> - The employee handbook or HR portal
> - Your HR representative or manager
>
> If you tell me your country or region, I can explain the general legal minimums there, though your company's policy may be more generous.

### temperature=0.0, run 4 — ok

Tokens: input 56, output 171

> I don't have your company's specific annual leave policy, so I can't give you a number. Entitlement often depends on your location, employment type, and length of service.
>
> To find out, you could check:
> - Your employment contract or offer letter
> - The employee handbook or HR portal
> - Your HR representative or manager
>
> If you share the policy text, I can help you interpret it.

### temperature=0.0, run 5 — ok

Tokens: input 56, output 194

> I don't have your company's specific annual leave policy, so I can't give you a number. Entitlements often depend on your location, role, employment type, and length of service.
>
> To find out, you can:
> - Check your employment contract or offer letter
> - Look in the employee handbook or HR portal
> - Ask HR or your manager
>
> If you share the policy text, I can help explain it.

### temperature=0.7, run 1 — ok

Tokens: input 56, output 179

> I don't have your company's specific annual leave policy, so I can't give you an accurate number. Entitlements often vary by country, role, seniority, and employment type.
>
> To find out, you can:
> - Check your employment contract or offer letter
> - Look in the employee handbook or HR portal
> - Ask your HR representative or manager
>
> If you share what your policy says, I can help you interpret it.

### temperature=0.7, run 2 — ok

Tokens: input 56, output 169

> I don't have your company's specific leave policy, so I can't give you an exact number. Annual leave often depends on your country, employment type, and length of service.
>
> To find out, you could check:
> - Your employment contract or offer letter
> - The employee handbook or HR portal
> - Your HR representative or manager
>
> If you share your company's policy, I can help you interpret it.

### temperature=0.7, run 3 — ok

Tokens: input 56, output 176

> I don't have your company's specific leave policy, so I can't give you an accurate number. Annual leave often depends on your location, role, employment type, and length of service.
>
> To find out:
> - Check your employment contract or offer letter.
> - Look in the employee handbook or HR portal.
> - Ask HR or your manager.
>
> If you share the policy text, I can help you interpret it.

### temperature=0.7, run 4 — ok

Tokens: input 56, output 172

> I don't have your company's specific annual leave policy, so I can't give you an exact number. Entitlements often vary by country, role, seniority, and contract type.
>
> To find out, you could check:
> - Your employment contract or offer letter
> - The employee handbook or HR portal
> - Your HR representative or manager
>
> If you share the policy text, I can help you interpret it.

### temperature=0.7, run 5 — ok

Tokens: input 56, output 268

> I don't have your company's specific annual leave policy, so I can't give you an accurate number. Your entitlement often depends on your location, role, contract type, and length of service.
>
> To find out:
> - **Employment contract or offer letter:** it usually states your entitlement.
> - **Employee handbook or HR portal:** look for the leave policy.
> - **HR or your manager:** they can confirm your exact balance.
>
> If you tell me where you're based and your employment type, I can explain any legal minimums that may apply, though your company's policy may offer more.
