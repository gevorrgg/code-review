import pytest

from app.core.config import settings
from app.schemas.commit_evaluation import AiCommitReview, ScoreAdjustment
from app.services.errors import CommitEvaluationUnavailableError

API = "/api/v1"


def review_scoring(points: float) -> AiCommitReview:
    kind = "improvement" if points > 0 else "regression"
    return AiCommitReview(
        summary=f"scored {points}",
        insufficient_information=False,
        adjustments=[ScoreAdjustment(kind=kind, category="reliability", description="d", evidence="e", points=points)],
        engineering_decisions_to_remember=["Errors are mapped to HTTP in one place"],
    )


def create_project(client) -> str:
    response = client.post(f"{API}/projects/", json={"name": "demo", "engineering_conventions": ["No raw SQL"]})
    assert response.status_code == 201
    return response.json()["id"]


def submit_commit(client, project_id: str, commit_sha: str):
    return client.post(
        f"{API}/projects/{project_id}/commits",
        json={"commit_sha": commit_sha, "commit_message": "msg", "author": "dev", "diff": "+x"},
    )


def test_health(client):
    assert client.get(f"{API}/health").json() == {"status": "ok"}


def test_new_project_starts_at_zero(client):
    project_id = create_project(client)
    project = client.get(f"{API}/projects/{project_id}").json()
    assert project["cumulative_score"] == 0
    assert project["evaluated_commit_count"] == 0


def test_scores_accumulate_like_a_chess_evaluation(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(2), review_scoring(-0.5)]

    first = submit_commit(client, project_id, "aaaaaaa").json()
    second = submit_commit(client, project_id, "bbbbbbb").json()

    assert (first["score_adjustment"], first["cumulative_score_after"]) == (2.0, 2.0)
    assert (second["score_adjustment"], second["cumulative_score_after"]) == (-0.5, 1.5)

    project = client.get(f"{API}/projects/{project_id}").json()
    assert project["cumulative_score"] == 1.5
    assert project["evaluated_commit_count"] == 2
    assert "Errors are mapped to HTTP in one place" in project["recorded_engineering_decisions"]


def test_previous_evaluations_are_passed_to_the_evaluator(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(1), review_scoring(1)]
    submit_commit(client, project_id, "aaaaaaa")
    submit_commit(client, project_id, "bbbbbbb")
    assert commit_evaluator.received_history_sizes == [0, 1]


def test_same_commit_is_never_scored_twice(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(1), review_scoring(1)]

    assert submit_commit(client, project_id, "ABCDEF1").status_code == 201
    repeated = submit_commit(client, project_id, "abcdef1")

    assert repeated.status_code == 409
    assert commit_evaluator.received_history_sizes == [0]  # no paid model call for the duplicate
    assert client.get(f"{API}/projects/{project_id}").json()["cumulative_score"] == 1.0


def test_unknown_project_returns_404(client):
    assert submit_commit(client, "missing", "aaaaaaa").status_code == 404
    assert client.get(f"{API}/projects/missing/commits").status_code == 404


def test_failed_evaluation_leaves_score_untouched(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [CommitEvaluationUnavailableError("model declined")]

    response = submit_commit(client, project_id, "aaaaaaa")

    assert response.status_code == 502
    assert "model declined" in response.json()["detail"]
    assert client.get(f"{API}/projects/{project_id}/commits").json() == []


def test_history_is_listed_newest_first(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(1), review_scoring(2)]
    submit_commit(client, project_id, "aaaaaaa")
    submit_commit(client, project_id, "bbbbbbb")

    history = client.get(f"{API}/projects/{project_id}/commits").json()
    assert [evaluation["commit_sha"] for evaluation in history] == ["bbbbbbb", "aaaaaaa"]


def test_invalid_commit_sha_is_rejected(client):
    project_id = create_project(client)
    assert submit_commit(client, project_id, "not-a-sha").status_code == 422


def review_with_insufficient_information() -> AiCommitReview:
    return AiCommitReview(
        summary="cannot judge",
        insufficient_information=True,
        adjustments=[ScoreAdjustment(kind="improvement", category="tests", description="d", evidence="e", points=3)],
        engineering_decisions_to_remember=[],
    )


def test_duplicate_is_detected_before_the_model_call_whatever_the_sha_case(client, commit_evaluator):
    # Regression: lowercase first, uppercase second used to reach the (paid) model call.
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(1), review_scoring(1)]

    assert submit_commit(client, project_id, "abcdef1").status_code == 201
    repeated = submit_commit(client, project_id, "ABCDEF1")

    assert repeated.status_code == 409
    assert commit_evaluator.received_history_sizes == [0]


