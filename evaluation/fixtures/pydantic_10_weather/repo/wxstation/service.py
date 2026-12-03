from typing import Any, Dict, List
from wxstation.models import StationConfig, WeatherReading, StationReport


def register_station(station_data: Dict[str, Any]) -> Dict[str, Any]:
    """Validates and registers a weather station."""
    station = StationConfig.parse_obj(station_data)
    return station.dict()


def ingest_reading(
    station_data: Dict[str, Any],
    reading_data: Dict[str, Any]
) -> Dict[str, Any]:
    """Validates and enriches a reading against a registered station."""
    station = StationConfig.parse_obj(station_data)
    if not station.is_active:
        raise ValueError(f"Station {station.station_code} is inactive")

    reading = WeatherReading.parse_obj(reading_data)
    if reading.station_code != station.station_code:
        raise ValueError(
            f"Reading station {reading.station_code} does not match {station.station_code}"
        )
    return reading.dict()


def calibrate_reading(
    reading_data: Dict[str, Any],
    temp_offset: float = 0.0,
    pressure_offset: float = 0.0,
) -> Dict[str, Any]:
    """Applies calibration adjustments directly to reading fields."""
    reading = WeatherReading.parse_obj(reading_data)
    reading.temperature_c = round(reading.temperature_c + temp_offset, 2)
    reading.pressure_hpa = round(reading.pressure_hpa + pressure_offset, 2)

    data = reading.dict()
    data["dew_point_c"] = None
    recalculated = WeatherReading.parse_obj(data)
    return recalculated.dict()


def summarize_station_readings(
    station_data: Dict[str, Any],
    readings_data: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Computes summary statistics for a series of station readings."""
    station = StationConfig.parse_obj(station_data)
    if not readings_data:
        raise ValueError("No readings provided for summary")

    parsed_readings: List[WeatherReading] = []
    all_tags = set()
    for r_dict in readings_data:
        reading = WeatherReading.parse_obj(r_dict)
        if reading.station_code != station.station_code:
            raise ValueError(
                f"Reading from {reading.station_code} does not match station {station.station_code}"
            )
        parsed_readings.append(reading)
        all_tags.update(reading.tags)

    temps = [r.temperature_c for r in parsed_readings]
    report = StationReport(
        station_code=station.station_code,
        reading_count=len(parsed_readings),
        avg_temp_c=round(sum(temps) / len(temps), 2),
        min_temp_c=min(temps),
        max_temp_c=max(temps),
        unique_tags=sorted(list(all_tags)),
    )
    return report.dict()
