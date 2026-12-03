import pytest
from leavereq.models import LeaveRequest, LeaveRequestBatch, LeaveStatus
from leavereq.service import create_leave_request
from pydantic import ValidationError


def test_pre_validator_empty_reason_becomes_none():
    payload = {
        "request_id": "LR-3001",
        "employee_id": "EMP-301",
        "leave_type": "vacation",
        "start_date": "2021-09-01",
        "end_date": "2021-09-02",
        "days": 2.0,
        "reason": "    ",
    }
    res = create_leave_request(payload)
    assert res == {
        "request_id": "LR-3001",
        "employee_id": "EMP-301",
        "leave_type": "vacation",
        "start_date": "2021-09-01",
        "end_date": "2021-09-02",
        "days": 2.0,
        "reason": None,
        "status": "pending",
        "approver_id": None,
    }


def test_root_validator_date_ordering():
    payload = {
        "request_id": "LR-3002",
        "employee_id": "EMP-302",
        "leave_type": "personal",
        "start_date": "2021-09-10",
        "end_date": "2021-09-05",
        "days": 5.0,
    }
    with pytest.raises(ValidationError) as exc_info:
        create_leave_request(payload)
    errors = exc_info.value.errors()
    assert len(errors) == 1
    assert errors[0]["msg"] == "end_date cannot be earlier than start_date"
    assert errors[0]["type"] == "value_error"


def test_use_enum_values_stores_strings():
    payload = {
        "request_id": "LR-3003",
        "employee_id": "EMP-303",
        "leave_type": "sick",
        "start_date": "2021-09-12",
        "end_date": "2021-09-12",
        "days": 1.0,
    }
    req = LeaveRequest.parse_obj(payload)
    assert isinstance(req.leave_type, str)
    assert not isinstance(req.leave_type, LeaveStatus)
    assert req.leave_type == "sick"
    assert req.status == "pending"
    dumped = req.dict()
    assert dumped["leave_type"] == "sick"
    assert dumped["status"] == "pending"


def test_validate_assignment_on_attribute_mutation():
    req = LeaveRequest.parse_obj({
        "request_id": "LR-3004",
        "employee_id": "EMP-304",
        "leave_type": "vacation",
        "start_date": "2021-09-15",
        "end_date": "2021-09-16",
        "days": 2.0,
        "reason": "Original note",
    })
    req.reason = "   "
    assert req.reason is None
    with pytest.raises(ValidationError) as exc_info:
        req.days = -1.0
    assert exc_info.value.errors()[0]["type"] == "value_error.number.not_gt"


def test_batch_root_model_dict_structure():
    items = [
        {
            "request_id": "LR-3005",
            "employee_id": "EMP-305",
            "leave_type": "vacation",
            "start_date": "2021-10-01",
            "end_date": "2021-10-02",
            "days": 2.0,
        },
        {
            "request_id": "LR-3006",
            "employee_id": "EMP-305",
            "leave_type": "sick",
            "start_date": "2021-10-05",
            "end_date": "2021-10-05",
            "days": 1.0,
        },
    ]
    batch = LeaveRequestBatch.parse_obj(items)
    result_dict = batch.dict()
    assert isinstance(result_dict, dict)
    assert "__root__" in result_dict
    assert result_dict == {
        "__root__": [
            {
                "request_id": "LR-3005",
                "employee_id": "EMP-305",
                "leave_type": "vacation",
                "start_date": "2021-10-01",
                "end_date": "2021-10-02",
                "days": 2.0,
                "reason": None,
                "status": "pending",
                "approver_id": None,
            },
            {
                "request_id": "LR-3006",
                "employee_id": "EMP-305",
                "leave_type": "sick",
                "start_date": "2021-10-05",
                "end_date": "2021-10-05",
                "days": 1.0,
                "reason": None,
                "status": "pending",
                "approver_id": None,
            },
        ]
    }
    assert len(batch.__root__) == 2
    assert batch.__root__[0].request_id == "LR-3005"
    assert batch.__root__[1].leave_type == "sick"


def test_model_copy_with_update():
    req = LeaveRequest.parse_obj({
        "request_id": "LR-3007",
        "employee_id": "EMP-307",
        "leave_type": "unpaid",
        "start_date": "2021-11-01",
        "end_date": "2021-11-03",
        "days": 3.0,
        "reason": "Personal sabbatical",
    })
    copied = req.copy(update={"status": "approved", "approver_id": "MGR-555"})
    assert copied.status == "approved"
    assert copied.approver_id == "MGR-555"
    assert req.status == "pending"
    assert req.approver_id is None
    assert copied.dict() == {
        "request_id": "LR-3007",
        "employee_id": "EMP-307",
        "leave_type": "unpaid",
        "start_date": "2021-11-01",
        "end_date": "2021-11-03",
        "days": 3.0,
        "reason": "Personal sabbatical",
        "status": "approved",
        "approver_id": "MGR-555",
    }


def test_extra_forbid_rejects_unknown_fields():
    payload = {
        "request_id": "LR-3008",
        "employee_id": "EMP-308",
        "leave_type": "vacation",
        "start_date": "2021-12-01",
        "end_date": "2021-12-02",
        "days": 2.0,
        "custom_metadata": "not_allowed",
    }
    with pytest.raises(ValidationError) as exc_info:
        create_leave_request(payload)
    errors = exc_info.value.errors()
    assert len(errors) == 1
    assert errors[0]["type"] == "value_error.extra"
    assert errors[0]["loc"] == ("custom_metadata",)


def test_regex_validation_on_request_id():
    payload = {
        "request_id": "INVALID-123",
        "employee_id": "EMP-309",
        "leave_type": "vacation",
        "start_date": "2021-12-10",
        "end_date": "2021-12-11",
        "days": 2.0,
    }
    with pytest.raises(ValidationError) as exc_info:
        create_leave_request(payload)
    errors = exc_info.value.errors()
    assert len(errors) == 1
    assert errors[0]["loc"] == ("request_id",)
    assert errors[0]["type"] == "value_error.str.regex"
