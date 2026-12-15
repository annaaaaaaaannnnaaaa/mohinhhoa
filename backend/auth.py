"""Email verification and password-reset endpoints for Encore."""
import hashlib
import logging
import hmac
import os
import secrets
import smtplib
from email.message import EmailMessage
from flask import Blueprint, jsonify, request
from werkzeug.security import generate_password_hash
from db import get_db_connection


auth_bp = Blueprint("auth", __name__)
logger = logging.getLogger(__name__)
OTP_TTL_MINUTES = 5
OTP_COOLDOWN_SECONDS = 60
OTP_MAX_SENDS_PER_HOUR = 5
OTP_MAX_ATTEMPTS = 5


def _secret_key():
    key = os.environ.get("SECRET_KEY", "")
    if len(key) < 32:
        raise RuntimeError("SECRET_KEY must be set to a random value of at least 32 characters.")
    return key.encode("utf-8")


def _otp_digest(email, purpose, otp):
    payload = f"{email.lower()}:{purpose}:{otp}".encode("utf-8")
    return hmac.new(_secret_key(), payload, hashlib.sha256).hexdigest()


def _send_otp_email(to_email, otp, purpose):
    host = os.environ.get("SMTP_HOST")
    port = int(os.environ.get("SMTP_PORT", "587"))
    username = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    sender = os.environ.get("SMTP_FROM") or username
    use_tls = os.environ.get("SMTP_USE_TLS", "1").lower() not in ("0", "false", "no")
    if not all((host, username, password, sender)):
        raise RuntimeError("Email service is not configured. Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD and SMTP_FROM.")

    if purpose == "register":
        subject = "Verify your Encore account"
        intro = "Use this code to verify your email address and finish creating your Encore account."
    else:
        subject = "Reset your Encore password"
        intro = "Use this code to reset the password for your Encore account."

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(
        f"{intro}\n\nYour verification code is: {otp}\n\n"
        f"This code expires in {OTP_TTL_MINUTES} minutes. If you did not request this, ignore this email."
    )
    with smtplib.SMTP(host, port, timeout=15) as smtp:
        if use_tls:
            smtp.starttls()
        smtp.login(username, password)
        smtp.send_message(msg)


def _json_error(message, status):
    return jsonify({"success": False, "message": message}), status


def _normalise_email(value):
    return (value or "").strip().lower()


def _valid_email(email):
    return len(email) <= 100 and "@" in email and "." in email.rsplit("@", 1)[-1] and not any(c.isspace() for c in email)


def _issue_otp(email, purpose, full_name=None, phone=None, password_hash=None):
    otp = f"{secrets.randbelow(1_000_000):06d}"
    digest = _otp_digest(email, purpose, otp)
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            "SELECT SendCount, WindowStartedAt, LastSentAt FROM AUTH_OTP WHERE Email=%s AND Purpose=%s",
            (email, purpose),
        )
        old = cur.fetchone()
        if old and old["LastSentAt"]:
            cur.execute("SELECT TIMESTAMPDIFF(SECOND, %s, NOW()) AS elapsed", (old["LastSentAt"],))
            elapsed = cur.fetchone()["elapsed"]
            if elapsed is not None and elapsed < OTP_COOLDOWN_SECONDS:
                return None, ("Please wait before requesting another code.", 429)

        if old:
            cur.execute("SELECT CASE WHEN %s < DATE_SUB(NOW(), INTERVAL 1 HOUR) THEN 1 ELSE 0 END AS reset_window", (old["WindowStartedAt"],))
            reset_window = bool(cur.fetchone()["reset_window"])
            count = 0 if reset_window else int(old["SendCount"] or 0)
            if count >= OTP_MAX_SENDS_PER_HOUR:
                return None, ("Too many codes requested. Try again in an hour.", 429)
            cur.execute("""
                UPDATE AUTH_OTP
                SET OTPHash=%s, FullName=%s, PhoneNumber=%s, PasswordHash=%s,
                    ExpiresAt=DATE_ADD(NOW(), INTERVAL %s MINUTE), Attempts=0,
                    SendCount=%s, WindowStartedAt=CASE WHEN %s=1 THEN NOW() ELSE WindowStartedAt END,
                    LastSentAt=NOW()
                WHERE Email=%s AND Purpose=%s
            """, (digest, full_name, phone, password_hash, OTP_TTL_MINUTES,
                  count + 1, int(reset_window), email, purpose))
        else:
            cur.execute("""
                INSERT INTO AUTH_OTP
                    (Email, Purpose, OTPHash, FullName, PhoneNumber, PasswordHash,
                     ExpiresAt, Attempts, SendCount, WindowStartedAt, LastSentAt)
                VALUES (%s,%s,%s,%s,%s,%s,DATE_ADD(NOW(), INTERVAL %s MINUTE),0,1,NOW(),NOW())
            """, (email, purpose, digest, full_name, phone, password_hash, OTP_TTL_MINUTES))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    try:
        _send_otp_email(email, otp, purpose)
    except Exception:
        # Do not leave a valid OTP behind if delivery failed.
        cleanup = get_db_connection()
        cleanup_cur = cleanup.cursor()
        try:
            cleanup_cur.execute("DELETE FROM AUTH_OTP WHERE Email=%s AND Purpose=%s", (email, purpose))
            cleanup.commit()
        finally:
            cleanup_cur.close()
            cleanup.close()
        raise
    return True, None


