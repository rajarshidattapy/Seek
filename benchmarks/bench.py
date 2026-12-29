"""Measures every implementation and writes benchmarks/results/<platform>.json and .md.

    python benchmarks/bench.py [--build] [--ai] [rust cpp blood rattle]

--build also times clean builds. --ai also measures the real service, which has to be running.
methodology.md explains what each number means.
"""

import argparse
import array
import json
import math
import os
import platform
import random
import shutil
import statistics
import struct
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from common import DIMENSIONS, LINUX_BUILD, MODEL, REPO, WINDOWS, Stub, programs, run_json

FILES = 2000
CHUNKS = 20000
ROUNDS = 5
STARTS = 20
AI_URL = os.environ.get("AI_SERVICE_URL", "http://127.0.0.1:8787")


# --- Running a program and measuring it from outside

if WINDOWS:
    import ctypes
    from ctypes import wintypes

    class MemoryCounters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ("peak", "now", "a", "b", "c", "d", "e", "f")]

    get_memory = ctypes.WinDLL("psapi").GetProcessMemoryInfo
    get_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
    get_times = ctypes.WinDLL("kernel32").GetProcessTimes
    get_times.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4


def measure(program, *args, url="http://127.0.0.1:9", expect=0):
    """Runs the program and returns its JSON output (if any), wall ms, CPU ms and peak memory in MiB."""
    env = {**os.environ, "AI_SERVICE_URL": url}
    with tempfile.TemporaryFile() as out:
        start = time.perf_counter()
        process = subprocess.Popen([str(program), *map(str, args)], stdout=out, stderr=subprocess.DEVNULL, env=env)
        if WINDOWS:
            process.wait()
            wall = time.perf_counter() - start
            memory = MemoryCounters(cb=ctypes.sizeof(MemoryCounters))
            times = [wintypes.FILETIME() for _ in range(4)]
            # The handle stays valid until the Popen object is gone, so the counters are final.
            if not get_memory(int(process._handle), memory, memory.cb) or not get_times(int(process._handle), *times):
                raise ctypes.WinError()
            cpu = sum((t.dwHighDateTime << 32 | t.dwLowDateTime) for t in times[2:]) / 1e7
            peak = memory.peak / 2**20
        else:
            _, status, usage = os.wait4(process.pid, 0)
            wall = time.perf_counter() - start
            process.returncode = os.waitstatus_to_exitcode(status)
            # ru_maxrss would be wrong here: a child starts with the peak of the large Python process that
            # forked it. peak_memory() measures it instead.
            cpu, peak = usage.ru_utime + usage.ru_stime, None
        if process.returncode != expect:
            raise RuntimeError(f"{program} {args} exited with {process.returncode}")
        out.seek(0)
        text = out.read()
    return {"json": json.loads(text) if text else None, "wall": wall * 1000, "cpu": cpu * 1000, "peak": peak}


def peak_memory(runs, program, *args, url):
    """Peak memory in MiB: the median of `runs`, or on Linux one more run below the tiny `time` program."""
    if WINDOWS:
        return statistics.median(run["peak"] for run in runs)
    command = ["/usr/bin/time", "-f", "%M", str(program), *map(str, args)]
    result = subprocess.run(command, env={**os.environ, "AI_SERVICE_URL": url}, capture_output=True, check=True)
    return int(result.stderr.split()[-1]) / 1024


def p95(values):
    return sorted(values)[math.ceil(len(values) * 0.95) - 1]


def rounds(chosen, count):
    """Yields (name, program), starting each round with a different one so that none always goes first."""
    items = list(chosen.items())
    for i in range(count):
        shift = i % len(items)
        yield from items[shift:] + items[:shift]


# --- Inputs, the same on every run and platform

