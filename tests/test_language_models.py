import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import ollama
import pytest

from app.core.config import settings
from app.llm.base import LanguageModelUnavailableError
from app.llm.claude import ClaudeLanguageModel
from app.llm.model import create_language_model
from app.llm.ollama import OllamaLanguageModel
from app.schemas.commit_evaluation import AiCommitReview, CommitSubmission
from app.schemas.project import Project
from app.services.commit_evaluator import CommitEvaluator
from app.services.errors import CommitEvaluationUnavailableError

VALID_REVIEW_JSON = (
    '{"summary": "ok", "insufficient_information": false, "adjustments": [],'
    ' "engineering_decisions_to_remember": []}'
)


def make_project() -> Project:
    return Project(
        id="p", name="demo", description="", engineering_conventions=[], recorded_engineering_decisions=[],
        cumulative_score=0, evaluated_commit_count=0, created_at=datetime.now(UTC),
    )


class FakeOllamaClient:
    """Stands in for ollama.AsyncClient: returns a fixed answer or raises a fixed error."""

    def __init__(self, answer: str | None = None, error: Exception | None = None) -> None:
        self.answer, self.error, self.received_format = answer, error, None

    async def chat(self, model, messages, format, options):
        self.received_format = format
        if self.error:
            raise self.error
        return SimpleNamespace(message=SimpleNamespace(content=self.answer))


def generate_review(language_model) -> AiCommitReview:
    return asyncio.run(language_model.generate_structured_output("system", "user", AiCommitReview))


@pytest.mark.parametrize(
    ("provider", "configured_model", "expected_name"),
    [
        ("ollama", "", "ollama/qwen3:8b"),
        ("ollama", "llama3.2:3b", "ollama/llama3.2:3b"),
        ("claude", "", "claude/claude-opus-5-5"),
    ],
)
def test_provider_is_selected_from_settings(monkeypatch, provider, configured_model, expected_name):
    monkeypatch.setattr(settings, "LLM_PROVIDER", provider)
    monkeypatch.setattr(settings, "LLM_MODEL", configured_model)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")  # the Claude client only needs some credential to build
    assert create_language_model().name == expected_name


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "unknown")
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
        create_language_model()


def test_ollama_answer_is_constrained_to_the_schema_and_validated():
    client = FakeOllamaClient(answer=VALID_REVIEW_JSON)
    review = generate_review(OllamaLanguageModel(client, "qwen3:8b"))
    assert review.summary == "ok"
    assert client.received_format == AiCommitReview.model_json_schema()


@pytest.mark.parametrize(
    ("client", "expected_message"),
    [
        (FakeOllamaClient(answer='{"summary": "missing fields"}'), "does not match the expected format"),
        (FakeOllamaClient(answer=""), "empty answer"),
        (FakeOllamaClient(error=ollama.ResponseError("model not found", 404)), "ollama pull qwen3:8b"),
        (FakeOllamaClient(error=ConnectionError("refused")), "ollama serve"),
    ],
)
def test_ollama_failures_explain_what_to_do(client, expected_message):
    with pytest.raises(LanguageModelUnavailableError, match=expected_message):
        generate_review(OllamaLanguageModel(client, "qwen3:8b"))


def test_claude_without_credentials_gives_a_clear_error_instead_of_a_crash():
    client_without_credentials = SimpleNamespace(api_key=None, auth_token=None, credentials=None)
    with pytest.raises(LanguageModelUnavailableError, match="credentials are not configured"):
        generate_review(ClaudeLanguageModel(client_without_credentials, "claude-opus-5-5", "high"))


def test_commit_evaluator_reports_model_failures_as_evaluation_unavailable():
    failing_model = OllamaLanguageModel(FakeOllamaClient(error=ConnectionError("refused")), "qwen3:8b")
    evaluator = CommitEvaluator(failing_model)

    assert evaluator.model_name == "ollama/qwen3:8b"
    with pytest.raises(CommitEvaluationUnavailableError, match="ollama serve"):
        asyncio.run(evaluator.review_commit(make_project(), [], CommitSubmission(commit_sha="abc1234", diff="+x")))
