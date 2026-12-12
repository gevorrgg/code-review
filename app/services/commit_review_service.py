"""
@brief The commit evaluation workflow: review a commit, score it, store it, update the project.
"""
import uuid
from datetime import UTC, datetime

from app.core.config import settings
from app.repositories.commit_evaluation_repository import CommitEvaluationRepository
from app.repositories.project_repository import ProjectRepository
from app.schemas.commit_evaluation import AiCommitReview, CommitEvaluation, CommitSubmission
from app.schemas.project import Project
from app.services.commit_evaluator import CommitEvaluator
from app.services.commit_scoring import calculate_commit_score_adjustment
from app.services.errors import CommitAlreadyEvaluatedError, ProjectNotFoundError


class CommitReviewService:
    """
    @brief Coordinates the evaluation of commits and the project's cumulative score.
    """

    def __init__(
        self,
        project_repository: ProjectRepository,
        evaluation_repository: CommitEvaluationRepository,
        commit_evaluator: CommitEvaluator,
    ) -> None:
        self._projects = project_repository
        self._evaluations = evaluation_repository
        self._evaluator = commit_evaluator

    async def evaluate_commit(self, project_id: str, commit: CommitSubmission) -> CommitEvaluation:
        """
        @brief Evaluates a commit and adds its score to the project.

        @param project_id Project the commit belongs to.
        @param commit The commit to evaluate.
        @return The stored evaluation, including the project's score after this commit.
        @throws ProjectNotFoundError The project does not exist.
        @throws CommitAlreadyEvaluatedError The commit was already scored for this project.
        @throws CommitEvaluationUnavailableError The language model could not review the commit.

        @warning The evaluation and the project score are two separate MongoDB writes. If the
                 process dies between them, the evaluation stays stored with
                 cumulative_score_after = None and its score is not added to the project.
        """
        project = await self.get_project(project_id)
        await self.ensure_commit_not_yet_evaluated(project_id, commit.commit_sha)

        recent_evaluations = await self._evaluations.list_recent(
            project_id, limit=settings.EVALUATION_HISTORY_SIZE
        )
        review = await self._evaluator.review_commit(project, recent_evaluations, commit)
        score_adjustment = calculate_commit_score_adjustment(review)

        evaluation = self.build_evaluation(project_id, commit, review, score_adjustment)
        await self.persist_evaluation_and_update_project_score(evaluation, review)
        return evaluation

    async def get_project(self, project_id: str) -> Project:
        """
        @return The project.
        @throws ProjectNotFoundError The project does not exist.
        """
        project = await self._projects.get(project_id)
        if project is None:
            raise ProjectNotFoundError(project_id)
        return project

    async def list_evaluations(self, project_id: str, limit: int) -> list[CommitEvaluation]:
        """
        @return The project's most recent evaluations, newest first.
        @throws ProjectNotFoundError The project does not exist.
        """
        await self.get_project(project_id)
        return await self._evaluations.list_recent(project_id, limit=limit)

    async def ensure_commit_not_yet_evaluated(self, project_id: str, commit_sha: str) -> None:
        """
        @brief Rejects a repeated evaluation before paying for a model call.
        @throws CommitAlreadyEvaluatedError The commit already has an evaluation.
        """
        if await self._evaluations.is_commit_evaluated(project_id, commit_sha):
            raise CommitAlreadyEvaluatedError(commit_sha)

    def build_evaluation(
        self,
        project_id: str,
        commit: CommitSubmission,
        review: AiCommitReview,
        score_adjustment: float,
    ) -> CommitEvaluation:
        """@brief Combines the commit, the AI review and the computed score into a record to store."""
        return CommitEvaluation(
            id=str(uuid.uuid4()),
            project_id=project_id,
            commit_sha=commit.commit_sha,  # already lowercase: CommitSubmission normalizes it
            commit_message=commit.commit_message,
            author=commit.author,
            summary=review.summary,
            insufficient_information=review.insufficient_information,
            adjustments=review.adjustments,
            score_adjustment=score_adjustment,
            cumulative_score_after=None,
            evaluation_model=self._evaluator.model_name,
            evaluated_at=datetime.now(UTC),
        )

    async def persist_evaluation_and_update_project_score(
        self, evaluation: CommitEvaluation, review: AiCommitReview
    ) -> None:
        """
        @brief Stores the evaluation, then adds its score and decisions to the project.

        @note The evaluation is inserted first: its unique index rejects a concurrent duplicate
              before the project score is touched, so a commit can never be counted twice.
        """
        await self._evaluations.insert(evaluation)
        cumulative_score = await self._projects.apply_commit_score(
            evaluation.project_id,
            evaluation.score_adjustment,
            review.engineering_decisions_to_remember,
            max_recorded_decisions=settings.MAX_RECORDED_ENGINEERING_DECISIONS,
        )
        await self._evaluations.set_cumulative_score_after(evaluation.id, cumulative_score)
        evaluation.cumulative_score_after = cumulative_score
