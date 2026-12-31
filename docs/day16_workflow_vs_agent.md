# Day 16: Fixed Workflow vs. Autonomous Agent

**Date:** 2026-12-31  
**Decision:** ZenAssist should use a **fixed workflow**.

## The two approaches

- **Fixed workflow:** code decides the steps and their order. Claude only does the language work inside a step. `POST /ask` works this way: retrieve, check relevance, one Claude call, validate, cite.
- **Autonomous agent:** Claude decides which tools to call, in what order, and when to stop. The Day 15 tool loop (`app/tool_loop.py`) is a small, limited version: two tools and at most five tool rounds. It is not connected to `/ask`.

## Comparison

| | Fixed workflow | Autonomous agent | Better |
|---|---|---|---|
| **Cost** | Normally one Claude call, two if the reply is invalid. About $0.00019 per question. | One call per step, and each call resends the conversation. About $0.00045 with one tool; up to six calls per message. | Workflow |
| **Predictability** | Same steps every time. Only the wording varies. | Steps can change between runs of the same message, so cost and response time vary too. | Workflow |
| **Testing** | Each step is tested alone, and answers are compared with the 30-question golden dataset. | Tool choice, order and stopping need testing too, with repeated live runs. Our 10-message test passed 10/10, but each message ran only once. | Workflow |
| **Risk** | Claude cannot start an action. The main risk is a wrong answer, reduced by abstaining and by citations built in code. | Claude can start actions. Asking before creating a ticket is only a prompt rule, so a mistake or prompt injection could create an unwanted one. | Workflow |

An agent's real strength is **flexibility**: it handles mixed or unexpected requests without a new code path for each one.

## Why a fixed workflow

1. **The task is known in advance.** Employees ask policy questions, look up a policy owner or request a ticket. Three known paths do not need open-ended planning.
2. **Wrong answers matter.** Employees act on these answers, so every one should pass the same checks. `/ask` builds citations in code; the tool loop leaves them to Claude.
3. **Actions need a guarantee.** Code can require confirmation before a ticket is created. A prompt can only ask for it.

Cost supports the choice but does not decide it. At 1,720 questions a month, the difference is about $0.33 against $0.77.

## How to apply it

- Keep `/ask` as it is for policy questions.
- Add a routing step that sorts each message into policy, owner or ticket. Code then runs the matching path.
- Create a ticket only after code has recorded the user's confirmation.
- Accept the trade-off: a mixed request needs its own rule, or the user must ask in two messages.

**Reconsider an agent if** real requests often need several tools in an order we cannot predict, and confirmation is enforced in code.

## Limits of the evidence

Costs are averages from `logs/llm_usage.jsonl` with Haiku 5.5: 29 RAG calls (Day 11) and 12 one-tool messages (Day 15). The questions and prompts differed, so treat the gap as approximate. The routing step is a proposal and has not been built or tested; if it uses Claude, it adds a small cost per message.
