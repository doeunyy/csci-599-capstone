from marathonsplits.service import analyze_runner_splits

def test_pace_analysis_structure():
    splits = [1200.0, 2410.0, 3630.0, 4840.0, 6060.0, 7300.0, 8550.0, 9820.0, 10400.0]
    res = analyze_runner_splits(splits)
    assert "bonus_first_split" in res
    assert "split_count" in res
    assert res["split_count"] == 8

def test_pace_analysis_values():
    splits = [1000.0, 2000.0, 3000.0, 4000.0, 5000.0]
    res = analyze_runner_splits(splits)
    assert res["bonus_first_split"] > 1000.0
    assert res["first_diff"] == 1000.0

def test_pace_types_format():
    splits = [1150.0, 2300.0, 3500.0]
    res = analyze_runner_splits(splits)
    assert isinstance(res["bonus_dtype"], str)
    assert isinstance(res["min_diff_repr"], str)
    assert isinstance(res["is_fast_repr"], str)
    assert isinstance(res["split_count_repr"], str)
    assert isinstance(res["is_f_order"], bool)
