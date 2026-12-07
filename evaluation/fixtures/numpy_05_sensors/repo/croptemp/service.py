import numpy as np
from croptemp.models import (
    calibrate_sensor_readings,
    compute_diurnal_variation,
    compute_growing_degree_hours,
    compute_viability_score,
    detect_frost_risk,
    evaluate_safety_bounds,
    round_sensor_summary,
)


def analyze_zone_climate(zone_id, raw_readings, offset, base_temp, time_step=1.0):
    """Analyze greenhouse zone temperature telemetry over a monitoring window."""
    calibrated_info = calibrate_sensor_readings(raw_readings, offset)
    calibrated_temps = calibrated_info["calibrated"]

    if not calibrated_temps:
        return {
            "zone_id": zone_id,
            "reading_count": 0,
            "diurnal_range": 0.0,
            "growing_degree_hours": 0.0,
            "mean_temperature": 0.0,
            "frost_alert": False,
            "precision": calibrated_info["dtype"],
        }

    dtr = compute_diurnal_variation(calibrated_temps)
    gdh = compute_growing_degree_hours(
        calibrated_temps, base_temp=base_temp, time_step_hours=time_step
    )
    mean_temp = float(np.mean(calibrated_temps))
    frost = detect_frost_risk(calibrated_temps, frost_threshold=2.0)

    summary = round_sensor_summary(
        {
            "diurnal_range": dtr,
            "growing_degree_hours": gdh,
            "mean_temperature": mean_temp,
        },
        decimals=2,
    )

    return {
        "zone_id": zone_id,
        "reading_count": calibrated_info["sample_count"],
        "diurnal_range": summary["diurnal_range"],
        "growing_degree_hours": summary["growing_degree_hours"],
        "mean_temperature": summary["mean_temperature"],
        "frost_alert": frost,
        "precision": calibrated_info["dtype"],
    }


def audit_sensor_telemetry(zone_id, raw_readings, offset):
    """Calibrate sensor telemetry and audit stored precision and sample count."""
    result = calibrate_sensor_readings(raw_readings, offset)
    return {
        "zone_id": zone_id,
        "calibrated_readings": [round(x, 4) for x in result["calibrated"]],
        "precision": result["dtype"],
        "sample_count": result["sample_count"],
    }


def verify_zone_safety(zone_configs, min_temp=12.0, max_temp=32.0):
    """Verify safety bounds across greenhouse zones."""
    results = {}
    all_safe = True
    for zone_id, readings in zone_configs.items():
        safe = evaluate_safety_bounds(readings, min_temp, max_temp)
        results[zone_id] = safe
        if not safe:
            all_safe = False

    return {"zone_safety": results, "all_zones_compliant": all_safe}


def assess_greenhouse_risk(zone_readings, frost_threshold=2.0):
    """Check frost risk and compute zone-level viability scores."""
    alerts = {}
    viability_scores = {}
    for zone_id, readings in zone_readings.items():
        frost = detect_frost_risk(readings, frost_threshold=frost_threshold)
        alerts[zone_id] = frost
        if readings:
            factors = [min(max((t - 0.0) / 20.0, 0.5), 1.0) for t in readings]
            raw_score = compute_viability_score(factors)
        else:
            raw_score = 1.0
        viability_scores[zone_id] = raw_score

    rounded_scores = round_sensor_summary(viability_scores, decimals=4)
    has_any_alert = any(alerts.values())
    return {
        "frost_alerts": alerts,
        "any_frost_alert": has_any_alert,
        "viability_scores": rounded_scores,
    }


def batch_thermal_report(zones_telemetry, base_temp=10.0, time_step=1.0):
    """Generate thermal exposure (GDH) and diurnal ranges for multiple zones."""
    report = {}
    for zone_id, readings in zones_telemetry.items():
        gdh = compute_growing_degree_hours(readings, base_temp, time_step)
        dtr = compute_diurnal_variation(readings)
        rounded = round_sensor_summary({"gdh": gdh, "dtr": dtr}, decimals=2)
        report[zone_id] = {
            "gdh": rounded["gdh"],
            "dtr": rounded["dtr"],
        }
    return report
