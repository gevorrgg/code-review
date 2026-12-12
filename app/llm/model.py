"""
@brief The single place where the language model is chosen.

Switching the LLM normally needs no code change, only .env:

    LLM_PROVIDER=ollama          # free, local (default)
    LLM_MODEL=qwen3:8b

    LLM_PROVIDER=claude          # paid, best quality
    LLM_MODEL=claude-opus-5-5

To add another provider: implement LanguageModel (app/llm/base.py) in a new module,
then add one entry to LANGUAGE_MODEL_FACTORIES and DEFAULT_MODEL_IDS below.
"""
from collections.abc import Callable

import anthropic
import ollama

from app.core.config import settings
from app.llm.base import LanguageModel
from app.llm.claude import ClaudeLanguageModel
from app.llm.ollama import OllamaLanguageModel


def create_claude_model(model_id: str) -> LanguageModel:
    return ClaudeLanguageModel(anthropic.AsyncAnthropic(), model_id, effort=settings.CLAUDE_EFFORT)


def create_ollama_model(model_id: str) -> LanguageModel:
    return OllamaLanguageModel(ollama.AsyncClient(host=settings.OLLAMA_URL), model_id)


## Provider name (LLM_PROVIDER) → function that builds the model.
LANGUAGE_MODEL_FACTORIES: dict[str, Callable[[str], LanguageModel]] = {
    "claude": create_claude_model,
    "ollama": create_ollama_model,
}

## Model used when LLM_MODEL is empty.
DEFAULT_MODEL_IDS: dict[str, str] = {
    "claude": "claude-opus-5-5",
    "ollama": "qwen3:8b",
}


def create_language_model() -> LanguageModel:
    """
    @brief Builds the language model selected by LLM_PROVIDER and LLM_MODEL.
    @throws ValueError When LLM_PROVIDER names an unknown provider.
    """
    provider = settings.LLM_PROVIDER
    if provider not in LANGUAGE_MODEL_FACTORIES:
        known_providers = ", ".join(LANGUAGE_MODEL_FACTORIES)
        raise ValueError(f"Unknown LLM_PROVIDER {provider!r}; expected one of: {known_providers}")

    model_id = settings.LLM_MODEL or DEFAULT_MODEL_IDS[provider]
    return LANGUAGE_MODEL_FACTORIES[provider](model_id)


_language_model: LanguageModel | None = None


def get_language_model() -> LanguageModel:
    """
    @brief FastAPI dependency returning the shared language model, created on first use.
    """
    global _language_model
    if _language_model is None:
        _language_model = create_language_model()
    return _language_model