@auth_bp.post("/api/auth/register/request-otp")
def register_request_otp():
    body = request.get_json(silent=True) or {}
    email = _normalise_email(body.get("email"))
    full_name = (body.get("fullName") or "").strip()
    phone = (body.get("phone") or "").strip()
    password = body.get("password") or ""
    if not _valid_email(email):
        return _json_error("Please enter a valid email address.", 400)
    if not full_name or len(full_name) > 50:
        return _json_error("Full name is required and must be at most 50 characters.", 400)
    if not phone or len(phone) > 20 or not phone.replace(" ", "").replace(".", "").replace("-", "").isdigit():
        return _json_error("A valid phone number is required.", 400)
    if len(password) < 8:
        return _json_error("Password must contain at least 8 characters.", 400)

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM USER_ACCOUNT WHERE Email=%s LIMIT 1", (email,))
        if cur.fetchone():
            return _json_error("An account with this email already exists.", 409)
    finally:
        cur.close()
        conn.close()

    try:
        ok, error = _issue_otp(email, "register", full_name, phone, generate_password_hash(password))
        if error:
            return _json_error(*error)
        return jsonify({"success": True, "message": "A verification code has been sent to your email."})
    except Exception:
        logger.exception("Registration OTP delivery failed")
        return _json_error("Unable to send the verification email. Please try again later.", 503)


@auth_bp.post("/api/auth/register/verify-otp")
def register_verify_otp():
    body = request.get_json(silent=True) or {}
    email = _normalise_email(body.get("email"))
    otp = (body.get("otp") or "").strip()
    if not _valid_email(email) or not (len(otp) == 6 and otp.isdigit()):
        return _json_error("Email or verification code is invalid.", 400)

    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cur.execute("""
            SELECT OTPHash, FullName, PhoneNumber, PasswordHash, Attempts
            FROM AUTH_OTP
            WHERE Email=%s AND Purpose='register' AND ExpiresAt > NOW()
            FOR UPDATE
        """, (email,))
        row = cur.fetchone()
        if not row:
            conn.rollback()
            return _json_error("The code has expired or was not found. Request a new code.", 400)
        if int(row["Attempts"] or 0) >= OTP_MAX_ATTEMPTS:
            conn.rollback()
            return _json_error("Too many incorrect attempts. Request a new code.", 429)
        if not hmac.compare_digest(row["OTPHash"], _otp_digest(email, "register", otp)):
            cur.execute("UPDATE AUTH_OTP SET Attempts=Attempts+1 WHERE Email=%s AND Purpose='register'", (email,))
            conn.commit()
            return _json_error("The verification code is incorrect.", 400)

        user_id = "U" + secrets.token_hex(8).upper()
        customer_id = "C" + secrets.token_hex(8).upper()
        cur.execute("INSERT INTO USER_ACCOUNT (UserID, Email, PasswordHash, Role) VALUES (%s,%s,%s,'Customer')",
                    (user_id, email, row["PasswordHash"]))
        cur.execute("INSERT INTO CUSTOMER (CustomerID, UserID, FullName, PhoneNumber) VALUES (%s,%s,%s,%s)",
                    (customer_id, user_id, row["FullName"], row["PhoneNumber"]))
        cur.execute("DELETE FROM AUTH_OTP WHERE Email=%s AND Purpose='register'", (email,))
        conn.commit()
        return jsonify({"success": True, "message": "Email verified. Your Encore account has been created."}), 201
    except Exception:
        conn.rollback()
        logger.exception("Account registration failed")
        return _json_error("Unable to create the account. Please try again.", 500)
    finally:
        cur.close()
        conn.close()


