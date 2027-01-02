# Prompt Caching and Batch Processing in ZenAssist

**Date:** 2027-01-02. This is an evaluation only. No code was changed and no model calls were made for it.

## Summary

| | Useful | Not useful |
|---|---|---|
| **Prompt caching** | Intent router, conversation tool loop, fixed rules for RAG answers | Policy chunks and questions, rare or very short prompts, steps without a model call, the free judge model |
| **Batch processing** | Offline evaluations, mainly the Sonnet and Haiku comparison | Anything an employee is waiting for, tool loops, latency tests, ingestion |

- **Caching today:** only the RAG answer step asks for it. The router and the tool loop do not.
- **Batch today:** not used.
- **Expected saving:** small in money, because Haiku is cheap. All logged model calls so far cost about $0.21. The main benefit is making limited OpenRouter credit last longer, especially for Sonnet tests.

## How each one works

| | Prompt caching | Batch processing |
|---|---|---|
| What it does | Reuses the unchanged start of a prompt | Runs many requests later, at half price |
| Price for Haiku 5.5 | Reading costs 0.1x the input price. Writing costs 1.25x (5 minutes) or 2x (1 hour) | 0.5x for input and output |
| Main limit | The repeated part must be at least 512 tokens for Haiku 5.5 and Sonnet 5.6. Shorter prompts are not cached, and no error is shown | Can take up to 24 hours |
| Works through OpenRouter | Yes | Yes. Both models have a `:batch` version |

Caching only pays back if the prompt is reused before it expires. With the 5-minute cache, more than about 22% of calls must find it. With the 1-hour cache, more than about 53%.

## Where prompt caching is useful

| Step | Cached today? | Decision | Reasoning |
|---|---|---|---|
| **Intent router** (`app/intent_classifier.py`) | No | **Add it** | Runs for most messages with the same rules each time. Its calls used about 1,050 to 1,150 input tokens, nearly all of them fixed rules, so it is well above 512 |
| **Conversation tool loop** (`app/tool_loop.py`) | No | **Add it** for the tools and rules | Each message can need several calls within seconds, and every call resends the same tools, rules and history |
| **RAG answer rules** (`app/rag_answer.py`) | Requested | **Keep it, but check that it works** | The rules are the same on every call. On Day 9, 901 tokens were cached. The prompt was replaced on Day 11 with a shorter one, estimated at about 600 tokens. That is close to the 512 minimum, and caching has not been confirmed since |

**A possible improvement for RAG answers:** the fixed rules and examples in `prompts/answer_v3.txt` are sent in the user message, after the cached part. Moving them into the system prompt would make the cached part clearly longer than 512 tokens. This changes the prompt, so the answer evaluations must be run again.

**Limit in long conversations:** after 6 turns, older turns are summarised again on each new message. That changes the start of the history, so the cached history is lost each time. The tools and rules come first and stay cached.

## Where prompt caching is not useful

| Step | Reasoning |
|---|---|
| **Policy chunks and questions** | They change with every question, so there is nothing to reuse |
| **Policy matching and ticket drafts** | They run only for some messages. Their whole prompts are about 550 to 650 tokens, so the fixed part is close to or below 512 |
| **Conversation summaries** | They run only in long chats, and most of the prompt is new text |
| **Ticket confirmation, refusals, clarifying questions, owner lookup tool, MCP server** | They make no model call |
| **Ingestion** | Embeddings are made by a local model, not by Claude |
| **Faithfulness judge, as used now** | The recorded judge is a free model, so there is no cost to reduce. With a paid Claude judge, caching could help if the fixed rules were moved to the system prompt |

## Where batch processing is useful

| Work | Decision | Reasoning |
|---|---|---|
| **Sonnet and Haiku comparison on the 30 golden questions** | **Best use** | Nobody is waiting, and Sonnet costs 20 times more per token than Haiku. Known limit: Sonnet not tested with policy text; half price makes that test easier to afford |
| **Faithfulness judging with a paid Claude model** | **Useful** | One independent request per answer. The only logged Sonnet judge call cost $0.0106, so 30 answers would cost about $0.32, or about $0.16 in a batch |
| **Answer and prompt evaluations** (`eval/`) | **Useful for larger runs** | The questions are independent. The saving is very small with Haiku, so it is not worth new code for small runs |
| **Intent classification accuracy** | **Useful for larger runs** | Each message is classified on its own. The same test cannot measure latency in a batch |

## Where batch processing is not useful

| Work | Reasoning |
|---|---|
| **`/ask` and `/ask/stream`** | The employee is waiting. Answers took about 1.3 seconds on Day 16, but a batch can take up to 24 hours |
| **Intent router and ticket drafts** | The next step cannot start until the result arrives |
| **Conversation tool loop** | Each call depends on the previous tool result, and the employee is waiting |
| **Conversation summaries** | The summary is needed before the next reply |
| **Latency tests** | Batch timing says nothing about live response time |
| **Ingestion, ticket confirmation, MCP server** | They make no Claude calls |
| **Free models** | They already cost nothing |
| **Anything containing real employee messages** | OpenRouter keeps batch requests and results for 30 days unless they are deleted. Use synthetic data only |

## Possible saving from caching the router

| Case | Saving per month (1,720 messages) |
|---|---|
| Every call finds the cache | About $0.16, which is the maximum |
| Real use | Lower, and not measured |

The maximum uses 1,050 tokens per message at the Haiku input price, with a 90% discount.

Traffic decides how much is really saved. If the 400 weekly questions were spread evenly over a 40-hour week (an assumption), there would be one every 6 minutes. That is just longer than the 5-minute cache, so the 1-hour cache would suit the router better. The tool loop can use the 5-minute cache, because its calls are seconds apart.

## Recommended order

1. **Record cache use.** Add cache read and write tokens to `logs/llm_usage.jsonl`. Today they appear only in debug messages, and the cost log charges cached tokens at the full price.
2. **Check the RAG answer step.** Send the same question twice. The second call should report cached tokens.
3. **Add caching to the router and the tool loop,** then compare cost and latency before and after.
4. **Use a batch for the Sonnet comparison,** when there is enough credit.

Do not build batch support for the live app.

## Evidence and limits

**From the project**
- Token counts and costs: `logs/llm_usage.jsonl`, which is not committed.
- Caching on Day 9: a live check wrote 901 tokens, then read 901 (full review log, `git show 5e0bf6d:ai_usage_review_log.md`).
- Latency: [day16_routing_results.md](day16_routing_results.md).
- The size of the RAG answer rules is an estimate based on text length. Only a live call can confirm it.
- The effect of caching on latency was not measured.

**From provider documentation, checked 2027-01-02**
- [Claude prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [Claude batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- [OpenRouter prompt caching](https://openrouter.ai/docs/features/prompt-caching)
- [OpenRouter Batch API](https://openrouter.ai/docs/guides/features/batch-api.md)
- [OpenRouter models API](https://openrouter.ai/api/v1/models), for the `:batch` versions and prices
