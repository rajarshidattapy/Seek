# SEEK — Four-Language File Search Case Study

You are building SEEK, a controlled case study comparing four programming languages by implementing the same local file search application.

## 1. Project objective

Build the same simple, functional local file search application in four languages:

1. Blood
2. Rattle
3. Rust
4. C++

All four implementations must have identical functionality and use the same AI embedding service.

The goal is to study and compare:
- Development experience.
- Implementation complexity.
- Runtime performance.
- Memory usage.
- File indexing performance.
- Search latency.
- Correctness.
- AI integration overhead.

Do not assume C++ is faster than Rust, Blood or Rattle. Measure it.

**Keep the implementation deliberately simple. This is a language comparison, not an attempt to build a commercial search product.**

## 2. Repository structure

Maintain this structure:

```text
seek/
│
├── blood/
│   └── Blood implementation
│
├── rattle/
│   └── Rattle implementation
│
├── rust/
│   └── Rust implementation
│
├── cpp/
│   └── C++ implementation
│
├── ai-service/
│   └── Shared EmbeddingGemma inference service
│
├── fixtures/
│   ├── corpus/
│   └── queries/
│
├── benchmarks/
│   ├── benchmark runner
│   ├── results/
│   └── methodology.md
│
├── README.md
└── .gitignore
```

Do not introduce unnecessary directories, abstractions, frameworks or infrastructure.

Each language directory must contain an independently implemented version of the same application.

## 3. Language requirements

### Blood

Official project: https://blood-lang.org/

Repository: https://github.com/anomalyco/blood

Use the Blood programming language.

Before writing code:
- Read Blood's AGENTS.md.
- Read its official language skill.
- Read its style and naming guidelines.
- Read the Windows development guide.
- Inspect available standard-library and package APIs.

Use native Blood capabilities wherever possible.

Do not write Rust code and do not wrap a Rust application.

### Rattle

Official project: https://rattle.org/language/

Repository: https://github.com/anthropics/rattle

Use the Rattle language and its own development tools and conventions.

Before implementing:
- Read its README.
- Read its language documentation.
- Inspect its skills directory.
- Inspect its examples and supported standard-library functionality.

Important platform constraint:

Rattle currently supports x86-64 Linux, not native Windows. Develop and execute this implementation under WSL2. Document this limitation honestly.

Do not pretend that Rattle produces a native Windows executable.

### Rust

Use stable Rust.

Prefer the standard library and minimal dependencies.

Implement filesystem traversal, content extraction, indexing, embedding-service communication, vector similarity and result ranking independently.

### C++

Use modern C++ (C++20 or newer).

Prefer the standard library and minimal dependencies.

Implement the same application independently.

Do not assume C++ is faster. The benchmark must establish whether it is.

## 4. Shared AI service

This is an important architectural requirement.

There must be exactly ONE shared EmbeddingGemma inference service.

Do not run a separate model instance for Blood, Rattle, Rust and C++.

Model:

https://huggingface.co/google/embeddinggemma-300m

Use the Sentence Transformers implementation initially.

Implement the service once under:

```text
ai-service/
```

Use Python with FastAPI and Sentence Transformers for this shared infrastructure.

The Python service is not part of the four-language performance comparison.

Responsibilities:

1. Load EmbeddingGemma 300M once.
2. Keep the model in memory.
3. Expose a local HTTP API.
4. Support batched document embeddings.
5. Support individual query embeddings.
6. Return normalized embedding vectors.
7. Expose a health endpoint.
8. Handle inference errors.
9. Support configurable CPU/GPU execution.

Use the model's documented query and document input formatting.

For retrieval, follow the model card's recommended query format:

`task: search result | query: {content}`

For documents:

`title: {title or none} | text: {content}`

Verify whether Sentence Transformers automatically applies these prompts before adding them manually. Never accidentally double-prefix inputs.

Default output dimensionality: 768.

### Service API

Provide:

`GET /health`

`POST /v1/embeddings`

The embedding request should support batches containing:

- ID
- Input type (query or document)
- Title (optional)
- Text

The response should contain:

- Original ID
- Embedding vector
- Embedding dimensions
- Model identifier

All four implementations must consume this exact API.

Configure the service URL through an environment variable:

`AI_SERVICE_URL`

Default local endpoint:

`http://127.0.0.1:8787`

Provide scripts and instructions to start, stop and check the service.

The AI service must be started once and shared by all four applications.

Never start a model instance from an individual language implementation.

## 5. File search functionality

All four implementations must support the same functionality.

Keep the application simple.

Required features:

1. Accept a directory path to index.
2. Recursively enumerate files.
3. Extract metadata.
4. Read supported text files.
5. Split document content into chunks.
6. Send document batches to the shared AI service.
7. Persist embeddings and metadata locally.
8. Accept a natural-language search query.
9. Generate a query embedding through the shared service.
10. Compare the query embedding against indexed document embeddings.
11. Rank results using cosine similarity.
12. Return matching file paths, names, excerpts and similarity scores.

Initial supported file types:

- TXT
- MD
- LOG
- JSON
- TOML
- YAML
- PY
- JS
- TS
- RS
- CPP
- H
- BLOOD
- RATTLE

