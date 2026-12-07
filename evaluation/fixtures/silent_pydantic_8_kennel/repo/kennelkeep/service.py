import json
from typing import Any, Dict
from kennelkeep.models import DogProfile, KennelStay, CheckInReport

def register_stay(payload: Dict[str, Any]) -> Dict[str, Any]:
    stay = KennelStay.parse_obj(payload)
    data = stay.dict()
    data["calculated_total"] = stay.total_cost()
    return data

def create_check_in_summary(report_id: str, stay_data: Dict[str, Any], allergies: Any = None) -> Dict[str, Any]:
    dog = DogProfile.parse_obj(stay_data.get("dog", {}))
    stay = KennelStay(
        dog=dog,
        room_number=stay_data.get("room_number", 101),
        daily_rate=stay_data.get("daily_rate", 45.0),
        duration_days=stay_data.get("duration_days", 1),
        discount_ratio=stay_data.get("discount_ratio", 0.0),
        special_requests=stay_data.get("special_requests"),
    )
    report = CheckInReport(
        stay_id=report_id,
        stay=stay,
        allergies=allergies or set(),
        services=stay_data.get("services", []),
        extra_charges=stay_data.get("extra_charges", {})
    )
    return report.dict()

def update_dog_metadata(profile_data: Dict[str, Any], new_key: str, new_val: Any) -> Dict[str, Any]:
    dog = DogProfile.parse_obj(profile_data)
    updated = dog.copy(update={"metadata": {**dog.metadata, new_key: new_val}})
    return updated.dict()

def format_stay_export(payload: Dict[str, Any]) -> Dict[str, Any]:
    stay = KennelStay.parse_obj(payload)
    raw_json = stay.json()
    parsed = json.loads(raw_json)
    parsed["is_free"] = (stay.discount_ratio == 1 or stay.discount_ratio == 1.0)
    return parsed
