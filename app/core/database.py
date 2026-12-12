"""
@brief MongoDB connection lifecycle and access for request handlers.
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import settings

PROJECTS_COLLECTION = "projects"
COMMIT_EVALUATIONS_COLLECTION = "commit_evaluations"


@asynccontextmanager
async def mongodb_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    @brief Opens the MongoDB connection on startup and closes it on shutdown.

    The database handle is stored in app.state so request handlers can reach it
    through get_database().

    @param app The FastAPI application being started.
    """
    mongo_client: AsyncMongoClient = AsyncMongoClient(settings.MONGODB_URL, tz_aware=True)
    database = mongo_client[settings.MONGODB_DATABASE]
    await ensure_indexes(database)
    app.state.database = database
    try:
        yield
    finally:
        await mongo_client.close()


async def ensure_indexes(database: AsyncDatabase) -> None:
    """
    @brief Creates the indexes the service relies on (idempotent).

    @note The unique (project_id, commit_sha) index is what guarantees that a commit
          is scored at most once, even when two evaluation requests race each other.
    """
    evaluations = database[COMMIT_EVALUATIONS_COLLECTION]
    await evaluations.create_index(
        [("project_id", ASCENDING), ("commit_sha", ASCENDING)], unique=True
    )
    await evaluations.create_index([("project_id", ASCENDING), ("evaluated_at", DESCENDING)])


def get_database(request: Request) -> AsyncDatabase:
    """
    @brief FastAPI dependency returning the database opened by mongodb_lifespan().
    """
    return request.app.state.database
