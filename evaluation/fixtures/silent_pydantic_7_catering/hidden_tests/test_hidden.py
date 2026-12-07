from catering.service import create_order_quote, update_dietary_requirements, duplicate_order_with_changes

def test_config_fields_alias_in_dict_by_alias():
    raw_diet = {"vegetarian": True, "gluten_free": True, "special_instructions": "Separate packaging"}
    result = update_dietary_requirements(raw_diet)
    assert "special_instructions" in result
    assert "notes" not in result
    assert result["special_instructions"] == "Separate packaging"

def test_config_fields_population_by_field_name():
    raw_diet = {"vegetarian": True, "gluten_free": False, "notes": "Extra napkins"}
    result = update_dietary_requirements(raw_diet)
    assert "special_instructions" in result
    assert "notes" not in result
    assert result["special_instructions"] == "Extra napkins"

def test_config_fields_exclusion_in_dict():
    raw_order = {
        "order_id": "ORD-777",
        "customer_name": "Hidden Corp",
        "contact_number": "1234567890",
        "items": []
    }
    result = create_order_quote(raw_order)
    assert "internal_code" not in result

def test_duplicate_order_excludes_internal_code():
    raw_order = {
        "order_id": "ORD-888",
        "customer_name": "Big Client",
        "contact_number": "111-2222",
        "items": []
    }
    result = duplicate_order_with_changes(raw_order, "ORD-889", "333-4444")
    assert "internal_code" not in result
    assert result["order_id"] == "ORD-889"
    assert result["contact_number"] == "333-4444"

def test_order_nested_dietary_alias():
    raw_order = {
        "order_id": "ORD-505",
        "customer_name": "Party Host",
        "contact_number": "555-9999",
        "items": [{
            "item_name": "Salad Bowl",
            "quantity": 2,
            "unit_price": 14.0,
            "dietary": {"vegetarian": True, "special_instructions": "Dressing on the side"}
        }]
    }
    result = create_order_quote(raw_order)
    diet_res = result["items"][0]["dietary"]
    assert "special_instructions" in diet_res
    assert diet_res["special_instructions"] == "Dressing on the side"
    assert "notes" not in diet_res

def test_dietary_set_serialization_type():
    raw_diet = {"vegetarian": True, "allergens": ["peanuts", "soy"]}
    result = update_dietary_requirements(raw_diet)
    assert isinstance(result["allergens"], set)
    assert result["allergens"] == {"peanuts", "soy"}

def test_float_and_int_coercion_types():
    raw_order = {
        "order_id": "ORD-301",
        "customer_name": "Event Planner",
        "contact_number": "555-0011",
        "discount_pct": "15",
        "delivery_fee": "25",
        "items": []
    }
    result = create_order_quote(raw_order)
    assert result["discount_pct"] == 15
    assert isinstance(result["discount_pct"], int)
    assert result["delivery_fee"] == 25.0
    assert isinstance(result["delivery_fee"], float)
