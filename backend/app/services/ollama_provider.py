"""Local Ollama provider. Uses Ollama's localhost HTTP API without API keys."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.services.llm_provider import LLMProvider, LLMProviderError


class OllamaProvider(LLMProvider):
    def __init__(self) -> None:
        self.base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        self.model = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
        self.timeout = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "180"))

    def generate_response(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            raise LLMProviderError(
                f"Ollama returned HTTP {error.code}: {details[:500]}"
            ) from error
        except URLError as error:
            raise LLMProviderError(
                "Cannot connect to Ollama at "
                f"{self.base_url}. Is Ollama installed and running?"
            ) from error
        except TimeoutError as error:
            raise LLMProviderError(
                f"Ollama request timed out after {self.timeout} seconds"
            ) from error
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise LLMProviderError("Ollama returned an invalid JSON response") from error

        answer = result.get("message", {}).get("content", "")
        if not isinstance(answer, str) or not answer.strip():
            raise LLMProviderError("Ollama returned an empty response")
        return answer.strip()
