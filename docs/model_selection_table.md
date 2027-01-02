# ZenAssist Model Selection

Which model each step uses today, with the cost and latency measured on Days 6, 9 and 16.

**Main finding:** every step in the app, including answer generation, uses the fast model, Haiku 5.5. All of them read one setting, `CLAUDE_MODEL`. Sonnet 5.6 is the capable model tested on Day 6, but no step in the app uses it, mainly because of [API access limits](#why-sonnet-is-not-used-api-access-limits).

## Model for each step

| Step | Model type | Model used today | Measured cost per message | Measured latency (median) | Evidence |
|---|---|---|---|---|---|
| Intent router | Fast | Haiku 5.5 | $0.00013 | 0.81 s | Day 16 |
| Answer generation (RAG) | Fast. Sonnet 5.6 is the capable option | Haiku 5.5 | $0.00019 | 1.27 s, including policy search | Day 16 |
| Owner lookup, after routing | Fast | Haiku 5.5, only if no policy ID is given | $0.00006 | 0.67 s | Day 16 |
| Ticket draft, after routing | Fast | Haiku 5.5 | $0.00009 | 0.94 s | Day 16 |
| Ticket confirmation, refusal, clarifying question | None | Code only | No model call | Not applicable | Code |
| Conversation chat and its summaries | Fast | Haiku 5.5 | Not measured on these days | Not measured on these days | None |

Costs are averages. A routed policy question costs the router plus the answer: $0.00015 + $0.00019 = $0.00034. The router figure is higher here because it is the average for policy questions only.

Outside the app, the faithfulness judge has its own setting, `CAPABLE_MODEL`. Its recorded results used `nvidia/nemotron-3-ultra-550b-a55b:free`, not Sonnet.

## Why Sonnet is not used: API access limits

No Claude API key was provided for this project, so every model call goes through OpenRouter. This is a practical disadvantage, separate from model quality:

- **Limits run out quickly.** The OpenRouter credit also ran out during Day 8 testing (see [model_selection_note.md](model_selection_note.md)).
- **Work is interrupted.** The developer had to create 3 to 4 OpenRouter keys and switch between them when a limit was reached.
- **Sonnet uses up credit faster.** Its price per token is 20 times Haiku's, so continued Sonnet testing was not practical.
- **Evidence is missing.** Sonnet was not compared with Haiku on routing or on answers that use policy text.

Switching keys is a workaround for development, not a solution for production. ZenAssist needs one approved key with enough credit for its expected use.

## Evidence

### Day 6: fast and capable models compared

Five questions, one run each, with no policy text. Source: [model_comparison.md](model_comparison.md).

| Measure | Haiku 5.5 (fast) | Sonnet 5.6 (capable) |
|---|---|---|
| Average latency | 2.12 s | 2.03 s |
| Input tokens, total | 333 | 333 |
| Output tokens, total | 1,062 | 562 |
| Cost recorded on Day 6 | Not recorded | Not recorded |
| Cost per question, calculated later | $0.00011 | $0.00126 |
| Questions answered correctly | 0 of 5, all declined | 0 of 5, all declined |

The calculated cost uses the Day 6 tokens and the prices recorded on Day 9. Sonnet cost about 11 times as much per question, and was not meaningfully faster or slower.

### Day 9: answer generation with Haiku

23 calls with policy text supplied by hand, before policy search was added. Sources: [day9_cost_estimate.csv](day9_cost_estimate.csv) for cost and tokens, and `logs/llm_usage.jsonl` (2026-12-23) for latency.

| Measure | Haiku 5.5 | Sonnet 5.6 |
|---|---|---|
| Average tokens per question | 977 input, 89 output | Not measured |
| Cost per question | $0.00014 | Not measured |
| Cost per month (1,720 questions) | $0.24 | Not measured |
| Latency, median | 1.06 s | Not measured |
| Latency, average | 1.19 s | Not measured |
| Latency, lowest to highest | 0.85 to 1.75 s | Not measured |

Prices per million tokens, checked 2026-12-23:

| Model | Input | Output |
|---|---|---|
| Haiku 5.5 | $0.10 | $0.50 |
| Sonnet 5.6 | $2.00 | $10.00 |

### Day 16: the router and each path with Haiku

15 messages, 3 runs each. Source: [day16_routing_results.md](day16_routing_results.md).

| Measure | Haiku 5.5 | Sonnet 5.6 |
|---|---|---|
| Messages routed correctly | 15 of 15 in each run (14 of 15 with the original labels) | Not measured |
| Router cost per message | $0.00013 | Not measured |
| Router cost per month (1,720 messages) | $0.23 | Not measured |
| Router latency, median | 0.81 s | Not measured |
| Router latency, average | 0.96 s | Not measured |
| Answer step cost, after routing | $0.00019 | Not measured |
| Answer step latency, median | 1.27 s | Not measured |

## Recommendation

- **Intent router: keep Haiku.** It met the target of 13 of 15 in every run, at low cost.
- **Answer generation: keep Haiku for now.** No measurement shows that Sonnet gives better answers from ZenCorp's policies, and its price per token is 20 times higher.
- **Get suitable API access:** a Claude API key, or one OpenRouter key with enough credit. This is needed before Sonnet can be tested properly.
- **Before choosing Sonnet for answers:** run both models on the same golden questions with retrieved policy text, and compare accuracy, citations, cost and latency.

Using a different model for each step needs a code change. `.env.example` lists `MODEL_ROUTER` and `MODEL_ANSWER` as planned, but no code reads them yet.

## Limits of the evidence

- **Known limit: Sonnet not tested with policy text.** Sonnet and Haiku were compared only on Day 6, without policy text.
- The three days used different prompts, questions and amounts of policy text, so do not compare latency between days.
- Day 6 had one run per question and no policy text. It does not show which model answers policy questions better.
- The Day 9 log is not committed, so its latency can only be checked on the machine that has the log.
- Costs use the full input price. Prompt caching can make the real cost lower.
