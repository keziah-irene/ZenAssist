# Day 16: deliverables

**Date:** 2026-12-31. **Model for all live tests:** `anthropic/claude-haiku-5.5`.

| # | Deliverable | Where |
|---|---|---|
| 1 | Workflow vs. autonomous agent note | `docs/day16_workflow_vs_agent.md` |
| 2 | Intent router | `app/router.py`, `app/intent_classifier.py`, `app/json_request.py`, and 3 prompts: `intent_classifier_v1`, `policy_match_v1`, `ticket_draft_v1` |
| 3 | Results and analysis for the 15 messages | `docs/day16_routing_results.md`, made by `eval/routing_eval.py` from `eval/routing_messages.json` |

## Validation

| Requirement | Result | Evidence |
|---|---|---|
| Ambiguous messages get a clarifying question, not a guess | Met in every test after one fix | See below |
| The note states a clear choice and the reason | Met | Fixed workflow: the tasks are known in advance, and code must control answers and actions |
| Router errors are categorised | Met | Five categories in `eval/routing_eval.py`. R10 is the only message that missed its first label: "missed refusal" |
| At least 13 of 15 messages routed correctly | Met | 15 of 15 in each of 3 runs; 14 of 15 with R10's first label |
| Router cost and latency measured | Met | About $0.00013 and 0.8 s (median) per message |

## Ambiguous messages

- **In the 15 messages:** R13 to R15 got the clarifying question in all 3 runs.
- **Problem found:** of 14 more vague messages, "WFH" on its own was treated as a policy question.
- **Fix:** the classifier prompt now treats a topic on its own as `clarify`, and code asks the question whenever the classifier's confidence is low.
- **After the fix:** those 14 and 12 new vague messages, such as "Probation" and "It happened again", were each sent twice. All 52 replies were the clarifying question, and no other path ran.
- **Side effect:** of 8 short but clear messages sent twice, one ("probation length") got the question once. An unneeded question is safer than a guess.

These extra messages were a one-off check and are not in the repo.

## Known limits

- The router runs in the terminal only. It is not connected to `/ask`.
- AI wrote most messages, the expected results and the prompts. Real employee messages may score lower.
- Tickets are mock and are saved to `tickets.jsonl`.

## Run it

```powershell
.venv312\Scripts\python -m app.router          # chat in the terminal
.venv312\Scripts\python -m eval.routing_eval   # 15 messages x 3, about 80 paid calls
.venv312\Scripts\python -m pytest tests/test_router.py tests/test_intent_classifier.py tests/test_routing_eval.py
```
