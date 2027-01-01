# Day 12 – Retrieval Variant Comparison

**Date:** 2026-12-28  
**Best variant:** Vector only  
**Questions:** the 15 hard questions in `eval/day12_hard_questions.json`

## Comparison

| Variant | hit@4 | Average latency |
|---|---|---|
| **Vector only** | 14/15 (93%) | 0.065 s |
| Hybrid (BM25 + vector) | 11/15 (73%) | 0.076 s |
| Hybrid + re-rank | 13/15 (87%) | 0.246 s |
| Query rewriting (+ vector) | 14/15 (93%) | 0.061 s |
| Metadata filtering (+ vector) | 14/15 (93%) | 0.063 s |

- **hit@4:** all expected chunks are in the top 4.
- **Average latency:** retrieval only, without Claude, over 75 timed searches per variant, with models already loaded.
- Query rewriting and metadata filtering are each added to vector search.

## More detail

| Variant | Expected chunks ranked first | Day 11 source in top 4 | Median latency |
|---|---|---|---|
| **Vector only** | 13 of 21 (61.9%) | 34 of 34 (100.0%) | 0.062 s |
| Hybrid (BM25 + vector) | 9 of 21 (42.9%) | 33 of 34 (97.1%) | 0.075 s |
| Hybrid + re-rank | 11 of 21 (52.4%) | 32 of 34 (94.1%) | 0.240 s |
| Query rewriting (+ vector) | 13 of 21 (61.9%) | 34 of 34 (100.0%) | 0.061 s |
| Metadata filtering (+ vector) | 13 of 21 (61.9%) | 34 of 34 (100.0%) | 0.063 s |

## Decision: Vector only

- No variant has a higher hit@4. Query rewriting and metadata filtering only equal it.
- It finds the source for every answerable Day 11 question; hybrid and re-ranking do not.
- Rewriting and filtering add word lists that must be maintained, with no gain in hit@4 or in chunks ranked first. Their latency difference is not a reason to switch.
- Rewriting fixes H14 but breaks H15, and its rules were written after the hard questions, so its score may be flattering.
- It is what `/ask` already uses, so no change is needed.

## Remaining failures

| Variant | ID | Expected chunk (rank) | Reason |
|---|---|---|---|
| **Vector only** | H14 | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | Three questions in one search. The onboarding clause is 5th, 0.007 below the 4th chunk; searched on its own, that part finds the clause first. |
| Hybrid (BM25 + vector) | H1 | POL-HR-001#2.1 (missed) | The right chunk shares no words with the question, so BM25 gives it nothing, and RRF moves chunks that match on ordinary words above it. It falls from 1st to 9th. |
| Hybrid (BM25 + vector) | H3 | POL-HR-003#2.1 (missed) | The right chunk shares no words with the question, so BM25 gives it nothing, and RRF moves chunks that match on ordinary words above it. It falls from 2nd to 13th. |
| Hybrid (BM25 + vector) | H11 | POL-FIN-001#2.1 (missed), POL-FIN-001#3.2 (1) | The right chunk shares no words with the question, so BM25 gives it nothing, and RRF moves chunks that match on ordinary words above it. The flight approval clause falls from 2nd to 5th. |
| Hybrid (BM25 + vector) | H14 | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | 'Supplier' and 'vendor' do not match in BM25, so the onboarding clause falls from 5th to 27th. |
| Hybrid + re-rank | H3 | POL-HR-003#2.1 (missed) | The right chunk is 13th in hybrid search, outside the 10 the re-ranker sees. |
| Hybrid + re-rank | H14 | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (3), POL-FIN-002#4.1 (missed) | The onboarding clause is 27th in hybrid search, outside the 10 the re-ranker sees. |
| Query rewriting (+ vector) | H15 | POL-IT-004#2.2 (1), POL-IT-003#2.2 (missed) | 'My own phone' becomes four device terms, and the sharing part shrinks to 'allowed share', so the sharing clause falls from 2nd to 8th. |
| Metadata filtering (+ vector) | H14 | POL-FIN-002#2.1 (1), POL-FIN-002#3.2 (2), POL-FIN-002#4.1 (missed) | No obvious category word, so no filter is applied and the result is the same as vector only. |

## Limits

- With 15 questions, one question changes hit@4 by about 7 points, so 14 and 13 are close.
- The questions and their expected chunks were written by AI and checked by Keziah Irene, 2027-01-01.
- Latency was measured on one computer with 57 chunks; it will differ elsewhere.
