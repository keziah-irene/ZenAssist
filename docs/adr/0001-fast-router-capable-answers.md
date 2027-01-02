# ADR 0001: Use a fast model for routing and a capable model for answers

**Date:** 2027-01-02  
**Status:** Accepted. The capable model for answers is not in use yet: see [Decision](#decision).

## Context

- **Three request types.** Employees ask policy questions, look up who owns a policy, or request a helpdesk ticket. The router also handles two other cases: out-of-scope messages are refused, and unclear ones get a clarifying question.
- **The router adds latency.** Each message needs one extra model call before the real work starts, so this step should be fast and cheap.
- **Answers need accuracy.** Employees act on them. A wrong deadline or limit does more harm than a slower reply.
- **API access is limited.** There is no Claude API key, and the OpenRouter limits run out quickly. This has prevented proper testing of the more expensive model.

Today every step uses Haiku 5.5, through one setting (`CLAUDE_MODEL`). The router runs in the terminal only; `/ask` goes straight to the answer step.

## Options

| Option | For | Against |
|---|---|---|
| **1. A single model** | Simplest. Works today, and Haiku has met the routing and faithfulness checks | One setting controls both steps, so a better answer model would also make routing more expensive |
| **2. Two models** | Each step gets the model it needs. Only answers pay the higher price | Needs a code change, and two models to test and maintain. No evidence yet that Sonnet's answers are better |
| **3. Autonomous agent** | Flexible. Can handle mixed requests | Steps vary between runs, and only a prompt rule makes it ask before creating a ticket. Rejected on Day 16: see [workflow vs. agent](../day16_workflow_vs_agent.md) |

## Decision

**Choose option 2, two models, inside the fixed workflow. Introduce it in two stages.**

| Step | Now | Target |
|---|---|---|
| Routing | Haiku 5.5 (fast) | Haiku 5.5 |
| Answers | Haiku 5.5 (fast) | Sonnet 5.6 (capable), **only if it passes the test below** |

The current choice and measurements for each step are in the [model-selection table](../model_selection_table.md).

**Why not use Sonnet for answers now:** the project has not tested it on answers that use policy text. Haiku's answers already pass the faithfulness check, and Sonnet costs 20 times more per token.

**Test before switching:** run both models on the 30 golden questions with the same retrieved policy text. Switch only if Sonnet gives more correct answers, is at least as faithful, and has acceptable cost and latency. If it does not, keep Haiku for both steps and update this ADR.

**Work needed first:**
1. Get one approved API key with enough credit.
2. Add a separate model setting for each step. `.env.example` lists `MODEL_ROUTER` and `MODEL_ANSWER`, but no code reads them.

## Evidence

All results below are for Haiku 5.5.

| Evidence | Result | What it supports |
|---|---|---|
| **Day 9 cost log** ([estimate](../day9_cost_estimate.csv)) | 23 calls, averaging 977 input and 89 output tokens. $0.00014 per question, or $0.24 a month for 1,720 questions | Haiku's cost is very low |
| **Day 16 routing accuracy** ([results](../day16_routing_results.md)) | 15 of 15 in each of 3 runs; the target was 13. It was 14 of 15 before the expected result for one message (R10) was changed | A fast model is accurate enough for routing |
| **Day 16 router overhead** (same file) | $0.00013 and 0.81 s (median) per message | Routing adds a noticeable delay but almost no cost |
| **Day 14 faithfulness** ([v1 results](../faithfulness_results.md), [v2 comparison](../judge_v2_comparison.md)) | 29 of 30 with judge prompt v1, and 30 of 30 for the same answers with v2. A person had found the one rejected answer (Q9) faithful | Haiku's answers stay within the policy text, so there is no urgent need to switch |

**Estimated monthly cost** if all 1,720 messages were policy questions:

| Setup | Router | Answers | Total |
|---|---|---|---|
| Haiku for both | $0.26 | $0.33 | $0.58 |
| Haiku for routing, Sonnet for answers | $0.26 | about $6.50 | about $6.80 |

This is calculated, not measured, and rounded. It uses the Day 16 costs for policy questions and assumes that Sonnet uses the same number of tokens as Haiku. The cost is affordable either way, so answer quality and API access should decide.

**Limits of this evidence**
- **Known limit: Sonnet not tested with policy text.** Its only comparison with Haiku was 5 questions on Day 6 without policy text. Both models declined all 5, at similar speed (2.03 s and 2.12 s).
- **Faithful does not mean correct.** Before a fix, "not found" was judged faithful for a question the policies could answer (Q14). The judge is also a model and can be wrong.
- **Small samples.** There were 15 routing messages, mostly written by AI, and 30 golden questions. Real messages may score lower.
- **Day 9 came before policy search,** so its token counts are not those of today's answers.

## Risks

| Risk | Effect | Mitigation |
|---|---|---|
| **A model changes.** It is updated, retired or replaced | Routing or answers get worse without any code change | Run the Day 21 regression suite before changing a model, and regularly after that |
| **The Day 21 suite does not exist yet** | Until then, a worse model could go unnoticed. The normal tests use mocked model replies | Use the existing checks by hand: see below |
| **Wrong route** | The employee gets the wrong kind of reply | Low confidence leads to a clarifying question. Code requires a yes before any ticket is created |
| **Sonnet is slower or uses more tokens with policy text** | Longer waits and higher cost | Measure both in the comparison before switching |
| **API limits run out** | Answers or tests stop | One approved key with enough credit. Switching between keys is not a production solution |

**What the Day 21 suite should cover.** These pass marks are proposals, except the routing target, which was set on Day 16.

| Check | Already available | Pass mark |
|---|---|---|
| Routing | `eval/routing_eval.py`, 15 messages | At least 13 of 15 |
| Faithfulness | `eval/faithfulness_eval.py --regenerate`, 30 golden questions. Without that option it judges the saved answers again, so it would miss a model change | No answer that a person confirms as unfaithful |
| Correctness | Expected answers in `eval/golden.csv`; comparing them is still manual | No fewer correct answers than the current model |
| Past failures (Q7, Q14) | `tests/test_failure_regressions.py`, with `RUN_LIVE_TESTS=1` | All pass. Q7 can vary: it passed 9 of 10 repeated runs, so repeat it before blaming the model |

These checks call real models, and most of them cost money, so they need approval before each run.

## Review this decision when

- the Sonnet and Haiku comparison is finished
- a model, its price or the API access changes
- a regression check fails
