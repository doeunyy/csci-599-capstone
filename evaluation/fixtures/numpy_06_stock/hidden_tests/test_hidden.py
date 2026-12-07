import pytest
import numpy as np
from whstock.models import (
    compute_daily_demand_stats,
    calculate_safety_stock,
    calculate_reorder_point,
    evaluate_bin_spread,
    verify_thresholds,
    load_matrix_snapshot,
    forecast_lead_times,
)
from whstock.service import batch_reorder_status, calibrate_inventory_snapshot

def test_forecast_lead_times_float_alias():
    times = [2.5, 4.0, 6.5]
    result = forecast_lead_times(times, 1.5)
    assert result == [3.75, 6.0, 9.75]

def test_bin_spread_ptp_method():
    counts = [105, 140, 95, 110]
    min_val, max_val, spread = evaluate_bin_spread(counts)
    assert min_val == 95
    assert max_val == 140
    assert spread == 45

def test_verify_thresholds_alltrue():
    assert verify_thresholds([12, 18, 25], 10) is True
    assert verify_thresholds([12, 18, 9], 10) is False

def test_matrix_snapshot_copy_false():
    raw_grid = [[100.0, 200.0], [300.0, 400.0]]
    arr = load_matrix_snapshot(raw_grid)
    assert isinstance(arr, np.ndarray)
    assert arr.shape == (2, 2)
    assert arr[0, 1] == 200.0
    assert float(np.sum(arr)) == 1000.0

def test_compute_demand_stats_nep50_preserves_float32():
    demands = [12.5, 14.5, 15.0]
    mean_val, std_val, dtype_name = compute_daily_demand_stats(demands)
    assert mean_val == 14.0
    assert round(std_val, 4) == 1.3229
    assert dtype_name == "float32"

def test_calculate_safety_stock_and_rop_round_alias():
    ss = calculate_safety_stock(std_demand=4.0, lead_time_days=9.0, service_factor=1.65)
    assert ss == 19.8
    rop = calculate_reorder_point(mean_demand=20.0, lead_time_days=4.0, safety_stock=ss)
    assert rop == 99.8

def test_calibrate_inventory_snapshot_full_integration():
    grid = [[50.0, 50.0], [100.0, 100.0]]
    res = calibrate_inventory_snapshot(grid, shrinkage_rate=0.10)
    assert res["zones_count"] == 2
    assert res["bins_per_zone"] == 2
    assert res["total_original"] == 300.0
    assert res["total_adjusted"] == 270.0
    assert res["adjusted_grid"] == [[45.0, 45.0], [90.0, 90.0]]

def test_batch_reorder_status_lead_time_scaling():
    catalog = [
        {"sku": "SKU-A", "daily_usage": [10.0, 10.0, 10.0], "lead_time_days": 2.0, "current_stock": 15.0},
        {"sku": "SKU-B", "daily_usage": [4.0, 4.0, 4.0], "lead_time_days": 2.0, "current_stock": 50.0},
    ]
    report = batch_reorder_status("WH-SOUTH", catalog, lead_time_factor=2.0)
    assert report["warehouse_id"] == "WH-SOUTH"
    assert report["total_items"] == 2
    assert report["reorder_needed_count"] == 1
    item_a = report["items"][0]
    item_b = report["items"][1]
    assert item_a["sku"] == "SKU-A"
    assert item_a["reorder_point"] == 40.0
    assert item_a["reorder_required"] is True
    assert item_a["suggested_order_qty"] == 95.0
    assert item_b["sku"] == "SKU-B"
    assert item_b["reorder_point"] == 16.0
    assert item_b["reorder_required"] is False
    assert item_b["suggested_order_qty"] == 0.0
