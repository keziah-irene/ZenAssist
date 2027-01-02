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
- **Q7 still fails the original check,** because all 5 new answers begin "Yes, for domestic flights". Such answers are now accepted; see "Decision on Q7". All 5 now add that the policy does not say whether the rule covers international flights. None of the 5 earlier answers put it that way: 2 said other flights are not covered, and 3 did not mention them.
- Regression tests for Q14 and Q7: `tests/test_failure_regressions.py`. Faithfulness before and after: `docs/faithfulness_before_after.md`.
- Neither fix supplies the contact email expected for Q14, because it is in no policy file.
- Rule 7 only makes the answer say what is unclear. It does not settle what POL-FIN-001 2.1 covers.

## Decision on Q7 (2027-01-01)

**Accepted as a documented limitation of the policy.** Suggested by AI, agreed by Keziah Irene. The model does not give the accepted answer every time; see "Live checks of Q7".

- **Why:** POL-FIN-001 2.1 does not mention international flights. The policies are synthetic and have no real owner to ask, so any firm answer about international flights would be a guess.
- **Accepted answer:** gives the manager approval rule and says that the policy does not specify international flights.
- **What changed:** only the rule for accepting the answer. The model, prompt and policy are the same, and the scores above still use the original check.
- **Not done:** no international flight rule was added to the policy, because that would invent a rule to make a test pass.
- **In a real company:** Finance Operations, the policy owner, would be asked to clarify the clause.

## Live checks of Q7 (2027-01-01)

All with `anthropic/claude-haiku-5.5`. "Correct" means that the answer gives the approval rule and says that other flights are not specified, judged by reading the answers. Read by AI; the 30 answers with the 1,000 limit were also checked by Keziah Irene, 2027-01-01.

| Prompt | Output token limit | Correct | Automatic check at the time |
|---|---|---|---|
| v3, one run by Keziah Irene | 500, then 1,000 on retry | 0 of 1 | 0 of 1 |
| v3 | 500 | 8 of 10 | 8 of 10 |
| v3 | 1,000 | 10 of 10 | 9 of 10 |
| v4 | 1,000 | 20 of 20 | 17 of 20 |

- **Problem:** the 3 wrong answers gave the rule but did not say that international flights are not specified. In one of them, the first reply was cut off at 500 tokens.
- **Token limit raised to 1,000** (`ANSWER_MAX_TOKENS` in `app/rag_answer.py`). Replies are short but sometimes use 250 or more extra output tokens, probably hidden reasoning. One reply in the last run used 510, which the old limit would have cut off.
- **Prompt v4 not adopted.** `prompts/answer_v4.txt` adds rule 8 and an example. It missed the rule set before the run: 17 of 20 on Q7 (19 needed), and 17 of 18 development questions (18 with v3), because Q2 gained a sentence about other types of leave. Read by meaning, v4 is not shown to be better than v3 with the same limit. All answers: `docs/answer_v4_results.md`.
- **Check corrected afterwards:** it had rejected 4 correct answers for wording such as "other types of flights". The recorded scores were not changed.
- **Still open:** 10 of 10 is a small sample, and the difference from 8 of 10 can be chance. ZenAssist may still leave out the gap sometimes.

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

## Judge prompt v2

- [x] Run `eval/rejudge_v2.py` to judge the old and new answers with `prompts/judge_faithfulness_v2.txt`, which adds a rule for "the policy does not mention" statements. Check the 10 controls first; use v2 only if it still rejects every planted mistake. Until then the evaluation uses v1.

**Done 2027-01-02, run by Keziah Irene: the evaluation now uses v2.** Full results: `docs/judge_v2_comparison.md`.

| Answers | v1 faithful | v2 faithful |
|---|---|---|
| Before the fixes | 30 of 30 | 30 of 30 |
| After the fixes | 29 of 30 | 30 of 30 |
| Controls judged correctly | 5 of 5 (only A1 to A5 were run) | 10 of 10 |

- **Condition met:** v2 rejected all 8 wrong controls, including the 5 planted mistakes, and accepted the 2 correct ones.
- **One verdict changed:** Q9 is now faithful, which agrees with the human check.
- **Q9 may be partly chance.** v1 had also rejected "Dubai is outside India" and "you would need that approval first", which the new rule does not cover. Each answer was judged once per prompt.
- **This tests the judge, not the current app.** The answers were saved before the answer token limit was raised to 1,000.
- `docs/faithfulness_results.md` still holds the v1 verdicts. The next run of `eval/faithfulness_eval.py` backs them up and judges the saved answers again with v2.
