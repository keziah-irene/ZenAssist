# Faithfulness Before and After the Fixes

**Before:** commit `5e0bf6d`, prompt v2, judged by `nvidia/nemotron-3-ultra-550b-a55b:free`  
**After:** current results, prompt v3 and policy owner, judged by `nvidia/nemotron-3-ultra-550b-a55b:free`

| Measure (of 30) | Before | After |
|---|---|---|
| Faithful | 30 | 29 |
| Unfaithful | 0 | 1 |
| Not judged | 0 | 0 |
| Answered | 24 | 25 |
| Answered and judged faithful | 24 | 24 |
| Replied "not found" | 6 | 5 |

## Questions that failed before

| ID | Question | Answer before | Verdict | Answer after | Verdict |
|---|---|---|---|---|---|
| Q7 | Do I need approval before booking a flight? | Yes. Manager approval is required before you book a domestic flight, and domestic flights are economy class. [POL-FIN-001 2.1] | faithful | Yes, for domestic flights. Manager approval is required before you book. The policy does not say whether this applies to international flights. [POL-FIN-001 2.1] | faithful |
| Q14 | Who owns the travel policy? | I could not find this in the current policies. | faithful | The Travel and Expense Policy is owned by Finance Operations. [POL-FIN-001 2.1] | faithful |

## Other changes

- **Q9:** faithful -> unfaithful

The judge also passed both failures before the fixes: Q14's "not found" makes no claims, and Q7's answer was a possible reading of the policy. The faithfulness score therefore cannot show these fixes; the answers and `docs/fix_comparison.md` do.
