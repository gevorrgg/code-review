from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

## Strongest score change a single commit (or a single finding) may cause, in either direction.
MAX_SCORE_CHANGE_PER_COMMIT = 5.0


class CommitSubmission(BaseModel):
    """
    @brief Request body: a commit to be evaluated.
    """

    commit_sha: str = Field(pattern=r"^[0-9a-fA-F]{7,64}$")
    commit_message: str = ""
    author: str = ""
    diff: str = Field(min_length=1, description="Unified diff of the commit.")

    @field_validator("commit_sha")
    @classmethod
    def normalize_commit_sha(cls, commit_sha: str) -> str:
        """
        @brief Converts the SHA to lowercase, the single form used for storage and lookups.

        @note Git SHAs are case-insensitive hex. Without one canonical form, "abc1234" stored
              earlier would not match a later "ABC1234": the duplicate check would pass, the
              paid model call would run, and only the unique index would reject the insert.
        """
        return commit_sha.lower()


class ScoreAdjustment(BaseModel):
    """
    @brief One concrete engineering improvement or regression found in a commit.
    """

    kind: Literal["improvement", "regression"]
    category: str = Field(
        description="Area affected, e.g. security, performance, reliability, maintainability, tests, architecture.",
    )
    description: str = Field(description="What was done well or badly, and why it matters.")
    evidence: str = Field(description="Concrete excerpt or location from the diff that supports the finding.")
    points: float = Field(
        description="Signed contribution: positive for improvements (+1 to +5), negative for regressions (-0.1 to -5).",
    )


class AiCommitReview(BaseModel):
    """
    @brief Structured review returned by the language model for a single commit.

    @note The model proposes adjustments; the final score is computed by
          calculate_commit_score_adjustment(), which enforces the scoring rules.
    """

    summary: str = Field(description="Two or three sentences on the engineering value of the commit.")
    insufficient_information: bool = Field(
        description="True when the diff does not allow a confident evaluation; the commit then scores 0.",
    )
    adjustments: list[ScoreAdjustment] = Field(
        description="Only findings with genuine engineering impact. Empty for neutral or trivial commits.",
    )
    engineering_decisions_to_remember: list[str] = Field(
        description="Architectural decisions or conventions this commit establishes that later commits should be judged against. Usually empty.",
    )


class CommitEvaluation(BaseModel):
    """
    @brief Stored evaluation of one commit, including its effect on the project score.
    """

    id: str
    project_id: str
    commit_sha: str
    commit_message: str
    author: str
    summary: str
    insufficient_information: bool
    adjustments: list[ScoreAdjustment]
    score_adjustment: float
    cumulative_score_after: float | None = Field(
        description="Project score right after this commit was applied; None only if the score update did not complete.",
    )
    evaluation_model: str
    evaluated_at: datetime
