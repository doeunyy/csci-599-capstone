import json
from choirhub.service import register_member, update_experience, summarize_rehearsal, export_attendance_json

def test_validator_always_defaults_omitted_dues():
    data = {"member_id": "M102", "name": "Henry", "voice_part": "Tenor"}
    res = register_member(data)
    assert res["dues_paid"] is False

def test_custom_json_encoders_order():
    data = [{"member_id": "M104", "name": "Julia", "voice_part": "Alto", "tags": ["soloist", "alto_rep"]}]
    raw_json = export_attendance_json("R301", data)
    parsed = json.loads(raw_json)
    assert parsed["attendees"][0]["tags"] == ["alto_rep", "soloist"]

def test_union_int_str_coerces_str_to_int_in_pydantic1():
    data = {"member_id": "M105", "name": "Karl", "voice_part": "Bass", "contact_ref": "12345"}
    res = register_member(data)
    assert type(res["contact_ref"]) is int
    assert res["contact_ref"] == 12345

def test_union_str_int_order_in_rehearsal():
    members = [{"member_id": "M106", "name": "Laura", "voice_part": "Soprano", "contact_ref": "999"}]
    summary = summarize_rehearsal("R302", members)
    assert type(summary["attendees"][0]["contact_ref"]) is int
    assert summary["attendees"][0]["contact_ref"] == 999

def test_summarize_rehearsal_omitted_dues():
    members = [{"member_id": "M108", "name": "Nora", "voice_part": "Soprano"}]
    res = summarize_rehearsal("R303", members)
    assert res["attendees"][0]["dues_paid"] is False

def test_update_experience_preserves_int_coercion():
    data = {"member_id": "M109", "name": "Oscar", "voice_part": "Bass", "contact_ref": "42"}
    res = update_experience(data, 1)
    assert type(res["contact_ref"]) is int
    assert res["contact_ref"] == 42
