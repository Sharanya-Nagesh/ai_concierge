# AI Concierge: free local Ollama provider patch

This patch enables local LLM inference through Ollama. It does not require an OpenAI or Gemini API key and does not add a Python package dependency (uses Python's standard library HTTP client).

## Files to copy into your repository

Copy the `backend/app/...` files into the matching paths in your project:

- `backend/app/services/ollama_provider.py` (new)
- `backend/app/services/llm_service.py` (replace)
- `backend/app/core/config.py` (replace; Gemini key becomes optional)

Keep `mock_llm_provider.py` and `llm_provider.py` unchanged. `openai_provider.py` can remain in the repository but is no longer selected by this patched service.

## Install Ollama on Windows

1. Install Ollama from https://ollama.com/download/windows and launch it.
2. In PowerShell, run:

   ```powershell
   ollama pull qwen2.5:3b
   ollama run qwen2.5:3b
   ```

   Ask it a quick question, then type `/bye` to exit the interactive chat. `qwen2.5:3b` is about 1.9 GB to download. If your computer has limited RAM, try `ollama pull llama3.2:1b` and set `OLLAMA_MODEL=llama3.2:1b` instead.

3. Copy the settings from `.env.ollama.example` into your existing `backend/.env`. Do not replace your existing `DATABASE_URL`, `SECRET_KEY`, or `QDRANT_URL` values. Set `LLM_PROVIDER=ollama` and remove any dependency on `OPENAI_API_KEY` for the active local provider.
4. Start FastAPI from the `backend` folder so its `.env` is loaded:

   ```powershell
   python -m uvicorn app.main:app --reload --env-file .env
   ```

5. Test `POST /chat/` in Swagger. Use a real conversation ID belonging to your user.

## Tests

For deterministic unit tests, set `LLM_PROVIDER=mock` in the test environment or inject `MockLLMProvider`. Ollama must be running only for integration tests that exercise the real local model.

## Cost note

Ollama local inference has no per-token API fee; it uses your computer's RAM/CPU/GPU and electricity. Other services in the project (database, Qdrant, hosting) are separate and may have their own free-tier limits or costs.
