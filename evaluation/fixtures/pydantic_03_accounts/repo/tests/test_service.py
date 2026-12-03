import pytest

from accounts.service import display_name, register

ACCOUNT = {"username": "ada", "email": "ada@example.com", "tags": ["VIP"], "plan": "pro", "seats": 3}


def test_register():
    assert register(ACCOUNT)["tags"] == ["vip"]


def test_display_name():
    assert display_name(ACCOUNT) == "ada <ada@example.com>"


def test_free_plan_limit():
    with pytest.raises(ValueError):
        register({**ACCOUNT, "plan": "free"})
