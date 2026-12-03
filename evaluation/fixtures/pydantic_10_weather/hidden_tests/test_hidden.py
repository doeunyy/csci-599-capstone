import pytest
from pydantic import ValidationError
from wxstation.models import StationConfig, WeatherReading
from wxstation.service import ingest_reading


def test_config_anystr_strip_whitespace_pre_validation():
    station = StationConfig.parse_obj({
        "station_code": "  BER-001  ",
        "name": "   Berlin Tempelhof   ",
        "elevation_m": 48.0,
    })
    assert station.station_code == "BER-001"
    assert station.name == "Berlin Tempelhof"


def test_validator_each_item_applied_to_elements():
    reading = WeatherReading.parse_obj({
        "station_code": "BER-001",
        "temperature_c": 21.0,
        "humidity_pct": 45.0,
        "pressure_hpa": 1013.0,
        "tags": ["  humid ", "thunder "],
    })
    assert reading.tags == ["HUMID", "THUNDER"]


def test_validator_each_item_raises_value_error():
    with pytest.raises(ValidationError) as exc_info:
        WeatherReading.parse_obj({
            "station_code": "BER-001",
            "temperature_c": 21.0,
            "humidity_pct": 45.0,
            "pressure_hpa": 1013.0,
            "tags": ["VALID", "   "],
        })
    errors = exc_info.value.errors()
    assert len(errors) == 1
    assert errors[0]["loc"] == ("tags", 1)
    assert errors[0]["type"] == "value_error"
    assert errors[0]["msg"] == "Tag cannot be blank"


def test_validate_assignment_triggers_error():
    reading = WeatherReading.parse_obj({
        "station_code": "BER-001",
        "temperature_c": 20.0,
        "humidity_pct": 50.0,
        "pressure_hpa": 1013.0,
    })
    with pytest.raises(ValidationError) as exc_info:
        reading.temperature_c = 150.0
    errors = exc_info.value.errors()
    assert len(errors) == 1
    assert errors[0]["loc"] == ("temperature_c",)
    assert errors[0]["type"] == "value_error.number.not_le"
    assert errors[0]["msg"] == "ensure this value is less than or equal to 60.0"


def test_field_regex_validation_failure():
    with pytest.raises(ValidationError) as exc_info:
        StationConfig.parse_obj({
            "station_code": "invalid_code",
            "name": "Invalid Station",
        })
    errors = exc_info.value.errors()
    assert len(errors) == 1
    assert errors[0]["loc"] == ("station_code",)
    assert errors[0]["type"] == "value_error.str.regex"


def test_extra_forbid_error():
    with pytest.raises(ValidationError) as exc_info:
        StationConfig.parse_obj({
            "station_code": "BER-001",
            "name": "Tempelhof",
            "extra_field": 123,
        })
    errors = exc_info.value.errors()
    assert len(errors) == 1
    assert errors[0]["loc"] == ("extra_field",)
    assert errors[0]["type"] == "value_error.extra"


def test_root_validator_calculation_and_literal_dict():
    station = {
        "station_code": "KYO-999",
        "name": "Kyoto North",
        "elevation_m": 120.0,
        "is_active": True,
    }
    reading = {
        "station_code": "KYO-999",
        "temperature_c": 0.0,
        "humidity_pct": 100.0,
        "pressure_hpa": 1010.0,
        "wind_speed_mps": 1.0,
        "tags": ["fog"],
    }
    result = ingest_reading(station, reading)
    expected = {
        "station_code": "KYO-999",
        "temperature_c": 0.0,
        "humidity_pct": 100.0,
        "pressure_hpa": 1010.0,
        "wind_speed_mps": 1.0,
        "tags": ["FOG"],
        "dew_point_c": 0.0,
        "is_freezing": True,
    }
    assert result == expected


def test_pydantic1_model_fields_and_dict_export():
    assert "station_code" in StationConfig.__fields__
    field = StationConfig.__fields__["station_code"]
    assert field.required is True
    assert field.default is None

    reading = WeatherReading.parse_obj({
        "station_code": "KYO-999",
        "temperature_c": 25.0,
        "humidity_pct": 50.0,
        "pressure_hpa": 1008.0,
    })
    exported = reading.dict(include={"station_code", "is_freezing"})
    assert exported == {
        "station_code": "KYO-999",
        "is_freezing": False,
    }
