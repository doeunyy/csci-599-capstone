import pytest
import numpy as np
from meterbill.models import MeterReadingSeries, TariffPlan
from meterbill.service import calculate_demand_bill, calculate_tou_bill, audit_meter_data

def test_trapezoid_integration_non_uniform_profile():
    times = [0.0, 1.5, 4.0, 10.0]
    loads = [10.0, 20.0, 30.0, 15.0]
    series = MeterReadingSeries(
        meter_id="MTR-TRAPZ",
        reading_type="demand_kw",
        timestamps_hours=times,
        values=loads
    )
    energy = series.calculate_total_energy()
    assert energy == 220.0
    assert series.peak_demand_kw() == 30.0

def test_rounding_currency_and_quantities():
    reading = {
        "meter_id": "MTR-ROUND",
        "reading_type": "demand_kw",
        "timestamps_hours": [0.0, 1.0],
        "values": [33.333333, 33.333333],
        "billing_days": 1
    }
    tariff = {
        "plan_id": "P-ROUND",
        "rate_per_kwh": 0.123456,
        "standing_charge_daily": 1.1111,
        "demand_rate_per_kw": 2.2222,
        "loss_factors": [1.05]
    }
    res = calculate_demand_bill(reading, tariff)
    assert res["metered_kwh"] == 33.3333
    assert res["billed_kwh"] == 35.0
    assert res["energy_charge"] == 4.32
    assert res["demand_charge"] == 74.07
    assert res["standing_charge"] == 1.11
    assert res["total_bill"] == 79.51

def test_alltrue_monotonicity_and_order_checks():
    s_flat = MeterReadingSeries("M1", "cumulative_kwh", [0.0, 1.0, 2.0], [100.0, 100.0, 105.0])
    assert s_flat.is_monotonic_increasing() is True

    s_drop = MeterReadingSeries("M2", "cumulative_kwh", [0.0, 1.0, 2.0], [100.0, 99.9999, 105.0])
    assert s_drop.is_monotonic_increasing() is False

    s_unordered = MeterReadingSeries("M3", "cumulative_kwh", [0.0, 2.0, 1.5], [10.0, 20.0, 30.0])
    assert s_unordered.are_timestamps_ordered() is False
    with pytest.raises(ValueError, match="strictly increasing"):
        s_unordered.calculate_total_energy()

def test_cumproduct_cascaded_losses():
    tariff = TariffPlan(
        plan_id="CASC-LOSS",
        standing_charge_daily=0.0,
        loss_factors=[1.03125, 1.015625, 1.0625]
    )
    multipliers = tariff.get_compounded_loss_multipliers()
    assert len(multipliers) == 3
    assert multipliers[0] == 1.03125
    assert multipliers[1] == 1.04736328125
    assert multipliers[2] == 1.112823486328125
    assert tariff.total_loss_multiplier() == 1.112823486328125

def test_float_dtype_preservation():
    series = MeterReadingSeries(
        meter_id="MTR-DTYPE",
        reading_type="demand_kw",
        timestamps_hours=[0, 2, 4],
        values=[15, 30, 45]
    )
    assert series.timestamps_hours.dtype == np.float_
    assert series.values.dtype == np.float_
    peak = series.peak_demand_kw()
    assert isinstance(peak, float)
    assert peak == 45.0

def test_tou_billing_energy_buckets():
    reading = {
        "meter_id": "MTR-TOU-SPEC",
        "timestamps_hours": [6.0, 10.0, 16.0, 22.0],
        "values": [10.0, 20.0, 40.0, 10.0],
        "billing_days": 1
    }
    tariff = {
        "plan_id": "TOU-SPEC",
        "peak_hours": [12, 13, 14, 15, 16, 17, 18],
        "peak_rate": 0.30,
        "offpeak_rate": 0.10,
        "standing_charge_daily": 5.0
    }
    bill = calculate_tou_bill(reading, tariff)
    assert bill["peak_kwh"] == 180.0
    assert bill["offpeak_kwh"] == 210.0
    assert bill["peak_charge"] == 54.0
    assert bill["offpeak_charge"] == 21.0
    assert bill["standing_charge"] == 5.0
    assert bill["total_bill"] == 80.0

def test_audit_meter_data_batch():
    meters = [
        {"meter_id": "H-01", "reading_type": "cumulative_kwh", "timestamps_hours": [0.0, 24.0], "values": [500.0, 560.0]},
        {"meter_id": "H-02", "reading_type": "cumulative_kwh", "timestamps_hours": [0.0, 24.0], "values": [500.0, 480.0]},
        {"meter_id": "H-03", "reading_type": "demand_kw", "timestamps_hours": [0.0, 10.0], "values": [20.0, 20.0]},
        {"meter_id": "H-04", "reading_type": "demand_kw", "timestamps_hours": [10.0, 5.0], "values": [10.0, 10.0]}
    ]
    audit = audit_meter_data(meters)
    assert audit["total_meters"] == 4
    assert audit["valid_meters"] == 2
    assert audit["invalid_meters"] == ["H-02", "H-04"]
    assert audit["total_batch_kwh"] == 260.0
