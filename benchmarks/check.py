"""Checks every implementation against docs/contract.md, using the stub service.

    python benchmarks/check.py [rust cpp blood rattle]
"""

import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import REPO, WINDOWS, Stub, expected_index, expected_search, programs, run, run_json


def make_edge_cases(root):
    def put(path, data):
        path = root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())

    put("plain.txt", "hello\nworld\n")
    put("no-newline.md", "last line has no newline")
    put("UPPER.TXT", "upper-case extension")
    put("two.dots.md", "two dots")
    put("crlf.txt", "a\r\nb\r\nlone \r return\r\n")
    put("bom.txt", b"\xef\xbb\xbfafter a byte order mark")
    put("exact.txt", ("x" * 599 + "\n") * 2 + "next chunk")
    put("lines.log", "".join(f"line {i} of a longer log file\n" for i in range(400)))
    put("long.txt", "short\n" + "é" * 1500 + "\nafter\n" + "x" + "漢" * 900)
    put("emoji.txt", "ab" + "😀" * 700)
    put("escapes.json", '{"quote": "\\"", "tab": "\t", "control": "\x01\x1f\x7f", "slash": "\\\\"}')
    put("spaces.txt", "a  b\t\tc\n\n\nd\v\f e" + " word" * 100)
    put("blank-chunks.txt", "top\n" + " " * 1300 + "\n" + "\n" * 1300 + "bottom")
    put("limit.txt", "y" * (1 << 20))
    put("ünï/cödé 漢字 😀.txt", "unicode path")
    put("a/z.txt", "sorted by whole path")
    put("a.txt", "sorted by whole path, not by folder")
    put("a-b.txt", "a hyphen sorts before a slash")
    put("deep/1/2/3/4/5/file.rattle", "deep")
    put("Build/kept.txt", "only the exact name build is left out")
    # Skipped candidates.
    put("too-big.txt", "z" * ((1 << 20) + 1))
    put("nul.txt", b"text\0more")
    put("latin1.txt", b"caf\xe9")
    put("overlong.txt", b"\xc0\xaf")
    put("surrogate.txt", b"\xed\xa0\x80")
    put("truncated.txt", b"abc\xe2\x82")
    put("empty.txt", "")
    put("blank.txt", " \n\t\r\n")
    # Never candidates.
    put(".txt", "no stem")
    put("txt", "no dot")
    put("photo.png", "not text")
    put("trailing.md~", "backup")
    for name in (".git", "node_modules", "target", "build", "dist", ".venv", "__pycache__", ".seek", "sub/target"):
        put(f"{name}/hidden.txt", "in an excluded folder")
    # Links must not be followed.
    if WINDOWS:
        subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "junction"), str(root / "deep")],
                       check=True, capture_output=True)
    else:
        os.symlink(root / "deep", root / "linked-folder")
        os.symlink(root / "plain.txt", root / "linked-file.txt")
        os.symlink(root, root / "loop")


