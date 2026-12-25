# Day 10 – Chunk Statistics

**Date:** 2026-12-25  
**Source:** chunks read back from ChromaDB (`data/chroma`, collection `policy_chunks`) after running the ingestion pipeline  
**Embedding model:** `minishlab/potion-base-8M`  
**Chunking:** chunk size 500 characters, overlap ratio 0.15 (only used when a section is split)  
**Script:** `experiments/day10_chunk_statistics.py`

Lengths are characters of the stored chunk text. The context header added before embedding (policy title, doc_id, heading) is not stored and not counted.

## Statistics

| Measure | Value |
|---------|-------|
| Total chunks | 57 |
| Average length | 90.7 characters |
| Shortest | 41 characters (POL-IT-002#1.3) |
| Longest | 149 characters (POL-FIN-001#3.2) |

## Chunks per document

| doc_id | Chunks | Shortest | Longest |
|--------|--------|----------|---------|
| POL-FIN-001 | 5 | 53 | 149 |
| POL-FIN-002 | 5 | 56 | 99 |
| POL-HR-001 | 5 | 64 | 148 |
| POL-HR-002 | 3 | 54 | 83 |
| POL-HR-003 | 5 | 73 | 126 |
| POL-HR-004 | 5 | 77 | 110 |
| POL-HR-005 | 5 | 64 | 88 |
| POL-IT-001 | 5 | 72 | 145 |
| POL-IT-002 | 4 | 41 | 65 |
| POL-IT-003 | 5 | 55 | 91 |
| POL-IT-004 | 5 | 55 | 130 |
| POL-SEC-001 | 5 | 81 | 130 |

## Verification

| Check | Result | Detail |
|-------|--------|--------|
| Every chunk has doc_id, section, owner, version and category | PASS | 57 of 57 chunks have all 5 fields |
| No chunks have missing or blank metadata | PASS | 0 chunks with a missing or blank required field |
| Stored chunks match the pipeline's chunks | PASS | 57 stored, 57 generated; 0 extra, 0 missing, 0 with different text |
| No duplicate chunks in the store | PASS | 0 duplicate chunk IDs or doc_id/section/chunk_index combinations |
| Re-running ingestion creates no duplicates | PASS | run 2 added 0; store total 57 after run 1, 57 after run 2; stored IDs identical |

## Ingestion runs

| Run | Chunks generated | Added | Updated | Deleted | Total in store |
|-----|------------------|-------|---------|---------|----------------|
| 1 | 57 | 0 | 57 | 0 | 57 |
| 2 | 57 | 0 | 57 | 0 | 57 |
