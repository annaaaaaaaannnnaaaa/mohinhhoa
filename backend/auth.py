"""Authentication API: password login, email OTP registration and password reset (Gmail API)."""
import base64
import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from functools import wraps

from flask import Blueprint, current_app, jsonify, request
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db_connection  # also loads backend/.env

auth_bp = Blueprint("auth", __name__)


def _load_secret_key():
    key = os.getenv("SECRET_KEY", "").strip()
    weak = ("dev-only-change-me", "replace-with-a-long-random-secret")
    if len(key) < 32 or key in weak:
        raise RuntimeError(
            "Configuration error: SECRET_KEY is missing or too weak. Set a random value of at least "
            "32 characters (Render > Environment, or backend/.env). Generate one with: "
            "python -c \"import secrets; print(secrets.token_hex(32))\""
        )
    return key


serializer = URLSafeTimedSerializer(_load_secret_key())


def get_current_user():
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else ""
    try:
        return serializer.loads(token, max_age=60 * 60 * 12)
    except (BadSignature, SignatureExpired):
        return None


def roles_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                return jsonify({"success": False, "message": "Unauthorized"}), 401
            if user.get("role") not in roles:
                return jsonify({"success": False, "message": "Forbidden"}), 403
            return f(*args, **kwargs)
        return wrapper
    return decorator


@auth_bp.route("/api/login", methods=["POST"])
def login():
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").strip()
    password = body.get("password") or ""

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT u.UserID, u.Email, u.PasswordHash, u.Role, c.FullName FROM USER_ACCOUNT u "
            "LEFT JOIN CUSTOMER c ON c.UserID = u.UserID WHERE u.Email = %s LIMIT 1",
            (email,),
        )
        row = cursor.fetchone()
    except Exception as error:
        current_app.logger.exception("Login failed")
        return jsonify({"success": False, "message": "Unable to log in. Please try again."}), 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()
    try:
        ok = bool(row) and check_password_hash(row["PasswordHash"], password)
    except ValueError:
        ok = False
    if not ok:
        return jsonify({"success": False, "message": "Sai email hoặc mật khẩu"}), 401

    user = {"id": row["UserID"], "email": row["Email"], "role": row["Role"]}
    return jsonify({"success": True, "user": {**user, "name": row.get("FullName")}, "token": serializer.dumps(user)})

# ===================== EMAIL OTP AUTH =====================

OTP_TTL_MINUTES = 5
OTP_RESEND_SECONDS = 60
OTP_MAX_SENDS_PER_HOUR = 5
OTP_MAX_ATTEMPTS = 5


def _send_otp_email(to_email, code, purpose):
    """Send an Encore OTP email through the Gmail API."""
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    client_id = os.getenv("GMAIL_CLIENT_ID", "").strip()
    client_secret = os.getenv("GMAIL_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("GMAIL_REFRESH_TOKEN", "").strip()
    sender = os.getenv("GMAIL_SENDER_EMAIL", "").strip()

    if not all([client_id, client_secret, refresh_token, sender]):
        raise RuntimeError(
            "Gmail API settings are incomplete. Check GMAIL_CLIENT_ID, "
            "GMAIL_CLIENT_SECRET, GMAIL_REFRESH_TOKEN, and GMAIL_SENDER_EMAIL."
        )

    subject = (
        "Encore - Email verification code"
        if purpose == "register"
        else "Encore - Password reset code"
    )

    action = (
        "verify your Encore account"
        if purpose == "register"
        else "reset your Encore password"
    )

    html = f"""
        <h2>Encore</h2>
        <p>Your verification code is:</p>
        <h1>{code}</h1>
        <p>Use this code to {action}.</p>
        <p>This code expires in {OTP_TTL_MINUTES} minutes.</p>
        <p>If you did not request this, please ignore this email.</p>
    """

    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/gmail.send"],
    )

    service = build(
        "gmail",
        "v1",
        credentials=credentials,
        cache_discovery=False,
    )

    message = MIMEText(html, "html", "utf-8")
    message["to"] = to_email
    message["from"] = sender
    message["subject"] = subject

    raw_message = base64.urlsafe_b64encode(
        message.as_bytes()
    ).decode("utf-8")

    service.users().messages().send(
        userId="me",
        body={"raw": raw_message},
    ).execute()