@auth_bp.post("/api/auth/password/request-reset")
def password_request_reset():
    body = request.get_json(silent=True) or {}
    email = _normalise_email(body.get("email"))
    if not _valid_email(email):
        return _json_error("Please enter a valid email address.", 400)

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM USER_ACCOUNT WHERE Email=%s LIMIT 1", (email,))
        exists = cur.fetchone() is not None
    finally:
        cur.close()
        conn.close()

    # Same public response whether or not the email exists (prevents account enumeration).
    if exists:
        try:
            ok, error = _issue_otp(email, "reset")
            # Keep the same response for rate limits and delivery errors to avoid
            # revealing whether an email address is registered.
            if error:
                logger.warning("Password reset OTP request throttled")
        except Exception:
            logger.exception("Password reset OTP delivery failed")
    return jsonify({"success": True, "message": "If this email belongs to an Encore account, a reset code has been sent."})


@auth_bp.post("/api/auth/password/reset")
def password_reset():
    body = request.get_json(silent=True) or {}
    email = _normalise_email(body.get("email"))
    otp = (body.get("otp") or "").strip()
    new_password = body.get("newPassword") or ""
    if not _valid_email(email) or not (len(otp) == 6 and otp.isdigit()):
        return _json_error("Email or reset code is invalid.", 400)
    if len(new_password) < 8:
        return _json_error("New password must contain at least 8 characters.", 400)

    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cur.execute("""
            SELECT OTPHash, Attempts FROM AUTH_OTP
            WHERE Email=%s AND Purpose='reset' AND ExpiresAt > NOW()
            FOR UPDATE
        """, (email,))
        row = cur.fetchone()
        if not row:
            conn.rollback()
            return _json_error("The code has expired or was not found. Request a new code.", 400)
        if int(row["Attempts"] or 0) >= OTP_MAX_ATTEMPTS:
            conn.rollback()
            return _json_error("Too many incorrect attempts. Request a new code.", 429)
        if not hmac.compare_digest(row["OTPHash"], _otp_digest(email, "reset", otp)):
            cur.execute("UPDATE AUTH_OTP SET Attempts=Attempts+1 WHERE Email=%s AND Purpose='reset'", (email,))
            conn.commit()
            return _json_error("The reset code is incorrect.", 400)

        cur.execute("UPDATE USER_ACCOUNT SET PasswordHash=%s WHERE Email=%s",
                    (generate_password_hash(new_password), email))
        if cur.rowcount != 1:
            conn.rollback()
            return _json_error("Account not found.", 404)
        cur.execute("DELETE FROM AUTH_OTP WHERE Email=%s AND Purpose='reset'", (email,))
        conn.commit()
        return jsonify({"success": True, "message": "Password updated. You can now sign in."})
    except Exception:
        conn.rollback()
        logger.exception("Password reset failed")
        return _json_error("Unable to reset the password. Please try again.", 500)
    finally:
        cur.close()
        conn.close()
