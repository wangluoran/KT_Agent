"""Synchronous client for a Cohere-compatible reranking endpoint."""
from __future__ import annotations

import json
import math
import threading
from urllib.request import Request, urlopen

_REQUEST_LOCK = threading.Lock()


class Reranker:
    def __init__(self, url, model, api_key=""):
        self.url, self.model, self.api_key = url, model, api_key

    def score(self, query, documents):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = {"model": self.model, "query": query, "documents": documents,
                "return_documents": False}
        request = Request(self.url, data=json.dumps(body).encode(), headers=headers, method="POST")
        with _REQUEST_LOCK, urlopen(request, timeout=30) as response:
            results = json.load(response)["results"]
        scores = {}
        for row in results:
            index, value = row["index"], row["relevance_score"]
            if (type(index) is not int or not 0 <= index < len(documents) or index in scores
                    or type(value) not in (int, float) or not math.isfinite(value)):
                raise ValueError("Invalid reranker result")
            scores[index] = value
        if len(scores) != len(documents):
            raise ValueError("Incomplete reranker result")
        return [scores[index] for index in range(len(documents))]
