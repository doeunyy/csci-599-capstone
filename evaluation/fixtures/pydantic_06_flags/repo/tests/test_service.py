from flags.service import is_on, save

FLAG = {"name": "dark", "rollout": 50, "enabled": True, "owner": "ui"}


def test_save():
    assert save(FLAG) == FLAG


def test_rollout():
    assert is_on(FLAG, 10) is True
    assert is_on(FLAG, 90) is False


def test_extra_fields_kept():
    assert save({**FLAG, "ticket": "T-1"})["ticket"] == "T-1"
