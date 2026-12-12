from app.schemas.commit_evaluation import AiCommitReview, ScoreAdjustment
from app.services.commit_scoring import calculate_commit_score_adjustment


def make_review(*adjustments: ScoreAdjustment, insufficient_information: bool = False) -> AiCommitReview:
    return AiCommitReview(
        summary="test",
        insufficient_information=insufficient_information,
        adjustments=list(adjustments),
        engineering_decisions_to_remember=[],
    )


def improvement(points: float) -> ScoreAdjustment:
    return ScoreAdjustment(kind="improvement", category="tests", description="d", evidence="e", points=points)


def regression(points: float) -> ScoreAdjustment:
    return ScoreAdjustment(kind="regression", category="security", description="d", evidence="e", points=points)


def test_neutral_commit_scores_zero():
    assert calculate_commit_score_adjustment(make_review()) == 0.0


def test_findings_are_summed():
    assert calculate_commit_score_adjustment(make_review(improvement(2), regression(-0.3))) == 1.7


def test_insufficient_information_scores_zero_even_with_findings():
    review = make_review(improvement(3), insufficient_information=True)
    assert calculate_commit_score_adjustment(review) == 0.0


def test_total_is_limited_to_five_in_both_directions():
    assert calculate_commit_score_adjustment(make_review(improvement(4), improvement(4))) == 5.0
    assert calculate_commit_score_adjustment(make_review(regression(-4), regression(-4))) == -5.0


def test_points_pointing_the_wrong_way_are_ignored():
    review = make_review(improvement(-2), regression(1.5), improvement(1))
    assert calculate_commit_score_adjustment(review) == 1.0


def test_each_finding_is_capped_before_the_findings_are_summed():
    # An oversized improvement counts as +5, so a later regression still lowers the total.
    review = make_review(improvement(8), regression(-1))
    assert calculate_commit_score_adjustment(review) == 4.0


def test_a_single_exceptional_finding_reaches_the_limit_exactly():
    assert calculate_commit_score_adjustment(make_review(improvement(5))) == 5.0
    assert calculate_commit_score_adjustment(make_review(regression(-5))) == -5.0


def test_total_is_rounded_to_one_decimal_without_float_drift():
    review = make_review(improvement(0.1), improvement(0.2))
    assert calculate_commit_score_adjustment(review) == 0.3


def test_minor_mistakes_still_lower_the_score():
    assert calculate_commit_score_adjustment(make_review(regression(-0.3))) == -0.3
