"""CPU-only Qwen3 API for RAGFlow.

Mount: /data/apps/models -> /app
Start: uvicorn main:app --host 0.0.0.0 --port 6868 --workers 1
Both 4B models use float32. Allow additional RAM for activations.
"""
from pathlib import Path
from typing import Literal

import torch
from fastapi import FastAPI
from pydantic import BaseModel, Field
from sentence_transformers import CrossEncoder, SentenceTransformer


MODEL_DIR = Path("/app")
EMBEDDING_MODEL_NAME = "Qwen3-Embedding-4B"
RERANK_MODEL_NAME = "Qwen3-Reranker-4B"
app = FastAPI(title="Qwen3 CPU Embedding and Rerank", version="1.0.1")

# Use a float32 baseline rather than relying on native CPU FP16 support.
print(f">>> Loading {EMBEDDING_MODEL_NAME} (cpu, float32)...", flush=True)
embed_model = SentenceTransformer(
    str(MODEL_DIR / "Qwen-Embedding-4B"),
    device="cpu",
    model_kwargs={"dtype": torch.float32},
)
embed_model.eval()
print(f">>> {EMBEDDING_MODEL_NAME} ready", flush=True)

print(f">>> Loading {RERANK_MODEL_NAME} (cpu, float32)...", flush=True)
rerank_model = CrossEncoder(
    str(MODEL_DIR / "Qwen-Reranker-4B"),
    device="cpu",
    model_kwargs={"dtype": torch.float32},
)
rerank_model.eval()
print(f">>> {RERANK_MODEL_NAME} ready", flush=True)


class EmbedRequest(BaseModel):
    model: Literal["Qwen3-Embedding-4B"] = EMBEDDING_MODEL_NAME
    input: str | list[str] = Field(min_length=1)
    dimensions: int = Field(default=2560, ge=32, le=2560)


class RerankRequest(BaseModel):
    model: Literal["Qwen3-Reranker-4B"] = RERANK_MODEL_NAME
    query: str
    documents: list[str] = Field(min_length=1)
    top_n: int | None = Field(default=None, ge=1)


@app.get("/health")
def health():
    return {"status": "ok", "version": app.version}


@app.get("/v1/models")
def list_models():
    return {
        "object": "list",
        "data": [
            {"id": name, "object": "model", "created": 0, "owned_by": "local"}
            for name in (EMBEDDING_MODEL_NAME, RERANK_MODEL_NAME)
        ],
    }


@app.post("/v1/embeddings")
def openai_embedding(req: EmbedRequest):
    inputs = [req.input] if isinstance(req.input, str) else req.input
    # This API does not distinguish queries from documents; use no query prompt.
    # Dimension truncation happens before L2 normalization.
    vectors = embed_model.encode(
        inputs,
        prompt="",
        batch_size=1,
        show_progress_bar=False,
        truncate_dim=req.dimensions,
        normalize_embeddings=True,
    ).tolist()
    return {
        "object": "list",
        "model": EMBEDDING_MODEL_NAME,
        "data": [
            {"object": "embedding", "index": i, "embedding": vector}
            for i, vector in enumerate(vectors)
        ],
    }


@app.post("/v1/rerank")
def rerank(req: RerankRequest):
    pairs = [[req.query, document] for document in req.documents]
    scores = rerank_model.predict(
        pairs,
        batch_size=1,
        show_progress_bar=False,
        activation_fn=torch.nn.Sigmoid(),
    )
    results = [
        {
            "index": i,
            "relevance_score": float(score),
            "document": {"text": req.documents[i]},
        }
        for i, score in enumerate(scores)
    ]
    results.sort(key=lambda item: item["relevance_score"], reverse=True)
    if req.top_n is not None:
        results = results[:req.top_n]
    return {"results": results}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=6868)
