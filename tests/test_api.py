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
