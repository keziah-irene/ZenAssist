# Day 12 – Decision Note: Retriever for ZenAssist

**Date:** 2026-12-28  
**Decision:** keep **vector only** as the default retriever. The other variants stay available through the `RETRIEVER` setting.

## Comparison

15 hard questions, top 4 chunks. Full results: `docs/day12_comparison.md`.

| Variant | `RETRIEVER` | hit@4 | Average latency |
|---|---|---|---|
| **Vector only** | `vector` (default) | 14/15 (93%) | 0.065 s |
| Hybrid (BM25 + vector) | `hybrid` | 11/15 (73%) | 0.076 s |
| Hybrid + re-rank | `rerank` | 13/15 (87%) | 0.246 s |
| Query rewriting (+ vector) | `rewrite` | 14/15 (93%) | 0.061 s |
| Metadata filtering (+ vector) | `filter` | 14/15 (93%) | 0.063 s |

A question is a hit only if all its expected chunks are in the top 4. Latency covers retrieval only, without Claude.

## Why vector only

- No variant has a higher hit@4. Rewriting and filtering equal it but add word lists to maintain.
- It finds the source for all 34 answerable Day 11 questions. Hybrid finds 33 and re-ranking 32.
- Hybrid is worse because employees often use different words from the policies, and BM25 only matches exact words.
- Re-ranking recovers part of that loss but takes almost four times as long as vector only.

The latency differences between vector, rewriting and filtering are too small to matter.

## Remaining failure

**H14** (buying from a new supplier) asks three things in one search. The vendor onboarding clause, `POL-FIN-002#4.1`, comes 5th, 0.007 below the 4th chunk. Searched on its own, that part finds the clause first.

## How to switch

Set `RETRIEVER` in the environment or `.env` and restart the app. An unknown value stops the app at startup. `rerank` downloads a 91 MB model on first use.

## Limits

- One question is worth about 7 points, so 14 and 13 are close.
- The questions and their expected chunks were written by AI and checked by Keziah Irene, 2027-01-01. The rewriting rules were also written by AI and still need a human check.
- Only retrieval was compared; the variants' final answers from Claude were not.

## When to decide again

- After adding many policies: filtering and hybrid search may help more in a larger collection.
- After collecting questions from real employees.
- After trying to split multi-part questions, which targets H14.
