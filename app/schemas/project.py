from datetime import datetime

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    """
    @brief Request body for registering a project whose commits will be evaluated.
    """

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", description="What the project does and how it is built.")
    engineering_conventions: list[str] = Field(
        default_factory=list,
        description="Architecture rules and conventions commits are expected to follow.",
    )


class Project(BaseModel):
    """
    @brief A project together with its accumulated engineering evaluation.

    cumulative_score behaves like a chess engine evaluation: positive values mean
    accumulated engineering improvements, negative values accumulated regressions.
    It has no upper or lower bound.
    """

    id: str
    name: str
    description: str
    engineering_conventions: list[str]
    recorded_engineering_decisions: list[str] = Field(
        description="Decisions learned from evaluated commits; used as context for later evaluations.",
    )
    cumulative_score: float
    evaluated_commit_count: int
    created_at: datetime
