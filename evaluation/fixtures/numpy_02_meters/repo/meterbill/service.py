import numpy as np
from meterbill.models import MeterReadingSeries, TariffPlan

def calculate_demand_bill(reading_data: dict, tariff_data: dict) -> dict:
    series = MeterReadingSeries(
        meter_id=reading_data["meter_id"],
        reading_type=reading_data.get("reading_type", "demand_kw"),
        timestamps_hours=reading_data["timestamps_hours"],
        values=reading_data["values"]
    )
    billing_days = np.float_(reading_data.get("billing_days", 30))
    tariff = TariffPlan(
        plan_id=tariff_data["plan_id"],
        standing_charge_daily=np.float_(tariff_data.get("standing_charge_daily", 0.0)),
        rate_per_kwh=np.float_(tariff_data.get("rate_per_kwh", 0.0)),
        demand_rate_per_kw=np.float_(tariff_data.get("demand_rate_per_kw", 0.0)),
        loss_factors=tariff_data.get("loss_factors")
    )
    metered_kwh = series.calculate_total_energy()
    peak_kw = series.peak_demand_kw()
    loss_multipliers = tariff.get_compounded_loss_multipliers()
    billed_kwh = metered_kwh * tariff.total_loss_multiplier()

    energy_charge = billed_kwh * tariff.rate_per_kwh
    demand_charge = peak_kw * tariff.demand_rate_per_kw
    standing_charge = billing_days * tariff.standing_charge_daily
    total_bill = energy_charge + demand_charge + standing_charge

    return {
        "meter_id": series.meter_id,
        "plan_id": tariff.plan_id,
        "metered_kwh": float(np.round_(metered_kwh, 4)),
        "billed_kwh": float(np.round_(billed_kwh, 4)),
        "peak_demand_kw": float(np.round_(peak_kw, 4)),
        "energy_charge": float(np.round_(energy_charge, 2)),
        "demand_charge": float(np.round_(demand_charge, 2)),
        "standing_charge": float(np.round_(standing_charge, 2)),
        "loss_stage_multipliers": [float(x) for x in np.round_(loss_multipliers, 6)],
        "total_bill": float(np.round_(total_bill, 2))
    }

def calculate_tiered_bill(reading_data: dict, tariff_data: dict) -> dict:
    series = MeterReadingSeries(
        meter_id=reading_data["meter_id"],
        reading_type="cumulative_kwh",
        timestamps_hours=reading_data["timestamps_hours"],
        values=reading_data["values"]
    )
    total_kwh = series.calculate_total_energy()
    billing_days = np.float_(reading_data.get("billing_days", 30))
    standing_charge_daily = np.float_(tariff_data.get("standing_charge_daily", 0.0))
    standing_charge = float(billing_days * standing_charge_daily)

    tiers = tariff_data["tiers"]
    remaining_kwh = total_kwh
    prev_limit = 0.0
    tier_charges = []
    total_energy_charge = 0.0

    for tier in tiers:
        limit = tier.get("up_to_kwh")
        rate = np.float_(tier["rate"])
        if limit is None:
            tier_kwh = max(0.0, remaining_kwh)
        else:
            tier_capacity = np.float_(limit) - prev_limit
            tier_kwh = min(remaining_kwh, tier_capacity)
            tier_kwh = max(0.0, tier_kwh)
            prev_limit = np.float_(limit)

        cost = tier_kwh * rate
        remaining_kwh -= tier_kwh
        total_energy_charge += cost

        tier_charges.append({
            "tier_limit": limit,
            "rate": float(np.round_(rate, 4)),
            "kwh": float(np.round_(tier_kwh, 4)),
            "charge": float(np.round_(cost, 2))
        })

    total_bill = total_energy_charge + standing_charge

    return {
        "meter_id": series.meter_id,
        "plan_id": tariff_data["plan_id"],
        "total_kwh": float(np.round_(total_kwh, 4)),
        "tier_breakdown": tier_charges,
        "energy_charge": float(np.round_(total_energy_charge, 2)),
        "standing_charge": float(np.round_(standing_charge, 2)),
        "total_bill": float(np.round_(total_bill, 2))
    }

def calculate_tou_bill(reading_data: dict, tariff_data: dict) -> dict:
    times = np.asarray(reading_data["timestamps_hours"], dtype=np.float_)
    values = np.asarray(reading_data["values"], dtype=np.float_)

    if len(times) > 1 and not bool(np.alltrue(np.diff(times) > 0)):
        raise ValueError("Timestamps must be strictly increasing.")

    peak_hours = set(tariff_data.get("peak_hours", []))
    offpeak_rate = np.float_(tariff_data["offpeak_rate"])
    peak_rate = np.float_(tariff_data["peak_rate"])

    peak_kwh = 0.0
    offpeak_kwh = 0.0

    for i in range(len(times) - 1):
        t_slice = times[i:i+2]
        v_slice = values[i:i+2]
        interval_energy = float(np.trapz(v_slice, t_slice))
        midpoint_hour = int((times[i] + times[i+1]) / 2.0) % 24
        if midpoint_hour in peak_hours:
            peak_kwh += interval_energy
        else:
            offpeak_kwh += interval_energy

    loss_factors = tariff_data.get("loss_factors")
    if loss_factors:
        cum_loss = float(np.cumproduct(np.asarray(loss_factors, dtype=np.float_))[-1])
    else:
        cum_loss = 1.0

    billed_peak_kwh = peak_kwh * cum_loss
    billed_offpeak_kwh = offpeak_kwh * cum_loss

    peak_charge = billed_peak_kwh * peak_rate
    offpeak_charge = billed_offpeak_kwh * offpeak_rate
    total_energy_charge = peak_charge + offpeak_charge
    standing_charge = float(np.float_(reading_data.get("billing_days", 1)) * np.float_(tariff_data.get("standing_charge_daily", 0.0)))
    total_bill = total_energy_charge + standing_charge

    return {
        "meter_id": reading_data["meter_id"],
        "plan_id": tariff_data["plan_id"],
        "peak_kwh": float(np.round_(peak_kwh, 4)),
        "offpeak_kwh": float(np.round_(offpeak_kwh, 4)),
        "billed_peak_kwh": float(np.round_(billed_peak_kwh, 4)),
        "billed_offpeak_kwh": float(np.round_(billed_offpeak_kwh, 4)),
        "peak_charge": float(np.round_(peak_charge, 2)),
        "offpeak_charge": float(np.round_(offpeak_charge, 2)),
        "standing_charge": float(np.round_(standing_charge, 2)),
        "total_bill": float(np.round_(total_bill, 2))
    }

def audit_meter_data(meters_batch: list) -> dict:
    valid_count = 0
    invalid_meters = []
    total_consumption = 0.0

    for meter in meters_batch:
        series = MeterReadingSeries(
            meter_id=meter["meter_id"],
            reading_type=meter.get("reading_type", "cumulative_kwh"),
            timestamps_hours=meter["timestamps_hours"],
            values=meter["values"]
        )
        if not series.is_monotonic_increasing() or not series.are_timestamps_ordered():
            invalid_meters.append(meter["meter_id"])
        else:
            valid_count += 1
            total_consumption += series.calculate_total_energy()

    return {
        "total_meters": len(meters_batch),
        "valid_meters": valid_count,
        "invalid_meters": invalid_meters,
        "total_batch_kwh": float(np.round_(total_consumption, 4))
    }
