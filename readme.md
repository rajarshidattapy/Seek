# Seek

This is a case study of blood vs rattle vs rust vs c++, on a file search app on windows, powered by EmbeddingGemma.


### File structure:

1) blood/ -> has the implementation of a local file search in [blood language](https://blood-lang.org/) by the [OpenCode team](https://github.com/anomalyco).
2) rattle/ -> has the implementation of a local file search in [rattle language](https://blood-lang.org/) by the [Anthropic team](claude.ai).
3) rust/   -> has the same implementation of it in rust.
4) cpp/    -> has the same implementation in c++, because I believe it will be faster in c++.

### Others:
- ai-service/ -> has the [EmbeddingGemma](https://huggingface.co/google/embeddinggemma-300m) 300m parameter model from [huggingface](huggingface.co).


### Blog about findings:

https://rajarshiwrites.hashnode.dev/what-happens-when-four-programming-languages-build-the-same-ai-powered-file-search-engine



### Results

Rust, C++ and Blood are done and return identical results. **Rattle is not implemented yet**: its compiler has to be
bootstrapped with 32 GiB of memory, which this machine does not have ([details](rattle/README.md)).

Medians in milliseconds, lower is better:

| | Rust | C++ | Blood |
|---|---:|---:|---:|
| **Linux (WSL2)**: scan 2,000 files | 19 | 32 | 17 |
| Embedding client, without the model | 467 | 450 | 596 |
| Similarity over 20,000 chunks | 6.0 | 6.5 | 5.0 |
| Whole search | 88 | 118 | 98 |
| **Windows (native)**: scan 2,000 files | 357 | 454 | 523 |
| Embedding client, without the model | 1,485 | 2,187 | 1,121 |
| Similarity over 20,000 chunks | 9.9 | 19.4 | 9.7 |
| Whole search | 126 | 331 | 137 |

- **C++ was not the fastest here.** In this table it leads only the embedding client on Linux, by a margin too small to count.
- With the real model the language hardly matters: a search takes about 135 ms, of which 8 ms is the program's
  side of the request.
- No language won everything, and the numbers are noisy. Read [the methodology](benchmarks/methodology.md) before
  quoting them. Full tables: [Linux](benchmarks/results/linux.md), [Windows](benchmarks/results/windows.md).

What came up while writing them:

- **C++** (MSVC, `/W4`) compiled a `string_view` into a buffer that was then changed, without a warning. Only a test
  caught it. Rust's borrow checker rejects that kind of mistake.
- **Blood** needed the least plumbing written by hand, since JSON, sockets and SIMD are in its library. Its
  `std.path.parent` only understands `/`, which broke Windows paths until the host-aware variant was used.
- **Rust** needed a hand-written JSON parser to stay free of dependencies, and otherwise worked first time.


### How it works

One Python service loads EmbeddingGemma once, and every program calls it over HTTP. Finding files, chunking, the index,
similarity and ranking are written separately in each language, following [one contract](docs/contract.md).

Start the service (Windows). The model is gated, so accept its licence on Hugging Face and run `hf auth login` first:

```powershell
uv venv --python 3.11 ai-service\.venv
uv pip install --python ai-service\.venv\Scripts\python.exe torch --index-url https://download.pytorch.org/whl/cu126
uv pip install --python ai-service\.venv\Scripts\python.exe -r ai-service\requirements.txt
.\ai-service\service.ps1 start    # or stop, status
```

`SEEK_DEVICE` picks `cpu` or `cuda`, and `AI_SERVICE_URL` tells the programs where the service is. On Linux, run
`python ai-service/server.py`.

Build and use a program. Blood needs Clang 16 or newer on `PATH`:

```powershell
cd rust; cargo build --release; cd ..
.\cpp\build.ps1
.\blood\build.ps1

.\rust\target\release\seek.exe index --root C:\some\folder
.\rust\target\release\seek.exe search --query "papers about transformer architectures" --top-k 10
```

Check and benchmark:

```sh
python benchmarks/check.py                # every program against the contract
python benchmarks/bench.py --build --ai   # Windows, with the service running

bash benchmarks/build-linux.sh            # in WSL2
python3 benchmarks/check.py && python3 benchmarks/bench.py --build
```
