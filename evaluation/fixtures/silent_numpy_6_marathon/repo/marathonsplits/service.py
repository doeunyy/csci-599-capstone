from typing import List, Dict, Any
from marathonsplits.models import compute_split_metrics

def analyze_runner_splits(splits_seconds: List[float]) -> Dict[str, Any]:
    if not splits_seconds or len(splits_seconds) < 2:
        raise ValueError("At least two split recordings are required to analyze splits.")
    return compute_split_metrics(splits_seconds)
