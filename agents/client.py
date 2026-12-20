"""Small OpenAI-compatible HTTP client; credentials stay in local environment settings."""

import json
import math
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import AgentSettings


class OpenAICompatibleClient:
    """Call chat-completion and embedding endpoints without implicit fallbacks."""

    def __init__(self, settings: AgentSettings | None = None):
        self.settings = settings or AgentSettings.from_env()

    def _post(self, path: str, payload: dict) -> dict:
        if not self.settings.configured:
            raise RuntimeError(
                "LLM is not configured. Set LLM_API_KEY in your local .env file."
            )
        request = Request(
            f"{self.settings.base_url}/{path.lstrip('/')}",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.settings.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.settings.timeout_seconds) as response:
                body = response.read().decode("utf-8")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"LLM service returned HTTP {exc.code}: {detail}") from exc
        except TimeoutError as exc:
            raise RuntimeError(
                f"LLM service timed out after {self.settings.timeout_seconds} seconds "
                "waiting for a response."
            ) from exc
        except URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise RuntimeError(
                    f"LLM service timed out after {self.settings.timeout_seconds} seconds "
                    "waiting for a response."
                ) from exc
            raise RuntimeError(f"Could not reach the configured LLM service: {exc}") from exc
        except OSError as exc:
            raise RuntimeError(f"Could not reach the configured LLM service: {exc}") from exc
        try:
            data = json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError("LLM service returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise RuntimeError("LLM service response must be a JSON object")
        return data

    def chat_json(self, system_prompt: str, user_prompt: str) -> dict:
        json_system_prompt = (
            f"{system_prompt}\nReturn a valid json object that follows the requested schema."
        )
        response = self._post("chat/completions", {
            "model": self.settings.chat_model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": json_system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        })
        try:
            content = response["choices"][0]["message"]["content"]
            result = json.loads(content)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("LLM response did not contain a valid JSON object") from exc
        if not isinstance(result, dict):
            raise RuntimeError("LLM response must be a JSON object")
        return result

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self._post("embeddings", {
            "model": self.settings.embedding_model,
            "input": texts,
        })
        try:
            rows = sorted(response["data"], key=lambda row: row["index"])
            vectors = [[float(value) for value in row["embedding"]] for row in rows]
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("Embedding response had an invalid shape") from exc
        if len(vectors) != len(texts) or any(not vector for vector in vectors):
            raise RuntimeError("Embedding service returned a different number of vectors")
        dimension = len(vectors[0])
        if any(len(vector) != dimension for vector in vectors):
            raise RuntimeError("Embedding service returned vectors with inconsistent dimensions")
        if any(not math.isfinite(value) for vector in vectors for value in vector):
            raise RuntimeError("Embedding service returned non-finite values")
        return vectors
