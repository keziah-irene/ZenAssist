# Failure Analysis: Faithfulness Evaluation

**Date:** 2026-12-30  
**Scope:** the 30 ZenAssist answers in `docs/faithfulness_results.json`  
**Method:** each answer was compared with the expected answer in `eval/golden.csv`, the policy text it cites and the sections that were retrieved. Classified by AI; categories confirmed by Keziah Irene, 2026-12-31.

## Result

The judge found no unfaithful answers (30 of 30 faithful). Checking against the expected answers found **1 failure** and **1 borderline case**.

| ID | Question | What went wrong | Category | Evidence | Suggested fix |
|---|---|---|---|---|---|
| Q14 | Who owns the travel policy? | **Failure.** Answered "not found"; expected Finance Operations | 1. Retrieval missed it | The right policy was retrieved (4 sections of POL-FIN-001), but the owner is stored only as metadata and is not in the text sent to the model | Build the planned `get_policy_owner` tool, or add the owner to the context |
| Q7 | Do I need approval before booking a flight? | **Borderline.** Limits the approval rule to domestic flights; judged faithful | 4. Policy ambiguous | POL-FIN-001 2.1: "Domestic flights are economy class. Manager approval is required before booking." It does not say whether approval covers other flights | Policy owner to state which bookings need approval |

## Count by category

| Category | Failures | Borderline |
|---|---|---|
| 1. Retrieval missed it | 1 (Q14) | 0 |
| 2. Model ignored context | 0 | 0 |
| 3. Prompt unclear | 0 | 0 |
| 4. Policy ambiguous | 0 | 1 (Q7) |

## Why not another category

- **Q14 is not "Model ignored context":** the owner was not in the context, so "not found" was the correct reply under the prompt's rules. The search itself worked; the needed fact was lost between the store and the prompt. The contact email in the expected answer is not in any policy file, so adding the owner to the context would fix the name only.
- **Q7 is not "Model ignored context":** the model used the cited section, and reading the second sentence as being about domestic flights is reasonable.

## Not counted as failures

- **Q11, Q12, Q13, Q29, Q30:** "not found" is the expected answer.
- **A1–A5:** mistakes planted to test the judge, not ZenAssist answers.
- **API errors (402, 404, 429) and unusable judge replies:** problems with running the evaluation, not with the answers.

## Limits

One failure is too few to show a pattern. Zero in a category means it did not occur in these 30 questions, not that it cannot. A harder question set would be needed to compare the categories.

## Fixes applied

The two causes found were "Retrieval missed it" (Q14) and "Policy ambiguous" (Q7).

| Cause | Type of change | Change | Before | After |
|---|---|---|---|---|
| Retrieval missed it | Retrieval | `app/rag.py`: each section sent to the model now ends with the policy's title and owner | 0 of 8 owner questions answered correctly; Q14 "not found" | 8 of 8; Q14 "Finance Operations" |
| Policy ambiguous | Prompt rule | `prompts/answer_v3.txt`: v2 plus rule 7, do not narrow or widen a rule, and say what the policy does not specify | 2 of 7 scope questions got the rule and what it leaves open; Q7 check 1 of 5 | 6 of 7; Q7 check 0 of 5 |

- Measured by `eval/fix_comparison.py` with `anthropic/claude-haiku-5.5`, one run per question, and 5 runs of Q7 for the prompt rule. The prompt rule is measured with the retrieval fix already in place. All answers are in `docs/fix_comparison.md`.
- The other 18 development questions passed before and after (18 of 18).
- **Q7 is only partly fixed.** All 5 new answers still begin "Yes, for domestic flights", so they fail the check. All 5 now add that the policy does not say whether the rule covers international flights. None of the 5 earlier answers put it that way: 2 said other flights are not covered, and 3 did not mention them.
- Regression tests for Q14 and Q7: `tests/test_failure_regressions.py`. Faithfulness before and after: `docs/faithfulness_before_after.md`.
- Neither fix supplies the contact email expected for Q14, because it is in no policy file.
- Rule 7 only makes the answer say what is unclear. Only the policy owner can settle what POL-FIN-001 2.1 covers.

## Rerun after the fixes

29 of 30 answers were judged faithful (30 of 30 before). Q7 and Q14 are faithful; **Q9 is new: judged unfaithful.** Human check (Keziah Irene, 2026-12-31): the Q9 answer is faithful, so this is probably a judge error.

| Claim in the Q9 answer that the judge rejected | Assessment |
|---|---|
| "Dubai is outside India" | True, but not written in the policy. The same judge accepted this in the earlier Q9 answer |
| "You would need that approval first" | Follows from POL-HR-002 3.1 |
| "The policy does not mention stays of a set length" | True, but there are no words to quote for something a policy leaves out. The judge accepted the same kind of statement for Q7 |

- **Likely cause:** the judge prompt has no rule for "the policy does not mention" statements.
- **Side effect of rule 7:** it makes such statements more common, so more verdicts like this are possible. In Q9 the added sentence was not needed.
- The verdict is kept as given. No answer or judge rule was changed because of it.

## Open task

- [ ] Run `eval/rejudge_v2.py` to judge the old and new answers with `prompts/judge_faithfulness_v2.txt`, which adds a rule for "the policy does not mention" statements. Check the 10 controls first; use v2 only if it still rejects every planted mistake. Until then the evaluation uses v1.
