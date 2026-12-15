"""Phase 7 tests: Achievement badges evaluation for duels, stats, CF rank, and consistency."""

from datetime import timedelta
import json

from app.database import utcnow
from app.models import (
    CodeforcesProfileCache,
    Duel,
    DuelProblem,
    LeetCodeProfileCache,
    Notification,
    User,
    UserBadge,
)
from app.services.badges_service import evaluate_badges_for_user
from app.services.duel_engine import finalize_duel


def _mk_user(db_session, email, username, duel_rating=1200):
    u = User(
        email=email,
        username=username,
        full_name=username,
        password_hash="x",
        is_verified=True,
        duel_rating=duel_rating,
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


def test_duel_badges_speed_giant_clean_sweep_and_platform_master(db_session):
    underdog = _mk_user(db_session, "iit2025001@iiita.ac.in", "underdog", duel_rating=1100)
    giant = _mk_user(db_session, "iit2025002@iiita.ac.in", "giant", duel_rating=1350)

    # 3-problem CF duel won by underdog solving all 3, one in 180s (<5 min)
    d1 = Duel(
        challenger_id=underdog.id,
        opponent_id=giant.id,
        platform="codeforces",
        problem_count=3,
        cf_count=3,
        duration_minutes=30,
        is_rated=True,
        status="active",
        invite_expires_at=utcnow(),
        start_time=utcnow() - timedelta(minutes=10),
        end_time=utcnow() + timedelta(minutes=20),
    )
    db_session.add(d1)
    db_session.commit()
    for i in range(3):
        db_session.add(
            DuelProblem(
                duel_id=d1.id,
                position=i,
                platform="codeforces",
                problem_key=f"100:{chr(65 + i)}",
                title=f"P{i}",
                difficulty_label="1200",
                url="https://codeforces.com",
                challenger_status="solved",
                challenger_solve_seconds=180 if i == 0 else 400,
                opponent_status="not_tried",
            )
        )
    db_session.commit()
    db_session.refresh(d1)

    finalize_duel(db_session, d1)
    slugs = {b.slug for b in db_session.query(UserBadge).filter(UserBadge.user_id == underdog.id).all()}
    assert {"first_duel", "first_win", "giant_slayer", "speed_demon", "clean_sweep"}.issubset(slugs)

    # Also win a LeetCode duel -> Platform Master; 3rd win -> 3-Win Streak
    for plat in ("leetcode", "codeforces"):
        d = Duel(
            challenger_id=underdog.id,
            opponent_id=giant.id,
            platform=plat,
            problem_count=1,
            duration_minutes=20,
            is_rated=True,
            status="active",
            invite_expires_at=utcnow(),
        )
        db_session.add(d)
        db_session.commit()
        finalize_duel(db_session, d, forfeit_winner_id=underdog.id)

    slugs2 = {b.slug for b in db_session.query(UserBadge).filter(UserBadge.user_id == underdog.id).all()}
    assert "platform_master" in slugs2
    assert "streak_3" in slugs2
    assert db_session.query(Notification).filter(Notification.user_id == underdog.id, Notification.kind == "badge").count() >= 5


def test_problem_solver_cf_rank_and_consistency_badges(db_session):
    u = _mk_user(db_session, "iit2025010@iiita.ac.in", "grinder")
    days_cf = [f"2026-11-{d:02d}" for d in range(1, 21)]  # 20 days
    days_lc = [f"2026-12-{d:02d}" for d in range(1, 16)]  # +15 days = 35 days

    db_session.add(
        CodeforcesProfileCache(
            user_id=u.id,
            handle="cf_grinder",
            rating=1650,
            max_rating=1920,
            unique_solved_count=320,
            active_days_60d_json=json.dumps(days_cf),
        )
    )
    db_session.add(
        LeetCodeProfileCache(
            user_id=u.id,
            username="lc_grinder",
            total_solved=210,
            active_days_60d_json=json.dumps(days_lc),
        )
    )
    db_session.commit()

    evaluate_badges_for_user(db_session, u)
    slugs = {b.slug for b in db_session.query(UserBadge).filter(UserBadge.user_id == u.id).all()}
    assert {"solved_100", "solved_250", "solved_500"}.issubset(slugs)
    assert "solved_1000" not in slugs
    assert {"cf_pupil", "cf_specialist", "cf_expert", "cf_cm_plus"}.issubset(slugs)
    assert {"consistency_7", "consistency_30"}.issubset(slugs)
