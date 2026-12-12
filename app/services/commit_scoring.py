"""
@brief Converts an AI review into the score change applied to the project.

The language model proposes findings with points, but the scoring rules are
enforced here, in code, so a misbehaving model cannot break them.
"""
from app.schemas.commit_evaluation import (
    MAX_SCORE_CHANGE_PER_COMMIT,
    AiCommitReview,
    ScoreAdjustment,
)


def calculate_commit_score_adjustment(review: AiCommitReview) -> float:
    """
    @brief Calculates the signed score change a commit contributes to its project.

    @param review Structured review produced by the language model.
    @return Score change rounded to one decimal place, within
            [-MAX_SCORE_CHANGE_PER_COMMIT, +MAX_SCORE_CHANGE_PER_COMMIT].
            Positive values are engineering improvements, negative values regressions.

    @note When the reviewer reports insufficient information the commit scores 0,
          regardless of any findings it listed: uncertain findings must not move the score.
    """
    if review.insufficient_information:
        return 0.0

    total_points = sum(points_with_correct_sign(adjustment) for adjustment in review.adjustments)
    return round(clamp_to_single_commit_limit(total_points), 1)


def points_with_correct_sign(adjustment: ScoreAdjustment) -> float:
    """
    @brief Returns the finding's points, forced to agree with its kind and limited in size.

    An "improvement" can never lower the score and a "regression" can never raise it;
    points pointing the wrong way count as 0.
    """
    if adjustment.kind == "improvement":
        return min(max(adjustment.points, 0.0), MAX_SCORE_CHANGE_PER_COMMIT)
    return max(min(adjustment.points, 0.0), -MAX_SCORE_CHANGE_PER_COMMIT)


def clamp_to_single_commit_limit(points: float) -> float:
    """@brief Limits a commit's total score change to the allowed per-commit range."""
    return max(-MAX_SCORE_CHANGE_PER_COMMIT, min(points, MAX_SCORE_CHANGE_PER_COMMIT))
