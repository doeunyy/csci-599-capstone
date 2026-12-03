import math
import pytest
from croptemp.models import (
    calibrate_sensor_readings,
    compute_diurnal_variation,
    compute_growing_degree_hours,
    compute_viability_score,
    detect_frost_risk,
    evaluate_safety_bounds,
    round_sensor_summary,
)
from croptemp.service import (
    analyze_zone_climate,
    assess_greenhouse_risk,
    batch_thermal_report,
    verify_zone_safety,
)


def test_trapz_thermal_time_integration():
    readings = [14.0, 18.0, 22.0, 20.0]
    # excess above 12.0: [2.0, 6.0, 10.0, 8.0]
    # np.trapz(..., dx=1.5): 1.5 * (0.5*(2.0 + 8.0) + 6.0 + 10.0) = 31.5
    gdh = compute_growing_degree_hours(readings, base_temp=12.0, time_step_hours=1.5)
    assert gdh == 31.5


def test_alltrue_safety_evaluation():
    safe_readings = [15.5, 16.0, 20.5, 25.0]
    unsafe_readings = [15.5, 14.9, 20.5, 25.0]
    assert evaluate_safety_bounds(safe_readings, min_threshold=15.0, max_threshold=26.0) is True
    assert evaluate_safety_bounds(unsafe_readings, min_threshold=15.0, max_threshold=26.0) is False


def test_sometrue_frost_detection():
    frost_readings = [4.5, 3.2, 1.8, 5.0]
    normal_readings = [4.5, 3.2, 2.1, 5.0]
    assert detect_frost_risk(frost_readings, frost_threshold=2.0) is True
    assert detect_frost_risk(normal_readings, frost_threshold=2.0) is False


def test_round_sensor_summary():
    raw_metrics = {"temp_mean": 21.34567, "humidity_mean": 65.4321}
    rounded = round_sensor_summary(raw_metrics, decimals=3)
    assert rounded == {"temp_mean": 21.346, "humidity_mean": 65.432}


def test_float_alias_telemetry_calibration():
    res = calibrate_sensor_readings([17.2, 18.4, 19.6], calibration_offset=0.8)
    assert res["dtype"] == "float64"
    assert res["sample_count"] == 3
    assert [round(x, 1) for x in res["calibrated"]] == [18.0, 19.2, 20.4]


def test_product_viability_score():
    factors = [0.95, 0.90, 0.80]
    score = compute_viability_score(factors)
    assert round(score, 6) == 0.684


def test_service_analyze_zone_climate_exact_output():
    readings = [15.0, 18.5, 21.0, 23.5]
    # offset 1.5 -> [16.5, 20.0, 22.5, 25.0]
    # dtr: 25.0 - 16.5 = 8.5
    # excess above 16.0: [0.5, 4.0, 6.5, 9.0]
    # trapz dx=2.0 -> 2.0 * (0.5*(0.5 + 9.0) + 4.0 + 6.5) = 30.5
    # mean: 84.0 / 4 = 21.0
    result = analyze_zone_climate("zone_east_wing", readings, offset=1.5, base_temp=16.0, time_step=2.0)
    assert result == {
        "zone_id": "zone_east_wing",
        "reading_count": 4,
        "diurnal_range": 8.5,
        "growing_degree_hours": 30.5,
        "mean_temperature": 21.0,
        "frost_alert": False,
        "precision": "float64",
    }


def test_service_assess_greenhouse_risk():
    readings = {
        "zone_hydro": [10.0, 15.0],
        "zone_loading": [0.5, 12.0],
    }
    result = assess_greenhouse_risk(readings, frost_threshold=1.0)
    assert result == {
        "frost_alerts": {"zone_hydro": False, "zone_loading": True},
        "any_frost_alert": True,
        "viability_scores": {"zone_hydro": 0.375, "zone_loading": 0.3},
    }
