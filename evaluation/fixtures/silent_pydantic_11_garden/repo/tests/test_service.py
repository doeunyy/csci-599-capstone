import pytest
from gardenplot.service import register_plot, update_plot_notes, audit_garden_plots


def test_register_basic_plot():
    raw = {
        "plot_id": "A-101",
        "gardener_name": "Alice Green",
        "zone": 3,
        "tags": ["Organic", "HERB"],
    }
    result = register_plot(raw)
    assert result["plot_id"] == "A-101"
    assert result["gardener_name"] == "Alice Green"
    assert "organic" in result["tags"]
    assert "herb" in result["tags"]


def test_update_notes():
    raw = {
        "plot_id": "B-202",
        "gardener_name": "Bob Smith",
        "zone": 2,
    }
    updated = update_plot_notes(raw, "Needs compost added.")
    assert updated["notes"] == "Needs compost added."


def test_audit_garden_plots_count():
    plots_data = [
        {"plot_id": "C-301", "gardener_name": "Charlie", "zone": 1},
        {"plot_id": "C-302", "gardener_name": "Dana", "zone": 1},
    ]
    report = audit_garden_plots(plots_data)
    assert report["total_plots"] == 2
    assert len(report["plots"]) == 2
