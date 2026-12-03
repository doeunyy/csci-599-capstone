"""Service routines for grading, curving, and cohort distribution analysis."""

from typing import Any, Dict, List, Optional
import numpy as np

from examstat.models import ScoreProfile, ExamCohort


def grade_submissions(
    submissions: List[Dict[str, Any]],
    rubric: Dict[str, Any],
) -> Dict[str, Any]:
    """Grade student submissions against an answer key rubric."""
    answer_key = rubric["answer_key"]
    weights = rubric.get("question_weights", [1.0] * len(answer_key))
    profile = ScoreProfile(weights)

    graded_students = []
    raw_totals = []

    for sub in submissions:
        student_id = sub["student_id"]
        answers = sub["answers"]
        if len(answers) != len(answer_key):
            raise ValueError(f"Student {student_id} answered {len(answers)} questions, expected {len(answer_key)}.")

        match_mask = np.array([a == k for a, k in zip(answers, answer_key)], dtype=np.float_)
        q_scores = match_mask * profile.weights
        total_earned = float(np.sum(q_scores))
        pct = (total_earned / profile.total_points) * 100.0

        # np.round_ removed in NumPy 2.0
        rounded_total = float(np.round_(total_earned, decimals=2))
        rounded_pct = float(np.round_(pct, decimals=2))

        graded_students.append({
            "student_id": student_id,
            "score": rounded_total,
            "percentage": rounded_pct,
        })
        raw_totals.append(rounded_total)

    cohort = ExamCohort(
        student_ids=[s["student_id"] for s in graded_students],
        raw_scores=raw_totals,
        max_score=profile.total_points,
    )

    return {
        "total_students": len(cohort),
        "max_possible": profile.total_points,
        "results": graded_students,
    }


def compute_class_statistics(
    raw_scores: List[float],
    max_score: float = 100.0,
    passing_threshold: float = 60.0,
) -> Dict[str, Any]:
    """Compute summary metrics, quartiles, and inequality index of exam scores."""
    if not raw_scores:
        raise ValueError("raw_scores list cannot be empty.")

    cohort = ExamCohort(
        student_ids=[f"S{i+1}" for i in range(len(raw_scores))],
        raw_scores=raw_scores,
        max_score=max_score,
    )
    scores = cohort.scores

    mean_val = float(np.mean(scores))
    std_val = float(np.std(scores))

    # interpolation keyword removed in NumPy 2.0 (replaced by method)
    p25, median_val, p75 = np.percentile(scores, [25, 50, 75], interpolation="midpoint")

    sorted_scores = np.sort(scores)
    n = len(sorted_scores)
    sum_scores = float(np.sum(sorted_scores))
    if sum_scores == 0.0:
        gini = 0.0
    else:
        p = np.linspace(0.0, 1.0, n + 1)
        cum_s = np.concatenate(([0.0], np.cumsum(sorted_scores) / sum_scores))
        # np.trapz removed in NumPy 2.0
        auc = float(np.trapz(cum_s, p))
        gini = float(np.clip(1.0 - 2.0 * auc, 0.0, 1.0))

    passing_count = int(np.sum(scores >= passing_threshold))
    pass_rate = (passing_count / n) * 100.0

    return {
        "count": n,
        "mean": float(np.round_(mean_val, decimals=2)),
        "std_dev": float(np.round_(std_val, decimals=2)),
        "min": float(np.min(scores)),
        "max": float(np.max(scores)),
        "median": float(np.round_(float(median_val), decimals=2)),
        "iqr": float(np.round_(float(p75 - p25), decimals=2)),
        "q1": float(np.round_(float(p25), decimals=2)),
        "q3": float(np.round_(float(p75), decimals=2)),
        "gini_index": float(np.round_(gini, decimals=4)),
        "pass_rate": float(np.round_(pass_rate, decimals=2)),
    }


def apply_linear_curve(
    raw_scores: List[float],
    target_mean: float,
    max_score: float = 100.0,
) -> Dict[str, Any]:
    """Adjust scores so that the cohort achieves the specified target mean."""
    if not raw_scores:
        raise ValueError("raw_scores cannot be empty.")

    cohort = ExamCohort(
        student_ids=[f"std_{i}" for i in range(len(raw_scores))],
        raw_scores=raw_scores,
        max_score=max_score,
    )
    current_mean = float(np.mean(cohort.scores))
    offset = target_mean - current_mean

    curved = np.clip(cohort.scores + offset, 0.0, max_score)
    curved_rounded = np.round_(curved, decimals=2)

    return {
        "original_mean": float(np.round_(current_mean, decimals=2)),
        "target_mean": float(np.round_(target_mean, decimals=2)),
        "applied_offset": float(np.round_(offset, decimals=2)),
        "curved_scores": [float(x) for x in curved_rounded],
    }


def rank_percentiles(
    raw_scores: List[float],
    percentile_ranks: List[float],
) -> Dict[str, float]:
    """Compute score cutoffs for specified percentile ranks using linear interpolation."""
    if not raw_scores:
        raise ValueError("raw_scores cannot be empty.")
    if not percentile_ranks:
        raise ValueError("percentile_ranks cannot be empty.")

    scores = np.array(raw_scores, dtype=np.float_, copy=False)
    ranks = np.array(percentile_ranks, dtype=np.float_, copy=False)

    if not np.alltrue((ranks >= 0.0) & (ranks <= 100.0)):
        raise ValueError("Percentile ranks must be between 0 and 100.")

    # interpolation keyword removed in NumPy 2.0
    cutoffs = np.percentile(scores, ranks, interpolation="linear")
    cutoffs_rounded = np.round_(cutoffs, decimals=2)

    return {
        str(r): float(c) for r, c in zip(percentile_ranks, cutoffs_rounded)
    }
