import pytest
from gardenplot.service import register_plot, update_plot_notes, append_crop, audit_garden_plots


def test_whitespace_stripping_on_string_fields():
    # Pydantic 1 anystr_strip_whitespace=True strips whitespace;
    # In Pydantic 2, Config.anystr_strip_whitespace is ignored without str_strip_whitespace.
    data = {
        "plot_id": "  P-909  ",
        "gardener_name": "  Fiona Apple  ",
        "zone": 3,
    }
    res = register_plot(data)
    assert res["plot_id"] == "P-909"
    assert res["gardener_name"] == "Fiona Apple"


def test_whitespace_stripping_on_updated_field():
    # validate_assignment and anystr_strip_whitespace together in Pydantic 1 strip strings on assignment.
    data = {
        "plot_id": "P-910",
        "gardener_name": "George",
        "zone": 2,
    }
    res = update_plot_notes(data, "  Needs mulching urgently.  ")
    assert res["notes"] == "Needs mulching urgently."


def test_validator_always_pre_membership_code_generation():
    # In Pydantic 1, @validator with pre=True, always=True triggers and populates
    # default membership code based on values['plot_id'].
    data = {
        "plot_id": "PLOT-42",
        "gardener_name": "Hannah Abbott",
        "zone": 1,
    }
    res = register_plot(data)
    assert res["membership_code"] == "MEM-PLOT-42"


def test_validator_explicit_membership_code_preserved():
    data = {
        "plot_id": "PLOT-43",
        "gardener_name": "Ian Malcolm",
        "zone": 2,
        "membership_code": "CUSTOM-ID-999",
    }
    res = register_plot(data)
    assert res["membership_code"] == "CUSTOM-ID-999"


def test_validator_each_item_normalizes_set_tags():
    # In Pydantic 1, each_item=True normalizes each item in the tags set to lowercase.
    data = {
        "plot_id": "PLOT-88",
        "gardener_name": "Julia Child",
        "zone": 4,
        "tags": ["Heirloom_Tomatoes", "NATIVE_POLLINATORS"],
    }
    res = register_plot(data)
    assert res["tags"] == {"heirloom_tomatoes", "native_pollinators"}


def test_dict_returns_native_set_in_dict_output():
    # In Pydantic 1, plot.dict()['tags'] is a python set() object, preserving set type
    data = {
        "plot_id": "PLOT-77",
        "gardener_name": "Kevin Bacon",
        "zone": 1,
        "tags": ["PEPPERS"],
    }
    res = register_plot(data)
    assert isinstance(res["tags"], set)
    assert res["tags"] == {"peppers"}


def test_append_crop_history_order_and_types():
    data = {
        "plot_id": "PLOT-55",
        "gardener_name": "Laura Croft",
        "zone": 3,
        "crop_history": ["Spinach", "Lettuce"],
    }
    res = append_crop(data, "Arugula")
    assert res["crop_history"] == ["Spinach", "Lettuce", "Arugula"]
    assert res["membership_code"] == "MEM-PLOT-55"


def test_audit_report_nested_plots_dict_structure():
    plots = [
        {"plot_id": "P-1", "gardener_name": "  Sam  ", "zone": 1, "tags": ["CARROTS"]},
        {"plot_id": "P-2", "gardener_name": "Frodo", "zone": 1, "membership_code": None},
    ]
    report = audit_garden_plots(plots)
    assert report["plots"][0]["gardener_name"] == "Sam"
    assert report["plots"][0]["tags"] == {"carrots"}
    assert report["plots"][0]["membership_code"] == "MEM-P-1"
    assert report["plots"][1]["membership_code"] == "MEM-P-2"
