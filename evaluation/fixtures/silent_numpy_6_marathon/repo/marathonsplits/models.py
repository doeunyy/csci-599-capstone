from typing import List, Dict, Any
import numpy as np

def compute_split_metrics(splits_seconds: List[float]) -> Dict[str, Any]:
    splits = np.array(splits_seconds, dtype=np.float64)
    diffs = np.diff(splits)
    
    # 1. NEP 50 type promotion between float32 array and Python float literal
    # In NumPy 1.x: float32 array + float literal remains float32 array
    # In NumPy 2.x: float32 array + float literal promotes to float64 array
    f32_diffs = diffs.astype(np.float32)
    bonus = f32_diffs + 0.123456789
    bonus_dtype = str(bonus.dtype)
    bonus_val = float(bonus[0])
    
    # 2. repr() on float64 scalar
    # In NumPy 1.x: repr(np.float64(x)) -> 'x'
    # In NumPy 2.x: repr(np.float64(x)) -> 'np.float64(x)'
    min_val_repr = repr(np.min(diffs))
    
    # 3. repr() on bool_ scalar
    # In NumPy 1.x: repr(np.bool_(True)) -> 'True'
    # In NumPy 2.x: repr(np.bool_(True)) -> 'np.True_'
    is_fast_repr = repr(np.bool_(diffs[0] < 1000.0))
    
    # 4. repr() on int64 scalar
    # In NumPy 1.x: repr(np.int64(n)) -> 'n'
    # In NumPy 2.x: repr(np.int64(n)) -> 'np.int64(n)'
    split_count_repr = repr(np.int64(len(diffs)))
    
    # 5. np.isfortran on 1D contiguous array
    # In NumPy 1.x: np.isfortran(1D_array) is False
    # In NumPy 2.x: 1D array has flags.f_contiguous=True, so isfortran is True
    is_f_order = bool(np.isfortran(diffs))
    
    return {
        "split_count": int(len(diffs)),
        "split_count_repr": split_count_repr,
        "bonus_dtype": bonus_dtype,
        "bonus_first_split": round(bonus_val, 6),
        "min_diff_repr": min_val_repr,
        "is_fast_repr": is_fast_repr,
        "is_f_order": is_f_order,
        "first_diff": float(diffs[0])
    }
