from typing import Any, Dict, List
from pydantic import ValidationError
from leaderboard.models import (
    LeaderboardEntry,
    PaginatedLeaderboard,
    PlayerProfile,
    ScoreSubmission,
)


def determine_tier(game_mode: str, score: int) -> str:
    if game_mode == "hardcore":
        if score >= 30000:
            return "Legend"
        if score >= 10000:
            return "Survivor"
        return "Mortal"
    elif game_mode == "survival":
        if score >= 50000:
            return "Grandmaster"
        if score >= 20000:
            return "Master"
        if score >= 5000:
            return "Diamond"
        return "Gold"
    else:
        if score >= 100000:
            return "Speed Demon"
        if score >= 50000:
            return "Racer"
        return "Challenger"


def submit_score(payload: Dict[str, Any]) -> Dict[str, Any]:
    submission = ScoreSubmission.parse_obj(payload)
    tier = determine_tier(submission.game_mode, submission.score)
    result = submission.dict()
    result["tier"] = tier
    return result


def update_player_profile(
    current_profile: Dict[str, Any],
    updates: Dict[str, Any],
) -> Dict[str, Any]:
    profile = PlayerProfile.parse_obj(current_profile)
    updated = profile.copy(update=updates)
    return updated.dict()


def build_leaderboard(
    submissions: List[Dict[str, Any]],
    page: int = 1,
    page_size: int = 10,
) -> Dict[str, Any]:
    parsed = [ScoreSubmission.parse_obj(s) for s in submissions]
    parsed.sort(key=lambda s: s.score, reverse=True)

    total = len(parsed)
    start = (page - 1) * page_size
    end = start + page_size
    paged = parsed[start:end]

    entries: List[LeaderboardEntry] = []
    for i, sub in enumerate(paged, start=start + 1):
        tier = determine_tier(sub.game_mode, sub.score)
        badge = "TOP_TEN" if i <= 10 else None
        entries.append(
            LeaderboardEntry(
                rank=i,
                player_id=sub.player_id,
                display_name=sub.display_name,
                game_mode=sub.game_mode,
                score=sub.score,
                tier=tier,
                badge=badge,
            )
        )

    has_more = end < total
    leaderboard_page = PaginatedLeaderboard[LeaderboardEntry](
        entries=entries,
        total=total,
        page=page,
        page_size=page_size,
        has_more=has_more,
    )
    return leaderboard_page.dict(exclude_none=True)


def batch_process_submissions(
    submissions: List[Dict[str, Any]],
) -> Dict[str, Any]:
    accepted: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []

    for item in submissions:
        try:
            sub = ScoreSubmission.parse_obj(item)
            tier = determine_tier(sub.game_mode, sub.score)
            data = sub.dict()
            data["tier"] = tier
            accepted.append(data)
        except ValidationError as exc:
            rejected.append({
                "raw": item,
                "errors": exc.errors(),
            })

    return {
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "accepted": accepted,
        "rejected": rejected,
    }
