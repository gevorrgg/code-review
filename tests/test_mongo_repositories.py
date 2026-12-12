"""
Integration tests for the MongoDB repositories.

They run against the MongoDB at MONGODB_URL in a throwaway database and are skipped
when no MongoDB is reachable, so the rest of the suite works without one.
"""
import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from app.core.config import settings
from app.core.database import ensure_indexes
from app.repositories.commit_evaluation_repository import MongoCommitEvaluationRepository
from app.repositories.project_repository import MongoProjectRepository
from app.schemas.commit_evaluation import CommitEvaluation, ScoreAdjustment
from app.schemas.project import ProjectCreate
from app.services.errors import CommitAlreadyEvaluatedError


def mongodb_is_reachable() -> bool:
    async def ping() -> bool:
        client = AsyncMongoClient(settings.MONGODB_URL, serverSelectionTimeoutMS=500)
        try:
            await client.admin.command("ping")
            return True
        except PyMongoError:
            return False
        finally:
            await client.close()

    return asyncio.run(ping())


pytestmark = pytest.mark.skipif(not mongodb_is_reachable(), reason="MongoDB is not reachable")


def run_with_test_database(test_body) -> None:
    """Runs an async test body against a fresh database that is dropped afterwards."""

    async def run() -> None:
        client = AsyncMongoClient(settings.MONGODB_URL, tz_aware=True)
        database_name = f"commit_review_test_{uuid.uuid4().hex[:8]}"
        database = client[database_name]
        try:
            await ensure_indexes(database)
            await test_body(database)
        finally:
            await client.drop_database(database_name)
            await client.close()

    asyncio.run(run())


def make_evaluation(project_id: str, commit_sha: str, evaluated_at: datetime) -> CommitEvaluation:
    return CommitEvaluation(
        id=str(uuid.uuid4()), project_id=project_id, commit_sha=commit_sha, commit_message="m",
        author="a", summary="s", insufficient_information=False,
        adjustments=[ScoreAdjustment(kind="improvement", category="tests", description="d", evidence="e", points=1)],
        score_adjustment=1.0, cumulative_score_after=None, evaluation_model="model", evaluated_at=evaluated_at,
    )


def test_project_score_accumulates_and_decisions_are_capped():
    async def body(database):
        projects = MongoProjectRepository(database)
        project = await projects.create(ProjectCreate(name="demo", engineering_conventions=["c"]))

        await projects.apply_commit_score(project.id, 0.1, ["d1", "d2"], max_recorded_decisions=2)
        score = await projects.apply_commit_score(project.id, 0.2, ["d3"], max_recorded_decisions=2)

        stored = await projects.get(project.id)
        assert score == 0.3  # no floating-point drift such as 0.30000000000000004
        assert stored.cumulative_score == 0.3
        assert stored.evaluated_commit_count == 2
        assert stored.recorded_engineering_decisions == ["d2", "d3"]
        assert stored.created_at.tzinfo is not None
        assert await projects.get("missing") is None

    run_with_test_database(body)


def test_missing_project_cannot_receive_a_score():
    async def body(database):
        with pytest.raises(LookupError):
            await MongoProjectRepository(database).apply_commit_score("missing", 1.0, [], 10)

    run_with_test_database(body)


def test_evaluations_are_unique_per_commit_and_listed_newest_first():
    async def body(database):
        evaluations = MongoCommitEvaluationRepository(database)
        now = datetime.now(UTC)
        older = make_evaluation("p1", "aaaaaaa", now - timedelta(minutes=1))
        newer = make_evaluation("p1", "bbbbbbb", now)
        await evaluations.insert(older)
        await evaluations.insert(newer)
        await evaluations.insert(make_evaluation("p2", "aaaaaaa", now))  # same SHA, other project: allowed

        with pytest.raises(CommitAlreadyEvaluatedError):
            await evaluations.insert(make_evaluation("p1", "aaaaaaa", now))

        await evaluations.set_cumulative_score_after(newer.id, 2.0)
        recent = await evaluations.list_recent("p1", limit=10)

        assert [evaluation.commit_sha for evaluation in recent] == ["bbbbbbb", "aaaaaaa"]
        assert recent[0].cumulative_score_after == 2.0
        assert await evaluations.is_commit_evaluated("p1", "aaaaaaa")
        assert not await evaluations.is_commit_evaluated("p1", "ccccccc")

    run_with_test_database(body)
