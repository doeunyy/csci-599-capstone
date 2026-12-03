import pytest
from leaderboard.service import (
    submit_score,
    update_player_profile,
    build_leaderboard,
)


def test_submit_valid_survival_score():
    payload = {
        "player_id": "player_01",
        "display_name": "  Valkyrie  ",
        "game_mode": "survival",
        "score": 25000,
    }
    res = submit_score(payload)
    assert res["player_id"] == "player_01"
    assert res["display_name"] == "Valkyrie"
    assert res["game_mode"] == "survival"
    assert res["score"] == 25000
    assert res["tier"] == "Master"


def test_update_profile_preserves_id():
    current = {
        "player_id": "player_02",
        "display_name": "Striker",
        "region": "GLOBAL",
    }
    updates = {"region": "EU_WEST"}
    res = update_player_profile(current, updates)
    assert res == {
        "player_id": "player_02",
        "display_name": "Striker",
        "region": "EU_WEST",
    }


def test_leaderboard_ranking_order():
    scores = [
        {"player_id": "p_low", "display_name": "Low", "game_mode": "survival", "score": 1000},
        {"player_id": "p_high", "display_name": "High", "game_mode": "survival", "score": 9000},
        {"player_id": "p_mid", "display_name": "Mid", "game_mode": "survival", "score": 5000},
    ]
    board = build_leaderboard(scores, page=1, page_size=2)
    assert board["total"] == 3
    assert board["page"] == 1
    assert board["page_size"] == 2
    assert board["has_more"] is True
    assert len(board["entries"]) == 2
    assert board["entries"][0]["player_id"] == "p_high"
    assert board["entries"][0]["rank"] == 1
    assert board["entries"][1]["player_id"] == "p_mid"
    assert board["entries"][1]["rank"] == 2
