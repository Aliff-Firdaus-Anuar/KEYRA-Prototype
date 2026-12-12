"""Go-live preflight for KEYRA V3 production hosts.

Run this on the machine that will serve https://keyra.glenmarieproperties.com *before* you
open the firewall, and again after any configuration change:

    python backend/app/tools/preflight_deploy.py
    python backend/app/tools/preflight_deploy.py --json      # machine-readable output

Exit code 0 = safe to go live. Exit code 1 = at least one blocking problem (see FAIL rows).
Exit code 2 = nothing blocking, but warnings need a human decision.

The tool never prints secret values, prompts, documents, or tenant data - only key names,
counts, paths, and pass/fail states.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import config  # noqa: E402

_DEMO_PASSWORDS = {"PAC#2026", "Admin@12345", "Test@12345", "changeme", "password"}
_MIN_DISK_FREE_GB = 20


def _load_env_file(repo_root: Path) -> bool:
    """Load .env into the process environment without echoing values (existing env wins)."""
    env_file = repo_root / ".env"
    if not env_file.is_file():
        return False
    try:
        text = env_file.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
    return True


class Report:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, status: str, check: str, detail: str = "") -> None:
        self.rows.append({"status": status, "check": check, "detail": detail})

    def fail(self, check: str, detail: str = "") -> None:
        self.add("FAIL", check, detail)

    def warn(self, check: str, detail: str = "") -> None:
        self.add("WARN", check, detail)

    def ok(self, check: str, detail: str = "") -> None:
        self.add("PASS", check, detail)

    @property
    def failures(self) -> int:
        return sum(1 for r in self.rows if r["status"] == "FAIL")

    @property
    def warnings(self) -> int:
        return sum(1 for r in self.rows if r["status"] == "WARN")

    def render(self) -> str:
        icons = {"PASS": "[ ok ]", "WARN": "[warn]", "FAIL": "[FAIL]"}
        width = max((len(r["check"]) for r in self.rows), default=10)
        lines = []
        for row in self.rows:
            line = f"{icons[row['status']]} {row['check'].ljust(width)}  {row['detail']}".rstrip()
            lines.append(line)
        return "\n".join(lines)


def _check_environment(rep: Report, repo_root: Path, env_loaded: bool) -> None:
    if env_loaded:
        rep.ok("configuration file", ".env loaded from repository root")
    else:
        rep.fail("configuration file", f"missing {repo_root / '.env'} - copy .env.example and fill it in")

    if config.is_production_mode():
        rep.ok("runtime mode", "KEYRA_MODE=production (clean bootstrap, no demo seed)")
    else:
        rep.fail("runtime mode", f"KEYRA_MODE={config.get_app_mode()} - set production before exposing the app")

    if os.environ.get("KEYRA_AUTO_SEED", "1").strip() == "0":
        rep.ok("demo seeding", "KEYRA_AUTO_SEED=0")
    else:
        rep.fail("demo seeding", "KEYRA_AUTO_SEED must be 0 so dummy tenants/SOPs are never seeded")

    password = os.environ.get("KEYRA_BOOTSTRAP_ADMIN_PASSWORD", "").strip() or config.get_admin_default_password()
    if not password:
        rep.fail("bootstrap admin password", "KEYRA_BOOTSTRAP_ADMIN_PASSWORD is empty")
    elif password in _DEMO_PASSWORDS:
        rep.fail("bootstrap admin password", "still a shipped default - rotate before go-live")
    elif len(password) < 12:
        rep.warn("bootstrap admin password", f"only {len(password)} characters - prefer 14+ for the admin")
    else:
        rep.ok("bootstrap admin password", f"custom value set ({len(password)} characters)")

    domain = config.get_allowed_domain()
    if domain == "glenmarieproperties.com":
        rep.ok("allowed signup domain", domain)
    else:
        rep.warn("allowed signup domain", f"KEYRA_ALLOWED_DOMAIN={domain} - confirm this is intentional")


def _check_storage(rep: Report, repo_root: Path) -> None:
    data_root = config.get_data_root()
    try:
        resolved = data_root.resolve()
    except OSError:
        resolved = data_root

    if not os.environ.get("KEYRA_DATA_DIR", "").strip():
        rep.warn("data directory", f"KEYRA_DATA_DIR unset - defaulting to {resolved}")
    elif repo_root in resolved.parents or resolved == repo_root:
        rep.fail("data directory", f"{resolved} is inside the git repository - move it outside")
    else:
        rep.ok("data directory", str(resolved))

    root = config.ensure_storage()
    try:
        probe = root / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        rep.ok("data directory writable", "create/delete probe succeeded")
    except OSError as exc:
        rep.fail("data directory writable", f"{type(exc).__name__} - check NTFS permissions for the service account")

    try:
        usage = shutil.disk_usage(str(root))
        free_gb = usage.free / (1024**3)
        detail = f"{free_gb:.1f} GB free"
        if free_gb < _MIN_DISK_FREE_GB:
            rep.fail("free disk space", detail + f" - below the {_MIN_DISK_FREE_GB} GB floor for vault + hourly backups")
        else:
            rep.ok("free disk space", detail)
    except OSError:
        rep.warn("free disk space", "could not read volume statistics")

    db_path = config.get_db_path()
    if not db_path.is_file():
        rep.warn("database", f"no database yet at {db_path} - it will be created on first boot")
        return
    try:
        from db.connection import session  # imported lazily so the tool works on a bare host

        with session() as con:
            integrity = str(con.execute("PRAGMA integrity_check").fetchone()[0])
            tables = int(con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0])
            journal = str(con.execute("PRAGMA journal_mode").fetchone()[0])
        if integrity == "ok":
            rep.ok("database integrity", f"{tables} tables, journal_mode={journal}")
        else:
            rep.fail("database integrity", f"PRAGMA integrity_check -> {integrity}")
        if journal.lower() == "wal":
            rep.ok("database WAL mode", "concurrent reads during ingestion enabled")
        else:
            rep.warn("database WAL mode", f"journal_mode={journal} - expected wal")
    except Exception as exc:  # noqa: BLE001 - report, never crash the preflight
        rep.fail("database integrity", f"{type(exc).__name__}: {exc}")


def _check_frontend(rep: Report, repo_root: Path) -> None:
    dist_index = config.get_frontend_dist() / "index.html"
    src_dir = repo_root / "frontend" / "src"
    if not dist_index.is_file():
        rep.fail("frontend bundle", "frontend/dist/index.html missing - run `npm run build` in frontend/")
        return
    rep.ok("frontend bundle", f"built {datetime.fromtimestamp(dist_index.stat().st_mtime).strftime('%Y-%m-%d %H:%M')}")
    if not src_dir.is_dir():
        return
    newest = max(
        (p.stat().st_mtime for p in src_dir.rglob("*") if p.suffix in {".ts", ".tsx", ".css"} and p.is_file()),
        default=0.0,
    )
    if newest > dist_index.stat().st_mtime:
        rep.warn("frontend bundle freshness", "source is newer than dist - rebuild before go-live")
    else:
        rep.ok("frontend bundle freshness", "dist is newer than all sources")


def _check_local_ai(rep: Report) -> None:
    from services.rag import ollama_client

    if not ollama_client.is_up(timeout=1.5):
        rep.fail(
            "local Ollama",
            f"unreachable at {os.environ.get('KEYRA_OLLAMA_URL', 'http://127.0.0.1:11434')} - start `ollama serve`",
        )
        return
    rep.ok("local Ollama", "reachable (100% on-premise inference, RM 0 cloud cost)")

    installed = {name.lower() for name in ollama_client.list_models(timeout=2.0)}
    if not installed:
        rep.warn("Ollama models", "server reachable but returned no installed models")
        return

    required = {"chat": ollama_client.chat_model(), "embedding": ollama_client.embed_model()}
    for label, model in required.items():
        base = model.lower()
        if base in installed or f"{base}:latest" in installed:
            rep.ok(f"Ollama {label} model", model)
        else:
            rep.fail(f"Ollama {label} model", f"{model} not pulled - run `ollama pull {model}`")


def _check_backups(rep: Report) -> None:
    if os.environ.get("KEYRA_BACKUP_SCHEDULER", "1").strip() == "1":
        rep.ok("backup scheduler", "KEYRA_BACKUP_SCHEDULER=1 (hourly GFS)")
    else:
        rep.warn("backup scheduler", "disabled in .env - rely only on the Task Scheduler job")

    if config.backup_encryption_enabled():
        key_path = config.get_backup_key_path()
        if key_path.is_file():
            rep.ok("backup encryption", "AES-256-GCM enabled, key file present")
        else:
            rep.ok("backup encryption", "AES-256-GCM enabled, key will be generated on first backup")
    else:
        rep.fail("backup encryption", "KEYRA_BACKUP_ENCRYPTION=0 - archives hold the full ledger in plaintext")

    backups_dir = config.get_data_root() / "backups"
    archives = sorted(backups_dir.glob("*.zip")) if backups_dir.is_dir() else []
    if not archives:
        rep.warn("restore point", "no backup archive yet - take one and verify it before go-live")
        return
    latest = archives[-1]
    age_hours = (datetime.now(timezone.utc).timestamp() - latest.stat().st_mtime) / 3600
    detail = f"{len(archives)} archive(s), newest {latest.name} ({age_hours:.1f}h old)"
    if age_hours > 26:
        rep.warn("restore point", detail + " - hourly job may not be running")
    else:
        rep.ok("restore point", detail)


def _check_logging(rep: Report) -> None:
    """An app you cannot observe is an app you cannot operate."""
    try:
        from services import app_logging
    except Exception as exc:  # pragma: no cover - defensive
        rep.fail("application log", f"logging module failed to import ({type(exc).__name__})")
        return
    info = app_logging.status()
    if not info["ok"]:
        rep.fail(
            "application log",
            f"cannot write {info['path']} ({info['error']}) - failures would be invisible",
        )
        return
    level = os.environ.get("KEYRA_LOG_LEVEL", "INFO").strip().upper() or "INFO"
    size_kb = 0
    target = Path(info["path"])
    if target.is_file():
        size_kb = target.stat().st_size // 1024
    rep.ok("application log", f"JSON lines, level {level}, {size_kb} KB at {info['path']}")


_SECRET_PATTERNS = (
    (re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"), "private key block", True),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key", True),
    (re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"), "API secret key", True),
    (re.compile(r"\bbot[0-9]{8,}:[A-Za-z0-9_-]{30,}\b"), "Telegram bot token", True),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "Slack token", False),
)
_SCAN_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".json", ".ps1", ".bat", ".yml", ".yaml", ".txt", ".md", ".conf", ".env"}


def _check_secret_hygiene(rep: Report, repo_root: Path) -> None:
    """Scan tracked source for leaked credentials. Never prints the matched value."""
    try:
        listed = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=20,
        )
        if listed.returncode != 0:
            rep.warn("secret scan", "git unavailable - run a manual credential scan")
            return
        tracked = [p for p in listed.stdout.split("\x00") if p]
    except Exception:
        rep.warn("secret scan", "git unavailable - run a manual credential scan")
        return

    critical: list[str] = []
    advisory: list[str] = []
    for rel in tracked:
        path = repo_root / rel
        if not path.is_file() or path.suffix.lower() not in _SCAN_SUFFIXES:
            continue
        if rel in {".env.example"} or rel.startswith("docs/"):
            continue
        try:
            if path.stat().st_size > 512 * 1024:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pattern, label, is_critical in _SECRET_PATTERNS:
            if pattern.search(text):
                (critical if is_critical else advisory).append(f"{rel} ({label})")

    if critical:
        rep.fail("secret scan", f"{len(critical)} tracked file(s) contain a credential: " + ", ".join(critical[:5]))
    elif advisory:
        rep.warn("secret scan", f"{len(advisory)} possible credential string(s): " + ", ".join(advisory[:5]))
    else:
        rep.ok("secret scan", f"{len(tracked)} tracked files scanned, no credentials found")

    if config.external_notifications_allowed() and config.is_production_mode():
        rep.fail(
            "external notifications",
            "KEYRA_ALLOW_EXTERNAL_NOTIFICATIONS=1 in production - sends company data to a third party",
        )
    elif os.environ.get("KEYRA_TELEGRAM_BOT_TOKEN", "").strip() and not config.external_notifications_allowed():
        rep.ok("external notifications", "token configured but sending is blocked by policy (local-only)")
    else:
        rep.ok("external notifications", "local-only, no third-party push configured")


def _check_git_hygiene(rep: Report, repo_root: Path) -> None:
    if not (repo_root / ".git").exists():
        rep.warn("git hygiene", "not a git checkout - cannot verify that secrets are untracked")
        return
    try:
        tracked = subprocess.run(
            ["git", "ls-files", "--error-unmatch", ".env"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=15,
        )
        if tracked.returncode == 0:
            rep.fail("git hygiene", ".env is tracked by git - remove it with `git rm --cached .env` and rotate secrets")
        else:
            rep.ok("git hygiene", ".env is not tracked")
    except Exception:
        rep.warn("git hygiene", "git executable unavailable - skip manually")

    data_root = config.get_data_root()
    try:
        inside = repo_root.resolve() in data_root.resolve().parents
    except OSError:
        inside = False
    if inside:
        rep.warn("git hygiene", "runtime data directory sits inside the repository - ensure it stays gitignored")


def _check_tls(rep: Report, repo_root: Path) -> None:
    conf = repo_root / "deploy" / "nginx-keyra.conf"
    if not conf.is_file():
        rep.warn("reverse proxy", "deploy/nginx-keyra.conf missing - use deploy/Caddyfile instead")
        return
    text = conf.read_text(encoding="utf-8", errors="replace")
    certs = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("ssl_certificate ", "ssl_certificate_key ")):
            raw = stripped.split(None, 1)[1].strip().rstrip(";").strip()
            certs.append(Path(raw))
    if not certs:
        return
    missing = [str(p) for p in certs if not p.is_file()]
    if missing:
        rep.warn("TLS certificate", f"not readable from this host: {', '.join(missing)}")
    else:
        rep.ok("TLS certificate", "certificate and key present")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KEYRA V3 go-live preflight checks")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON instead of a table")
    args = parser.parse_args(argv)

    repo_root = config.REPO_ROOT
    env_loaded = _load_env_file(repo_root)

    rep = Report()
    _check_environment(rep, repo_root, env_loaded)
    if env_loaded:
        _check_storage(rep, repo_root)
    _check_frontend(rep, repo_root)
    _check_local_ai(rep)
    _check_backups(rep)
    _check_logging(rep)
    _check_git_hygiene(rep, repo_root)
    _check_secret_hygiene(rep, repo_root)
    _check_tls(rep, repo_root)

    exit_code = 1 if rep.failures else (2 if rep.warnings else 0)

    if args.json:
        print(json.dumps({"rows": rep.rows, "failures": rep.failures, "warnings": rep.warnings}, indent=2))
        return exit_code

    print("KEYRA V3 - Production Go-Live Preflight")
    print(f"host data root : {config.get_data_root()}")
    print(f"checked at     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    print(rep.render())
    print()
    if rep.failures:
        print(f"BLOCKED: {rep.failures} blocking problem(s), {rep.warnings} warning(s). Fix the [FAIL] rows and re-run.")
    elif rep.warnings:
        print(f"READY WITH WARNINGS: 0 blocking problem(s), {rep.warnings} warning(s). Review each [warn] row.")
    else:
        print("READY: every check passed. Safe to expose behind Caddy/Nginx.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
