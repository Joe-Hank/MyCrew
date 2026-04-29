"""Dashscope-compatible embedding function with batch size limiting."""

import os

import numpy as np
from openai import OpenAI
from crewai.rag.embeddings.providers.custom.embedding_callable import (
    CustomEmbeddingFunction,
)

DASHSCOPE_EMBEDDING_BATCH_LIMIT = 10


class DashscopeEmbeddingFunction(CustomEmbeddingFunction):
    """Calls dashscope embedding API in batches of ≤10 to respect API limits."""

    def __init__(self):
        self._client = OpenAI(
            api_key=os.getenv("OPENAI_API_KEY", ""),
            base_url=os.getenv(
                "OPENAI_API_BASE",
                "https://dashscope.aliyuncs.com/compatible-mode/v1",
            ),
        )
        self._model = "text-embedding-v3"

    def __call__(self, input):
        if not input:
            return []
        results = []
        for i in range(0, len(input), DASHSCOPE_EMBEDDING_BATCH_LIMIT):
            batch = input[i : i + DASHSCOPE_EMBEDDING_BATCH_LIMIT]
            response = self._client.embeddings.create(model=self._model, input=batch)
            results.extend(
                np.array(d.embedding, dtype=np.float32) for d in response.data
            )
        return results
