import hashlib
import os
import re
from datetime import datetime, timedelta, timezone

from flask import (
    Blueprint,
    current_app,
    jsonify,
    redirect,
    request,
    session,
)

from authlib.integrations.flask_client import OAuth
from flask_wtf.csrf import generate_csrf

from database.db import db_cursor
from extensions import limiter
from services.email import APP_BASE_URL, send_verification_email
from utils.passwords import hash_password, verify_password
from utils.tokens import generate_verification_token


auth_bp = Blueprint("auth", __name__)

oauth = OAuth()

oauth.register(
    name="google",
    server_metadata_url=(
        "https://accounts.google.com/.well-known/openid-configuration"
    ),
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    client_kwargs={
        "scope": "openid profile email",
    },
)




@auth_bp.get("/csrf")
def get_csrf_token():
    response = jsonify({
        "csrf_token": generate_csrf()
    })
    response.headers["Cache-Control"] = "no-store"
    return response

EMAIL_PATTERN = re.compile(
    r"^[^\s@]+@[^\s@]+\.[^\s@]+$"
)


def validate_password(password: str) -> str | None:
    if len(password) < 8:
        return "Password must be at least 8 characters"

    if re.search(r"\s", password):
        return "Spaces aren't allowed"

    if not re.search(r"[A-Z]", password):
        return "Add an uppercase letter"

    if not re.search(r"\d", password):
        return "Add a number"

    if not re.search(
        r"""[!@#$%^&*(),.?":{}|<>\_\-\\[\]/;'`~+=]""",
        password,
    ):
        return "Add a special character"

    return None


# ============================================================
# EMAIL / PASSWORD SIGNUP
# ============================================================

@auth_bp.post("/signup")
@limiter.limit(
    lambda: "3 per hour"
    if current_app.config.get("IS_PRODUCTION", False)
    else "20 per hour"
)
def signup():
    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")

    if not isinstance(password, str):
        password = ""

    # Validate email
    if not email or not EMAIL_PATTERN.fullmatch(email):
        return jsonify({
            "error": "Enter a valid email address"
        }), 400

    # Validate password
    password_error = validate_password(password)

    if password_error:
        return jsonify({
            "error": password_error
        }), 400

    password_hash = hash_password(password)

    # Temporary username.
    # We will improve username generation later.
    username = email.split("@", 1)[0][:50]

    try:
        with db_cursor() as cursor:

            # Check whether this email already exists
            cursor.execute(
                """
                SELECT id, email_verified
                FROM users
                WHERE LOWER(email) = %s
                """,
                (email,),
            )

            existing_user = cursor.fetchone()

            if existing_user:

                # Account exists but hasn't verified email
                if not existing_user["email_verified"]:
                    return jsonify({
                        "error": (
                            "An account already exists with this email "
                            "and is waiting for verification."
                        )
                    }), 409

                # Fully verified account already exists
                return jsonify({
                    "error": "An account with this email already exists"
                }), 409

            # Create unverified account
            cursor.execute(
                """
                INSERT INTO users (
                    username,
                    email,
                    password_hash,
                    email_verified
                )
                VALUES (%s, %s, %s, FALSE)
                RETURNING id
                """,
                (
                    username,
                    email,
                    password_hash,
                ),
            )

            user = cursor.fetchone()

            # Generate secure verification token
            token, token_hash = generate_verification_token()

            # Token expires in 30 minutes
            expires_at = (
                datetime.now(timezone.utc)
                + timedelta(minutes=30)
            )

            # Store ONLY the hash in the database
            cursor.execute(
                """
                INSERT INTO email_verification_tokens (
                    user_id,
                    token_hash,
                    expires_at
                )
                VALUES (%s, %s, %s)
                """,
                (
                    user["id"],
                    token_hash,
                    expires_at,
                ),
            )

        # Send email after successful database transaction
        send_verification_email(
            email=email,
            token=token,
        )

        # Keep a temporary reference to this account in the
        # browser that initiated signup. This is NOT authentication.
        session.clear()
        session["pending_verification_user_id"] = user["id"]
        session.permanent = True

        return jsonify({
            "message": (
                "Account created. "
                "Check your email to verify your account."
            ),
            "user": {
                "id": user["id"],
                "email": email,
                "email_verified": False,
            },
        }), 201

    except Exception:
        raise


