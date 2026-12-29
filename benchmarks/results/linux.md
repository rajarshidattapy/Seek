# Results: Linux (WSL2)

12th Gen Intel(R) Core(TM) i5-12500H, 2026-12-29. Medians. Lower is better, except files per second. See [methodology.md](../methodology.md).

| | rust | cpp | blood |
|---|---:|---:|---:|
| Index: scan 2,000 files (ms) | 19.1 | 31.5 | 17.2 |
| Index: files per second (scan) | 104,495 | 63,500 | 116,578 |
| Index: embedding client + stub (ms) | 467 | 450 | 596 |
| Index: write (ms) | 27.7 | 30.2 | 56.2 |
| Index: total (ms) | 513 | 506 | 658 |
| Index: CPU time (ms) | 358 | 349 | 479 |
| Index: CPU use (% of one core) | 67 | 69 | 72 |
| Index: peak memory (MiB) | 37.8 | 48.3 | 36.9 |
| Search: load 20,000 chunks (ms) | 92.6 | 131.4 | 98.5 |
| Search: similarity p50 (ms) | 5.97 | 6.48 | 5.02 |
| Search: similarity p95 (ms) | 7.89 | 8.87 | 7.33 |
| Search: ranking p50 (ms) | 0.366 | 0.609 | 0.581 |
| Search: ranking p95 (ms) | 0.526 | 0.893 | 0.828 |
| Search: whole process p50 (ms) | 88.4 | 117.7 | 98.3 |
| Search: whole process p95 (ms) | 118.3 | 145.7 | 145.3 |
| Search: peak memory (MiB) | 155.6 | 157.2 | 157.8 |
| Startup, cold (ms) | 10.1 | 11.9 | 10.6 |
| Startup, warm (ms) | 0.9 | 1.5 | 0.9 |
| Executable (KiB) | 535 | 126 | 727 |
| Clean build (s) | 6.9 | 6.6 | 3.3 |

Toolchains: rust rustc 1.101.0 (4fe83d837 2026-12-22); cpp g++ (Ubuntu 13.3.0-6ubuntu2~24.04.2) 13.3.0; blood blood 0.0.26 (#9278c48e, store vintage #33f2e756).
