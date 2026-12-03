import pytest
from pydantic import ValidationError
from leaderboard.service import (
    build_leaderboard,
    submit_score,
    update_player_profile,
)


def test_float_score_truncation_to_int():
    payload = {
        "player_id": "sniper_pro",
        "display_name": "Sniper",
        "game_mode": "survival",
        "score": 15200.99,
    }
    result = submit_score(payload)
    assert result["score"] == 15200
    assert result == {
        "player_id": "sniper_pro",
        "display_name": "Sniper",
        "game_mode": "survival",
        "score": 15200,
        "raw_stats": {},
        "tier": "Diamond",
    }


def test_anystr_strip_whitespace_config():
    payload = {
        "player_id": "  pilot_7  ",
        "display_name": "   Ace Pilot  ",
        "game_mode": "time_attack",
        "score": 60000,
    }
    result = submit_score(payload)
    assert result["player_id"] == "pilot_7"
    assert result["display_name"] == "Ace Pilot"


def test_extra_fields_ignored():
    payload = {
        "player_id": "stealth_9",
        "display_name": "Stealth",
        "game_mode": "survival",
        "score": 8000,
        "client_build": "v1.2.3",
        "cheat_engine": False,
        "extra_tag": 999,
    }
    result = submit_score(payload)
    assert "client_build" not in result
    assert "cheat_engine" not in result
    assert "extra_tag" not in result
    assert result == {
        "player_id": "stealth_9",
        "display_name": "Stealth",
        "game_mode": "survival",
        "score": 8000,
        "raw_stats": {},
        "tier": "Diamond",
    }


def test_regex_validation_on_player_id():
    payload = {
        "player_id": "bad$$id",
        "display_name": "Bad",
        "game_mode": "survival",
        "score": 1000,
    }
    with pytest.raises(ValidationError) as exc_info:
        submit_score(payload)
    errs = exc_info.value.errors()
    assert len(errs) == 1
    assert errs[0]["loc"] == ("player_id",)
    assert errs[0]["type"] == "value_error.str.regex"
    assert errs[0]["msg"] == 'string does not match regex "^[a-zA-Z0-9_]{3,16}$"'


def test_validator_with_values_argument():
    with pytest.raises(ValidationError) as exc_1:
        submit_score({
            "player_id": "neg_score",
            "display_name": "Neg",
            "game_mode": "survival",
            "score": -10,
        })
    assert "survival score cannot be negative" in exc_1.value.errors()[0]["msg"]

    with pytest.raises(ValidationError) as exc_2:
        submit_score({
            "player_id": "zero_time",
            "display_name": "Zero",
            "game_mode": "time_attack",
            "score": 0,
        })
    assert "time_attack time must be positive milliseconds" in exc_2.value.errors()[0]["msg"]


def test_root_validator_hardcore_flawless_bonus():
    payload_flawless = {
        "player_id": "iron_man",
        "display_name": "Iron",
        "game_mode": "hardcore",
        "score": 25000,
        "raw_stats": {"flawless": True, "kills": 40},
    }
    res_flawless = submit_score(payload_flawless)
    assert res_flawless["score"] == 30000
    assert res_flawless["tier"] == "Legend"

    payload_normal = {
        "player_id": "iron_man",
        "display_name": "Iron",
        "game_mode": "hardcore",
        "score": 25000,
        "raw_stats": {"flawless": False, "kills": 40},
    }
    res_normal = submit_score(payload_normal)
    assert res_normal["score"] == 25000
    assert res_normal["tier"] == "Survivor"


def test_generic_model_pagination_exclude_none_badge():
    items = [
        {
            "player_id": f"player_{i:02d}",
            "display_name": f"P{i}",
            "game_mode": "survival",
            "score": 1000 * (20 - i),
        }
        for i in range(1, 13)
    ]
    p1 = build_leaderboard(items, page=1, page_size=10)
    assert p1["total"] == 12
    assert p1["has_more"] is True
    assert len(p1["entries"]) == 10
    assert p1["entries"][0]["badge"] == "TOP_TEN"
    assert p1["entries"][9]["badge"] == "TOP_TEN"

    p2 = build_leaderboard(items, page=2, page_size=10)
    assert p2["total"] == 12
    assert p2["has_more"] is False
    assert len(p2["entries"]) == 2
    assert p2["entries"][0]["rank"] == 11
    assert "badge" not in p2["entries"][0]
    assert p2["entries"][1]["rank"] == 12
    assert "badge" not in p2["entries"][1]


def test_update_player_profile_copy():
    current = {
        "player_id": "veteran_1",
        "display_name": "OldName",
        "region": "EU_WEST",
    }
    updates = {"display_name": "NewName"}
    res = update_player_profile(current, updates)
    assert res == {
        "player_id": "veteran_1",
        "display_name": "NewName",
        "region": "EU_WEST",
    }
