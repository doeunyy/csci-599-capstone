from typing import Dict, Any
from tracklabel.models import LabelManifest

def register_manifest(data: Dict[str, Any]) -> Dict[str, Any]:
    manifest = LabelManifest.parse_obj(data)
    return manifest.dict()

def update_event_checkpoint(manifest_data: Dict[str, Any], event_idx: int, new_index: Any) -> Dict[str, Any]:
    manifest = LabelManifest.parse_obj(manifest_data)
    if 0 <= event_idx < len(manifest.events):
        manifest.events[event_idx].checkpoint_index = new_index
    return manifest.dict()

def duplicate_with_override(manifest_data: Dict[str, Any], overrides: Dict[str, Any]) -> Dict[str, Any]:
    manifest = LabelManifest.parse_obj(manifest_data)
    copied = manifest.copy(update=overrides)
    return copied.dict()

def format_summary(manifest_data: Dict[str, Any]) -> Dict[str, Any]:
    manifest = LabelManifest.parse_obj(manifest_data)
    return manifest.dict(exclude={"events"})
