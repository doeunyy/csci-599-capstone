from clinicapp.service import (
    schedule_appointment,
    assign_room,
    estimate_patient_bill,
    export_appointment_details,
)


def test_room_assignment_numeric_string_coerced_to_int():
    payload = {
        "appointment_id": "APT-H1",
        "room_identifier": "104",
    }
    result = assign_room(payload)
    assert result["room_identifier"] == 104
    assert isinstance(result["room_identifier"], int)


def test_room_assignment_zero_padded_string_coerced_to_int():
    payload = {
        "appointment_id": "APT-H2",
        "room_identifier": "02",
    }
    result = assign_room(payload)
    assert result["room_identifier"] == 2
    assert isinstance(result["room_identifier"], int)


def test_billing_copay_integer_coerced_to_float():
    payload = {
        "appointment_id": "APT-H3",
        "copay_amount": 50,
    }
    result = estimate_patient_bill(payload)
    assert result["copay_amount"] == 50.0
    assert type(result["copay_amount"]) is float


def test_billing_copay_zero_coerced_to_float():
    payload = {
        "appointment_id": "APT-H4",
        "copay_amount": 0,
    }
    result = estimate_patient_bill(payload)
    assert result["copay_amount"] == 0.0
    assert type(result["copay_amount"]) is float


def test_export_appointment_datetime_custom_encoder():
    payload = {
        "appointment_id": "APT-H5",
        "patient_id": "P-901",
        "doctor_id": "D-304",
        "scheduled_time": "2021-11-20T14:30:00",
    }
    result = export_appointment_details(payload)
    assert result["scheduled_time"] == "2021-11-20 14:30"


def test_export_appointment_morning_slot_custom_encoder():
    payload = {
        "appointment_id": "APT-H6",
        "patient_id": "P-902",
        "doctor_id": "D-305",
        "scheduled_time": "2021-08-05T08:15:00",
    }
    result = export_appointment_details(payload)
    assert result["scheduled_time"] == "2021-08-05 08:15"


def test_schedule_ticket_badge_uses_enum_value():
    payload = {
        "appointment_id": "APT-H7",
        "patient_name": "Claire Vance",
        "urgency": "urgent",
        "room_identifier": "Room-B",
        "copay_amount": 20.0,
        "scheduled_time": "2021-12-01T09:00:00",
    }
    result = schedule_appointment(payload)
    assert result["badge"] == "[urgent]"
