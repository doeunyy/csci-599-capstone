import pytest

from accounts.service import display_name, register


def account(**over):
    return {"username": "zoe", "email": "z@example.com", "tags": ["A"], "plan": "pro", "seats": 2, **over}


def test_username_padding_is_stripped_before_matching():
    assert register(account(username=" zoe "))["username"] == "zoe"


def test_tags_are_stripped_and_lowercased():
    assert register(account(tags=[" Beta "]))["tags"] == ["beta"]


def test_label_uses_stripped_email():
    assert display_name(account(email=" z@example.com\n")) == "zoe <z@example.com>"


def test_plan_defaults_to_none():
    data = account()
    del data["plan"]
    assert register(data)["plan"] is None


def test_trailing_newline_username_rejected_or_stripped_like_before():
    assert register(account(username="zoe\n"))["username"] == "zoe"


def test_uppercase_username_rejected():
    with pytest.raises(ValueError):
        register(account(username="Zoe"))
