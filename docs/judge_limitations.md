# Limitations of the LLM Judge

ZenAssist's answers are checked for faithfulness by another language model. **The judge can be wrong and it can be biased.** Its verdict is a signal for a person to follow up, not proof.

## It can be wrong

| Limitation | What we saw |
|---|---|
| Rejects correct answers | Q9 was judged unfaithful, partly because the policy does not say that Dubai is outside India. A person checked the answer and found it faithful. Judge prompt v2 accepted it, but this may be partly chance |
| Not consistent | The same judge accepted "applies to Dubai too" in the earlier Q9 answer. It accepted "the policy does not say ..." for Q7 but rejected a similar statement for Q9 |
| Faithful does not mean correct | Q14 answered "not found" when the expected answer was Finance Operations, and was judged faithful, because "not found" makes no claims |
| Does not check retrieval | It sees only the retrieved sections, so it cannot tell that a needed section or fact is missing |
| Can fail to answer | Two replies (Q7, Q9) were cut off at the token limit and had to be judged again |

## It can be biased

These are known risks of LLM judges. We have not measured how large they are here.

| Bias | Why it matters here | What we do |
|---|---|---|
| Favours its own style | A model may be lenient with answers from the same model. ZenAssist's answers come from Claude Haiku, and the first run was also judged by Haiku | The current results are judged by a different model, Nemotron. The optional fallback judge is Haiku, so check "Verdicts by fallback" in the results |
| Favours fluent, confident answers | A well-written wrong answer may pass | The judge must list each claim and quote the policy words that support it |
| Follows its prompt | The wording and examples of the judge prompt affect the verdicts | Prompts are versioned; compare results only if they used the same prompt and judge |

## The human check has limits too

- One person labelled 10 real answers and agreed with the judge on 10 of 10. All 10 were labelled faithful, so they do not show whether the judge catches mistakes.
- The judge caught 5 of 5 answers with a planted mistake, but these mistakes were written by AI for the test.
- The person's first labels found only 2 of those 5 mistakes. The other 3 were corrected after AI explained them, so that agreement is not fully independent.
- 15 answers are too few for a reliable error rate.

## How to use the verdicts

1. Read every answer judged unfaithful before changing anything.
2. Also compare the answers with `eval/golden.csv`, because the judge does not check correctness.
3. Do not treat a change of one or two verdicts as an improvement or a decline.
4. After changing the judge model or prompt, check it again against the human labels and the planted mistakes.

**Evidence:** `docs/judge_agreement.md`, `docs/failure_analysis.md`, `docs/faithfulness_before_after.md`
