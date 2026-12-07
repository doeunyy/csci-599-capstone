from typing import Dict, Any, List, Optional
from choirhub.models import MemberProfile, AttendanceRecord

def register_member(data: Dict[str, Any]) -> Dict[str, Any]:
    member = MemberProfile(**data)
    return member.dict()

def update_experience(member_data: Dict[str, Any], added_years: int) -> Dict[str, Any]:
    member = MemberProfile(**member_data)
    updated = member.copy(update={"experience_years": member.experience_years + added_years})
    return updated.dict()

def summarize_rehearsal(rehearsal_id: str, members_data: List[Dict[str, Any]], notes: Optional[str] = None) -> Dict[str, Any]:
    members = [MemberProfile(**m) for m in members_data]
    record = AttendanceRecord(rehearsal_id=rehearsal_id, attendees=members, notes=notes)
    dumped = record.dict()
    voice_counts: Dict[str, int] = {}
    for m in dumped["attendees"]:
        voice = m["voice_part"]
        voice_counts[voice] = voice_counts.get(voice, 0) + 1
    dumped["voice_counts"] = voice_counts
    return dumped

def export_attendance_json(rehearsal_id: str, members_data: List[Dict[str, Any]]) -> str:
    members = [MemberProfile(**m) for m in members_data]
    record = AttendanceRecord(rehearsal_id=rehearsal_id, attendees=members)
    return record.json()
