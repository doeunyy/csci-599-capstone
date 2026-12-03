"""Data models and numerical array wrappers for exam grading."""

from typing import Any, Dict, List
import numpy as np


class ScoreProfile:
    """Encapsulates question weights and validation for exam scoring."""

    def __init__(self, question_weights: List[float]):
        # In NumPy 1.x, np.float_ is an alias for float64 (removed in NumPy 2.0)
        # Passing a python list with copy=False creates an array in NumPy 1.x (raises in NumPy 2.0)
        self.weights = np.array(question_weights, dtype=np.float_, copy=False)
        if len(self.weights) == 0:
            raise ValueError("Question weights cannot be empty.")
        # np.alltrue removed in NumPy 2.0
        if not np.alltrue(self.weights > 0.0):
            raise ValueError("All question weights must be positive.")

    @property
    def total_points(self) -> float:
        return float(np.sum(self.weights))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "weights": [float(w) for w in self.weights],
            "total_points": self.total_points,
        }


class ExamCohort:
    """Container for a cohort's score array and metadata."""

    def __init__(self, student_ids: List[str], raw_scores: List[float], max_score: float = 100.0):
        if len(student_ids) != len(raw_scores):
            raise ValueError("student_ids and raw_scores must have the same length.")
        self.student_ids = list(student_ids)
        self.max_score = float(max_score)
        # Using np.float_ and copy=False on python list
        self.scores = np.array(raw_scores, dtype=np.float_, copy=False)

        # np.alltrue removed in NumPy 2.0
        if not np.alltrue(self.scores >= 0.0):
            raise ValueError("Scores must be non-negative.")
        if not np.alltrue(self.scores <= self.max_score):
            raise ValueError(f"Scores cannot exceed max_score ({self.max_score}).")

    def __len__(self) -> int:
        return len(self.scores)