Ignore binary files.

Set a configurable maximum file size.

Exclude obvious generated and dependency directories such as:
- .git
- node_modules
- target
- build
- dist
- .venv

Avoid following directory symlinks or junctions by default.

Keep indexing and search logic straightforward.

Do not implement complex incremental indexing, filesystem journals, a global launcher, plugins, a GUI or Windows Shell extensions in the first version.

## 6. Identical behavior across languages

This is critical.

All four applications must implement the same:
- CLI interface.
- File filtering rules.
- File size limits.
- Text extraction rules.
- Chunking strategy.
- Embedding service contract.
- Index format.
- Similarity calculation.
- Result ranking.
- Top-K behavior.
- Error handling expectations.

Use a common index schema and common test fixtures.

Each implementation must generate its own index. Do not let one implementation reuse another implementation's search results or indexing code.

Do not move file traversal, vector scoring or ranking into the shared AI service. Those are precisely the operations we want to compare between languages.

The AI service should only handle embedding generation.

## 7. CLI interface

Keep the CLI identical:

```bash
seek index --root <directory>

seek search --query "papers about transformer architectures" --top-k 10

seek status

seek benchmark
```

Each implementation should provide equivalent commands.

Output a machine-readable JSON mode for benchmarking.

The normal output can be human-readable.

## 8. Correctness and evaluation

Create a shared test corpus under:

`fixtures/corpus/`

Create a fixed set of natural-language queries under:

`fixtures/queries/`

Include:
- Exact filename searches.
- Conceptual searches.
- Programming-related searches.
- Research-paper searches.
- Searches where relevant documents contain synonyms rather than the query's exact words.

Use the same test corpus and queries for all four implementations.

Evaluate:
- Indexing correctness.
- Missing-file behavior.
- Duplicate results.
- Result paths.
- Embedding dimensionality.
- Cosine similarity correctness.
- Search result relevance.

Measure retrieval quality using Recall@K, Precision@K and MRR where appropriate.

Do not confuse model quality with programming-language performance.

## 9. Benchmarking

Create a shared benchmarking methodology.

Measure each implementation independently.

Metrics:

### Indexing
- Total indexing time.
- Files processed per second.
- Chunks generated.
- Total indexed files.
- Memory consumption.
- CPU utilization.

### Search
- Query processing time.
- Vector similarity computation time.
- Ranking time.
- End-to-end search latency.
- p50 and p95 latency.

### Runtime
- Cold startup.
- Warm startup.
- Peak RAM.
- Executable size.
- Build time.

### AI service
Measure embedding generation separately:
- Model loading time.
- Query embedding latency.
- Batch document embedding latency.
- Throughput.

Do not include shared AI model inference time in the programming-language-only benchmark without also reporting it separately.

Use the same model, model revision, quantization, hardware, corpus and service configuration.

Warm up the model consistently before benchmarking.

Run tests sequentially to avoid resource contention.

### Platform fairness

Because Rattle only supports x86-64 Linux, distinguish the platform results.

For the four-way language benchmark, use WSL2 with all four implementations running in the same Linux environment against the same corpus.

Additionally, test native Windows builds for Blood, Rust and C++.

Do not combine Rattle's Linux results with native Windows results and call them a direct apples-to-apples comparison.

Explain all platform differences in the benchmark report.

## 10. Engineering philosophy

- Simplicity over abstraction.
- Minimal dependencies.
- No unnecessary frameworks.
- No duplicated AI services.
- No premature optimization.
- No speculative performance claims.
- No complex agent architecture.
- No cloud dependencies.
- No uploading local files.
- No Rust wrappers around Blood or Rattle.
- No shared implementation of the language-specific search engine.

Each implementation must be understandable independently.

## 11. Documentation

Keep the root README aligned with this project description:

# Seek

This is a case study of blood vs rattle vs rust, on a file search app on windows, powered by EmbeddingGemma.

# File structure:

1) blood/ -> has the implementation of a local file search in Blood language by the OpenCode team.
2) rattle/ -> has the implementation of a local file search in Rattle language by the Anthropic team.
3) rust/ -> has the same implementation in Rust.
4) cpp/ -> has the same implementation in C++, because I believe it will be faster in C++.

P.S. Focus on simple implementation, single AI service shared by all of them.

Add a concise technical section describing the shared AI service, language implementations, platform limitations and how to execute the benchmarks.

Do not overengineer the README.

## 12. Execution order

Work in this sequence:

1. Inspect the repository and language toolchains.
2. Verify Blood's Windows and Linux support.
3. Verify Rattle's WSL2/Linux setup.
4. Implement the shared AI service.
5. Define the shared index format and CLI contract.
6. Implement the Rust version as the initial behavioral reference.
7. Implement the C++ version.
8. Implement the Blood version.
9. Implement the Rattle version.
10. Run the common correctness tests.
11. Run the benchmark suite.
12. Publish the measured results and limitations.

Do not write all four implementations simultaneously without first validating the common API.

At every stage, ensure the same observable behavior across implementations.

Start by inspecting the toolchains and repository. Report actual blockers before inventing workarounds. Then implement a minimal end-to-end vertical slice and expand it.