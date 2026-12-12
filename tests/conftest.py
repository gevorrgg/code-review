import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_commit_evaluation_repository, get_project_repository
from app.main import app
from app.services.commit_evaluator import get_commit_evaluator
from tests.fakes import (
    InMemoryCommitEvaluationRepository,
    InMemoryProjectRepository,
    ScriptedCommitEvaluator,
)


@pytest.fixture
def commit_evaluator() -> ScriptedCommitEvaluator:
    return ScriptedCommitEvaluator()


@pytest.fixture
def client(commit_evaluator):
    """
    API client wired to in-memory storage and a scripted evaluator.
    TestClient is used without a `with` block, so the MongoDB lifespan does not start.
    """
    project_repository = InMemoryProjectRepository()
    evaluation_repository = InMemoryCommitEvaluationRepository()
    app.dependency_overrides[get_project_repository] = lambda: project_repository
    app.dependency_overrides[get_commit_evaluation_repository] = lambda: evaluation_repository
    app.dependency_overrides[get_commit_evaluator] = lambda: commit_evaluator
    yield TestClient(app)
    app.dependency_overrides.clear()
