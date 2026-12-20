"""Configuration for an OpenAI-compatible LLM and embedding service."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class AgentSettings:
    api_key: str
    base_url: str
    chat_model: str
    embedding_model: str
    timeout_seconds: int = 180

    @classmethod
    def from_env(cls) -> "AgentSettings":
        return cls(
            api_key=os.getenv("LLM_API_KEY", "").strip(),
            base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            chat_model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip(),
            embedding_model=os.getenv("LLM_EMBEDDING_MODEL", "text-embedding-3-small").strip(),
            timeout_seconds=int(os.getenv("LLM_TIMEOUT_SECONDS", "180")),
        )

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.base_url and self.chat_model and self.embedding_model)
