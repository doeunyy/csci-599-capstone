from choirhub.service import register_member, update_experience, summarize_rehearsal

def test_register_member_basic():
    data = {"member_id": "M001", "name": "Alice Smith", "voice_part": "soprano"}
    res = register_member(data)
    assert res["member_id"] == "M001"
    assert res["name"] == "Alice Smith"
    assert res["voice_part"] == "Soprano"

def test_update_experience():
    data = {"member_id": "M002", "name": "Bob Jones", "voice_part": "Tenor", "experience_years": 3}
    res = update_experience(data, 2)
    assert res["experience_years"] == 5

def test_summarize_rehearsal():
    members = [
        {"member_id": "M001", "name": "Alice", "voice_part": "soprano"},
        {"member_id": "M002", "name": "Bob", "voice_part": "bass"}
    ]
    summary = summarize_rehearsal("R101", members, notes="First rehearsal")
    assert summary["rehearsal_id"] == "R101"
    assert len(summary["attendees"]) == 2
    assert summary["voice_counts"] == {"Soprano": 1, "Bass": 1}
