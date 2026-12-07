from kennelkeep.service import register_stay, create_check_in_summary, update_dog_metadata, format_stay_export

def test_union_int_coercion_first_order():
    # In Pydantic 1, Union[int, str] with numeric string "12345" coerces to int 12345
    # In Pydantic 2, Union types without smart mode check types or preserve string representation
    data = {
        "dog": {"name": "Charlie", "contact": "98765"},
        "room_number": 102,
        "daily_rate": 40.0,
        "duration_days": 1
    }
    res = register_stay(data)
    assert res["dog"]["contact"] == 98765
    assert type(res["dog"]["contact"]) is int

def test_check_in_summary_union_contact_coercion():
    stay_data = {
        "dog": {"name": "Archie", "contact": "55512"},
        "room_number": 105,
        "daily_rate": 50.0,
        "duration_days": 2
    }
    res = create_check_in_summary("REP-55", stay_data, ["pollen"])
    assert res["stay"]["dog"]["contact"] == 55512
    assert isinstance(res["stay"]["dog"]["contact"], int)

def test_root_validator_int_assignment_to_float():
    payload = {
        "dog": {"name": "Shadow"},
        "room_number": 110,
        "daily_rate": 0.0,
        "duration_days": 3,
        "discount_ratio": 0.0
    }
    res = register_stay(payload)
    assert res["discount_ratio"] == 1
    assert type(res["discount_ratio"]) is int

def test_copy_update_unvalidated_type():
    # In Pydantic 1, dog.copy(update=...) does NOT validate the update payload
    # In Pydantic 2, model_copy(update=...) validates assignments or behaves differently
    profile = {
        "name": "Zoe",
        "metadata": {"owner": "Alice"}
    }
    res = update_dog_metadata(profile, "status", "active")
    assert res["metadata"] == {"owner": "Alice", "status": "active"}

def test_format_stay_export_zero_rate_int_discount():
    payload = {
        "dog": {"name": "Rusty"},
        "room_number": 108,
        "daily_rate": 0.0,
        "duration_days": 2
    }
    res = format_stay_export(payload)
    assert res["is_free"] is True
    assert res["discount_ratio"] == 1
    assert type(res["discount_ratio"]) is int

def test_stay_union_coercion_and_root_validator():
    payload = {
        "dog": {"name": "Zeus", "contact": "1001"},
        "room_number": 204,
        "daily_rate": 0.0,
        "duration_days": 1
    }
    res = register_stay(payload)
    assert res["dog"]["contact"] == 1001
    assert type(res["dog"]["contact"]) is int
    assert res["discount_ratio"] == 1
    assert type(res["discount_ratio"]) is int
