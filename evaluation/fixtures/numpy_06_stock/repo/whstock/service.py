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

def compute_reorder_summary(sku_data: dict) -> dict:
    sku = sku_data["sku"]
    demands = sku_data.get("daily_usage", [])
    lead_time = float(sku_data.get("lead_time_days", 1.0))
    service_factor = float(sku_data.get("service_factor", 1.65))
    current_stock = float(sku_data.get("current_stock", 0.0))

    mean_demand, std_demand, precision = compute_daily_demand_stats(demands)
    safety_stock = calculate_safety_stock(std_demand, lead_time, service_factor)
    reorder_point = calculate_reorder_point(mean_demand, lead_time, safety_stock)

    reorder_required = current_stock <= reorder_point
    order_quantity = 0.0
    if reorder_required:
        target_stock = reorder_point + (mean_demand * 7.0)
        order_quantity = float(np.round_(max(0.0, target_stock - current_stock), decimals=2))

    return {
        "sku": sku,
        "mean_daily_usage": round(mean_demand, 2),
        "safety_stock": safety_stock,
        "reorder_point": reorder_point,
        "current_stock": current_stock,
        "reorder_required": reorder_required,
        "suggested_order_qty": order_quantity,
        "calc_dtype": precision,
    }

def audit_bin_stock(sku: str, bin_counts: list, min_threshold: int = 5) -> dict:
    min_val, max_val, spread = evaluate_bin_spread(bin_counts)
    all_above = verify_thresholds(bin_counts, min_threshold)
    total = int(sum(bin_counts)) if bin_counts else 0

    return {
        "sku": sku,
        "total_stock": total,
        "bin_spread": spread,
        "min_bin_count": min_val,
        "max_bin_count": max_val,
        "all_above_threshold": all_above,
    }

def batch_reorder_status(warehouse_id: str, items: list, lead_time_factor: float = 1.0) -> dict:
    if not items:
        return {
            "warehouse_id": warehouse_id,
            "total_items": 0,
            "reorder_needed_count": 0,
            "items": [],
        }

    lead_times = [float(item.get("lead_time_days", 1.0)) for item in items]
    adjusted_lead_times = forecast_lead_times(lead_times, lead_time_factor)

    summaries = []
    needed_count = 0
    for item, adj_lt in zip(items, adjusted_lead_times):
        item_data = dict(item)
        item_data["lead_time_days"] = adj_lt
        summary = compute_reorder_summary(item_data)
        if summary["reorder_required"]:
            needed_count += 1
        summaries.append(summary)

    return {
        "warehouse_id": warehouse_id,
        "total_items": len(items),
        "reorder_needed_count": needed_count,
        "items": summaries,
    }

def calibrate_inventory_snapshot(matrix: list, shrinkage_rate: float = 0.02) -> dict:
    arr = load_matrix_snapshot(matrix)
    discount = 1.0 - shrinkage_rate
    adjusted = np.round_(arr * discount, decimals=2)

    return {
        "zones_count": int(arr.shape[0]),
        "bins_per_zone": int(arr.shape[1]) if arr.ndim > 1 and arr.shape[0] > 0 else 0,
        "total_original": float(np.sum(arr)),
        "total_adjusted": float(np.round_(float(np.sum(adjusted)), decimals=2)),
        "adjusted_grid": adjusted.tolist(),
    }
