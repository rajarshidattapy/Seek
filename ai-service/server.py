"""The one EmbeddingGemma service shared by every Seek implementation."""

import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from typing import Literal

import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer

MODEL = os.environ.get("SEEK_MODEL", "google/embeddinggemma-300m")
# Pinned, so that every benchmark uses the same weights.
REVISION = os.environ.get("SEEK_MODEL_REVISION", "57c266a740f537b4dc058e1b0cda161fd15afa75")
DEVICE = os.environ.get("SEEK_DEVICE", "auto")  # auto, cpu or cuda
PORT = int(os.environ.get("SEEK_PORT", "8787"))
BATCH_SIZE = 32

log = logging.getLogger("uvicorn.error")
state = {}
# One inference at a time: requests stay deterministic and cannot exhaust GPU memory.
lock = threading.Lock()


class Input(BaseModel):
    id: str
    type: Literal["query", "document"]
    title: str | None = None
    text: str = Field(min_length=1)


class EmbeddingRequest(BaseModel):
    inputs: list[Input] = Field(min_length=1, max_length=256)


def with_prompt(item: Input) -> str:
    """Format an input as the model card asks. Sentence Transformers' own prompts are turned off in
    embed(), because its document prompt cannot carry a title."""
    if item.type == "query":
        return f"task: search result | query: {item.text}"
    return f"title: {item.title or 'none'} | text: {item.text}"


def embed(texts: list[str]):
    # prompt="" stops encode() from adding a prompt of its own.
    with lock:
        return state["model"].encode(
            texts, prompt="", batch_size=BATCH_SIZE, normalize_embeddings=True,
            convert_to_numpy=True, show_progress_bar=False,
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    device = DEVICE if DEVICE != "auto" else ("cuda" if torch.cuda.is_available() else "cpu")
    start = time.perf_counter()
    model = SentenceTransformer(
        MODEL, revision=REVISION, device=device, model_kwargs={"dtype": torch.float32}
    )
    state["model"] = model
    state["info"] = {
        "status": "ok",
        "model": MODEL,
        "revision": REVISION,
        "device": device,
        "dtype": "float32",
        "dimensions": model.get_embedding_dimension(),
        "load_ms": (time.perf_counter() - start) * 1000,
    }
    embed(["warm up"])
    yield


app = FastAPI(title="Seek embedding service", lifespan=lifespan)


@app.get("/health")
def health():
    return state["info"]


@app.post("/v1/embeddings")
def embeddings(request: EmbeddingRequest):
    start = time.perf_counter()
    try:
        vectors = embed([with_prompt(item) for item in request.inputs])
    except Exception as error:
        log.exception("inference failed")
        raise HTTPException(500, f"inference failed: {type(error).__name__}") from error
    dimensions = int(vectors.shape[1])
    data = [
        {"id": item.id, "embedding": vector, "dimensions": dimensions, "model": MODEL}
        for item, vector in zip(request.inputs, vectors.tolist())
    ]
    elapsed = (time.perf_counter() - start) * 1000
    return JSONResponse(
        {"model": MODEL, "dimensions": dimensions, "processing_ms": elapsed, "data": data}
    )


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=PORT, access_log=False)
