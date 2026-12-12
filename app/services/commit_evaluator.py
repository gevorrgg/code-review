"""
@brief Sends a commit to Claude and returns its structured engineering review.
"""
from typing import Protocol

import anthropic

from app.core.config import settings
from app.schemas.commit_evaluation import AiCommitReview, CommitEvaluation, CommitSubmission
from app.schemas.project import Project
from app.services.commit_evaluation_prompt import (
    COMMIT_EVALUATION_SYSTEM_PROMPT,
    build_commit_evaluation_request,
)
from app.services.errors import CommitEvaluationUnavailableError

## Beta that lets the API retry a refused request on another model within the same call.
SERVER_SIDE_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class CommitEvaluator(Protocol):
    """
    @brief Anything that can review a commit. Lets tests substitute a fake for Claude.
    """

    model_name: str

    async def review_commit(
        self,
        project: Project,
        recent_evaluations: list[CommitEvaluation],
        commit: CommitSubmission,
    ) -> AiCommitReview: ...


class ClaudeCommitEvaluator:
    """
    @brief Reviews commits with Claude using structured output validated against AiCommitReview.
    """

    def __init__(self, client: anthropic.AsyncAnthropic, model_name: str, effort: str) -> None:
        """
        @param client Anthropic client; credentials are resolved from the environment.
        @param model_name Claude model ID, e.g. "claude-opus-5-5".
        @param effort Reasoning effort: low, medium, high, xhigh or max.
        """
        self._client = client
        self.model_name = model_name
        self._effort = effort

    async def review_commit(
        self,
        project: Project,
        recent_evaluations: list[CommitEvaluation],
        commit: CommitSubmission,
    ) -> AiCommitReview:
        """
        @brief Asks Claude to evaluate one commit in the context of its project.

        @param project Project the commit belongs to.
        @param recent_evaluations Earlier evaluations, used to avoid double-counting.
        @param commit The commit to evaluate.
        @return Review validated against the AiCommitReview schema.
        @throws CommitEvaluationUnavailableError When the API fails, the model declines,
                or the response cannot be parsed.
        """
        self.ensure_credentials_are_configured()
        request_text = build_commit_evaluation_request(project, recent_evaluations, commit)
        try:
            response = await self._client.beta.messages.parse(
                model=self.model_name,
                max_tokens=16000,
                system=COMMIT_EVALUATION_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": request_text}],
                output_format=AiCommitReview,
                output_config={"effort": self._effort},
                betas=[SERVER_SIDE_FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.APIError as error:
            raise CommitEvaluationUnavailableError(f"Claude API request failed: {error}") from error

        if response.stop_reason == "refusal":
            raise CommitEvaluationUnavailableError("The model declined to evaluate this commit.")
        if response.stop_reason == "max_tokens" or response.parsed_output is None:
            raise CommitEvaluationUnavailableError("The model did not return a complete review.")
        return response.parsed_output

    def ensure_credentials_are_configured(self) -> None:
        """
        @brief Fails with a clear message when no Claude credentials were found.

        @throws CommitEvaluationUnavailableError When the client has no API key, auth token
                or credentials (for example from `ant auth login`).
        @note Without this check the SDK raises a TypeError at request time, which would
              surface as an unexplained 500 response.
        """
        client_has_credentials = any(
            [self._client.api_key, self._client.auth_token, self._client.credentials]
        )
        if not client_has_credentials:
            raise CommitEvaluationUnavailableError(
                "Claude credentials are not configured: run `ant auth login` or set ANTHROPIC_API_KEY."
            )


_claude_commit_evaluator: ClaudeCommitEvaluator | None = None


def get_commit_evaluator() -> CommitEvaluator:
    """
    @brief FastAPI dependency returning a shared Claude evaluator, created on first use.
    """
    global _claude_commit_evaluator
    if _claude_commit_evaluator is None:
        _claude_commit_evaluator = ClaudeCommitEvaluator(
            client=anthropic.AsyncAnthropic(),
            model_name=settings.EVALUATION_MODEL,
            effort=settings.EVALUATION_EFFORT,
        )
    return _claude_commit_evaluator
