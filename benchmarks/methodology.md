# Methodology

## What is compared

`check.py` has to pass before numbers mean anything. It compares each program with an independent Python
model of [the contract](../docs/contract.md): the index files must be identical byte for byte, and the
results, errors and exit codes must match. `bench.py` also stops if two programs write different indexes or
disagree about a score.

Every program is a release build for the same CPU level, `x86-64-v3` (AVX2). That is Blood's default. Rust,
GCC and MSVC default to SSE2, so they are told to match it.

## What is measured

| Part | How |
|---|---|
| Indexing | 2,000 generated files, 5 rounds after an unmeasured one that fills the file cache |
| Similarity, ranking | `seek benchmark`, 100 searches of 20,000 chunks with 768 dimensions, 5 rounds |
| Whole search | 20 runs of `seek search` on that index, timed from outside |
| Startup | Printing the usage text. Cold means after dropping the Linux page cache |
| Memory | Peak working set on Windows, and maximum resident set from `/usr/bin/time` on Linux |
| Build | From nothing, without a compiler cache |
| Service, quality | The real model and `fixtures/`, only with `--ai` |

Programs run one at a time and take turns going first. Tables show medians.

**The model is kept out of the language numbers.** Those use a stub that answers at once with fixed vectors.
"Embedding client + stub" therefore covers writing and parsing JSON and local HTTP, plus the stub's own time,
which is the same for all. With the real model, client overhead is the request time minus the time the
service reports.

## Limits

- **Do not compare Windows with Linux.** File systems, compilers (MSVC and GCC) and antivirus scanning differ.
  Windows results are native programs, and Linux results ran under WSL2 on the same laptop.
- This is a laptop. Between two runs, Windows medians moved by up to half, and once by a factor of two (the
  C++ whole search). Treat small gaps as ties. GPU timings vary even more with its clock speed.
- Each program is one author's straightforward version, not the best its language can do. Rust and Blood bring
  tuned UTF-8 checks, and Blood brings a JSON reader that builds no tree. C++ has neither in its standard
  library, so its versions are simple hand-written ones. Rust's JSON parser is hand-written as well.
- Blood's similarity loop uses its SIMD type. Rust and C++ rely on the compiler to vectorise the same 8 lanes.
- The C++ version was revised once after a first measurement: its JSON values became a `std::variant`, and
  link detection stopped making extra system calls. The other two were not tuned.
- The retrieval fixtures are small and easy (25 files, 20 queries), so near-perfect scores say little about
  the model.
- Rattle is missing. See [its README](../rattle/README.md).
