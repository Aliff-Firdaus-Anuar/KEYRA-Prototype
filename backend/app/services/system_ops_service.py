"""AI Skills Registry, Hourly Backup telemetry, RAG health, and 24-hour Live Security Monitor."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

import config
from db.connection import session
from repositories import audit_repo, rag_repo
from services import automation_service, backup_service, event_bus
from services.errors import AppError
from services.rag import ollama_client

_SKILL_CATEGORIES: dict[str, str] = {
    "chief-of-staff": "Governance & Audit",
    "sast-sca-supply-chain-auditor": "Governance & Audit",
    "static-code-quality-scanner": "Governance & Audit",
    "cybersecurity-24x7-guardian": "Governance & Audit",
    "pentest-zero-leak-auditor": "Governance & Audit",
    "longevity-10yr-architecture": "Governance & Audit",
    "planner": "Governance & Audit",
    "dept-finance": "Department",
    "dept-hr": "Department",
    "dept-sales": "Department",
    "dept-it": "Department",
    "dept-project": "Department",
    "impeccable-design": "Design & UX",
    "design-taste-frontend": "Design & UX",
    "build-dashboard": "Analytics & Export",
    "data-visualization": "Analytics & Export",
    "document-export-studio": "Analytics & Export",
    "markdown": "Analytics & Export",
    "hourly-backup-guardian": "Engineering & Ops",
    "live-task-tracker-architect": "Engineering & Ops",
}


def _skills_root() -> Path:
    return Path(__file__).resolve().parents[3] / ".agents" / "skills"


def _parse_frontmatter(text: str) -> dict[str, str]:
    m = re.match(r"^---\s*\n([\s\S]*?)\n---", text)
    if not m:
        return {}
    block = m.group(1)
    out: dict[str, str] = {}
    for line in block.splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            val = v.strip().strip('"').strip("'")
            if val not in (">-", "|"):
                out[k.strip()] = val
    # Handle multiline description: >-
    desc_m = re.search(r"description:\s*>-?\s*\n((?:\s+.*\n?)+)", block)
    if desc_m and not out.get("description"):
        lines = [ln.strip() for ln in desc_m.group(1).splitlines() if ln.strip()]
        out["description"] = " ".join(lines)
    return out


def list_installed_skills() -> list[dict]:
    root = _skills_root()
    if not root.is_dir():
        return []
    skills: list[dict] = []
    for d in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not d.is_dir():
            continue
        skill_md = d / "SKILL.md"
        if not skill_md.is_file():
            continue
        meta = _parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace")[:4000])
        slug = d.name
        skills.append(
            {
                "slug": slug,
                "name": meta.get("name") or slug,
                "category": meta.get("category") or _SKILL_CATEGORIES.get(slug, "Engineering & Ops"),
                "description": (meta.get("description") or "Glenmarie KEYRA skill module.")[:260],
                "has_scripts": (d / "scripts").is_dir(),
            }
        )
    return skills


def get_system_ops_overview() -> dict:
    skills = list_installed_skills()
    sec = audit_repo.get_security_metrics_24h()
    telemetry = audit_repo.get_telemetry_timeseries_24h()
    rag_stats = audit_repo.get_rag_inventory_stats()
    backup_status = backup_service.get_scheduler_status()
    recent_runs = rag_repo.list_agent_runs(limit=20)
    return {
        "skills": skills,
        "skills_count": len(skills),
        "security_24h": sec,
        "telemetry_24h": telemetry,
        "rag_stats": rag_stats,
        "backup_scheduler": backup_status,
        "automation": automation_service.get_status(),
        "recent_agent_runs": recent_runs,
        "ollama": {
            "online": ollama_client.is_up(timeout=0.5),
            "chat_model": ollama_client.chat_model(),
            "embed_model": ollama_client.embed_model(),
        },
        "server_time": time.time(),
    }


def run_live_audit(actor: dict, ip: str = "") -> dict:
    db_status = audit_repo.quick_check_db()
    sec = audit_repo.get_security_metrics_24h()
    skills = list_installed_skills()
    skill_slugs = {s["slug"] for s in skills}
    required_skills = ("chief-of-staff", "sast-sca-supply-chain-auditor", "impeccable-design", "hourly-backup-guardian")
    missing_skills = [s for s in required_skills if s not in skill_slugs]

    backups = backup_service.list_backups()
    backup_check = {"status": "warn", "detail": "No backup snapshots created yet."}
    if backups:
        v = backup_service.verify_backup(backups[0]["filename"])
        backup_check = {
            "status": "pass" if v.get("valid") else "fail",
            "detail": f"{backups[0]['filename']} SHA-256 {'verified' if v.get('valid') else 'FAILED'}",
        }

    checks = [
        {
            "key": "sqlite_integrity",
            "label": "SQLite PRAGMA quick_check",
            "status": "pass" if db_status.lower() == "ok" else "fail",
            "detail": f"Database check returned '{db_status}'",
        },
        {
            "key": "backup_sha256",
            "label": "Latest Backup SHA-256 Integrity",
            "status": backup_check["status"],
            "detail": backup_check["detail"],
        },
        {
            "key": "auth_anomaly_24h",
            "label": "24h Brute-Force & Auth Telemetry",
            "status": "pass" if sec["failed_logins_24h"] < 5 else "warn",
            "detail": f"{sec['failed_logins_24h']} failed logins and {sec['rbac_denials_24h']} RBAC denials in last 24h",
        },
        {
            "key": "governance_skills",
            "label": "Chief-of-Staff & Audit Skills",
            "status": "pass" if not missing_skills else "warn",
            "detail": "All governance, security, export & anti-slop skills active"
            if not missing_skills
            else f"Missing skills: {', '.join(missing_skills)}",
        },
    ]

    overall = "fail" if any(c["status"] == "fail" for c in checks) else ("warn" if any(c["status"] == "warn" for c in checks) else "pass")
    with session(write=True) as con:
        audit_repo.record_audit(
            con,
            actor_id=actor.get("id"),
            actor_email=actor.get("email", ""),
            action="system_audit_run",
            resource_type="system_ops",
            resource_id="live_audit",
            detail_redacted=f"overall={overall} skills={len(skills)}",
            ip=ip,
        )
    event_bus.publish("security_event", {"kind": "system_audit_run", "overall": overall})
    return {"overall": overall, "checked_at": time.time(), "checks": checks}


def run_pentest_audit(actor: dict, ip: str = "") -> dict:
    """Execute the isolated OWASP & Zero-Leak pentest suite in a clean subprocess."""
    script = (config.APP_DIR / "tools" / "run_pentest_audit.py").resolve()
    if not script.is_file():
        raise AppError(404, "Pentest runner script not found.", "NOT_FOUND")
    proc = subprocess.run(
        [sys.executable, str(script), "--json"],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    raw = (proc.stdout or "").strip().splitlines()
    if not raw:
        raise AppError(500, f"Pentest suite failed: {(proc.stderr or '')[:200]}", "PENTEST_FAILED")
    try:
        report = json.loads(raw[-1])
    except ValueError as exc:
        raise AppError(500, "Could not parse pentest report JSON.", "PENTEST_PARSE_ERROR") from exc

    with session(write=True) as con:
        audit_repo.record_audit(
            con,
            actor_id=actor.get("id"),
            actor_email=actor.get("email", ""),
            action="pentest_audit_run",
            resource_type="security",
            resource_id="pentest",
            detail_redacted=f"overall={report.get('overall')} passed={report.get('passed')}/{report.get('total')}",
            ip=ip,
        )
    event_bus.publish("security_event", {"kind": "pentest_audit_run", "overall": report.get("overall")})
    return report
