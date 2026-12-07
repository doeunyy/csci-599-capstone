from kennelkeep.service import register_stay, create_check_in_summary, format_stay_export

def test_register_basic_stay():
    data = {
        "dog": {"name": "Barnaby", "breed": "Golden Retriever"},
        "room_number": 12,
        "daily_rate": 50.0,
        "duration_days": 3,
        "discount_ratio": 0.1
    }
    res = register_stay(data)
    assert res["room_number"] == 12
    assert res["dog"]["name"] == "Barnaby"
    assert res["calculated_total"] == 135.0

def test_create_check_in_summary():
    stay_data = {
        "dog": {"name": "Luna", "breed": "Husky"},
        "room_number": "RM-105",
        "daily_rate": 60.0,
        "duration_days": 2
    }
    res = create_check_in_summary("REP-101", stay_data, ["chicken"])
    assert res["stay_id"] == "REP-101"
    assert res["stay"]["room_number"] == 105

def test_format_stay_export():
    data = {
        "dog": {"name": "Milo", "tags": ["friendly", "vaccinated"]},
        "room_number": 5,
        "daily_rate": 40.0,
        "duration_days": 1
    }
    res = format_stay_export(data)
    assert res["room_number"] == 5
    assert set(res["dog"]["tags"]) == {"friendly", "vaccinated"}
