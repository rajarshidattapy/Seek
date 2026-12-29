# Seek contract

Every implementation follows this document exactly. Given the same corpus and the same
embeddings, all of them must write **byte-identical index files** and return identical results.

## CLI

```text
seek index --root <dir> [--index <file>] [--max-file-size <bytes>] [--json]
seek search --query <text> [--top-k <n>] [--index <file>] [--json]
seek status [--index <file>] [--json]
seek benchmark [--iterations <n>] [--top-k <n>] [--index <file>] [--json]
```

| Setting | Default |
|---|---|
| `--index` | `.seek/<implementation>.idx` in the working directory (parent is created) |
| `--max-file-size` | `1048576` |
| `--top-k` | `10` (must be at least 1) |
| `--iterations` | `200` (must be at least 1) |
| `AI_SERVICE_URL` | `http://127.0.0.1:8787` (only `http://host[:port]`) |

`<implementation>` is `blood`, `rattle`, `rust` or `cpp`.

Exit codes: `0` success, `1` runtime failure, `2` usage error. Errors go to stderr as `seek: <message>`.
`index` writes the index only after every embedding succeeded, so a failure leaves the old one intact.
`--query` that is empty or only whitespace is a usage error.

## File selection

1. Walk `--root` recursively. Never follow symlinks or junctions, for files or directories.
2. Do not enter directories named `.git`, `node_modules`, `target`, `build`, `dist`, `.venv`,
   `__pycache__` or `.seek` (exact, case-sensitive).
3. Candidates have one of these extensions (ASCII case-insensitive):
   `txt md log json toml yaml yml py js ts rs cpp h blood rattle`. The extension is what follows the
   last `.` of the name, and a name whose only `.` is its first character has none.
4. A candidate is **skipped** (counted in `files_skipped`) if it is larger than the size limit, cannot be
   read, contains a NUL byte, is not valid UTF-8, or yields no chunks. Other files are not counted.
5. Paths are relative to the root and use `/`. Files are processed in ascending byte order of that path.

## Text and chunks

1. Drop a leading UTF-8 BOM, then replace every `\r\n` with `\n`.
2. Split into lines, each keeping its `\n`. Lines are numbered from 1.
3. Pack lines greedily into chunks of at most **1200 bytes**:
   - If a line is longer than 1200 bytes, flush the current chunk, then cut the line into pieces, each
     the longest prefix of at most 1200 bytes that ends on a UTF-8 boundary. Each piece is its own chunk.
   - Otherwise, if adding the line would exceed 1200 bytes, flush first. Then add it.
4. Trim ASCII whitespace (space, `\t`, `\n`, `\r`, `\v`, `\f`) from both ends of each chunk and drop it
   if empty. A chunk's line is the number of its first line before trimming.

## Embedding service

`POST {AI_SERVICE_URL}/v1/embeddings`, HTTP/1.1, one connection per request with `Connection: close`.

```json
{"inputs":[{"id":"0","type":"document","title":"src/main.rs","text":"..."}]}
```

```json
{"model":"google/embeddinggemma-300m","dimensions":768,"processing_ms":12.3,
 "data":[{"id":"0","embedding":[0.01],"dimensions":768,"model":"google/embeddinggemma-300m"}]}
```

- Documents are sent in chunk order in batches of **32**. `id` is the global chunk number, `title` the
  relative path. A query is one input with `id` `"q"`, `type` `"query"` and no title.
- Clients send raw text. **The service adds the model's prompts.**
- Clients check the status, item count, ids and dimensions, and fail on any mismatch.
- Numbers are parsed as 64-bit floats, then narrowed to 32-bit.

`GET /health` returns `200` and `{"status":"ok",...}` once the model is loaded.

## Index file

Little-endian, no padding. `str` is a `u32` byte length followed by UTF-8.

```text
8 bytes   "SEEKIDX1"
u32       dimensions
str       model
u32       file count,  then per file:  str path, u64 size in bytes
u32       chunk count, then per chunk: u32 file number, u32 line, str text
f32[]     chunk count * dimensions values, in chunk order
```

Zero chunks is a valid index with dimensions `0` and an empty model. A reader must reject a bad magic,
truncated data and trailing bytes.

## Search

1. **Similarity.** For each chunk, cosine similarity `dot / (sqrt(qq) * sqrt(cc))`, or `0` if either norm
   is 0. All sums are `f32` in 8 independent lanes (`lane[i % 8] += a[i] * b[i]`, no fused
   multiply-add), then added in lane order starting from `0`. Lanes let compilers vectorise without
   changing the result.
   `qq` is computed once; `cc` for every chunk.
2. **Ranking.** Keep each file's best chunk (earliest on ties). Sort by score descending, then by path
   ascending in byte order. Return the first `top-k`.
3. **Excerpt.** The chunk text with every run of ASCII whitespace replaced by one space, cut to the
   longest prefix of at most 200 bytes that ends on a UTF-8 boundary.

## JSON output

One object on stdout. Times are milliseconds. Scores have 6 decimals.

```text
index      {"implementation","index","model","dimensions","files_indexed","files_skipped","chunks",
            "timing_ms":{"scan","embed","service","write","total"}}
search     {"implementation","query","results":[{"rank","path","name","score","line","excerpt"}],
            "timing_ms":{"load","embed","service","similarity","ranking","total"}}
status     {"implementation","index","index_exists","index_bytes","model","dimensions","files","chunks",
            "service_ok"}
benchmark  {"implementation","iterations","files","chunks","dimensions","load_ms",
            "similarity_ms":{"p50","p95"},"ranking_ms":{"p50","p95"},"checksum"}
```

- `scan` covers walking, reading and chunking. `embed` covers requests end to end; `service` is the sum of
  the service's own `processing_ms`, so `embed - service` is the client's cost.
- `status` with no index reports `index_exists: false` and zeros, and exits `0`.
- `benchmark` never calls the service. Iteration `i` uses the vector of chunk `i % chunks` as its query,
  timing similarity and ranking separately. Percentiles are nearest-rank. `checksum` is the sum, as
  `f64` with 6 decimals, of every iteration's top score.
