import httpx

MODEL = "gemini-embedding-001"
URL = "https://generativelanguage.googleapis.com/v1beta"


class EmbeddingClient:
    """The one place that turns a text into numbers (Google Gemini embeddings, free key from AI Studio)."""

    def __init__(self, api_key: str, url: str = URL):
        self.http = httpx.AsyncClient(base_url=url, headers={"x-goog-api-key": api_key},
                                      timeout=httpx.Timeout(10.0, connect=2.0))

    async def embed(self, texts: list[str], kind: str) -> list[list[float]]:
        """One call can carry many texts. kind is RETRIEVAL_DOCUMENT for a product and RETRIEVAL_QUERY for a search."""
        requests = [{"model": f"models/{MODEL}", "content": {"parts": [{"text": text}]},
                     "taskType": kind, "outputDimensionality": 768} for text in texts]
        response = await self.http.post(f"/models/{MODEL}:batchEmbedContents", json={"requests": requests})
        response.raise_for_status()
        return [item["values"] for item in response.json()["embeddings"]]

    async def close(self):
        await self.http.aclose()
