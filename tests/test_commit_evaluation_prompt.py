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


def make_empty_project() -> Project:
    return Project(
        id="p1", name="demo", description="", engineering_conventions=[], recorded_engineering_decisions=[],
        cumulative_score=0.0, evaluated_commit_count=0, created_at=datetime.now(UTC),
    )


def test_missing_context_is_shown_explicitly_instead_of_left_blank():
    commit = CommitSubmission(commit_sha="1234567", diff="+x")

    request_text = build_commit_evaluation_request(make_empty_project(), [], commit)

    assert "(no description)" in request_text
    assert "<engineering_conventions>\n(none)\n</engineering_conventions>" in request_text
    assert "<previous_evaluations>\n(none)\n</previous_evaluations>" in request_text
    assert "<message>\n(empty)\n</message>" in request_text


def test_previous_evaluations_show_short_sha_and_signed_points():
    previous = CommitEvaluation(
        id="e1", project_id="p1", commit_sha="0123456789abcdef0123", commit_message="", author="",
        summary="Leaked a token", insufficient_information=False,
        adjustments=[ScoreAdjustment(kind="regression", category="security",
                                     description="Token logged", evidence="+log(token)", points=-2)],
        score_adjustment=-2.0, cumulative_score_after=-2.0, evaluation_model="m", evaluated_at=datetime.now(UTC),
    )
    commit = CommitSubmission(commit_sha="1234567", diff="+x")

    request_text = build_commit_evaluation_request(make_empty_project(), [previous], commit)

    assert "- 0123456789ab (-2.0): Leaked a token" in request_text
    assert "-2.0 [security] Token logged" in request_text


def test_commit_metadata_is_included():
    commit = CommitSubmission(commit_sha="ABC1234", commit_message="Fix race", author="ann", diff="+x")

    request_text = build_commit_evaluation_request(make_empty_project(), [], commit)

    assert "<commit sha='abc1234' author='ann'>" in request_text
    assert "Fix race" in request_text
