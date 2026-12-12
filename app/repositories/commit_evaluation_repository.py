"""
@brief Storage of individual commit evaluations (the project's score history).
"""
from typing import Protocol

from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.database import COMMIT_EVALUATIONS_COLLECTION
from app.schemas.commit_evaluation import CommitEvaluation
from app.services.errors import CommitAlreadyEvaluatedError


class CommitEvaluationRepository(Protocol):
    """@brief Persistence operations for commit evaluations. Tests substitute an in-memory implementation."""

    async def is_commit_evaluated(self, project_id: str, commit_sha: str) -> bool: ...

    async def insert(self, evaluation: CommitEvaluation) -> None: ...

    async def set_cumulative_score_after(self, evaluation_id: str, cumulative_score: float) -> None: ...

    async def list_recent(self, project_id: str, limit: int) -> list[CommitEvaluation]: ...


class MongoCommitEvaluationRepository:
    """@brief CommitEvaluationRepository backed by the MongoDB "commit_evaluations" collection."""

    def __init__(self, database: AsyncDatabase) -> None:
        self._evaluations = database[COMMIT_EVALUATIONS_COLLECTION]

    async def is_commit_evaluated(self, project_id: str, commit_sha: str) -> bool:
        """@return True if this commit already has an evaluation in the project."""
        existing = await self._evaluations.find_one(
            {"project_id": project_id, "commit_sha": commit_sha}, projection={"_id": 1}
        )
        return existing is not None

    async def insert(self, evaluation: CommitEvaluation) -> None:
        """
        @brief Stores a new evaluation.
        @throws CommitAlreadyEvaluatedError When the commit was evaluated concurrently by another
                request; the unique (project_id, commit_sha) index detects this.
        """
        document = evaluation.model_dump(exclude={"id"})
        document["_id"] = evaluation.id
        try:
            await self._evaluations.insert_one(document)
        except DuplicateKeyError as error:
            raise CommitAlreadyEvaluatedError(evaluation.commit_sha) from error

    async def set_cumulative_score_after(self, evaluation_id: str, cumulative_score: float) -> None:
        """@brief Records the project score reached right after this evaluation was applied."""
        await self._evaluations.update_one(
            {"_id": evaluation_id}, {"$set": {"cumulative_score_after": cumulative_score}}
        )

    async def list_recent(self, project_id: str, limit: int) -> list[CommitEvaluation]:
        """@return Up to `limit` evaluations of the project, newest first."""
        cursor = (
            self._evaluations.find({"project_id": project_id})
            .sort("evaluated_at", DESCENDING)
            .limit(limit)
        )
        return [evaluation_from_document(document) async for document in cursor]


def evaluation_from_document(document: dict) -> CommitEvaluation:
    """@brief Converts a MongoDB document into a CommitEvaluation (_id becomes id)."""
    fields = {key: value for key, value in document.items() if key != "_id"}
    return CommitEvaluation(id=document["_id"], **fields)
