from clinicapp.service import (
    schedule_appointment,
    export_appointment_details,
    estimate_patient_bill,
)


def test_schedule_basic_appointment():
    payload = {
        "appointment_id": "APT-V10",
        "patient_name": "John Doe",
        "urgency": "routine",
        "room_identifier": "Suite-A",
        "copay_amount": 25.0,
        "scheduled_time": "2021-10-15T10:30:00",
    }
    result = schedule_appointment(payload)
    assert result["status"] == "confirmed"
    assert result["room_identifier"] == "Suite-A"
    assert result["urgency"] == "routine"


def test_export_appointment():
    payload = {
        "appointment_id": "APT-V20",
        "patient_id": "PAT-202",
        "doctor_id": "DOC-101",
        "scheduled_time": "2021-10-15T10:30:00",
    }
    result = export_appointment_details(payload)
    assert result["doctor_id"] == "DOC-101"
    assert result["patient_id"] == "PAT-202"
    assert "2021-10-15" in result["scheduled_time"]


def test_calculate_billing_with_discount():
    payload = {
        "appointment_id": "APT-V30",
        "copay_amount": 35.5,
        "discount_rate": 0.1,
    }
    result = estimate_patient_bill(payload)
    assert result["net_copay"] == 31.95
    assert result["discount_rate"] == 0.1
