from reslevel.service import calibrate_sensor_reading, analyze_reservoir_telemetry
import pytest


def test_calibrate_sensor_reading_basic():
    res = calibrate_sensor_reading(100.5, 0.5, 2.0)
    assert res["shifted_value"] == pytest.approx(101.0, rel=1e-5)
    assert res["scaled_value"] == pytest.approx(202.0, rel=1e-5)
    assert res["clamped_value"] == pytest.approx(100.5, rel=1e-5)


def test_calibrate_sensor_reading_clamped_negative():
    res = calibrate_sensor_reading(-12.5, 2.5, 1.0)
    assert res["shifted_value"] == pytest.approx(-10.0, rel=1e-5)
    assert res["clamped_value"] == 0.0


def test_analyze_reservoir_telemetry_basic():
    res = analyze_reservoir_telemetry(1001, [4.0, 5.0, 6.0], 5)
    assert res["next_id_val"] == 1006
    assert res["first_energy_val"] == pytest.approx(16.0, rel=1e-5)