@auth_bp.get("/verification-status")
@limiter.limit("30 per minute")
def verification_status():
    """
    Check verification status only for the account associated
    with this browser's pending signup session.
    """
    pending_user_id = session.get("pending_verification_user_id")

    if not pending_user_id:
        return jsonify({
            "pending": False,
            "verified": False,
        })

    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT email_verified
            FROM users
            WHERE id = %s
            """,
            (pending_user_id,),
        )
        user = cursor.fetchone()

    if not user:
        session.pop("pending_verification_user_id", None)
        return jsonify({
            "pending": False,
            "verified": False,
        })

    return jsonify({
        "pending": True,
        "verified": bool(user["email_verified"]),
    })


# ============================================================
# EMAIL VERIFICATION
# ============================================================

@auth_bp.get("/verify-email")
@limiter.limit("20 per minute")
def verify_email():
    """
    GET must never modify account state.
    It only forwards the token to the frontend confirmation page.
    """
    from urllib.parse import urlencode

    token = request.args.get("token", "").strip()
    status = "invalid" if not token else None

    query = {"token": token} if token else {"status": status}
    frontend_url = f"{APP_BASE_URL.rstrip('/')}/verify-email?{urlencode(query)}"

    response = redirect(frontend_url)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@auth_bp.post("/verify-email")
@limiter.limit("10 per minute")
def confirm_email():
    data = request.get_json(silent=True) or {}
    token = data.get("token", "")

    if not isinstance(token, str) or not token or len(token) > 200:
        return jsonify({"error": "invalid_or_expired"}), 400

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    with db_cursor() as cursor:
        # Atomically consume the token. Only one request can succeed.
        cursor.execute(
            """
            UPDATE email_verification_tokens
            SET used_at = NOW()
            WHERE token_hash = %s
              AND used_at IS NULL
              AND expires_at > NOW()
            RETURNING user_id
            """,
            (token_hash,),
        )
        verification = cursor.fetchone()

        if not verification:
            cursor.execute(
                """
                SELECT used_at, expires_at
                FROM email_verification_tokens
                WHERE token_hash = %s
                """,
                (token_hash,),
            )
            existing = cursor.fetchone()

            if not existing:
                result = "invalid"
            elif existing["used_at"] is not None:
                result = "used"
            else:
                result = "expired"

            return jsonify({"error": result}), 400

        # Update the account in the same transaction.
        cursor.execute(
            """
            UPDATE users
            SET email_verified = TRUE,
                updated_at = NOW()
            WHERE id = %s
            RETURNING id
            """,
            (verification["user_id"],),
        )

        user = cursor.fetchone()
        if not user:
            # Raising causes db_cursor() to roll back token consumption.
            raise RuntimeError("Verification token references a missing user")

    # Deliberately do not create an authenticated session here.
    return jsonify({
        "message": "Email verified successfully.",
        "status": "success",
    }), 200


# ============================================================
# EMAIL / PASSWORD LOGIN
# ============================================================

@auth_bp.post("/login")
@limiter.limit("5 per minute")
@limiter.limit("20 per hour")
def login():
    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")

    if not isinstance(password, str):
        password = ""

    if not email or not password:
        return jsonify({
            "error": "Invalid email or password"
        }), 401

    with db_cursor() as cursor:

        cursor.execute(
            """
            SELECT
                id,
                email,
                password_hash,
                email_verified
            FROM users
            WHERE LOWER(email) = %s
            """,
            (email,),
        )

        user = cursor.fetchone()

    # Invalid credentials
    if not user or not user["password_hash"]:
        return jsonify({
            "error": "Invalid email or password"
        }), 401

    # Verify password
    if not verify_password(
        password,
        user["password_hash"],
    ):
        return jsonify({
            "error": "Invalid email or password"
        }), 401

    # Don't allow unverified email/password accounts into the app
    if not user["email_verified"]:
        return jsonify({
            "error": (
                "Please verify your email before logging in."
            ),
            "email_verified": False,
        }), 403

    # Successful login
    session.clear()
    session["user_id"] = user["id"]

    return jsonify({
        "message": "Logged in",
        "user": {
            "id": user["id"],
            "email": user["email"],
            "email_verified": True,
        },
    })


# ============================================================
# LOGOUT
# ============================================================

@auth_bp.post("/logout")
def logout():
    session.clear()

    return jsonify({
        "message": "Logged out"
    })


# ============================================================
# CURRENT USER
# ============================================================

@auth_bp.get("/me")
def me():
    user_id = session.get("user_id")

    if not user_id:
        return jsonify({
            "authenticated": False
        })

    with db_cursor() as cursor:

        cursor.execute(
            """
            SELECT
                id,
                email,
                username,
                email_verified
            FROM users
            WHERE id = %s
            """,
            (user_id,),
        )

        user = cursor.fetchone()

    if not user:
        session.clear()

        return jsonify({
            "authenticated": False
        })

    return jsonify({
        "authenticated": True,
        "user": {
            "id": user["id"],
            "email": user["email"],
            "username": user["username"],
            "email_verified": user["email_verified"],
        },
    })


# ============================================================
# GOOGLE LOGIN
# ============================================================

@auth_bp.get("/google")
def google_login():
    redirect_uri = (
        "http://localhost:5000/auth/google/callback"
    )

    return oauth.google.authorize_redirect(
        redirect_uri
    )


# ============================================================
# GOOGLE CALLBACK
# ============================================================

@auth_bp.get("/google/callback")
def google_callback():
    token = oauth.google.authorize_access_token()

    userinfo = token["userinfo"]

    google_sub = userinfo["sub"]
    email = userinfo.get("email")

    if not email:
        return jsonify({
            "error": (
                "Google account did not provide "
                "an email address"
            )
        }), 400

    email = email.strip().lower()

    with db_cursor() as cursor:

        # Check whether this Google identity
        # is already connected to an ASCND account.
        cursor.execute(
            """
            SELECT user_id
            FROM auth_identities
            WHERE provider = %s
              AND provider_user_id = %s
            """,
            (
                "google",
                google_sub,
            ),
        )

        identity = cursor.fetchone()

        if identity:
            user_id = identity["user_id"]

        else:

            # Do NOT automatically link Google to an
            # existing password account based only on email.
            cursor.execute(
                """
                SELECT id
                FROM users
                WHERE LOWER(email) = %s
                """,
                (email,),
            )

            existing_user = cursor.fetchone()

            if existing_user:
                return jsonify({
                    "error": (
                        "An account with this email already exists. "
                        "Log in with your password first, then link Google."
                    )
                }), 409

            username = email.split("@", 1)[0][:50]

            # Google-authenticated account.
            # No password is stored.
            # Google identity is considered verified.
            cursor.execute(
                """
                INSERT INTO users (
                    username,
                    email,
                    password_hash,
                    email_verified
                )
                VALUES (%s, %s, NULL, TRUE)
                RETURNING id
                """,
                (
                    username,
                    email,
                ),
            )

            user = cursor.fetchone()
            user_id = user["id"]

            # Store Google's stable subject identifier
            cursor.execute(
                """
                INSERT INTO auth_identities (
                    user_id,
                    provider,
                    provider_user_id
                )
                VALUES (%s, %s, %s)
                """,
                (
                    user_id,
                    "google",
                    google_sub,
                ),
            )

    # Authenticate Google user
    session.clear()
    session["user_id"] = user_id

    # We'll change this to the actual onboarding
    # route once that frontend route exists.
    return redirect(
        f"{APP_BASE_URL.rstrip('/')}/onboarding"
    )

@auth_bp.post("/resend-verification")
@limiter.limit("3 per hour")
def resend_verification():
    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()

    if not email or not EMAIL_PATTERN.fullmatch(email):
        return jsonify({
            "error": "Enter a valid email address"
        }), 400

    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT id, email_verified
            FROM users
            WHERE LOWER(email) = %s
            """,
            (email,),
        )

        user = cursor.fetchone()

        # Don't reveal whether an account exists.
        if not user:
            return jsonify({
                "message": (
                    "If an account exists with this email, "
                    "a verification email has been sent."
                )
            })

        if user["email_verified"]:
            return jsonify({
                "message": (
                    "If an account exists with this email, "
                    "a verification email has been sent."
                )
            })

        # Invalidate previous verification tokens.
        cursor.execute(
            """
            UPDATE email_verification_tokens
            SET used_at = NOW()
            WHERE user_id = %s
              AND used_at IS NULL
            """,
            (user["id"],),
        )

        token, token_hash = generate_verification_token()

        expires_at = (
            datetime.now(timezone.utc)
            + timedelta(minutes=30)
        )

        cursor.execute(
            """
            INSERT INTO email_verification_tokens (
                user_id,
                token_hash,
                expires_at
            )
            VALUES (%s, %s, %s)
            """,
            (user["id"], token_hash, expires_at),
        )

    send_verification_email(
        email=email,
        token=token,
    )

    return jsonify({
        "message": "Verification email sent."
    })