def _send_auth_otp(email, purpose, full_name=None, password_hash=None):
    email = email.strip().lower()

    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        return {
            "success": False,
            "message": "Please enter a valid email address."
        }, 400

    conn = None
    cur = None

    try:
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)

        if purpose == "register":
            cur.execute(
                "SELECT UserID FROM USER_ACCOUNT WHERE Email=%s LIMIT 1",
                (email,)
            )
            if cur.fetchone():
                return {
                    "success": False,
                    "message": "This email is already registered."
                }, 409
        else:
            cur.execute(
                "SELECT UserID FROM USER_ACCOUNT WHERE Email=%s LIMIT 1",
                (email,)
            )
            if not cur.fetchone():
                return {
                    "success": True,
                    "message": "If the account exists, a reset code has been sent."
                }, 200

        cur.execute(
            """SELECT LastSentAt, SendCount, WindowStartedAt
               FROM AUTH_OTP
               WHERE Email=%s AND Purpose=%s""",
            (email, purpose)
        )
        previous = cur.fetchone()

        now = datetime.utcnow()

        if previous:
            if now - previous["LastSentAt"] < timedelta(seconds=OTP_RESEND_SECONDS):
                return {
                    "success": False,
                    "message": "Please wait 60 seconds before requesting another code."
                }, 429

            if (
                now - previous["WindowStartedAt"] < timedelta(hours=1)
                and previous["SendCount"] >= OTP_MAX_SENDS_PER_HOUR
            ):
                return {
                    "success": False,
                    "message": "Too many codes requested. Try again in an hour."
                }, 429

        code = f"{secrets.randbelow(1000000):06d}"

        _send_otp_email(email, code, purpose)

        window_started = (
            previous["WindowStartedAt"]
            if previous and now - previous["WindowStartedAt"] < timedelta(hours=1)
            else now
        )

        send_count = (
            previous["SendCount"] + 1
            if previous and window_started == previous["WindowStartedAt"]
            else 1
        )

        cur.execute(
            """INSERT INTO AUTH_OTP
            (Email, Purpose, OTPHash, FullName, PasswordHash,
             ExpiresAt, Attempts, SendCount, WindowStartedAt, LastSentAt)
            VALUES (%s,%s,%s,%s,%s,%s,0,%s,%s,%s)
            ON DUPLICATE KEY UPDATE
                OTPHash=VALUES(OTPHash),
                FullName=VALUES(FullName),
                PasswordHash=VALUES(PasswordHash),
                ExpiresAt=VALUES(ExpiresAt),
                Attempts=0,
                SendCount=VALUES(SendCount),
                WindowStartedAt=VALUES(WindowStartedAt),
                LastSentAt=VALUES(LastSentAt)""",
            (
                email,
                purpose,
                _otp_digest(code),
                full_name,
                password_hash,
                now + timedelta(minutes=OTP_TTL_MINUTES),
                send_count,
                window_started,
                now
            )
        )

        conn.commit()
        return {
            "success": True,
            "message": "Verification code sent. Please check your email."
        }, 200
    except Exception:
        if conn:
            conn.rollback()

        current_app.logger.exception("OTP send failed")
        return {
            "success": False,
            "message": "Unable to send verification email. Please check Gmail API settings and sender address."
        }, 500

    finally:
        if cur:
            cur.close()

        if conn and conn.is_connected():
            conn.close()

def _otp_digest(code):
    return hashlib.sha256(str(code).encode("utf-8")).hexdigest()

@auth_bp.route("/api/auth/register/send-otp", methods=["POST"])
def register_send_otp():
    body = request.get_json(silent=True) or {}
    name = (body.get("fullName") or "").strip()
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""

    if not name or len(name) > 50 or len(password) < 8:
        return jsonify({
            "success": False,
            "message": "Enter your name and a password of at least 8 characters."
        }), 400

    result, status = _send_auth_otp(
        email,
        "register",
        name,
        password_hash=generate_password_hash(password)
    )
    return jsonify(result), status

