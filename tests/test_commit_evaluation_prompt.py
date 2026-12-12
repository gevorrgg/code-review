from datetime import UTC, datetime

from app.schemas.commit_evaluation import CommitEvaluation, CommitSubmission, ScoreAdjustment
from app.schemas.project import Project
from app.services.commit_evaluation_prompt import build_commit_evaluation_request


def test_request_contains_conventions_history_and_full_diff():
    project = Project(
        id="p1", name="demo", description="", engineering_conventions=["Use the repository layer"],
        recorded_engineering_decisions=["Mongo is the only storage"], cumulative_score=1.0,
        evaluated_commit_count=1, created_at=datetime.now(UTC),
    )
    previous = CommitEvaluation(
        id="e1", project_id="p1", commit_sha="abcdef1234567", commit_message="", author="",
        summary="Added retry logic", insufficient_information=False,
        adjustments=[ScoreAdjustment(kind="improvement", category="reliability",
                                     description="Retries on network errors", evidence="+retry", points=1)],
        score_adjustment=1.0, cumulative_score_after=1.0, evaluation_model="m", evaluated_at=datetime.now(UTC),
    )
    diff = "+line\n" * 5000
    commit = CommitSubmission(commit_sha="1234567", diff=diff)

    request_text = build_commit_evaluation_request(project, [previous], commit)

    assert "Use the repository layer" in request_text
    assert "Mongo is the only storage" in request_text
    assert "Retries on network errors" in request_text  # lets the model avoid double-counting
    assert diff in request_text  # the diff is never truncated
