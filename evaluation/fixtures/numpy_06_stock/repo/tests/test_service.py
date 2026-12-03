import pytest
from whstock.service import (
    compute_reorder_summary,
    audit_bin_stock,
    calibrate_inventory_snapshot,
)

def test_compute_reorder_summary_order_needed():
    item_data = {
        "sku": "SKU-TEST-01",
        "daily_usage": [20.0, 25.0, 22.0, 21.0, 24.0],
        "lead_time_days": 4.0,
        "service_factor": 1.65,
        "current_stock": 50.0,
    }
    result = compute_reorder_summary(item_data)
    assert result["sku"] == "SKU-TEST-01"
    assert result["reorder_required"] is True
    assert result["suggested_order_qty"] > 0.0
    assert result["calc_dtype"] == "float32"

def test_audit_bin_stock_spread():
    counts = [50, 42, 65, 38]
    result = audit_bin_stock("SKU-TEST-02", counts, min_threshold=35)
    assert result["sku"] == "SKU-TEST-02"
    assert result["bin_spread"] == 27
    assert result["min_bin_count"] == 38
    assert result["max_bin_count"] == 65
    assert result["all_above_threshold"] is True

def test_calibrate_inventory_snapshot():
    matrix = [[100.0, 200.0], [150.0, 50.0]]
    result = calibrate_inventory_snapshot(matrix, shrinkage_rate=0.05)
    assert result["zones_count"] == 2
    assert result["bins_per_zone"] == 2
    assert result["total_original"] == 500.0
    assert result["total_adjusted"] == 475.0
    assert result["adjusted_grid"] == [[95.0, 190.0], [142.5, 47.5]]
