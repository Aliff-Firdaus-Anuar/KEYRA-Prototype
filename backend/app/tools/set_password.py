"""Operator password reset for KEYRA V3 (staff forgotten password / locked-out super admin).

Examples:
    python app/tools/set_password.py --list
    python app/tools/set_password.py --email admin@glenmarieproperties.com
    python app/tools/set_password.py --email admin@glenmarieproperties.com --password 'New-Strong-Passphrase-2026'
    python app/tools/set_password.py --email admin@glenmarieproperties.com --password 'Admin@12345' --allow-weak

Behaviour:
  - Reads the password from a hidden prompt unless `--password` is supplied (argv is visible in
    process lists and shell history, so the prompt is the safer default).
  - Refuses shipped demo defaults and anything under 12 characters unless `--allow-weak` is passed
    explicitly. Weak passwords are for throw-away demo machines only: `preflight_deploy.py` blocks
    them in production and `bootstrap_production.py` rejects them outright.
  - Clears failed-login counters and any lockout so the user can sign in immediately.
  - Writes a content-free `operator_password_reset` audit entry (no password, no hash).
  - `--revoke-sessions` ends every existing session for that user; the default leaves the current
    browser session alive so a step-up re-auth prompt can be completed.
"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import config  # noqa: E402
from db.connection import session  # noqa: E402
from db.schema import init_db  # noqa: E402
from repositories import audit_repo, users_repo  # noqa: E402
from services import security  # noqa: E402

_SHIPPED_DEFAULTS = {"Glenmarie#2026", "Admin@12345", "Test@12345", "changeme", "password", "P@ssw0rd"}
_MIN_LENGTH = 12


def list_users() -> int:
    with session() as con:
        rows = con.execute(
            "SELECT id, email, role, department, status FROM users ORDER BY id"
        ).fetchall()
        flags = {r["user_id"]: dict(r) for r in con.execute(
            "SELECT user_id, failed_attempts, locked_until FROM account_flags"
        ).fetchall()}
    if not rows:
        print("No users yet. Run bootstrap_production.py (production) or seed_demo.py (demo) first.")
        return 0
    print(f"{'id':>3}  {'email':<42} {'role':<18} {'department':<14} status")
    for row in rows:
        flag = flags.get(row["id"]) or {}
        locked = " LOCKED" if flag.get("locked_until") else ""
        fails = flag.get("failed_attempts") or 0
        extra = f" failed={fails}{locked}" if fails or locked else ""
        print(f"{row['id']:>3}  {row['email']:<42} {row['role']:<18} {row['department']:<14} {row['status']}{extra}")
    return 0


def reset_password(email: str, password: str, *, allow_weak: bool, revoke_sessions: bool) -> int:
    reason = ""
    if password in _SHIPPED_DEFAULTS:
        reason = "it is a shipped demo default"
    elif len(password) < _MIN_LENGTH:
        reason = f"it is shorter than {_MIN_LENGTH} characters"
    if reason and not allow_weak:
        print(f"Refusing to set this password: {reason}.")
        print("Re-run with --allow-weak for a throw-away demo machine, or choose a stronger password.")
        return 2
    if reason:
        print(f"WARNING: weak password accepted ({reason}). Never use this on the production host.")

    init_db()
    with session(write=True) as con:
        user = users_repo.get_by_email_with_hash(con, email.strip().lower())
        if not user:
            print(f"No account found for {email}. Use --list to see valid addresses.")
            return 1

        users_repo.update_user_password(
            con, user_id=user["id"], password_hash=security.hash_password(password)
        )
        users_repo.clear_failed_attempts(con, user["id"])
        if revoke_sessions:
            users_repo.revoke_all_user_sessions(con, user["id"])
        audit_repo.record_audit(
            con,
            actor_id=None,
            actor_email="cli:set_password",
            action="operator_password_reset",
            resource_type="user",
            resource_id=user["id"],
            detail_redacted=f"role={user['role']} weak={bool(reason)} sessions_revoked={revoke_sessions}",
            result="ok",
        )

    note = " All existing sessions were revoked; sign in again." if revoke_sessions else ""
    print(f"Password updated for {user['email']} ({user['role']}).{note}")
    print(f"Data root: {config.get_data_root()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reset a KEYRA V3 user password from the server console.")
    parser.add_argument("--email", help="Account email to update.")
    parser.add_argument("--password", help="New password. Omit to be prompted without echo.")
    parser.add_argument("--allow-weak", action="store_true", help="Permit shipped defaults / <12 characters (demo only).")
    parser.add_argument("--revoke-sessions", action="store_true", help="Sign the user out everywhere after the reset.")
    parser.add_argument("--list", action="store_true", help="List accounts and exit.")
    args = parser.parse_args(argv)

    if args.list:
        return list_users()
    if not args.email:
        parser.error("--email is required (or use --list)")

    password = args.password
    if password is None:
        password = getpass.getpass("New password (input hidden): ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Passwords do not match.")
            return 2
    if not password:
        print("Password cannot be empty.")
        return 2

    return reset_password(
        args.email,
        password,
        allow_weak=args.allow_weak,
        revoke_sessions=args.revoke_sessions,
    )


if __name__ == "__main__":
    raise SystemExit(main())