@auth_bp.route("/api/auth/register/verify-otp", methods=["POST"])
def register_verify_otp():
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").strip().lower()
    code = (body.get("code") or "").strip()
    if not re.fullmatch(r"\d{6}", code):
        return jsonify({"success": False, "message": "Enter the 6-digit verification code."}), 400
    conn = None; cur = None
    try:
        conn = get_db_connection(); cur = conn.cursor(dictionary=True)
        conn.start_transaction()
        cur.execute("SELECT * FROM AUTH_OTP WHERE Email=%s AND Purpose='register' FOR UPDATE", (email,))
        otp = cur.fetchone(); now = datetime.utcnow()
        if not otp or otp["ExpiresAt"] < now:
            conn.rollback(); return jsonify({"success": False, "message": "Code expired. Request a new one."}), 400
        if otp["Attempts"] >= OTP_MAX_ATTEMPTS:
            conn.rollback(); return jsonify({"success": False, "message": "Too many incorrect attempts. Request a new code."}), 429
        if not hmac.compare_digest(otp["OTPHash"], _otp_digest(code)):
            cur.execute("UPDATE AUTH_OTP SET Attempts=Attempts+1 WHERE Email=%s AND Purpose='register'", (email,)); conn.commit()
            return jsonify({"success": False, "message": "Incorrect verification code."}), 400
        cur.execute("SELECT UserID FROM USER_ACCOUNT WHERE Email=%s LIMIT 1", (email,))
        if cur.fetchone():
            conn.rollback(); return jsonify({"success": False, "message": "This email is already registered."}), 409
        user_id = "U" + secrets.token_hex(8).upper()[:19]
        customer_id = "C" + secrets.token_hex(8).upper()[:19]
        cur.execute("INSERT INTO USER_ACCOUNT (UserID, Email, PasswordHash, Role) VALUES (%s,%s,%s,'Customer')", (user_id, email, otp["PasswordHash"]))
        cur.execute(
            "INSERT INTO CUSTOMER (CustomerID, UserID, FullName) VALUES (%s,%s,%s)",
            (customer_id, user_id, otp["FullName"])
        )
        cur.execute("DELETE FROM AUTH_OTP WHERE Email=%s AND Purpose='register'", (email,))
        conn.commit()
        return jsonify({"success": True, "message": "Account created. You can now log in."}), 201
    except Exception:
        if conn: conn.rollback()
        current_app.logger.exception("Registration verification failed")
        return jsonify({"success": False, "message": "Unable to create account. Please try again."}), 500
    finally:
        if cur: cur.close()
        if conn and conn.is_connected(): conn.close()

@auth_bp.route("/api/auth/password/send-otp", methods=["POST"])
def password_send_otp():
    body = request.get_json(silent=True) or {}
    result, status = _send_auth_otp((body.get("email") or "").strip().lower(), "reset")
    return jsonify(result), status

@auth_bp.route("/api/auth/password/reset", methods=["POST"])
def password_reset():
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").strip().lower(); code = (body.get("code") or "").strip(); new_password = body.get("newPassword") or ""
    if not re.fullmatch(r"\d{6}", code) or len(new_password) < 8:
        return jsonify({"success": False, "message": "Enter a valid 6-digit code and a password of at least 8 characters."}), 400
    conn = None; cur = None
    try:
        conn = get_db_connection(); cur = conn.cursor(dictionary=True); conn.start_transaction()
        cur.execute("SELECT * FROM AUTH_OTP WHERE Email=%s AND Purpose='reset' FOR UPDATE", (email,)); otp = cur.fetchone()
        if not otp or otp["ExpiresAt"] < datetime.utcnow():
            conn.rollback(); return jsonify({"success": False, "message": "Code expired or not found. Request a new code."}), 400
        if otp["Attempts"] >= OTP_MAX_ATTEMPTS:
            conn.rollback(); return jsonify({"success": False, "message": "Too many incorrect attempts. Request a new code."}), 429
        if not hmac.compare_digest(otp["OTPHash"], _otp_digest(code)):
            cur.execute("UPDATE AUTH_OTP SET Attempts=Attempts+1 WHERE Email=%s AND Purpose='reset'", (email,)); conn.commit()
            return jsonify({"success": False, "message": "Incorrect verification code."}), 400
        cur.execute("UPDATE USER_ACCOUNT SET PasswordHash=%s WHERE Email=%s", (generate_password_hash(new_password), email))
        cur.execute("DELETE FROM AUTH_OTP WHERE Email=%s AND Purpose='reset'", (email,)); conn.commit()
        return jsonify({"success": True, "message": "Password updated. You can now log in."}), 200
    except Exception:
        if conn: conn.rollback()
        current_app.logger.exception("Password reset failed")
        return jsonify({"success": False, "message": "Unable to reset password. Please try again."}), 500
    finally:
        if cur: cur.close()
        if conn and conn.is_connected(): conn.close()
