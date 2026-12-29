*An experiment with Blood, Rattle, Rust, C++ and Google's EmbeddingGemma 300M.*

I've been spending quite some time thinking about a problem with AI-generated code.

![](https://cdn.hashnode.com/uploads/covers/65d5c4427fe2b12c6d9751a5/595854a3-362e-4f2d-90fc-c1ec2b8dbbc2.png align="center")

We have reached a point where getting an AI to write an application is becoming increasingly easy. Give an LLM a reasonably detailed prompt, and it can generate hundreds or even thousands of lines of code. It can set up databases, write APIs, build interfaces and connect different services.

But there is something that bothers me.

How do I know that the code it wrote actually does what I asked it to do?

Not whether it compiles. Not whether the tests pass. Not whether another LLM looks at the implementation and says it is correct.

I mean, how do I establish that the implementation satisfies the original requirement?

An LLM is probabilistic. The same instruction can produce different implementations, and even when the generated code looks convincing, it can contain subtle logical errors. More importantly, the tests generated alongside that code can inherit the same misunderstanding of the original requirement.

This got me interested in formal verification and, eventually, in programming languages that treat correctness as something more fundamental.

That is where I came across Blood and Rattle.

## Why Blood and Rattle caught my attention

As I opened X, the first thing I see are people converting every old tool to Blood.

[Blood](https://blood-lang.org/) is a programming language developed by the [OpenCode team](https://github.com/anomalyco/blood).

What caught my attention was its focus on correctness. It brings together compile-time ownership checking, explicit effects, property-based testing and model checking through its [`verify` library](https://github.com/anomalyco/blood/tree/dev/pkg/verify).

This becomes particularly interesting when AI is writing code. Imagine asking an AI to build a file search function that only searches inside a particular directory. The code compiles and the tests pass, but a path-handling bug allows it to access files outside that directory. The implementation works, but it violates the original requirement.

This is the problem I want to explore: **how do we verify that the code an AI generates actually satisfies the requirements we gave it?**

Another language exploring this problem is [Rattle](https://github.com/anthropics/rattle), developed by Anthropic. Rattle takes a much deeper approach to formal verification through dependent types, `requires` and `ensures` contracts, and a verified compiler backend. It aims to carry correctness guarantees all the way from program specifications to executable machine code.

In terms of formal verification, Rattle is currently much more ambitious than Blood. Blood, however, offers a broader, more integrated general-purpose development experience, with native UI, SQL, HTTP, structured concurrency and incremental tooling.

Both are experimental. Blood is early pre-alpha, while Rattle is a research preview that is no longer maintained. Neither should be treated as production-ready.

What interests me is how differently these two projects approach the same fundamental question: **can we make software correctness something the language helps establish, rather than something developers have to hope for?**

[Blood GitHub](https://github.com/anomalyco/blood) · [Rattle GitHub](https://github.com/anthropics/rattle)

## There is another reason I'm interested in this space

Correctness is one side of trustworthy software. Security is the other.

I've also been following the transition towards post-quantum cryptography.

A lot of the internet's existing cryptographic infrastructure relies on mathematical assumptions that could become vulnerable to sufficiently powerful quantum computers. This is why the industry is already moving towards post-quantum cryptographic standards.

The [NIST post-quantum cryptography standards](https://csrc.nist.gov/projects/post-quantum-cryptography) introduce algorithms such as [ML-KEM](https://csrc.nist.gov/pubs/fips/203/final) for key establishment and [ML-DSA](https://csrc.nist.gov/pubs/fips/204/final) for digital signatures.

HTTPS isn't disappearing. Its underlying cryptographic mechanisms are evolving, including the transition towards post-quantum and hybrid key establishment in TLS.

What I find interesting is the broader direction. We are moving towards a world where both software correctness and cryptographic security need to be considered much earlier in the development process.

Blood's own repository is quite explicit that its cryptography and TLS implementations are not audited and should not be used in production. I don't see Blood as a post-quantum solution. Rather, I see secure systems programming and verifiable software as two areas worth exploring together.

References: [NIST PQC](https://csrc.nist.gov/projects/post-quantum-cryptography) · [TLS 1.3 specification](https://www.rfc-editor.org/rfc/rfc8446)

## My little venture into formal verification

This interest eventually led me to build [Vericode SDK](https://github.com/rajarshidattapy/vericode-sdk), a small SDK that takes LLM-generated code through differential testing, fuzzing and SMT-based formal verification before execution. The idea is to generate multiple implementations for the same requirement, compare their behaviour, find counterexamples and then check the selected implementation against a formal specification using Z3.

![](https://cdn.hashnode.com/uploads/covers/65d5c4427fe2b12c6d9751a5/1d5c1be7-90d7-4fc9-8928-3cfe00b7ef74.png align="center")

I also started exploring something a little more ambitious in the [adaptive-language prototype](https://github.com/rajarshidattapy/vericode-sdk/tree/adaptive-language-prototype). The idea is to build a programming language that adapts to how developers express intent, learns from recurring syntax mistakes and proposes improvements to its grammar. The interesting constraint is that syntax should be allowed to evolve, but program semantics must remain fixed. Grammar changes require approval and regression checks, and execution is gated on verification. It is still an early prototype, but the longer-term idea of a self-improving language with stable semantics is something I want to explore further.

![](https://cdn.hashnode.com/uploads/covers/65d5c4427fe2b12c6d9751a5/9fee2d5c-ef79-40fa-a6c6-2b1c1fa90595.png align="center")

#### Apart from that I also contributed to

## So, what am I building now?

I wanted a practical experiment that could bring these interests together without turning into another unnecessarily complicated project.

I settled on a local file-search application for Windows, powered by Google's [EmbeddingGemma 300M](https://huggingface.co/google/embeddinggemma-300m).

The application is called **SEEK**.

Github: <https://github.com/rajarshidattapy/Seek>

The idea is simple. Instead of searching for a file using only its name, I want to search using what I remember about its contents.

For example, imagine typing:

*"Find that paper where I was experimenting with Physarum-inspired pose estimation."*

The application should be able to retrieve the relevant document even if its filename doesn't contain those exact words.

That's where EmbeddingGemma comes in.

[EmbeddingGemma 300M](https://huggingface.co/google/embeddinggemma-300m) is Google's lightweight text embedding model with approximately 300 million parameters. It converts text into numerical vector representations that can be compared for semantic similarity.

![](https://cdn.hashnode.com/uploads/covers/65d5c4427fe2b12c6d9751a5/bb92d917-ed16-44b3-9674-8bdb0b645c8d.png align="center")

The model supports a default embedding dimension of 768, with smaller dimensions available through Matryoshka Representation Learning.

For this experiment, the model will run as a separate local inference service. All four implementations will communicate with the same service over HTTP.

I deliberately want only one AI service shared across all the implementations. I don't want differences in model loading, inference frameworks or hardware configuration to distort the comparison.

The language implementations will handle filesystem traversal, document processing, chunking, indexing, vector storage, similarity calculations and ranking independently.

The embedding service will only generate embeddings.

[EmbeddingGemma model card](https://huggingface.co/google/embeddinggemma-300m) · [Sentence Transformers](https://sbert.net/)

## Four languages. One application.

This is the part I'm most excited about.

I'm going to implement the same local file-search application independently in four languages.

**Blood**

The implementation in [Blood](https://blood-lang.org/), developed by the OpenCode team. I want to explore its ownership model, effects, verification facilities and how comfortable it is for building an actual desktop and systems application.

**Rattle**

- **does the same stuff as Blood, but less hyped.**

The implementation in [Rattle](https://rattle.org/language/), developed by Anthropic. Rattle is a Rust-like, dependently typed language designed around strong correctness guarantees, including the possibility of reasoning about programs down to their executable behaviour.

One important limitation is that Rattle is currently a research preview, is not maintained and is not security-audited. Its current platform support also means this implementation will need to run under Linux through WSL2 rather than as a native Windows executable.

**Rust**

The implementation in [Rust](https://www.rust-lang.org/). Rust provides a useful established baseline for systems programming, with ownership, borrowing and memory safety built into its design.

**C++**

The implementation in [C++](https://isocpp.org/). I've always been curious about how far C++ can go when performance is the primary consideration. I suspect it could perform particularly well in some of these workloads, but I don't want to assume that before measuring it.

The repository will be structured as follows.

```text
seek/
│
├── blood/
├── rattle/
├── rust/
├── cpp/
│
├── ai-service/
│   └── EmbeddingGemma 300M
│
├── fixtures/
│   ├── corpus/
│   └── queries/
│
└── benchmarks/
    └── results/
```

Each directory contains an independent implementation of the same application. The AI service, test corpus and benchmark methodology are shared.

I'm intentionally avoiding a GUI, global launcher, plugins and other features for now. I want to isolate the file-search workload and keep the experiment manageable.

## What am I actually comparing?

I don't want this to become a contest where I simply run four programs and declare whichever finishes first the winner.

There are several dimensions I want to investigate.

**1) Performance**

How long does each implementation take to recursively index a directory? How many files can it process per second? What does the p50 and p95 search latency look like?

**2) Memory**

How much RAM does each implementation consume during indexing and retrieval? What is the baseline memory footprint?

**3) Correctness**

Do all four implementations return equivalent results? Do they handle inaccessible files, malformed documents, duplicate paths and deleted files correctly?

**4) Retrieval quality**

Does the same model produce equivalent retrieval quality when the indexing and ranking pipelines are implemented independently? I'll measure Recall@K, Precision@K and Mean Reciprocal Rank.

**5) Developer experience**

How much code does each implementation require? How difficult is filesystem integration? How expressive are the type systems? How much work is needed to handle errors and enforce invariants?

And finally, the question I'm particularly interested in:

**Does a language with stronger verification capabilities make it easier to establish that AI-generated code is correct?**

One important constraint is that Rattle is Linux-only at present, while the other three implementations can be evaluated on Windows. I'll therefore separate the native Windows measurements from the four-way comparison conducted under the same WSL2/Linux environment.

## Results

*This section will be updated after the implementations and benchmarks are complete.*

### Experimental environment

| Parameter | Configuration |
| --- | --- |
| CPU | \[To be added\] |
| GPU | \[To be added\] |
| RAM | \[To be added\] |
| OS | \[To be added\] |
| Dataset | \[To be added\] |
| Embedding model | EmbeddingGemma 300M |
| Embedding dimensions | \[To be added\] |

### Performance comparison

| Metric | Blood | Rattle | Rust | C++ |
| --- | --- | --- | --- | --- |
| Build time | — | — | — | — |
| Indexing time | — | — | — | — |
| Files per second | — | — | — | — |
| Search p50 | — | — | — | — |
| Search p95 | — | — | — | — |
| Peak RAM | — | — | — | — |

### Correctness and verification

\[Results to be added\]

### Developer experience

\[Observations to be added\]

### What surprised me

\[Findings to be added\]

## Why I'm doing this

I don't necessarily expect Blood to outperform Rust or C++. I don't expect Rattle to magically solve every correctness problem either.

What I want to understand is the trade-off.

If one language gives me stronger correctness guarantees but takes longer to develop in, is that worthwhile? If C++ is faster in a particular workload, how much of that difference actually matters in a real application? If Rust offers a good balance between performance and safety, where does Blood fit into the picture?

And perhaps the most interesting question is what happens when AI starts writing most of the code.

For a long time, programming languages have largely been evaluated by how expressive they are, how fast their programs execute and how much control they give developers.

I think we will increasingly care about another property.

How much confidence can a language give us in the software it produces?

SEEK is my attempt to explore that question through something practical, measurable and hopefully a little fun to build.