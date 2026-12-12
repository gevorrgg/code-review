"""
@brief FastAPI dependencies that assemble repositories and services for request handlers.
"""
from fastapi import Depends
from pymongo.asynchronous.database import AsyncDatabase

from app.core.database import get_database
from app.repositories.commit_evaluation_repository import (
    CommitEvaluationRepository,
    MongoCommitEvaluationRepository,
)
from app.repositories.project_repository import MongoProjectRepository, ProjectRepository
from app.services.commit_evaluator import CommitEvaluator, get_commit_evaluator
from app.services.commit_review_service import CommitReviewService


def get_project_repository(database: AsyncDatabase = Depends(get_database)) -> ProjectRepository:
    return MongoProjectRepository(database)


def get_commit_evaluation_repository(
    database: AsyncDatabase = Depends(get_database),
) -> CommitEvaluationRepository:
    return MongoCommitEvaluationRepository(database)


def get_commit_review_service(
    project_repository: ProjectRepository = Depends(get_project_repository),
    evaluation_repository: CommitEvaluationRepository = Depends(get_commit_evaluation_repository),
    commit_evaluator: CommitEvaluator = Depends(get_commit_evaluator),
) -> CommitReviewService:
    return CommitReviewService(project_repository, evaluation_repository, commit_evaluator)
