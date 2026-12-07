import pytest
from croptemp.service import (
    analyze_zone_climate,
    audit_sensor_telemetry,
    verify_zone_safety,
)


def test_analyze_zone_climate_basic():
    readings = [20.0, 24.0]
    result = analyze_zone_climate("zone_test", readings, offset=1.0, base_temp=18.0, time_step=1.0)
    assert result["zone_id"] == "zone_test"
    assert result["reading_count"] == 2
    assert result["diurnal_range"] == 4.0
    assert result["growing_degree_hours"] == 5.0
    assert result["mean_temperature"] == 23.0
    assert result["frost_alert"] is False
    assert result["precision"] == "float64"


def test_verify_zone_safety_nominal():
    zone_configs = {
        "zone_a": [18.0, 20.0, 22.0],
        "zone_b": [21.0, 23.0, 25.0],
    }
    report = verify_zone_safety(zone_configs, min_temp=15.0, max_temp=30.0)
    assert report["all_zones_compliant"] is True
    assert report["zone_safety"]["zone_a"] is True
    assert report["zone_safety"]["zone_b"] is True


def test_audit_sensor_telemetry_precision():
    readings = [21.0, 23.0]
    result = audit_sensor_telemetry("zone_audited", readings, offset=0.5)
    assert result["zone_id"] == "zone_audited"
    assert result["calibrated_readings"] == [21.5, 23.5]
    assert result["precision"] == "float64"
    assert result["sample_count"] == 2
