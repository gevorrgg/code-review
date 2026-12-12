import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.schemas.commit_evaluation import CommitSubmission
from app.schemas.project import Project
from app.services.commit_evaluator import ClaudeCommitEvaluator
from app.services.errors import CommitEvaluationUnavailableError


def test_missing_credentials_give_a_clear_error_instead_of_a_crash():
    client_without_credentials = SimpleNamespace(api_key=None, auth_token=None, credentials=None)
    evaluator = ClaudeCommitEvaluator(client_without_credentials, "claude-opus-5-5", "high")
    project = Project(
        id="p", name="demo", description="", engineering_conventions=[], recorded_engineering_decisions=[],
        cumulative_score=0, evaluated_commit_count=0, created_at=datetime.now(UTC),
    )

    with pytest.raises(CommitEvaluationUnavailableError, match="credentials are not configured"):
        asyncio.run(evaluator.review_commit(project, [], CommitSubmission(commit_sha="abc1234", diff="+x")))
