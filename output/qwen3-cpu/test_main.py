"""HTTP contract regression tests using fake model outputs, not real inference."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

import numpy as np
import torch
from fastapi.testclient import TestClient


class FakeEmbedding:
    def __init__(self, *args, **kwargs):
        pass

    def eval(self):
        return self

    def encode(self, inputs, **kwargs):
        dim = kwargs["truncate_dim"]
        vectors = np.tile(np.arange(1, dim + 1, dtype=np.float32), (len(inputs), 1))
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


class FakeReranker:
    def __init__(self, *args, **kwargs):
        pass

    def eval(self):
        return self

    def predict(self, pairs, **kwargs):
        return kwargs["activation_fn"](torch.tensor([-2.0, 3.0][:len(pairs)])).numpy()


fake_st = types.ModuleType("sentence_transformers")
fake_st.SentenceTransformer = FakeEmbedding
fake_st.CrossEncoder = FakeReranker
spec = importlib.util.spec_from_file_location("cpu_delivery_main", Path(__file__).with_name("main.py"))
service = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = service
with patch.dict(sys.modules, {"sentence_transformers": fake_st}), contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(service)
client = TestClient(service.app)


class APIContractTests(unittest.TestCase):
    def test_health(self):
        self.assertEqual(client.get("/health").json(), {"status": "ok", "version": "1.0.1"})

    def test_model_names(self):
        self.assertEqual({x["id"] for x in client.get("/v1/models").json()["data"]}, {"Qwen3-Embedding-4B", "Qwen3-Reranker-4B"})

    def test_embedding_default_dimension(self):
        response = client.post("/v1/embeddings", json={"model": "Qwen3-Embedding-4B", "input": "test"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["data"][0]["embedding"]), 2560)

    def test_embedding_batch_dimension_and_unit_length(self):
        response = client.post("/v1/embeddings", json={"input": ["one", "two"], "dimensions": 128})
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual([x["index"] for x in data], [0, 1])
        for item in data:
            self.assertEqual(len(item["embedding"]), 128)
            self.assertAlmostEqual(sum(x * x for x in item["embedding"]), 1.0, places=5)

    def test_rerank_documents_results_scores_indices_and_top_n(self):
        response = client.post("/v1/rerank", json={"model": "Qwen3-Reranker-4B", "query": "test", "documents": ["irrelevant", "relevant"], "top_n": 1})
        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["index"], 1)
        self.assertEqual(results[0]["document"]["text"], "relevant")
        self.assertAlmostEqual(results[0]["relevance_score"], float(torch.sigmoid(torch.tensor(3.0))), places=6)

    def test_openapi_expects_documents(self):
        schema = client.get("/openapi.json").json()["components"]["schemas"]["RerankRequest"]
        self.assertIn("documents", schema["required"])
        self.assertNotIn("passages", schema["properties"])

    def test_request_validation(self):
        for path, body in [
            ("/v1/embeddings", {"input": "test", "model": "wrong"}),
            ("/v1/embeddings", {"input": "test", "dimensions": 2561}),
            ("/v1/rerank", {"query": "test", "passages": ["text"]}),
            ("/v1/rerank", {"query": "test", "documents": ["text"], "top_n": 0}),
        ]:
            with self.subTest(path=path, body=body):
                self.assertEqual(client.post(path, json=body).status_code, 422)


if __name__ == "__main__":
    unittest.main()
