"""
Validation of the commit request body (CommitSubmission).
"""
import pytest
from pydantic import ValidationError

from app.schemas.commit_evaluation import CommitSubmission


def test_commit_sha_is_stored_in_lowercase():
    commit = CommitSubmission(commit_sha="ABCDEF1234", diff="+x")
    assert commit.commit_sha == "abcdef1234"


@pytest.mark.parametrize("commit_sha", ["a" * 7, "0123456789abcdef0123456789abcdef01234567", "f" * 64])
def test_short_full_and_sha256_shas_are_accepted(commit_sha):
    assert CommitSubmission(commit_sha=commit_sha, diff="+x").commit_sha == commit_sha


@pytest.mark.parametrize(
    "commit_sha",
    [
        "a" * 6,  # too short to identify a commit
        "a" * 65,  # longer than any git hash
        "abc123g",  # not hexadecimal
        " abc1234",  # surrounding whitespace is not silently accepted
        "",
    ],
)
def test_invalid_shas_are_rejected(commit_sha):
    with pytest.raises(ValidationError):
        CommitSubmission(commit_sha=commit_sha, diff="+x")


def test_empty_diff_is_rejected():
    with pytest.raises(ValidationError):
        CommitSubmission(commit_sha="abc1234", diff="")


def test_message_and_author_are_optional():
    commit = CommitSubmission(commit_sha="abc1234", diff="+x")
    assert (commit.commit_message, commit.author) == ("", "")
