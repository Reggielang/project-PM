"""Run on the model server after both vLLM services are ready.
Usage: python3 verify_vllm.py
This script performs real inference. It exits nonzero on failure.
"""
import json
import math
import time
import urllib.request


http = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request(url, payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    start = time.perf_counter()
    with http.open(req, timeout=180) as response:
        status = response.status
        raw = response.read()
    elapsed = time.perf_counter() - start
    print(f"{url} HTTP={status} seconds={elapsed:.3f}", flush=True)
    return json.loads(raw) if raw else None


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    targets = [
        ("http://127.0.0.1:6868", "Qwen3-Embedding-0.6B"),
        ("http://127.0.0.1:6869", "Qwen3-Reranker-0.6B"),
    ]
    for base, model in targets:
        request(base + "/health")
        catalog = request(base + "/v1/models")
        require(model in {entry["id"] for entry in catalog["data"]}, "Model name missing: " + model)

    embedding = request(targets[0][0] + "/v1/embeddings", {
        "model": "Qwen3-Embedding-0.6B",
        "input": ["Beijing is the capital of China.", "Bananas are fruit."],
        "encoding_format": "float",
    })
    vectors = sorted(embedding["data"], key=lambda item: item["index"])
    require([item["index"] for item in vectors] == [0, 1], "Invalid embedding indices")
    for item in vectors:
        vector = item["embedding"]
        require(len(vector) == 1024, "Expected 1024 embedding dimensions")
        require(all(math.isfinite(value) for value in vector), "Non-finite embedding value")
        norm = math.sqrt(sum(value * value for value in vector))
        require(abs(norm - 1) < 0.01, "Embedding is not L2-normalized")
    print("Embedding: count=2 dimensions=1024 finite=yes normalized=yes", flush=True)

    rerank = request(targets[1][0] + "/v1/rerank", {
        "model": "Qwen3-Reranker-0.6B",
        "query": "What is the capital of China?",
        "documents": ["Bananas are fruit.", "Beijing is the capital of China."],
        "top_n": 2,
    })
    results = rerank["results"]
    require(len(results) == 2, "Expected two rerank results")
    require({item["index"] for item in results} == {0, 1}, "Invalid rerank indices")
    scores = [item["relevance_score"] for item in results]
    require(all(math.isfinite(value) and 0 <= value <= 1 for value in scores), "Invalid rerank probabilities")
    require(scores == sorted(scores, reverse=True), "Rerank results are not sorted")
    require(results[0]["index"] == 1 and scores[0] > scores[1], "Relevant document did not rank first")
    print("Rerank:", json.dumps(results, ensure_ascii=True), flush=True)
    print("PASS: both services passed local API and simple relevance checks.")
    print("These timings cover short texts; benchmark real document batches separately.")


if __name__ == "__main__":
    main()
