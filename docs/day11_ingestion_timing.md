# Day 11 – Synchronous vs Asynchronous Ingestion

**Date:** 2026-12-26  
**Input:** 12 policy files, 57 chunks  
**Runs:** 10 of each, alternating order, after a warm-up; new store every run  
**Concurrency:** up to 8 files at once

Times are milliseconds: median (min-max). Speed-up is sync / async, so above 1 means async was faster. Loading the embedding model is not included.

| Scenario | Measured | Sync ms | Async ms | Speed-up |
|---|---|---|---|---|
| Local disk | File loading only | 12.1 (11.7-13.3) | 31.4 (30.6-32.3) | 0.39x |
| Local disk | Full ingestion | 311.0 (280.7-449.4) | 337.5 (323.1-424.7) | 0.92x |
| Simulated 50 ms delay per file | File loading only | 680.2 (677.9-704.7) | 131.6 (130.0-133.2) | 5.17x |
| Simulated 50 ms delay per file | Full ingestion | 1100.6 (1049.3-1172.3) | 551.9 (427.3-635.0) | 1.99x |

## Notes

- Both pipelines stored the same 57 chunks: IDs, text, metadata and embeddings were compared.
- Only file loading is concurrent. Embedding (one batch) and the ChromaDB write are the same in both.
- The delay is simulated, to show slow storage. It is not a measurement of a real network share.

## Every run (ms)

| Scenario | Measured | Version | Times |
|---|---|---|---|
| Local disk | File loading only | Sync | 12.3, 12.0, 11.7, 12.0, 12.0, 12.4, 11.9, 13.3, 12.3, 13.0 |
| Local disk | File loading only | Async | 31.2, 30.6, 32.2, 31.6, 31.9, 30.7, 31.1, 30.6, 32.3, 32.1 |
| Local disk | Full ingestion | Sync | 336.5, 321.9, 311.7, 310.2, 286.4, 449.4, 308.8, 310.2, 280.7, 312.8 |
| Local disk | Full ingestion | Async | 349.9, 335.5, 341.4, 330.3, 399.5, 424.7, 326.0, 339.6, 323.1, 326.6 |
| Simulated 50 ms delay per file | File loading only | Sync | 677.9, 678.9, 684.5, 680.1, 677.9, 679.7, 680.7, 680.2, 681.7, 704.7 |
| Simulated 50 ms delay per file | File loading only | Async | 131.8, 130.0, 132.4, 133.2, 130.0, 131.1, 131.3, 133.2, 132.0, 130.6 |
| Simulated 50 ms delay per file | Full ingestion | Sync | 1172.3, 1101.6, 1049.3, 1110.5, 1100.1, 1095.1, 1099.6, 1101.2, 1109.1, 1071.3 |
| Simulated 50 ms delay per file | Full ingestion | Async | 465.1, 552.8, 635.0, 613.9, 498.0, 547.0, 552.7, 557.4, 427.3, 551.2 |
