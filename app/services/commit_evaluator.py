"""
@brief Reviews a commit with whichever language model is configured in app/llm/model.py.
"""
from fastapi import Depends

from app.llm.base import LanguageModel, LanguageModelUnavailableError
from app.llm.model import get_language_model
from app.schemas.commit_evaluation import AiCommitReview, CommitEvaluation, CommitSubmission
from app.schemas.project import Project
from app.services.commit_evaluation_prompt import (
    COMMIT_EVALUATION_SYSTEM_PROMPT,
    build_commit_evaluation_request,
)
from app.services.errors import CommitEvaluationUnavailableError


class CommitEvaluator:
    """
    @brief Turns a commit and its project context into a structured AI review.

    It owns the prompts; the language model only answers them. This keeps every
    LLM provider interchangeable.
    """

    def __init__(self, language_model: LanguageModel) -> None:
        self._language_model = language_model

    @property
    def model_name(self) -> str:
        """@brief Identifier of the model that produces the reviews, stored with each evaluation."""
        return self._language_model.name

    async def review_commit(
        self,
        project: Project,
        recent_evaluations: list[CommitEvaluation],
        commit: CommitSubmission,
    ) -> AiCommitReview:
        """
        @brief Asks the language model to evaluate one commit in the context of its project.

        @param project Project the commit belongs to.
        @param recent_evaluations Earlier evaluations, used to avoid double-counting.
        @param commit The commit to evaluate.
        @return Review validated against the AiCommitReview schema.
        @throws CommitEvaluationUnavailableError When the model cannot produce a valid review.
        """
        request_text = build_commit_evaluation_request(project, recent_evaluations, commit)
        try:
            return await self._language_model.generate_structured_output(
                system_prompt=COMMIT_EVALUATION_SYSTEM_PROMPT,
                user_prompt=request_text,
                output_schema=AiCommitReview,
            )
        except LanguageModelUnavailableError as error:
            raise CommitEvaluationUnavailableError(str(error)) from error


def get_commit_evaluator(language_model: LanguageModel = Depends(get_language_model)) -> CommitEvaluator:
    """@brief FastAPI dependency: a CommitEvaluator using the configured language model."""
    return CommitEvaluator(language_model)
