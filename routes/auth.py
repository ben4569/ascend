import hashlib
import hmac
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
from flask_limiter.util import get_remote_address

from database.db import db_cursor
from extensions import limiter
from services.email import APP_BASE_URL, send_verification_email
from utils.passwords import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    verify_password,
    password_needs_rehash,
)
from utils.tokens import generate_verification_token


def login_account_rate_limit_key():
    """Return a pseudonymous rate-limit key for the submitted email."""
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return f"invalid-login:{get_remote_address()}"

    email = data.get("email")

    if not isinstance(email, str) or not email.strip():
        return f"invalid-login:{get_remote_address()}"

    normalized_email = email.strip().lower()
    secret = current_app.secret_key

    if isinstance(secret, str):
        secret = secret.encode("utf-8")

    digest = hmac.new(
        secret,
        normalized_email.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    return f"login-account:{digest}"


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
    if not isinstance(password, str):
        return "Password must be text"

    if len(password) < 15:
        return "Password must be at least 15 characters"

    if len(password) > 128:
        return "Password cannot exceed 128 characters"

    try:
        password_bytes = password.encode("utf-8")
    except UnicodeEncodeError:
        return "Password contains unsupported characters"

    if len(password_bytes) > 1024:
        return "Password is too long"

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
                return jsonify({
                    "message": (
                        "If an account can be created with this email, "
                        "you will receive further instructions."
                    )
                }), 202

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
        try:
            send_verification_email(
                email=email,
                token=token,
            )
        except Exception:
            current_app.logger.exception(
                "Signup verification email delivery failed."
            )
            # Account and token remain available for a resend attempt.

        # Keep a temporary reference to this account in the
        # browser that initiated signup. This is NOT authentication.
        session.clear()
        session["pending_verification_user_id"] = user["id"]
        session.permanent = True

        return jsonify({
            "message": (
                "If an account can be created with this email, "
                "you will receive further instructions."
            )
        }), 202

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
@limiter.limit(
    "20 per hour",
    key_func=login_account_rate_limit_key,
)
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

    # Perform equivalent Argon2 work for nonexistent accounts
    # and Google-only accounts to reduce timing-based enumeration.
    if not user or not user["password_hash"]:
        verify_password(password, DUMMY_PASSWORD_HASH)
        return jsonify({"error": "Invalid email or password"}), 401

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
            "error": "Invalid email or password"
        }), 401

    # Upgrade outdated password hashes after successful verification.
    if password_needs_rehash(user["password_hash"]):
        upgraded_hash = hash_password(password)

        with db_cursor() as cursor:
            cursor.execute(
                """
                UPDATE users
                SET password_hash = %s
                WHERE id = %s AND password_hash = %s
                """,
                (
                    upgraded_hash,
                    user["id"],
                    user["password_hash"],
                ),
            )

    # Successful login
    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True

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
        f"{current_app.config['AUTH_BASE_URL']}/auth/google/callback"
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
    userinfo = token.get("userinfo")

    if not userinfo or not hasattr(userinfo, "get"):
        return jsonify({
            "error": "Google did not return valid account information."
        }), 400

    google_sub = userinfo.get("sub")
    email = userinfo.get("email")
    email_verified = userinfo.get("email_verified")

    if not isinstance(google_sub, str) or not google_sub.strip():
        return jsonify({
            "error": "Google did not provide a valid account identifier."
        }), 400

    # Never create or authenticate an account using an
    # unverified Google email address.
    if email_verified is not True:
        return jsonify({
            "error": "Your Google email address must be verified."
        }), 403

    if not isinstance(email, str) or not email.strip():
        return jsonify({
            "error": "Google account did not provide a valid email address."
        }), 400

    google_sub = google_sub.strip()
    email = email.strip().lower()

    # Serialize callbacks for the same Google identity.
    identity_lock_key = int.from_bytes(
        hashlib.sha256(
            f"ascnd:google-identity:{google_sub}".encode("utf-8")
        ).digest()[:8],
        byteorder="big",
        signed=True,
    )

    with db_cursor() as cursor:

        cursor.execute(
            "SELECT pg_advisory_xact_lock(%s)",
            (identity_lock_key,),
        )

        # Recheck after acquiring the identity lock.
        cursor.execute(
            """
            SELECT user_id
            FROM auth_identities
            WHERE provider = %s
              AND provider_user_id = %s
            """,
            ("google", google_sub),
        )

        identity = cursor.fetchone()

        if identity:
            user_id = identity["user_id"]

        else:
            # Also serialize different Google accounts attempting
            # to register with the same email address.
            email_lock_key = int.from_bytes(
                hashlib.sha256(
                    f"ascnd:google-email:{email}".encode("utf-8")
                ).digest()[:8],
                byteorder="big",
                signed=True,
            )

            cursor.execute(
                "SELECT pg_advisory_xact_lock(%s)",
                (email_lock_key,),
            )

            # Check identity again while both locks are held.
            cursor.execute(
                """
                SELECT user_id
                FROM auth_identities
                WHERE provider = %s
                  AND provider_user_id = %s
                """,
                ("google", google_sub),
            )

            identity = cursor.fetchone()

            if identity:
                user_id = identity["user_id"]

            else:
                # Never automatically link Google to an existing
                # password account based only on matching email.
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

                # Generate a stable, collision-resistant username.
                # The Google subject is unique and does not expose
                # the user's email address in the username suffix.
                local_part = email.split("@", 1)[0].lower()
                username_base = (
                    re.sub(r"[^a-z0-9]", "", local_part)[:34]
                    or "user"
                )
                username_suffix = hashlib.sha256(
                    google_sub.encode("utf-8")
                ).hexdigest()[:16]

                username = f"{username_base}{username_suffix}"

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
                    (username, email),
                )

                user = cursor.fetchone()
                user_id = user["id"]

                cursor.execute(
                    """
                    INSERT INTO auth_identities (
                        user_id,
                        provider,
                        provider_user_id
                    )
                    VALUES (%s, %s, %s)
                    """,
                    (user_id, "google", google_sub),
                )

    # Authenticate Google user
    session.clear()
    session["user_id"] = user_id
    session.permanent = True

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
            FOR UPDATE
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

        # Enforce a per-account resend cooldown.
        cursor.execute(
            """
            SELECT created_at
            FROM email_verification_tokens
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (user["id"],),
        )

        latest_token = cursor.fetchone()

        if latest_token:
            elapsed = (
                datetime.now(timezone.utc)
                - latest_token["created_at"]
            )

            if elapsed < timedelta(seconds=60):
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

    try:
        send_verification_email(
            email=email,
            token=token,
        )
    except Exception:
        current_app.logger.exception(
            "Verification email resend delivery failed."
        )

    return jsonify({
        "message": (
            "If an account exists with this email, "
            "a verification email has been sent."
        )
    })
