import pytest
import numpy as np
from examstat.models import ScoreProfile, ExamCohort
from examstat.service import (
    grade_submissions,
    compute_class_statistics,
    apply_linear_curve,
    rank_percentiles,
)


def test_score_profile_copy_false_on_list():
    # In NumPy 1.x, np.array(list, copy=False) succeeds; in 2.0 it raises ValueError
    weights = [10.0, 15.0, 25.0]
    profile = ScoreProfile(weights)
    assert profile.total_points == 50.0
    assert profile.to_dict() == {"weights": [10.0, 15.0, 25.0], "total_points": 50.0}


def test_cohort_float_alias_dtype():
    # In NumPy 1.x, np.float_ is an alias for float64; removed in NumPy 2.0
    cohort = ExamCohort(["S1", "S2"], [78.5, 92.0])
    assert cohort.scores.dtype.type is np.float_
    assert cohort.scores.dtype.name == "float64"
    assert len(cohort) == 2


def test_validation_using_alltrue():
    # np.alltrue validation behavior under NumPy 1.x
    with pytest.raises(ValueError, match="Scores must be non-negative"):
        ExamCohort(["S1", "S2"], [45.0, -5.0])
    with pytest.raises(ValueError, match="Scores cannot exceed max_score"):
        ExamCohort(["S1", "S2"], [50.0, 105.0], max_score=100.0)
    valid = ExamCohort(["S1", "S2"], [0.0, 100.0], max_score=100.0)
    assert len(valid) == 2


def test_grade_submissions_np_round_precision():
    # np.round_ precision on fractional scores
    rubric = {
        "answer_key": ["A", "B", "C"],
        "question_weights": [1.0, 1.0, 1.0],
    }
    submissions = [
        {"student_id": "U1", "answers": ["A", "X", "Y"]},
    ]
    res = grade_submissions(submissions, rubric)
    assert res == {
        "total_students": 1,
        "max_possible": 3.0,
        "results": [
            {"student_id": "U1", "score": 1.0, "percentage": 33.33},
        ],
    }


def test_class_statistics_midpoint_interpolation():
    # np.percentile with interpolation='midpoint' (removed kwarg in NumPy 2.0)
    scores = [10.0, 20.0, 30.0, 40.0]
    stats = compute_class_statistics(scores, max_score=50.0, passing_threshold=25.0)
    assert stats["count"] == 4
    assert stats["mean"] == 25.0
    assert stats["std_dev"] == 11.18
    assert stats["min"] == 10.0
    assert stats["max"] == 40.0
    assert stats["median"] == 25.0
    assert stats["q1"] == 15.0
    assert stats["q3"] == 35.0
    assert stats["iqr"] == 20.0
    assert stats["pass_rate"] == 50.0
    assert stats["gini_index"] == 0.25


def test_gini_index_via_trapz():
    # np.trapz integration for Gini coefficient calculation (removed in NumPy 2.0)
    scores_unequal = [0.0, 10.0, 30.0, 60.0]
    stats_unequal = compute_class_statistics(scores_unequal, max_score=100.0, passing_threshold=50.0)
    assert stats_unequal["gini_index"] == 0.5

    scores_equal = [50.0, 50.0, 50.0]
    stats_equal = compute_class_statistics(scores_equal, max_score=100.0, passing_threshold=50.0)
    assert stats_equal["gini_index"] == 0.0


def test_rank_percentiles_linear_interpolation():
    # np.percentile with interpolation='linear' (removed kwarg in NumPy 2.0)
    scores = [10.0, 30.0, 50.0, 70.0]
    ranks = [25.0, 50.0, 75.0]
    cutoffs = rank_percentiles(scores, ranks)
    assert cutoffs == {
        "25.0": 25.0,
        "50.0": 40.0,
        "75.0": 55.0,
    }


def test_apply_linear_curve_clipping_and_round():
    # np.round_ on clipped curved distribution
    scores = [80.0, 90.0, 95.0]
    res = apply_linear_curve(scores, target_mean=95.0, max_score=100.0)
    assert res["original_mean"] == 88.33
    assert res["target_mean"] == 95.0
    assert res["applied_offset"] == 6.67
    assert res["curved_scores"] == [86.67, 96.67, 100.0]
