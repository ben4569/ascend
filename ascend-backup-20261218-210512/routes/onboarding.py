import json

from flask import Blueprint, jsonify, request, session

from database.db import db_cursor
from extensions import limiter

onboarding_bp = Blueprint("onboarding", __name__)

PROFILE_FIELDS = {
    "display_name": 100,
    "age_range": 50,
    "country": 100,
    "life_stage": 100,
    "current_level": 100,
}

STEP_FIELDS = {
    1: {"display_name", "age_range", "country"},
    2: {"life_stage", "current_level", "available_time_minutes"},
    3: set(),
}


def authenticated_user_id():
    user_id = session.get("user_id")

    if not user_id:
        return None

    with db_cursor() as cursor:
        cursor.execute(
            "SELECT id, email_verified FROM users WHERE id = %s",
            (user_id,),
        )
        user = cursor.fetchone()

    if not user or not user["email_verified"]:
        session.clear()
        return None

    return user["id"]


def unauthorized():
    return jsonify({
        "error": "authentication_required",
        "message": "Please sign in with a verified account.",
    }), 401


def get_progress(cursor, user_id):
    cursor.execute(
        """
        SELECT current_step, completed_steps, answers, is_completed
        FROM user_onboarding
        WHERE user_id = %s
        """,
        (user_id,),
    )
    onboarding = cursor.fetchone()

    cursor.execute(
        """
        SELECT display_name, age_range, country, life_stage,
               current_level, available_time_minutes
        FROM user_profile
        WHERE user_id = %s
        """,
        (user_id,),
    )
    profile = cursor.fetchone()

    answers = dict(onboarding["answers"] or {}) if onboarding else {}

    if profile:
        for field in PROFILE_FIELDS:
            if profile[field] is not None:
                answers[field] = profile[field]

        if profile["available_time_minutes"] is not None:
            answers["available_time_minutes"] = profile["available_time_minutes"]

    return {
        "current_step": int(onboarding["current_step"]) if onboarding else 1,
        "completed_steps": list(onboarding["completed_steps"] or []) if onboarding else [],
        "answers": answers,
        "is_completed": bool(onboarding["is_completed"]) if onboarding else False,
    }


@onboarding_bp.get("/progress")
@limiter.limit("60 per minute")
def progress():
    user_id = authenticated_user_id()
    if not user_id:
        return unauthorized()

    with db_cursor() as cursor:
        data = get_progress(cursor, user_id)

    return jsonify(data)


@onboarding_bp.put("/progress")
@limiter.limit("120 per hour")
def save_progress():
    user_id = authenticated_user_id()
    if not user_id:
        return unauthorized()

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "invalid_request"}), 400

    step = data.get("step")
    incoming = data.get("answers", {})
    mark_complete = data.get("mark_complete", False)

    if (
        not isinstance(step, int)
        or isinstance(step, bool)
        or step not in (1, 2)
        or not isinstance(incoming, dict)
        or not isinstance(mark_complete, bool)
    ):
        return jsonify({"error": "invalid_request"}), 400

    allowed = STEP_FIELDS[step]
    if any(field not in allowed for field in incoming):
        return jsonify({"error": "unknown_field"}), 400

    cleaned = {}

    for field, value in incoming.items():
        if field == "available_time_minutes":
            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or value not in (15, 30, 45, 60, 90, 120, 180, 240)
            ):
                return jsonify({"error": "invalid_available_time"}), 400
            cleaned[field] = value
            continue

        if not isinstance(value, str):
            return jsonify({"error": "invalid_field_type"}), 400

        value = value.strip()
        if len(value) > PROFILE_FIELDS[field]:
            return jsonify({"error": "field_too_long", "field": field}), 400

        cleaned[field] = value

    with db_cursor() as cursor:
        current = get_progress(cursor, user_id)
        answers = dict(current["answers"])
        answers.update(cleaned)

        cursor.execute(
            """
            INSERT INTO user_profile (
                user_id, display_name, age_range, country,
                life_stage, current_level, available_time_minutes
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id) DO UPDATE SET
                display_name = EXCLUDED.display_name,
                age_range = EXCLUDED.age_range,
                country = EXCLUDED.country,
                life_stage = EXCLUDED.life_stage,
                current_level = EXCLUDED.current_level,
                available_time_minutes = EXCLUDED.available_time_minutes,
                updated_at = NOW()
            """,
            (
                user_id,
                answers.get("display_name") or None,
                answers.get("age_range") or None,
                answers.get("country") or None,
                answers.get("life_stage") or None,
                answers.get("current_level") or None,
                answers.get("available_time_minutes"),
            ),
        )

        completed = list(current["completed_steps"])
        if mark_complete and step not in completed:
            completed.append(step)
        completed.sort()

        next_step = min(step + 1, 3) if mark_complete else step

        cursor.execute(
            """
            INSERT INTO user_onboarding (
                user_id, current_step, completed_steps, answers,
                is_completed, updated_at
            )
            VALUES (%s, %s, %s::jsonb, %s::jsonb, FALSE, NOW())
            ON CONFLICT (user_id) DO UPDATE SET
                current_step = EXCLUDED.current_step,
                completed_steps = EXCLUDED.completed_steps,
                answers = EXCLUDED.answers,
                updated_at = NOW()
            """,
            (
                user_id,
                next_step,
                json.dumps(completed),
                json.dumps(answers),
            ),
        )

    return jsonify({
        "saved": True,
        "current_step": next_step,
        "completed_steps": completed,
    })


@onboarding_bp.post("/complete")
@limiter.limit("10 per hour")
def complete():
    user_id = authenticated_user_id()
    if not user_id:
        return unauthorized()

    with db_cursor() as cursor:
        data = get_progress(cursor, user_id)
        answers = data["answers"]

        required = (
            "display_name",
            "age_range",
            "country",
            "life_stage",
            "current_level",
            "available_time_minutes",
        )

        missing = [
            field for field in required
            if answers.get(field) is None
            or answers.get(field) == ""
        ]

        if missing:
            return jsonify({
                "error": "profile_incomplete",
                "missing_fields": missing,
            }), 400

        if not {1, 2}.issubset(set(data["completed_steps"])):
            return jsonify({
                "error": "steps_incomplete",
                "message": "Please complete both profile steps first.",
            }), 400

        cursor.execute(
            """
            UPDATE user_onboarding
            SET current_step = 3,
                is_completed = TRUE,
                updated_at = NOW()
            WHERE user_id = %s
            """,
            (user_id,),
        )

    return jsonify({
        "completed": True,
        "redirect_to": "/dashboard",
    })
