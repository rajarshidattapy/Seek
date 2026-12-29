"""Shared by check.py and bench.py: finding the programs, a stub service, and an independent model of
docs/contract.md. Only the standard library is used."""

import hashlib
import json
import math
import os
import random
import stat
import struct
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WINDOWS = os.name == "nt"
MODEL = "stub"
DIMENSIONS = 768

# Linux builds live outside the repository's Windows build folders. SEEK_BUILD_DIR says where.
LINUX_BUILD = Path(os.environ.get("SEEK_BUILD_DIR", Path.home() / "seek-build"))
PROGRAMS = {
    "rust": REPO / "rust/target/release/seek.exe" if WINDOWS else LINUX_BUILD / "rust/release/seek",
    "cpp": REPO / "cpp/build/seek.exe" if WINDOWS else LINUX_BUILD / "cpp/seek",
    "blood": REPO / "blood/build/seek.exe" if WINDOWS else LINUX_BUILD / "blood/seek",
    "rattle": LINUX_BUILD / "rattle/seek",
}


def programs(names):
    """The chosen programs that are built. Says which ones are not, so that a gap is never silent."""
    found = {}
    for name in names or PROGRAMS:
        if PROGRAMS[name].exists():
            found[name] = PROGRAMS[name]
        else:
            print(f"NOT BUILT, left out: {name} ({PROGRAMS[name]})")
    if not found:
        raise SystemExit("no program to run")
    return found


def run(program, *args, url="http://127.0.0.1:9", cwd=None):
    env = {**os.environ, "AI_SERVICE_URL": url}
    return subprocess.run([str(program), *map(str, args)], capture_output=True, env=env, cwd=cwd, timeout=120)


def run_json(program, *args, **options):
    result = run(program, *args, "--json", **options)
    if result.returncode != 0:
        raise RuntimeError(f"{program} {args}: {result.stderr.decode(errors='replace')}")
    return json.loads(result.stdout.decode("utf-8"))


# --- Stub service: answers at once with repeatable vectors, so that no model time is measured.

_vectors = {}


def stub_vector(kind, title, text):
    key = f"{kind}\0{title}\0{text}"
    if key not in _vectors:
        rng = random.Random(hashlib.sha256(key.encode()).digest())
        raw = struct.unpack(f"<{DIMENSIONS}h", rng.randbytes(2 * DIMENSIONS))
        norm = math.sqrt(sum(x * x for x in raw))
        vector = struct.unpack(f"<{DIMENSIONS}f", struct.pack(f"<{DIMENSIONS}f", *(x / norm for x in raw)))
        _vectors[key] = (vector, json.dumps(vector))
    return _vectors[key]


def checked_id(value):
    """The only ids the contract allows are "q" and chunk numbers. Rebuilding them means that nothing from a
    request is copied into a reply."""
    return "q" if value == "q" else str(int(value))


class Stub:
    """A context manager. `broken` makes it misbehave in the named way."""

    def __init__(self):
        self.requests = []
        self.broken = None
        stub = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def do_GET(self):
                self.reply(200, '{"status":"ok"}')

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                inputs = json.loads(body.decode("utf-8"))["inputs"]
                stub.requests.append(inputs)
                try:
                    ids = [checked_id(i["id"]) for i in inputs]
                except ValueError:
                    return self.reply(400, '{"detail":"bad id"}')
                if stub.broken == "status":
                    return self.reply(500, '{"detail":"inference failed"}')
                if stub.broken == "json":
                    return self.reply(200, '{"model":')
                items = [
                    f'{{"id":"{name}","embedding":{stub_vector(i["type"], i.get("title"), i["text"])[1]},'
                    f'"dimensions":{DIMENSIONS},"model":"{MODEL}"}}'
                    for name, i in zip(ids, inputs)
                ]
                if stub.broken == "count":
                    items.pop()
                self.reply(200, f'{{"model":"{MODEL}","dimensions":{DIMENSIONS},"processing_ms":0.0,'
                                f'"data":[{",".join(items)}]}}')

            def reply(self, status, text):
                body = text.encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()


