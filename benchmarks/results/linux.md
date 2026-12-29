# Results: Linux (WSL2)

12th Gen Intel(R) Core(TM) i5-12500H, 2026-12-29. Medians. Lower is better, except files per second. See [methodology.md](../methodology.md).

| | rust | cpp | blood |
|---|---:|---:|---:|
| Index: scan 2,000 files (ms) | 21.5 | 31.1 | 18.5 |
| Index: files per second (scan) | 93,131 | 64,301 | 108,312 |
| Index: embedding client + stub (ms) | 474 | 470 | 558 |
| Index: write (ms) | 34.5 | 39.1 | 52.6 |
| Index: total (ms) | 520 | 542 | 621 |
| Index: CPU time (ms) | 344 | 373 | 447 |
| Index: CPU use (% of one core) | 66 | 71 | 71 |
| Index: peak memory (MiB) | 313.7 | 320.0 | 326.1 |
| Search: load 20,000 chunks (ms) | 75.5 | 116.6 | 90.1 |
| Search: similarity p50 (ms) | 5.74 | 5.62 | 5.15 |
| Search: similarity p95 (ms) | 8.05 | 7.44 | 6.93 |
| Search: ranking p50 (ms) | 0.361 | 0.603 | 0.601 |
| Search: ranking p95 (ms) | 0.606 | 0.796 | 0.963 |
| Search: whole process p50 (ms) | 86.4 | 116.8 | 94.5 |
| Search: whole process p95 (ms) | 107.4 | 143.4 | 109.8 |
| Search: peak memory (MiB) | 369.0 | 369.0 | 369.0 |
| Startup, cold (ms) | 5.6 | 8.6 | 6.7 |
| Startup, warm (ms) | 0.7 | 1.1 | 0.6 |
| Executable (KiB) | 535 | 126 | 727 |
| Clean build (s) | 7.0 | 8.4 | 3.7 |

Toolchains: rust rustc 1.101.0 (4fe83d837 2026-12-22); cpp g++ (Ubuntu 13.3.0-6ubuntu2~24.04.2) 13.3.0; blood blood 0.0.26 (#9278c48e, store vintage #33f2e756).
