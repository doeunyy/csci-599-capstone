from leavereq.service import (
    calculate_leave_payout,
    create_leave_request,
    review_leave_request,
)


def test_create_leave_request_trims_whitespace():
    payload = {
        "request_id": "LR-2001",
        "employee_id": "EMP-010",
        "leave_type": "vacation",
        "start_date": "2021-07-01",
        "end_date": "2021-07-05",
        "days": 5.0,
        "reason": "   Annual family vacation   ",
    }
    res = create_leave_request(payload)
    assert res["reason"] == "Annual family vacation"
    assert res["status"] == "pending"
    assert res["approver_id"] is None


def test_review_leave_request_reject():
    req = {
        "request_id": "LR-2002",
        "employee_id": "EMP-015",
        "leave_type": "sick",
        "start_date": "2021-07-10",
        "end_date": "2021-07-11",
        "days": 2.0,
        "reason": "Headache",
        "status": "pending",
        "approver_id": None,
    }
    res = review_leave_request(req, "MGR-001", "reject")
    assert res["approved"] is False
    assert res["request"]["status"] == "rejected"
    assert res["request"]["approver_id"] == "MGR-001"


def test_calculate_leave_payout():
    balance_data = {
        "employee_id": "EMP-020",
        "balances": {"vacation": 10.0, "sick": 5.0},
    }
    res = calculate_leave_payout(balance_data, 200.0, ["vacation"])
    assert res == {
        "employee_id": "EMP-020",
        "total_payout": 2000.0,
        "breakdown": {"vacation": 2000.0},
    }
