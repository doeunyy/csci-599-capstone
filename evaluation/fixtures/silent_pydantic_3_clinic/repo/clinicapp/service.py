import json
from clinicapp.models import (
    AppointmentRecord,
    AppointmentRequest,
    BillingEstimate,
    RoomAssignment,
)


def schedule_appointment(payload: dict) -> dict:
    appointment = AppointmentRequest.parse_obj(payload)
    badge = f"[{appointment.urgency}]"
    data = appointment.dict()
    data["badge"] = badge
    data["status"] = "confirmed"
    return data


def assign_room(payload: dict) -> dict:
    assignment = RoomAssignment.parse_obj(payload)
    return assignment.dict()


def estimate_patient_bill(payload: dict) -> dict:
    billing = BillingEstimate.parse_obj(payload)
    data = billing.dict()
    final_copay = billing.copay_amount * (1.0 - billing.discount_rate)
    data["net_copay"] = round(final_copay, 2)
    return data


def export_appointment_details(payload: dict) -> dict:
    record = AppointmentRecord.parse_obj(payload)
    serialized = record.json()
    return json.loads(serialized)
