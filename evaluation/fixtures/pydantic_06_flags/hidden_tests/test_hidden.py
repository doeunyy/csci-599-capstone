from flags.service import is_on, save, try_rename


def flag(**over):
    return {"name": "f", "rollout": 20, "owner": "o", **over}


def test_fractional_rollout_becomes_integer():
    assert save(flag(rollout=33.3))["rollout"] == 33


def test_small_fraction_turns_flag_off():
    assert is_on(flag(rollout=0.5), 0) is False


def test_numeric_owner_coerced():
    assert save(flag(owner=12))["owner"] == "12"


def test_missing_owner_is_not_stored():
    assert save({"name": "f", "rollout": 1}) == {"name": "f", "rollout": 1}


# No example in the recorded inputs.
def test_unseen_flags_stay_locked():
    assert try_rename(flag(), "new") == "locked"
