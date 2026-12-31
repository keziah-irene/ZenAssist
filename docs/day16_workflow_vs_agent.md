# Day 16: Fixed Workflow vs. Autonomous Agent

**Date:** 2026-12-31  
**Decision:** ZenAssist should use a **fixed workflow**, because its tasks are known in advance and code, not a prompt, must control answers and actions.

## The two approaches

- **Fixed workflow:** code decides the steps and their order. Claude only does the language work inside a step. The Day 16 router (`app/router.py`) works this way: classify the message, then run the one path for its intent.
- **Autonomous agent:** Claude decides which tools to call, in what order, and when to stop. The Day 15 tool loop (`app/tool_loop.py`) is a small, limited version: two tools and at most five tool rounds. It is not connected to `/ask`.

## Comparison

| | Fixed workflow | Autonomous agent | Better |
|---|---|---|---|
| **Cost** | Two Claude calls for most messages. About $0.00034 for a policy answer and $0.00018 for an owner lookup. | One call per step, and each call resends the conversation. About $0.00026 without a tool and $0.00045 with one; up to six calls per message. | Mixed: agent for policy answers, workflow for tool requests |
| **Predictability** | Same steps every time. Only the wording varies. | Steps can change between runs of the same message, so cost and response time vary too. | Workflow |
| **Testing** | Each path is tested alone. The router sent 15 of 15 test messages down the right path in 3 runs. | Tool choice, order and stopping need testing too. Our 10-message test passed 10/10, but each message ran only once. | Workflow |
| **Risk** | Claude cannot start an action. A ticket needs a yes that code checks. The main risk is a wrong path or a wrong answer. | Claude can start actions. Asking before creating a ticket is only a prompt rule, so a mistake or prompt injection could create an unwanted one. | Workflow |

An agent's real strength is **flexibility**: it handles mixed or unexpected requests without a new code path for each one.

## Why a fixed workflow

1. **The task is known in advance.** Employees ask policy questions, look up a policy owner or request a ticket. Three known paths do not need open-ended planning.
2. **Wrong answers matter.** Employees act on these answers, so every one should pass the same checks. The RAG path builds citations in code; the tool loop leaves them to Claude.
3. **Actions need a guarantee.** Code can require confirmation before a ticket is created. A prompt can only ask for it.

Cost does not decide it: at 1,720 messages a month, each average above comes to less than $1.

## What we accept

- **Extra time:** the routing step adds about 0.8 seconds to each message.
- **Less flexibility:** a message with two different requests gets a clarifying question, so the user must send them one at a time.

**Reconsider an agent if** real requests often need several tools in an order we cannot predict, and confirmation is enforced in code.

## Limits of the evidence

Costs are averages with Haiku 5.5. Workflow costs come from `docs/day16_routing_results.md`. Agent costs come from `logs/llm_usage.jsonl` for Day 15: 16 messages without a tool and 12 with one. The messages and prompts differed, so treat the gaps as approximate. The router is not connected to `/ask` yet.
