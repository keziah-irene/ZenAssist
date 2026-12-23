# ZenAssist – Model Selection Note

**For:** ZenAssist architecture review · **Date:** 2026-12-22 · **Status:** Provisional recommendation

**Evidence:** [temperature_results.md](temperature_results.md), [day6_experiments.md](day6_experiments.md), [model_comparison.md](model_comparison.md). All runs went through OpenRouter, with no policy context and a 500-token output cap. Every run used the same system prompt, which tells the model to say it doesn't know rather than guess.

## 1. Recommendation

**Use `CAPABLE_MODEL` (`anthropic/claude-sonnet-5.6`) as the provisional default.** In our comparison it gave equally safe answers with about 47% fewer output tokens, at similar latency.

**This is not evidence that it answers policy questions more accurately.** Neither model was given policy content, so accuracy wasn't measured. Confirm the choice once RAG is in place (section 5).

## 2. Faster vs. more capable model

Five ZenCorp questions, one run each, temperature 0:

| Metric | FAST_MODEL (`claude-haiku-5.5`) | CAPABLE_MODEL (`claude-sonnet-5.6`) |
|---|---|---|
| Requests succeeded | 5/5 | 5/5 |
| Correct / Invented / Declined | 0 / 0 / 5 | 0 / 0 / 5 |
| Average latency | 2.12 s | 2.03 s |
| Input tokens (total) | 333 | 333 |
| Output tokens (total) | 1,062 | 562 |
| Output tokens per answer | 106–348 | 70–204 |

## 3. Observations

- **Quality:** the two models performed the same. Both declined every question and neither invented a ZenCorp value. The capable model's answers were shorter and kept closer to the "briefly" instruction. The fast model added generic checklists and offers to help.
- **Latency:** no meaningful difference (2.03 s vs 2.12 s). Each question ran once, latency includes network time, and the fast model's longer answers probably cancelled out any speed advantage.
- **Tokens:** input was identical (same prompts). The capable model's output was 562 tokens vs 1,062 for the fast model. **We didn't record per-token prices, so cost isn't compared here.**
- **Temperature:** `claude-sonnet-5.5` was asked the annual-leave question 5 times at each temperature.
  - Temperature 0 still gave 5 differently worded answers (170–203 output tokens).
  - Temperature 0.7 gave 5 differently worded answers too, with one longer outlier (169–268 tokens).
  - All 10 answers meant the same thing: a polite decline.
  - So temperature 0 reduced variation but did not make the output identical.

## 4. Policy questions without context

The five questions had answers that can be checked in `data/policies/`, such as 18 days of annual leave, 14-character passwords and reporting a lost device to Information Security within 1 hour. Without the documents:

- **3 models, 15 answers:** 0 correct, 0 invented, 15 declined. The 3 models were `sonnet-5.5` (Day 6), `haiku-5.5` and `sonnet-5.6`.
- **Stolen laptop is the near miss.** All three models gave reasonable general advice ("report immediately", contact IT or security). None gave the actual policy: Information Security, within 1 hour. An employee following that advice could miss the deadline.

## 5. Why this points to RAG

- **We observed no invented answers.** The system prompt told the models to decline when unsure, and they did. We can't claim they would make things up without that instruction, because we didn't test it.
- **The gap we did observe:** a model that won't guess still can't answer. ZenCorp's policies aren't in its training data, so none of the 15 answers was useful.
- **A wrong guess would be worse than a refusal.** A plausible number, such as a typical leave allowance, would read as authoritative and could cause real harm. The stolen-laptop answer shows how even good general advice can differ from policy.
- **RAG addresses both problems.** It retrieves the relevant policy section, passes it as context and requires a citation (e.g. POL-HR-001 §1.1). That lets the model answer correctly and lets employees check the source.

**Next steps:**
1. Re-run the five questions with retrieved context and score accuracy and citations for both models.
2. Run a no-guardrail test to measure how often each model invents answers.
3. Repeat each question at least 5 times before drawing conclusions about latency.

## 6. Key concepts

- **Tokens:** the units models read and write, roughly word fragments. Input tokens cover the prompt and any context; output tokens cover the answer. Cost and latency grow with both. Our questions used 56–75 input tokens; answers used 70–378 output tokens.
- **Context window:** the most tokens a model can handle in one request, prompt plus answer. With RAG, retrieved policy sections take up part of the window, so retrieval should send only the relevant sections. Here, answers were also capped at 500 tokens with `max_tokens`; none reached the cap.
- **Temperature:** controls randomness. 0 gives the most consistent answers and suits policy Q&A; higher values add variety. As section 3 shows, 0 reduces variation but doesn't guarantee identical wording.
