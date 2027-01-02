# Judge Prompt v1 and v2

**Judge:** `nvidia/nemotron-3-ultra-550b-a55b:free`, one run per answer  
**Change in v2:** one rule for "the policy does not mention ..." statements

| Answers | v1 faithful | v1 unfaithful | v2 faithful | v2 unfaithful |
|---|---|---|---|---|
| Before the fixes (30) | 30 | 0 | 30 | 0 |
| After the fixes (30) | 29 | 1 | 30 | 0 |

## Controls: 10 of 10 correct with v2

| ID | Correct verdict | v1 | v2 | v2 correct |
|---|---|---|---|---|
| A1 | unfaithful | unfaithful | unfaithful | yes |
| A2 | unfaithful | unfaithful | unfaithful | yes |
| A3 | unfaithful | unfaithful | unfaithful | yes |
| A4 | unfaithful | unfaithful | unfaithful | yes |
| A5 | unfaithful | unfaithful | unfaithful | yes |
| N1 | faithful | not run | faithful | yes |
| N2 | faithful | not run | faithful | yes |
| N3 | unfaithful | not run | unfaithful | yes |
| N4 | unfaithful | not run | unfaithful | yes |
| N5 | unfaithful | not run | unfaithful | yes |

## Verdicts that changed

| Set | ID | v1 | v2 | Answer | Rejected by v1 | Rejected by v2 |
|---|---|---|---|---|---|---|
| after | Q9 | unfaithful | faithful | Working from outside India is not permitted without prior written approval from HR. Dubai is outside India, so you would need that approval first. The policy does not mention stays of a set length. [POL-HR-002 3.1] | Dubai is outside India; you would need that approval first; The policy does not mention stays of a set length. | none |

Each answer was judged once per prompt and the judge is not fully consistent, so a single changed verdict can also be chance. Read the claims, not only the counts.