def check(name, program, corpora, work):
    """Returns the failures of one implementation."""
    failures = []

    def expect(condition, message):
        if not condition:
            failures.append(message)

    def fails(code, what, *args, **options):
        result = run(program, *args, **options)
        expect(result.returncode == code, f"{what}: exit {result.returncode}, expected {code}")
        expect(result.stderr.startswith(b"seek: "), f"{what}: stderr is {result.stderr[:80]!r}")

    with Stub() as stub:
        for label, (root, (want, files, skipped, chunks)) in corpora.items():
            index = work / "new" / "folder" / f"{label}.idx"
            stub.requests.clear()
            got = run_json(program, "index", "--root", root, "--index", index, url=stub.url)
            counts = (got["files_indexed"], got["files_skipped"], got["chunks"])
            expect(counts == (len(files), skipped, len(chunks)),
                   f"{label}: counts {counts}, expected {(len(files), skipped, len(chunks))}")
            expect(index.read_bytes() == want, f"{label}: index differs from the contract")
            sizes = [len(batch) for batch in stub.requests]
            expect(all(size == 32 for size in sizes[:-1]) and sum(sizes) == len(chunks), f"{label}: batches {sizes}")
            sent = [(i["id"], i["type"], i["title"]) for batch in stub.requests for i in batch]
            expect(sent == [(str(n), "document", files[c[0]][0]) for n, c in enumerate(chunks)], f"{label}: requests")
            if not chunks:
                continue
            for query, top_k in (("papers about transformers", 10), ('say "é漢😀"\\', 3), ("x", 1000)):
                stub.requests.clear()
                got = run_json(program, "search", "--query", query, "--top-k", top_k, "--index", index, url=stub.url)
                expect(stub.requests == [[{"id": "q", "type": "query", "text": query}]], f"{label}: query request")
                want_results = expected_search(files, chunks, query, top_k)
                have = got["results"]
                expect(got["query"] == query, f"{label}: query is echoed as {got['query']!r}")
                expect([(r["path"], r["line"], r["excerpt"]) for r in have] ==
                       [(path, line, excerpt) for path, line, _, excerpt in want_results],
                       f"{label}: results for {query!r}")
                expect(all(abs(r["score"] - w[2]) < 2e-6 for r, w in zip(have, want_results)), f"{label}: scores")
                expect([r["rank"] for r in have] == list(range(1, len(have) + 1)), f"{label}: ranks")
                expect(all(r["name"] == r["path"].split("/")[-1] for r in have), f"{label}: names")
            status = run_json(program, "status", "--index", index, url=stub.url)
            expect((status["index_exists"], status["index_bytes"], status["files"], status["chunks"],
                    status["dimensions"], status["model"], status["service_ok"]) ==
                   (True, len(want), len(files), len(chunks), 768, "stub", True), f"{label}: status {status}")
            bench = run_json(program, "benchmark", "--iterations", 3, "--index", index)
            expect(abs(bench["checksum"] - 3) < 1e-5, f"{label}: a vector must match itself, got {bench['checksum']}")

        root, index = corpora["edge"][0], work / "edge-errors.idx"
        # Defaults, and human-readable output.
        folder = work / "cwd"
        folder.mkdir()
        result = run(program, "index", "--root", corpora["fixtures"][0], url=stub.url, cwd=folder)
        expect(result.returncode == 0 and (folder / f".seek/{name}.idx").exists(), "default index path")
        result = run(program, "search", "--query", "bread", url=stub.url, cwd=folder)
        expect(result.returncode == 0 and result.stdout.startswith(b"1. "), "human-readable search")
        got = run_json(program, "index", "--root", root, "--index", index, "--max-file-size", 10, url=stub.url)
        want = expected_index(root, 10)
        expect(got["files_skipped"] == want[2] and index.read_bytes() == want[0], "--max-file-size")

        # A failed run leaves the old index alone.
        before = index.read_bytes()
        for stub.broken in ("status", "json", "count"):
            fails(1, f"broken service ({stub.broken})", "index", "--root", root, "--index", index, url=stub.url)
        stub.broken = None
        fails(1, "no service", "index", "--root", root, "--index", index)
        fails(1, "missing root", "index", "--root", work / "nowhere", "--index", index, url=stub.url)
        expect(index.read_bytes() == before, "a failed run changed the index")

        # Bad indexes.
        good = (folder / f".seek/{name}.idx").read_bytes()
        damaged = {"truncated": good[:-1], "trailing": good + b"\0\0\0\0", "magic": b"X" + good[1:], "empty": b"",
                   "short": good[:40]}
        for label, data in damaged.items():
            (work / "bad.idx").write_bytes(data)
            fails(1, f"index with {label} data", "search", "--query", "x", "--index", work / "bad.idx", url=stub.url)
        fails(1, "missing index", "search", "--query", "x", "--index", work / "none.idx", url=stub.url)

    status = run_json(program, "status", "--index", work / "none.idx")
    expect((status["index_exists"], status["chunks"], status["service_ok"]) == (False, 0, False), "status of nothing")
    fails(1, "https URL", "search", "--query", "x", "--index", folder / f".seek/{name}.idx", url="https://localhost")
    for args in ([], ["fly"], ["index"], ["search"], ["search", "--query", " \t"], ["search", "--query"],
                 ["search", "--query", "x", "--top-k", "0"], ["search", "--query", "x", "--top-k", "-1"],
                 ["search", "--query", "x", "--top-k", "1x"], ["status", "--root", "."], ["benchmark", "--iterations", "+5"]):
        fails(2, f"usage {args}", *args)
    return failures


def main():
    chosen = programs(sys.argv[1:])
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        (temp / "edge").mkdir()
        make_edge_cases(temp / "edge")
        (temp / "nothing").mkdir()
        corpora = {label: (root, expected_index(root)) for label, root in
                   (("fixtures", REPO / "fixtures/corpus"), ("edge", temp / "edge"), ("nothing", temp / "nothing"))}

        def one(item):
            work = temp / f"work-{item[0]}"
            work.mkdir()
            try:
                return check(*item, corpora, work)
            except Exception as error:  # A crash is that implementation's failure, not the end of the run.
                return [f"{type(error).__name__}: {error}"]

        # They share nothing, so they can be checked at the same time.
        with ThreadPoolExecutor() as pool:
            results = dict(zip(chosen, pool.map(one, chosen.items())))
    for name, failures in results.items():
        print(f"{name}: {'FAILED' if failures else 'ok'}")
        for failure in failures:
            print(f"  - {failure}")
    sys.exit(any(results.values()))


if __name__ == "__main__":
    main()
