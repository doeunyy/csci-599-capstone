from typing import Dict, Any, List
from bikerent.models import RentalItem, RentalContract

def create_contract(data: Dict[str, Any]) -> Dict[str, Any]:
    contract = RentalContract.parse_obj(data)
    raw_dict = contract.dict()
    raw_dict["total_rate"] = contract.total_hourly_rate()
    return raw_dict

def export_contract_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    contract = RentalContract.parse_obj(data)
    return contract.dict()

def summarize_inventory(items_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    items = [RentalItem.parse_obj(i) for i in items_data]
    exported = [item.dict() for item in items]
    return {"count": len(items), "inventory": exported}
