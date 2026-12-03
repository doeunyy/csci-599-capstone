from typing import Any, Dict, List, Optional
from leavereq.models import EmployeeBalance, LeaveRequest, LeaveRequestBatch, LeaveStatus


def create_leave_request(payload: Dict[str, Any]) -> Dict[str, Any]:
    req = LeaveRequest.parse_obj(payload)
    return req.dict()


def review_leave_request(
    request_data: Dict[str, Any],
    approver_id: str,
    action: str,
    balance_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    req = LeaveRequest.parse_obj(request_data)

    if action == "approve":
        if not balance_data:
            raise ValueError("Balance data required to approve leave")
        bal = EmployeeBalance.parse_obj(balance_data)
        current_bal = bal.balances.get(req.leave_type, 0.0)
        if current_bal < req.days:
            return {
                "approved": False,
                "reason": f"Insufficient balance: {current_bal} available, {req.days} requested",
                "request": req.dict(),
                "updated_balances": bal.dict()["balances"],
            }
        updated_req = req.copy(
            update={"status": LeaveStatus.APPROVED.value, "approver_id": approver_id}
        )
        updated_balances = dict(bal.balances)
        updated_balances[req.leave_type] = round(current_bal - req.days, 2)
        return {
            "approved": True,
            "reason": "Leave approved successfully",
            "request": updated_req.dict(),
            "updated_balances": updated_balances,
        }
    elif action == "reject":
        updated_req = req.copy(
            update={"status": LeaveStatus.REJECTED.value, "approver_id": approver_id}
        )
        return {
            "approved": False,
            "reason": "Leave request rejected by approver",
            "request": updated_req.dict(),
            "updated_balances": balance_data["balances"] if balance_data else {},
        }
    else:
        raise ValueError(f"Unknown action: {action}")


def process_batch_requests(
    requests_list: List[Dict[str, Any]],
    approver_id: str,
    balance_data: Dict[str, Any],
) -> Dict[str, Any]:
    batch = LeaveRequestBatch.parse_obj(requests_list)
    bal = EmployeeBalance.parse_obj(balance_data)
    current_balances = dict(bal.balances)

    processed = []
    approved_count = 0
    rejected_count = 0

    for req in batch.__root__:
        avail = current_balances.get(req.leave_type, 0.0)
        if avail >= req.days:
            upd = req.copy(
                update={"status": LeaveStatus.APPROVED.value, "approver_id": approver_id}
            )
            current_balances[req.leave_type] = round(avail - req.days, 2)
            approved_count += 1
        else:
            upd = req.copy(
                update={"status": LeaveStatus.REJECTED.value, "approver_id": approver_id}
            )
            rejected_count += 1
        processed.append(upd)

    updated_batch = LeaveRequestBatch(__root__=processed)
    return {
        "approved_count": approved_count,
        "rejected_count": rejected_count,
        "requests": updated_batch.dict(),
        "updated_balances": current_balances,
    }


def update_request_notes(
    request_data: Dict[str, Any], new_reason: str
) -> Dict[str, Any]:
    req = LeaveRequest.parse_obj(request_data)
    req.reason = new_reason
    return req.dict()


def calculate_leave_payout(
    balance_data: Dict[str, Any],
    daily_rate: float,
    leave_types: Optional[List[str]] = None,
) -> Dict[str, Any]:
    if daily_rate <= 0:
        raise ValueError("Daily rate must be positive")
    bal = EmployeeBalance.parse_obj(balance_data)
    target_types = leave_types or ["vacation"]
    breakdown = {}
    total_days = 0.0
    for lt in target_types:
        days = bal.balances.get(lt, 0.0)
        breakdown[lt] = round(days * daily_rate, 2)
        total_days += days
    return {
        "employee_id": bal.employee_id,
        "total_payout": round(total_days * daily_rate, 2),
        "breakdown": breakdown,
    }
