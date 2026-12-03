import pytest
from meterbill.service import calculate_demand_bill, calculate_tiered_bill

def test_demand_billing():
    reading = {
        "meter_id": "MTR-V1",
        "reading_type": "demand_kw",
        "timestamps_hours": [0.0, 12.0, 24.0],
        "values": [50.0, 100.0, 50.0],
        "billing_days": 1
    }
    tariff = {
        "plan_id": "PLAN-V1",
        "standing_charge_daily": 10.0,
        "rate_per_kwh": 0.10,
        "demand_rate_per_kw": 5.0,
        "loss_factors": [1.02]
    }
    res = calculate_demand_bill(reading, tariff)
    assert res["meter_id"] == "MTR-V1"
    assert res["peak_demand_kw"] == 100.0
    assert res["metered_kwh"] == 1800.0
    assert res["demand_charge"] == 500.0
    assert res["standing_charge"] == 10.0
    assert res["total_bill"] == 693.6

def test_tiered_billing():
    reading = {
        "meter_id": "MTR-V2",
        "timestamps_hours": [0.0, 720.0],
        "values": [5000.0, 5600.0],
        "billing_days": 30
    }
    tariff = {
        "plan_id": "PLAN-TIER",
        "standing_charge_daily": 0.50,
        "tiers": [
            {"up_to_kwh": 250, "rate": 0.10},
            {"up_to_kwh": None, "rate": 0.20}
        ]
    }
    res = calculate_tiered_bill(reading, tariff)
    assert res["total_kwh"] == 600.0
    assert res["standing_charge"] == 15.0
    assert res["energy_charge"] == 95.0
    assert res["total_bill"] == 110.0

def test_cumulative_rollback_validation():
    reading = {
        "meter_id": "MTR-ERR",
        "timestamps_hours": [0.0, 24.0, 48.0],
        "values": [1200.0, 1150.0, 1300.0],
        "billing_days": 2
    }
    tariff = {
        "plan_id": "PLAN-TIER",
        "standing_charge_daily": 1.0,
        "tiers": [{"up_to_kwh": None, "rate": 0.15}]
    }
    with pytest.raises(ValueError, match="negative consumption"):
        calculate_tiered_bill(reading, tariff)
