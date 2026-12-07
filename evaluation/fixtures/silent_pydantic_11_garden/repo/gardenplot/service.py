from typing import List, Dict, Any
from gardenplot.models import GardenPlot, GardenAuditReport


def register_plot(plot_data: Dict[str, Any]) -> Dict[str, Any]:
    plot = GardenPlot(**plot_data)
    return plot.dict()


def update_plot_notes(plot_data: Dict[str, Any], new_notes: str) -> Dict[str, Any]:
    plot = GardenPlot(**plot_data)
    plot.notes = new_notes
    return plot.dict()


def append_crop(plot_data: Dict[str, Any], crop_name: str) -> Dict[str, Any]:
    plot = GardenPlot(**plot_data)
    # mutating in place and re-verifying dict output
    plot.crop_history.append(crop_name)
    return plot.dict()


def audit_garden_plots(plots_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    plots = [GardenPlot(**p) for p in plots_data]
    report = GardenAuditReport(total_plots=len(plots), plots=plots)
    return report.dict()