# --- Independent model of the contract.

SPACE = b" \t\n\r\v\f"
EXCLUDED = {".git", "node_modules", "target", "build", "dist", ".venv", "__pycache__", ".seek"}
EXTENSIONS = set("txt md log json toml yaml yml py js ts rs cpp h blood rattle".split())


def is_link(path):
    # os.walk() follows junctions before Python 3.12, and is_symlink() does not report them.
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == 0xA0000003


def cut(data, limit):
    if len(data) <= limit:
        return data
    while data[limit] & 0xC0 == 0x80:
        limit -= 1
    return data[:limit]


def chunks_of(data):
    text = data.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")
    pending, first, out = b"", 1, []
    for number, line in enumerate(text.split(b"\n"), 1):
        line += b"\n"
        if number == text.count(b"\n") + 1:
            line = line[:-1]  # The text after the last newline has none itself.
        if len(pending) + len(line) > 1200:
            out.append((first, pending))
            pending = b""
        if not pending:
            first = number
        if len(line) <= 1200:
            pending += line
            continue
        while line:
            piece = cut(line, 1200)
            out.append((number, piece))
            line = line[len(piece):]
    out.append((first, pending))
    return [(line, piece.strip(SPACE)) for line, piece in out if piece.strip(SPACE)]


def expected_index(root, max_size=1 << 20):
    """Returns (index bytes, files, skipped, chunks) for the stub's vectors."""
    paths = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in EXCLUDED and not is_link(Path(folder) / d)]
        for name in names:
            stem, dot, extension = name.rpartition(".")
            path = Path(folder) / name
            if stem and dot and extension.lower() in EXTENSIONS and not is_link(path):
                paths.append(path.relative_to(root).as_posix())
    files, chunks, skipped = [], [], 0
    for path in sorted(paths, key=str.encode):
        data = (Path(root) / path).read_bytes()
        found = []
        if len(data) <= max_size and b"\0" not in data:
            try:
                data.decode("utf-8")
                found = chunks_of(data)
            except UnicodeDecodeError:
                pass
        if not found:
            skipped += 1
            continue
        chunks += [(len(files), line, text) for line, text in found]
        files.append((path, len(data)))

    def string(data):
        return struct.pack("<I", len(data)) + data

    out = [b"SEEKIDX1", struct.pack("<I", DIMENSIONS if chunks else 0), string(MODEL.encode() if chunks else b"")]
    out.append(struct.pack("<I", len(files)))
    out += [string(path.encode()) + struct.pack("<Q", size) for path, size in files]
    out.append(struct.pack("<I", len(chunks)))
    out += [struct.pack("<II", file, line) + string(text) for file, line, text in chunks]
    for file, _, text in chunks:
        out.append(struct.pack(f"<{DIMENSIONS}f", *stub_vector("document", files[file][0], text.decode())[0]))
    return b"".join(out), files, skipped, chunks


def expected_search(files, chunks, query, top_k):
    """Returns [(path, line, score, excerpt)] for the stub's vectors."""
    target = stub_vector("query", None, query)[0]
    best = {}
    for file, line, text in chunks:
        vector = stub_vector("document", files[file][0], text.decode())[0]
        score = sum(a * b for a, b in zip(target, vector))
        if file not in best or score > best[file][0]:
            best[file] = (score, line, text)
    ranked = sorted(best.items(), key=lambda item: (-item[1][0], files[item[0]][0].encode()))
    results = []
    for file, (score, line, text) in ranked[:top_k]:
        words, previous = bytearray(), False
        for byte in text:
            space = byte in SPACE
            if not space:
                words.append(byte)
            elif not previous:
                words.append(32)
            previous = space
        results.append((files[file][0], line, score, cut(bytes(words), 200).decode()))
    return results
