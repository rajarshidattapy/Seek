# Results: Windows

12th Gen Intel(R) Core(TM) i5-12500H, 2026-12-29. Medians. Lower is better, except files per second. See [methodology.md](../methodology.md).

| | rust | cpp | blood |
|---|---:|---:|---:|
| Index: scan 2,000 files (ms) | 357.2 | 454.1 | 523.4 |
| Index: files per second (scan) | 5,599 | 4,404 | 3,821 |
| Index: embedding client + stub (ms) | 1,485 | 2,187 | 1,121 |
| Index: write (ms) | 29.8 | 34.3 | 59.3 |
| Index: total (ms) | 1,881 | 2,693 | 1,721 |
| Index: CPU time (ms) | 1,312 | 2,062 | 1,422 |
| Index: CPU use (% of one core) | 70 | 73 | 83 |
| Index: peak memory (MiB) | 40.1 | 42.9 | 49.4 |
| Search: load 20,000 chunks (ms) | 119.8 | 340.6 | 133.5 |
| Search: similarity p50 (ms) | 9.86 | 19.36 | 9.71 |
| Search: similarity p95 (ms) | 13.22 | 27.75 | 12.39 |
| Search: ranking p50 (ms) | 0.526 | 0.844 | 1.115 |
| Search: ranking p95 (ms) | 0.813 | 1.296 | 1.538 |
| Search: whole process p50 (ms) | 125.7 | 331.2 | 136.5 |
| Search: whole process p95 (ms) | 172.5 | 377.3 | 154.9 |
| Search: peak memory (MiB) | 158.7 | 159.4 | 162.2 |
| Startup, warm (ms) | 13.1 | 13.2 | 13.9 |
| Executable (KiB) | 309 | 509 | 800 |
| Clean build (s) | 14.3 | 17.6 | 7.3 |
| Real model: index the fixtures (ms) | 1,063 | 1,077 | 1,079 |
| Real model: of which client overhead (ms) | 28.6 | 49.4 | 29.2 |
| Real model: search p50 (ms) | 134.7 | 133.7 | 135.7 |
| Real model: of which client overhead (ms) | 7.6 | 8.1 | 8.8 |

Toolchains: rust rustc 1.101.0 (4fe83d837 2026-12-22); cpp MSVC 14.44.35207; blood blood 0.0.26 (#2be6ca2d, store vintage #33f2e756).

## Embedding service

google/embeddinggemma-300m at revision `57c266a740f5`, float32 on cuda.

| | |
|---|---:|
| Model load | 10.3 s |
| Query, p50 / p95 | 128.6 / 171.4 ms |
| Batch of 32 documents, p50 | 3022 ms |
| Throughput | 11 documents/s |

## Retrieval quality

This measures the model and the fixtures, not the languages: every implementation returns the same ranking.

| Queries | MRR | Recall@1 | Recall@3 | Recall@5 | Precision@1 | Precision@3 |
|---|---:|---:|---:|---:|---:|---:|
| filename | 1.00 | 0.88 | 1.00 | 1.00 | 1.00 | 0.42 |
| concept | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.33 |
| programming | 1.00 | 0.88 | 1.00 | 1.00 | 1.00 | 0.42 |
| paper | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.33 |
| synonym | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.33 |
| all | 1.00 | 0.95 | 1.00 | 1.00 | 1.00 | 0.37 |
