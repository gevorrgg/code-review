"""
@brief Storage of projects and their cumulative engineering score.
"""
import uuid
from datetime import UTC, datetime
from typing import Protocol

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.core.database import PROJECTS_COLLECTION
from app.schemas.project import Project, ProjectCreate


class ProjectRepository(Protocol):
    """@brief Persistence operations for projects. Tests substitute an in-memory implementation."""

    async def create(self, project_data: ProjectCreate) -> Project: ...

    async def get(self, project_id: str) -> Project | None: ...

    async def apply_commit_score(
        self,
        project_id: str,
        score_adjustment: float,
        new_engineering_decisions: list[str],
        max_recorded_decisions: int,
    ) -> float: ...


class MongoProjectRepository:
    """@brief ProjectRepository backed by the MongoDB "projects" collection."""

    def __init__(self, database: AsyncDatabase) -> None:
        self._projects = database[PROJECTS_COLLECTION]

    async def create(self, project_data: ProjectCreate) -> Project:
        """
        @brief Stores a new project with a score of zero.
        @return The created project.
        """
        project = Project(
            id=str(uuid.uuid4()),
            **project_data.model_dump(),
            recorded_engineering_decisions=[],
            cumulative_score=0.0,
            evaluated_commit_count=0,
            created_at=datetime.now(UTC),
        )
        await self._projects.insert_one(project_to_document(project))
        return project

    async def get(self, project_id: str) -> Project | None:
        """@return The project, or None if it does not exist."""
        document = await self._projects.find_one({"_id": project_id})
        return project_from_document(document) if document else None

    async def apply_commit_score(
        self,
        project_id: str,
        score_adjustment: float,
        new_engineering_decisions: list[str],
        max_recorded_decisions: int,
    ) -> float:
        """
        @brief Atomically adds a commit's score to the project and records its decisions.

        @param project_id Project to update.
        @param score_adjustment Signed score change of the evaluated commit.
        @param new_engineering_decisions Decisions to append to the project's context.
        @param max_recorded_decisions Only this many most recent decisions are kept.
        @return The project's cumulative score after the update.
        @throws LookupError When the project no longer exists.

        @note A single atomic $inc keeps the score correct when several commits of the same
              project are evaluated concurrently.
        """
        updated_document = await self._projects.find_one_and_update(
            {"_id": project_id},
            {
                "$inc": {"cumulative_score": score_adjustment, "evaluated_commit_count": 1},
                "$push": {
                    "recorded_engineering_decisions": {
                        "$each": new_engineering_decisions,
                        "$slice": -max_recorded_decisions,
                    }
                },
            },
            return_document=ReturnDocument.AFTER,
        )
        if updated_document is None:
            raise LookupError(f"Project {project_id} disappeared during evaluation")
        return round(updated_document["cumulative_score"], 1)


def project_to_document(project: Project) -> dict:
    """@brief Converts a Project into a MongoDB document (id is stored as _id)."""
    document = project.model_dump(exclude={"id"})
    document["_id"] = project.id
    return document


def project_from_document(document: dict) -> Project:
    """
    @brief Converts a MongoDB document back into a Project.
    @note The score is rounded because repeated floating-point $inc (e.g. 0.1 + 0.2) drifts slightly.
    """
    fields = {key: value for key, value in document.items() if key != "_id"}
    fields["cumulative_score"] = round(fields["cumulative_score"], 1)
    return Project(id=document["_id"], **fields)
