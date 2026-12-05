import os

from app.services.llm_provider import LLMProvider
from app.services.mock_llm_provider import MockLLMProvider
from app.services.ollama_provider import OllamaProvider


class LLMService:
    def __init__(self, provider: LLMProvider | None = None):
        if provider is not None:
            self.provider = provider
            return

        provider_name = os.getenv("LLM_PROVIDER", "mock").strip().lower()

        if provider_name == "mock":
            self.provider = MockLLMProvider()
        elif provider_name == "ollama":
            self.provider = OllamaProvider()
        else:
            raise ValueError(
                f"Unsupported LLM provider: {provider_name}. "
                "Use 'ollama' for local inference or 'mock' for tests."
            )

    def generate_response(self, messages: list[dict[str, str]]) -> str:
        return self.provider.generate_response(messages)
