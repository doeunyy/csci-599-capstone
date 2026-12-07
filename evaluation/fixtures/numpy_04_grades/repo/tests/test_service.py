import pytest
from examstat.service import grade_submissions, compute_class_statistics, apply_linear_curve


def test_grade_submissions_basic():
    rubric = {
        "answer_key": ["A", "B", "C", "D"],
        "question_weights": [10.0, 10.0, 10.0, 20.0],
    }
    submissions = [
        {"student_id": "STU_01", "answers": ["A", "B", "C", "D"]},
        {"student_id": "STU_02", "answers": ["A", "B", "A", "D"]},
    ]
    result = grade_submissions(submissions, rubric)
    assert result["total_students"] == 2
    assert result["max_possible"] == 50.0
    assert result["results"][0]["score"] == 50.0
    assert result["results"][0]["percentage"] == 100.0
    assert result["results"][1]["score"] == 40.0
    assert result["results"][1]["percentage"] == 80.0


def test_compute_class_statistics():
    scores = [50.0, 60.0, 70.0, 80.0, 90.0]
    stats = compute_class_statistics(scores, max_score=100.0, passing_threshold=70.0)
    assert stats["count"] == 5
    assert stats["mean"] == 70.0
    assert stats["median"] == 70.0
    assert stats["min"] == 50.0
    assert stats["max"] == 90.0
    assert stats["pass_rate"] == 60.0


def test_apply_linear_curve():
    scores = [60.0, 70.0, 80.0]
    res = apply_linear_curve(scores, target_mean=75.0, max_score=100.0)
    assert res["original_mean"] == 70.0
    assert res["target_mean"] == 75.0
    assert res["applied_offset"] == 5.0
    assert res["curved_scores"] == [65.0, 75.0, 85.0]