def make_corpus(root):
    rng = random.Random(1)
    words = ["".join(rng.choices("abcdefghijklmnopqrstuvwxyz", k=rng.randint(2, 10))) for _ in range(3000)]
    extensions = ["md", "txt", "py", "rs", "json", "log"]
    for i in range(FILES):
        folder = root / f"part{i % 20:02}" / f"group{i % 7}"
        folder.mkdir(parents=True, exist_ok=True)
        lines = (" ".join(rng.choices(words, k=rng.randint(4, 14))) for _ in range(rng.randint(5, 60)))
        (folder / f"file{i:05}.{extensions[i % 6]}").write_bytes("\n".join(lines).encode())
        if i % 10 == 0:  # Things that have to be passed over.
            (folder / f"image{i}.png").write_bytes(b"\0" * 5000)
            (folder / "node_modules").mkdir(exist_ok=True)
            (folder / "node_modules" / f"dep{i}.js").write_bytes(b"skip me")


def make_index(path):
    """An index of CHUNKS random vectors, 4 chunks a file."""
    rng = random.Random(2)
    pool = array.array("f", (rng.gauss(0, 1) for _ in range(1_000_000)))

    def string(text):
        return struct.pack("<I", len(text)) + text.encode()

    with open(path, "wb") as out:
        out.write(b"SEEKIDX1" + struct.pack("<I", DIMENSIONS) + string(MODEL) + struct.pack("<I", CHUNKS // 4))
        for i in range(CHUNKS // 4):
            out.write(string(f"folder{i % 50:02}/file{i:06}.txt") + struct.pack("<Q", 4000))
        out.write(struct.pack("<I", CHUNKS))
        for i in range(CHUNKS):
            out.write(struct.pack("<II", i // 4, 1 + i % 4 * 20) + string(f"chunk {i} " * 80))
        for _ in range(CHUNKS):
            at = rng.randrange(len(pool) - DIMENSIONS)
            out.write(pool[at:at + DIMENSIONS].tobytes())


# --- The benchmarks

def bench_startup(chosen, results):
    # Without arguments a program prints its usage and exits with 2.
    if not WINDOWS and os.geteuid() == 0:
        cold = {name: [] for name in chosen}
        for name, program in rounds(chosen, ROUNDS):
            subprocess.run(["sync"], check=True)
            Path("/proc/sys/vm/drop_caches").write_text("3")
            cold[name].append(measure(program, expect=2)["wall"])
        for name in chosen:
            results[name]["startup_cold_ms"] = statistics.median(cold[name])
    warm = {name: [] for name in chosen}
    for name, program in rounds(chosen, STARTS):
        warm[name].append(measure(program, expect=2)["wall"])
    for name in chosen:
        results[name]["startup_warm_ms"] = statistics.median(warm[name])


def bench_index(chosen, results, temp):
    root = temp / "corpus"
    make_corpus(root)
    runs = {name: [] for name in chosen}
    contents = set()
    with Stub() as stub:
        # An unmeasured round fills the file cache and the stub's vectors.
        for i, (name, program) in enumerate(rounds(chosen, ROUNDS + 1)):
            index = temp / f"{name}.idx"
            run = measure(program, "index", "--root", root, "--index", index, "--json", url=stub.url)
            contents.add(index.read_bytes())
            if i >= len(chosen):
                runs[name].append(run)
        peaks = {name: peak_memory(runs[name], program, "index", "--root", root, "--index", temp / f"{name}.idx",
                                   url=stub.url) for name, program in chosen.items()}
    if len(contents) != 1:
        raise RuntimeError("the implementations wrote different indexes")
    for name in chosen:
        def median(pick):
            return statistics.median(pick(run) for run in runs[name])
        last = runs[name][-1]["json"]
        results[name]["index"] = {
            "files": last["files_indexed"], "chunks": last["chunks"],
            **{f"{part}_ms": median(lambda run: run["json"]["timing_ms"][part])
               for part in ("scan", "embed", "write", "total")},
            "files_per_s": last["files_indexed"] / median(lambda run: run["json"]["timing_ms"]["scan"]) * 1000,
            "cpu_ms": median(lambda run: run["cpu"]),
            "cpu_percent": median(lambda run: run["cpu"] / run["wall"] * 100),
            "peak_mib": peaks[name],
        }


def bench_search(chosen, results, temp):
    index = temp / "large.idx"
    make_index(index)
    inner = {name: [] for name in chosen}
    outer = {name: [] for name in chosen}
    checksums = set()
    for name, program in rounds(chosen, ROUNDS):
        run = measure(program, "benchmark", "--iterations", 100, "--index", index, "--json")
        inner[name].append(run["json"])
        checksums.add(run["json"]["checksum"])
    if len(checksums) != 1:
        raise RuntimeError(f"the implementations disagree about scores: {checksums}")
    with Stub() as stub:
        for name, program in rounds(chosen, STARTS):
            outer[name].append(measure(program, "search", "--query", "a query", "--index", index, "--json", url=stub.url))
        peaks = {name: peak_memory(outer[name], program, "search", "--query", "a query", "--index", index,
                                   url=stub.url) for name, program in chosen.items()}
    for name in chosen:
        def median(pick):
            return statistics.median(pick(run) for run in inner[name])
        walls = [run["wall"] for run in outer[name]]
        results[name]["search"] = {
            "chunks": CHUNKS,
            "load_ms": median(lambda run: run["load_ms"]),
            **{f"{part}_{p}_ms": median(lambda run: run[f"{part}_ms"][p])
               for part in ("similarity", "ranking") for p in ("p50", "p95")},
            "process_p50_ms": statistics.median(walls), "process_p95_ms": p95(walls),
            "peak_mib": peaks[name],
        }


def bench_build(chosen, results):
    for name in chosen:
        folder = {"rust": REPO / "rust/target", "cpp": REPO / "cpp/build", "blood": REPO / "blood/build"}[name] \
            if WINDOWS else LINUX_BUILD / name
        shutil.rmtree(folder, ignore_errors=True)
        env = dict(os.environ)
        if WINDOWS:
            script = {"rust": ["cargo", "build", "--release"], "cpp": None, "blood": None}[name] or \
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(REPO / name / "build.ps1")]
        else:
            script = ["bash", str(REPO / "benchmarks/build-linux.sh"), name]
        if name == "blood":  # Its cache lives outside the build folder.
            cache = tempfile.mkdtemp()
            env["BLOOD_DB"] = str(Path(cache) / "db")
        start = time.perf_counter()
        subprocess.run(script, cwd=REPO / name, env=env, check=True, capture_output=True)
        results[name]["build_s"] = time.perf_counter() - start
        if name == "blood":
            shutil.rmtree(cache, ignore_errors=True)


def bench_ai(chosen, results, temp):
    """Returns numbers for the service itself, and adds each program's results with the real model."""
    def post(inputs):
        body = json.dumps({"inputs": inputs}).encode()
        request = urllib.request.Request(AI_URL + "/v1/embeddings", body, {"Content-Type": "application/json"})
        start = time.perf_counter()
        with urllib.request.urlopen(request) as response:
            response.read()
        return (time.perf_counter() - start) * 1000

    with urllib.request.urlopen(AI_URL + "/health") as response:
        service = json.load(response)
    text = (REPO / "docs/contract.md").read_text(encoding="utf-8")
    documents = [{"id": str(i), "type": "document", "title": "contract.md", "text": text[i * 40:i * 40 + 1100]}
                 for i in range(32)]
    query = [{"id": "q", "type": "query", "text": "how are results ranked"}]
    for _ in range(3):
        post(query), post(documents)
    single = [post(query) for _ in range(50)]
    batch = [post(documents) for _ in range(10)]
    service |= {"query_p50_ms": statistics.median(single), "query_p95_ms": p95(single),
                "batch32_p50_ms": statistics.median(batch), "documents_per_s": 32000 / statistics.median(batch)}

    queries = json.loads((REPO / "fixtures/queries/queries.json").read_text(encoding="utf-8"))
    indexed = {name: [] for name in chosen}
    searched = {name: [] for name in chosen}
    rankings = {name: [] for name in chosen}
    # Programs take turns, so that changes in GPU clock speed affect all of them alike.
    for name, program in rounds(chosen, 3):
        answer = run_json(program, "index", "--root", REPO / "fixtures/corpus", "--index", temp / f"{name}-real.idx",
                          url=AI_URL)
        indexed[name].append(answer["timing_ms"])
    for turn, (name, program) in enumerate(rounds(chosen, len(queries))):
        text = queries[turn // len(chosen)]["query"]
        answer = run_json(program, "search", "--query", text, "--index", temp / f"{name}-real.idx", url=AI_URL)
        rankings[name].append([result["path"] for result in answer["results"]])
        searched[name].append(answer["timing_ms"])
    for name in chosen:
        results[name]["ai"] = {
            "index_ms": statistics.median(t["total"] for t in indexed[name]),
            "index_client_ms": statistics.median(t["embed"] - t["service"] for t in indexed[name]),
            "search_p50_ms": statistics.median(t["total"] for t in searched[name]),
            "search_client_p50_ms": statistics.median(t["embed"] - t["service"] for t in searched[name]),
        }
    if any(ranking != rankings[next(iter(chosen))] for ranking in rankings.values()):
        print("NOTE: rankings with the real model differ between implementations")
    service["quality"] = quality(queries, rankings[next(iter(chosen))])
    return service


def quality(queries, rankings):
    rows = {}
    for item, paths in zip(queries, rankings):
        relevant = set(item["relevant"])
        first = next((i for i, path in enumerate(paths, 1) if path in relevant), None)
        row = {"mrr": 1 / first if first else 0}
        for k in (1, 3, 5):
            hits = len(relevant & set(paths[:k]))
            row |= {f"recall@{k}": hits / len(relevant), f"precision@{k}": hits / k}
        rows.setdefault(item["kind"], []).append(row)
    rows["all"] = [row for group in list(rows.values()) for row in group]
    return {group: {key: statistics.mean(row[key] for row in group_rows) for key in group_rows[0]}
            for group, group_rows in rows.items()}


# --- Report

ROWS = [
    ("Index: scan 2,000 files (ms)", "index.scan_ms", 1), ("Index: files per second (scan)", "index.files_per_s", 0),
    ("Index: embedding client + stub (ms)", "index.embed_ms", 0), ("Index: write (ms)", "index.write_ms", 1),
    ("Index: total (ms)", "index.total_ms", 0), ("Index: CPU time (ms)", "index.cpu_ms", 0),
    ("Index: CPU use (% of one core)", "index.cpu_percent", 0), ("Index: peak memory (MiB)", "index.peak_mib", 1),
    ("Search: load 20,000 chunks (ms)", "search.load_ms", 1),
    ("Search: similarity p50 (ms)", "search.similarity_p50_ms", 2),
    ("Search: similarity p95 (ms)", "search.similarity_p95_ms", 2),
    ("Search: ranking p50 (ms)", "search.ranking_p50_ms", 3), ("Search: ranking p95 (ms)", "search.ranking_p95_ms", 3),
    ("Search: whole process p50 (ms)", "search.process_p50_ms", 1),
    ("Search: whole process p95 (ms)", "search.process_p95_ms", 1),
    ("Search: peak memory (MiB)", "search.peak_mib", 1),
    ("Startup, cold (ms)", "startup_cold_ms", 1), ("Startup, warm (ms)", "startup_warm_ms", 1),
    ("Executable (KiB)", "executable_kib", 0), ("Clean build (s)", "build_s", 1),
    ("Real model: index the fixtures (ms)", "ai.index_ms", 0),
    ("Real model: of which client overhead (ms)", "ai.index_client_ms", 1),
    ("Real model: search p50 (ms)", "ai.search_p50_ms", 1),
    ("Real model: of which client overhead (ms)", "ai.search_client_p50_ms", 1),
]


def lookup(result, path):
    for key in path.split("."):
        result = result.get(key) if result else None
    return result


def report(data):
    results = data["results"]
    lines = [f"# Results: {data['platform']}", "", f"{data['cpu']}, {data['date']}. Medians. Lower is better, except "
             "files per second. See [methodology.md](../methodology.md).", "",
             "| | " + " | ".join(results) + " |", "|---|" + "---:|" * len(results)]
    for label, path, digits in ROWS:
        values = [lookup(result, path) for result in results.values()]
        if any(value is not None for value in values):
            lines.append(f"| {label} | " + " | ".join("" if v is None else f"{v:,.{digits}f}" for v in values) + " |")
    lines += ["", "Toolchains: " + "; ".join(f"{name} {version}" for name, version in data["toolchains"].items()) + "."]
    if service := data.get("service"):
        lines += ["", "## Embedding service", "",
                  f"{service['model']} at revision `{service['revision'][:12]}`, {service['dtype']} on {service['device']}.",
                  "", "| | |", "|---|---:|", f"| Model load | {service['load_ms'] / 1000:.1f} s |",
                  f"| Query, p50 / p95 | {service['query_p50_ms']:.1f} / {service['query_p95_ms']:.1f} ms |",
                  f"| Batch of 32 documents, p50 | {service['batch32_p50_ms']:.0f} ms |",
                  f"| Throughput | {service['documents_per_s']:.0f} documents/s |",
                  "", "## Retrieval quality", "",
                  "This measures the model and the fixtures, not the languages: every implementation returns the same "
                  "ranking.", "", "| Queries | MRR | Recall@1 | Recall@3 | Recall@5 | Precision@1 | Precision@3 |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for group, q in service["quality"].items():
            lines.append(f"| {group} | " + " | ".join(
                f"{q[k]:.2f}" for k in ("mrr", "recall@1", "recall@3", "recall@5", "precision@1", "precision@3")) + " |")
    return "\n".join(lines) + "\n"


def first_line(*command):
    try:
        result = subprocess.run(command, capture_output=True, text=True)
        return (result.stdout or result.stderr).strip().splitlines()[0]
    except (OSError, IndexError):
        return "unknown"


def cpu_name():
    if WINDOWS:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    return next(line.split(":")[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--ai", action="store_true")
    parser.add_argument("names", nargs="*")
    options = parser.parse_args()
    chosen = programs(options.names)
    results = {name: {} for name in chosen}
    if options.build:
        bench_build(chosen, results)
    for name, program in chosen.items():
        results[name]["executable_kib"] = program.stat().st_size / 1024

    if WINDOWS:
        compiler = (REPO / "cpp/build/CMakeCache.txt").read_text() if "cpp" in chosen else ""
        cpp = "MSVC " + next((line.split("/MSVC/")[1].split("/")[0] for line in compiler.splitlines()
                              if "/MSVC/" in line), "unknown")
    else:
        cpp = first_line("g++", "--version")
    versions = {"rust": first_line("rustc", "--version"), "cpp": cpp, "blood": first_line("blood", "--version")}
    data = {
        "platform": "Windows" if WINDOWS else "Linux (WSL2)" if "microsoft" in platform.release() else "Linux",
        "cpu": cpu_name(), "date": time.strftime("%Y-%m-%d"), "system": platform.platform(),
        "toolchains": {name: versions.get(name, "unknown") for name in chosen}, "results": results,
    }
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        bench_startup(chosen, results)
        bench_index(chosen, results, temp)
        bench_search(chosen, results, temp)
        if options.ai:
            data["service"] = bench_ai(chosen, results, temp)

    folder = REPO / "benchmarks/results"
    folder.mkdir(exist_ok=True)
    stem = "windows" if WINDOWS else "linux"
    text = report(data)
    (folder / f"{stem}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    (folder / f"{stem}.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
