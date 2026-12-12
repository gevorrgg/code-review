"""
@brief In-memory stand-ins for MongoDB repositories and the Claude evaluator, used by the API tests.
"""
import uuid
from datetime import UTC, datetime

from app.schemas.commit_evaluation import AiCommitReview, CommitEvaluation, CommitSubmission
from app.schemas.project import Project, ProjectCreate
from app.services.errors import CommitAlreadyEvaluatedError, CommitEvaluationUnavailableError


class InMemoryProjectRepository:
    def __init__(self) -> None:
        self.projects: dict[str, Project] = {}

    async def create(self, project_data: ProjectCreate) -> Project:
        project = Project(
            id=str(uuid.uuid4()),
            **project_data.model_dump(),
            recorded_engineering_decisions=[],
            cumulative_score=0.0,
            evaluated_commit_count=0,
            created_at=datetime.now(UTC),
        )
        self.projects[project.id] = project
        return project

    async def get(self, project_id: str) -> Project | None:
        return self.projects.get(project_id)

    async def apply_commit_score(
        self, project_id, score_adjustment, new_engineering_decisions, max_recorded_decisions
    ) -> float:
        project = self.projects[project_id]
        project.cumulative_score = round(project.cumulative_score + score_adjustment, 1)
        project.evaluated_commit_count += 1
        decisions = project.recorded_engineering_decisions + new_engineering_decisions
        project.recorded_engineering_decisions = decisions[-max_recorded_decisions:]
        return project.cumulative_score


class InMemoryCommitEvaluationRepository:
    def __init__(self) -> None:
        self.evaluations: list[CommitEvaluation] = []

    async def is_commit_evaluated(self, project_id: str, commit_sha: str) -> bool:
        # Exact match, like the MongoDB query: the fake must not normalize what the real
        # repository does not, or API tests would hide case bugs.
        return any(
            evaluation.project_id == project_id and evaluation.commit_sha == commit_sha
            for evaluation in self.evaluations
        )

    async def insert(self, evaluation: CommitEvaluation) -> None:
        if await self.is_commit_evaluated(evaluation.project_id, evaluation.commit_sha):
            raise CommitAlreadyEvaluatedError(evaluation.commit_sha)
        self.evaluations.append(evaluation)

    async def set_cumulative_score_after(self, evaluation_id: str, cumulative_score: float) -> None:
        for evaluation in self.evaluations:
            if evaluation.id == evaluation_id:
                evaluation.cumulative_score_after = cumulative_score

    async def list_recent(self, project_id: str, limit: int) -> list[CommitEvaluation]:
        project_evaluations = [e for e in self.evaluations if e.project_id == project_id]
        return list(reversed(project_evaluations))[:limit]


class ScriptedCommitEvaluator:
    """
    @brief Returns pre-defined reviews in order instead of calling Claude,
           and remembers what context each call received.
    """

    model_name = "scripted-test-evaluator"

    def __init__(self) -> None:
        self.reviews_to_return: list[AiCommitReview | Exception] = []
        self.received_history_sizes: list[int] = []

    async def review_commit(
        self, project: Project, recent_evaluations: list[CommitEvaluation], commit: CommitSubmission
    ) -> AiCommitReview:
        self.received_history_sizes.append(len(recent_evaluations))
        if not self.reviews_to_return:
            raise CommitEvaluationUnavailableError("no scripted review left")
        next_review = self.reviews_to_return.pop(0)
        if isinstance(next_review, Exception):
            raise next_review
        return next_review