def test_stored_sha_is_lowercase(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(1)]
    assert submit_commit(client, project_id, "ABCDEF1").json()["commit_sha"] == "abcdef1"


def test_same_sha_can_be_scored_in_different_projects(client, commit_evaluator):
    first_project, second_project = create_project(client), create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(1), review_scoring(2)]

    assert submit_commit(client, first_project, "aaaaaaa").status_code == 201
    assert submit_commit(client, second_project, "aaaaaaa").status_code == 201
    assert client.get(f"{API}/projects/{second_project}").json()["cumulative_score"] == 2.0


def test_insufficient_information_is_stored_but_scores_zero(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_with_insufficient_information()]

    evaluation = submit_commit(client, project_id, "aaaaaaa").json()

    assert (evaluation["score_adjustment"], evaluation["cumulative_score_after"]) == (0.0, 0.0)
    assert evaluation["insufficient_information"] is True
    project = client.get(f"{API}/projects/{project_id}").json()
    assert project["evaluated_commit_count"] == 1  # the commit counts as evaluated and cannot be resubmitted


def test_evaluation_records_the_model_and_the_score_after_it(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(1)]

    submit_commit(client, project_id, "aaaaaaa")
    stored = client.get(f"{API}/projects/{project_id}/commits").json()[0]

    assert stored["evaluation_model"] == "scripted-test-evaluator"
    assert stored["cumulative_score_after"] == 1.0


def test_model_sees_at_most_the_configured_number_of_previous_evaluations(client, commit_evaluator, monkeypatch):
    monkeypatch.setattr(settings, "EVALUATION_HISTORY_SIZE", 1)
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(1)] * 3

    for commit_sha in ["aaaaaaa", "bbbbbbb", "ccccccc"]:
        submit_commit(client, project_id, commit_sha)

    assert commit_evaluator.received_history_sizes == [0, 1, 1]


def test_only_the_most_recent_decisions_are_kept(client, commit_evaluator, monkeypatch):
    monkeypatch.setattr(settings, "MAX_RECORDED_ENGINEERING_DECISIONS", 1)
    project_id = create_project(client)
    first, second = review_scoring(1), review_scoring(1)
    first.engineering_decisions_to_remember = ["old decision"]
    second.engineering_decisions_to_remember = ["new decision"]
    commit_evaluator.reviews_to_return = [first, second]

    submit_commit(client, project_id, "aaaaaaa")
    submit_commit(client, project_id, "bbbbbbb")

    project = client.get(f"{API}/projects/{project_id}").json()
    assert project["recorded_engineering_decisions"] == ["new decision"]


def test_history_limit_returns_the_newest_evaluations(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [review_scoring(1), review_scoring(1)]
    submit_commit(client, project_id, "aaaaaaa")
    submit_commit(client, project_id, "bbbbbbb")

    history = client.get(f"{API}/projects/{project_id}/commits", params={"limit": 1}).json()
    assert [evaluation["commit_sha"] for evaluation in history] == ["bbbbbbb"]


@pytest.mark.parametrize("limit", [0, 501])
def test_history_limit_outside_the_allowed_range_is_rejected(client, limit):
    project_id = create_project(client)
    response = client.get(f"{API}/projects/{project_id}/commits", params={"limit": limit})
    assert response.status_code == 422


def test_unavailable_model_without_details_returns_the_plain_message(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [CommitEvaluationUnavailableError()]

    response = submit_commit(client, project_id, "aaaaaaa")

    assert response.status_code == 502
    assert response.json() == {"detail": "Commit evaluation is unavailable"}


def test_failed_evaluation_can_be_retried(client, commit_evaluator):
    project_id = create_project(client)
    commit_evaluator.reviews_to_return = [CommitEvaluationUnavailableError("timeout"), review_scoring(1)]

    assert submit_commit(client, project_id, "aaaaaaa").status_code == 502
    assert submit_commit(client, project_id, "aaaaaaa").status_code == 201  # nothing was stored the first time


def test_unknown_project_is_not_found(client):
    assert client.get(f"{API}/projects/missing").status_code == 404


@pytest.mark.parametrize("name", ["", "x" * 201])
def test_project_name_must_be_between_1_and_200_characters(client, name):
    assert client.post(f"{API}/projects/", json={"name": name}).status_code == 422


def test_new_project_keeps_its_description_and_conventions(client):
    response = client.post(
        f"{API}/projects/",
        json={"name": "demo", "description": "A CLI", "engineering_conventions": ["No globals"]},
    )
    project = response.json()
    assert (project["description"], project["engineering_conventions"]) == ("A CLI", ["No globals"])
    assert project["recorded_engineering_decisions"] == []
