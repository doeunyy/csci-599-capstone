import pytest
from wxstation.service import register_station, ingest_reading, summarize_station_readings


def test_register_station_trims_whitespace():
    data = {
        "station_code": "OSL-001",
        "name": "   Blindern Met Station   ",
        "elevation_m": 94.0,
    }
    result = register_station(data)
    assert result["station_code"] == "OSL-001"
    assert result["name"] == "Blindern Met Station"
    assert result["is_active"] is True


def test_ingest_reading_calculates_freezing_and_dew_point():
    station = {
        "station_code": "OSL-001",
        "name": "Blindern Met Station",
        "elevation_m": 94.0,
        "is_active": True,
    }
    reading = {
        "station_code": "OSL-001",
        "temperature_c": -2.0,
        "humidity_pct": 80.0,
        "pressure_hpa": 1005.0,
        "wind_speed_mps": 3.5,
        "tags": ["frost", "rime"],
    }
    result = ingest_reading(station, reading)
    assert result["is_freezing"] is True
    assert result["dew_point_c"] == -6.0
    assert result["tags"] == ["FROST", "RIME"]


def test_summarize_station_readings_success():
    station = {
        "station_code": "OSL-001",
        "name": "Blindern Met Station",
        "elevation_m": 94.0,
        "is_active": True,
    }
    readings = [
        {
            "station_code": "OSL-001",
            "temperature_c": 10.0,
            "humidity_pct": 60.0,
            "pressure_hpa": 1013.2,
            "tags": ["rain"],
        },
        {
            "station_code": "OSL-001",
            "temperature_c": 14.0,
            "humidity_pct": 50.0,
            "pressure_hpa": 1012.0,
            "tags": ["windy"],
        },
    ]
    summary = summarize_station_readings(station, readings)
    assert summary["reading_count"] == 2
    assert summary["avg_temp_c"] == 12.0
    assert summary["min_temp_c"] == 10.0
    assert summary["max_temp_c"] == 14.0
    assert summary["unique_tags"] == ["RAIN", "WINDY"]
