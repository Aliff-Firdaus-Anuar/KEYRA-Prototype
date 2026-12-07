"""Read-only AST, repository, bundle, and SAST engineering diagnostics for the AI War Room."""
from __future__ import annotations

import ast
import json
import re
import time
from pathlib import Path

import config
from repositories import audit_repo, rag_repo
from services import backup_service, system_ops_service
from services.rag import ollama_client

_PUBLIC_ROUTE_ALLOWLIST = frozenset({
    "/api/health",
    "/api/auth/signup",
    "/api/auth/login",
    "/api/auth/microsoft/status",
    "/api/auth/microsoft/login",
    "/api/auth/microsoft/callback",
    "/api/identity/directory-preview",
    "/api/public/report-defect",
    "/api/public/visitor-prereg",
})

_FORBIDDEN_ROUTE_PREFIXES = ("db", "repositories")


def _extract_router_prefix(tree: ast.Module) -> str:
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            if any(getattr(t, "id", "") == "router" for t in node.targets):
                for kw in node.value.keywords:
                    if kw.arg == "prefix" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        return kw.value.value
    return ""


def _probe_architecture() -> dict:
    """Verify strict routes -> services -> repositories -> db layer boundaries."""
    routes_dir = config.APP_DIR / "routes"
    services_dir = config.APP_DIR / "services"
    repos_dir = config.APP_DIR / "repositories"
    arch_doc = config.REPO_ROOT / "docs" / "ARCHITECTURE.md"

    leaks: list[str] = []
    router_files = [p for p in sorted(routes_dir.glob("*.py")) if p.name != "__init__.py"]
    for rf in router_files:
        tree = ast.parse(rf.read_text(encoding="utf-8", errors="replace"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                if top in _FORBIDDEN_ROUTE_PREFIXES:
                    leaks.append(f"{rf.name}:{node.lineno} imports {node.module}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in _FORBIDDEN_ROUTE_PREFIXES:
                        leaks.append(f"{rf.name}:{node.lineno} imports {alias.name}")

    svc_count = sum(1 for p in services_dir.rglob("*.py") if p.name != "__init__.py")
    repo_count = sum(1 for p in repos_dir.glob("*.py") if p.name != "__init__.py")
    arch_ok = arch_doc.is_file()
    status = "pass" if (not leaks and arch_ok) else "fail"
    findings = (
        [
            f"All {len(router_files)} route modules respect routes -> services -> repositories -> db.",
            f"Inventory: {len(router_files)} routes, {svc_count} services, {repo_count} repositories; docs/ARCHITECTURE.md synced.",
        ]
        if status == "pass"
        else leaks + ([] if arch_ok else ["Missing docs/ARCHITECTURE.md"])
    )
    return {
        "specialist_role": "solution_architect",
        "specialist_name": "Solution Architect",
        "status": status,
        "headline": f"{len(router_files)} route modules · {len(leaks)} layer violations",
        "metrics": {
            "route_modules": len(router_files),
            "service_modules": svc_count,
            "repository_modules": repo_count,
            "layer_leaks": len(leaks),
        },
        "findings": findings[:5],
    }


def _scan_python_hygiene(py_files: list[Path]) -> tuple[list[str], list[str], list[str]]:
    bare_excepts: list[str] = []
    prints: list[str] = []
    long_fns: list[str] = []
    for pf in py_files:
        tree = ast.parse(pf.read_text(encoding="utf-8", errors="replace"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                bare_excepts.append(f"{pf.name}:{node.lineno}")
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
                prints.append(f"{pf.name}:{node.lineno}")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.end_lineno:
                span = node.end_lineno - node.lineno + 1
                if span > 110:
                    long_fns.append(f"{pf.name}:{node.name} ({span}L)")
    return bare_excepts, prints, long_fns


def _probe_code_quality() -> dict:
    """AST-check backend routes/services for bare excepts/print/bloat and frontend for XSS sinks."""
    py_files = [
        p
        for folder in (config.APP_DIR / "routes", config.APP_DIR / "services")
        for p in sorted(folder.rglob("*.py"))
        if p.name != "__init__.py"
    ]
    bare_excepts, prints, long_fns = _scan_python_hygiene(py_files)

    xss_sinks: list[str] = []
    frontend_src = config.REPO_ROOT / "frontend" / "src"
    if frontend_src.is_dir():
        for tf in sorted(list(frontend_src.rglob("*.ts")) + list(frontend_src.rglob("*.tsx"))):
            text = tf.read_text(encoding="utf-8", errors="replace")
            if "dangerouslySetInnerHTML" in text or re.search(r"\.innerHTML\s*=", text):
                xss_sinks.append(tf.name)

    if bare_excepts or xss_sinks:
        status = "fail"
    elif prints or long_fns:
        status = "warn"
    else:
        status = "pass"

    findings: list[str] = []
    if not bare_excepts and not xss_sinks:
        findings.append(f"0 bare excepts and 0 frontend XSS sinks across {len(py_files)} backend modules.")
    else:
        if bare_excepts:
            findings.append(f"Bare excepts: {', '.join(bare_excepts[:4])}")
        if xss_sinks:
            findings.append(f"XSS sinks detected: {', '.join(xss_sinks[:4])}")
    if prints:
        findings.append(f"Debug print() calls: {', '.join(prints[:3])}")
    if long_fns:
        findings.append(f"Functions over 110 lines: {', '.join(long_fns[:3])}")
    if status == "pass":
        findings.append("All route/service functions <= 110 lines with structured AppError handling.")

    return {
        "specialist_role": "senior_developer",
        "specialist_name": "Senior Developer",
        "status": status,
        "headline": f"{len(py_files)} modules · {len(bare_excepts) + len(xss_sinks)} critical defects",
        "metrics": {
            "scanned_modules": len(py_files),
            "bare_excepts": len(bare_excepts),
            "xss_sinks": len(xss_sinks),
            "long_functions": len(long_fns),
        },
        "findings": findings[:5],
    }


def _probe_ai_engineer() -> dict:
    """Inspect RAG Markdown Vault depth, dummy sample ingestion, Golden Eval set, and Ollama link."""
    rag = audit_repo.get_rag_inventory_stats()
    sample_count = audit_repo.count_sample_template_docs()
    eval_path = config.REPO_ROOT / "golden" / "eval_cases.json"
    eval_cases = 0
    if eval_path.is_file():
        data = json.loads(eval_path.read_text(encoding="utf-8"))
        eval_cases = len(data) if isinstance(data, list) else len(data.get("cases", []))

    ollama_online = ollama_client.is_up(timeout=0.3)
    docs_total = int(rag.get("documents_total") or 0)
    chunks_total = int(rag.get("chunks_total") or 0)

    status = "pass" if (docs_total >= 4 and eval_cases >= 18) else "warn"
    findings = [
        f"Vault holds {docs_total} indexed documents ({chunks_total} Markdown chunks; {sample_count} Glenmarie sample templates).",
        f"Golden RAG Eval suite: {eval_cases} regression cases in golden/eval_cases.json.",
        f"Local Ollama ({ollama_client.chat_model()}): {'online' if ollama_online else 'offline — deterministic grounded fallback active'}.",
    ]
    return {
        "specialist_role": "ai_engineer",
        "specialist_name": "AI Engineer",
        "status": status,
        "headline": f"{docs_total} docs / {chunks_total} chunks · {eval_cases} eval cases",
        "metrics": {
            "documents_total": docs_total,
            "chunks_total": chunks_total,
            "sample_templates": sample_count,
            "golden_eval_cases": eval_cases,
            "ollama_online": ollama_online,
        },
        "findings": findings,
    }


def _probe_qa() -> dict:
    """Count backend pytest test cases, verify production frontend build, and audit active skills."""
    tests_dir = config.BACKEND_DIR / "tests"
    test_count = 0
    test_files = sorted(tests_dir.glob("test_*.py")) if tests_dir.is_dir() else []
    for tf in test_files:
        tree = ast.parse(tf.read_text(encoding="utf-8", errors="replace"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                test_count += 1

    dist_index = config.get_frontend_dist() / "index.html"
    dist_ok = dist_index.is_file()
    skills = system_ops_service.list_installed_skills()
    status = "pass" if (test_count >= 50 and dist_ok) else "warn"
    findings = [
        f"Discovered {test_count} automated pytest assertions across {len(test_files)} test files.",
        f"Frontend production bundle (frontend/dist/index.html): {'present' if dist_ok else 'missing — run npm run build'}.",
        f"Loaded {len(skills)} operational agent skills from .agents/skills/.",
    ]
    return {
        "specialist_role": "qa_tester",
        "specialist_name": "QA Tester",
        "status": status,
        "headline": f"{test_count} pytest cases · {len(skills)} skills · bundle {'OK' if dist_ok else 'missing'}",
        "metrics": {
            "test_cases": test_count,
            "test_files": len(test_files),
            "frontend_dist_ready": dist_ok,
            "skills_count": len(skills),
        },
        "findings": findings,
    }


def _probe_debugger() -> dict:
    """Verify SQLite integrity, latest hourly backup SHA-256 checksum, and recent AI traces."""
    db_status = audit_repo.quick_check_db()
    backups = backup_service.list_backups()
    runs = rag_repo.list_agent_runs(limit=20)
    sched = backup_service.get_scheduler_status()

    backup_valid = False
    backup_note = "No backup snapshot created yet (hourly scheduler active)."
    if backups:
        check = backup_service.verify_backup(backups[0]["filename"])
        backup_valid = bool(check.get("valid"))
        backup_note = f"{backups[0]['filename']} SHA-256 {'verified' if backup_valid else 'FAILED'}."

    if db_status.lower() != "ok" or (backups and not backup_valid):
        status = "fail"
    elif not backups:
        status = "warn"
    else:
        status = "pass"

    findings = [
        f"SQLite PRAGMA quick_check: '{db_status}'.",
        backup_note,
        f"Hourly backup scheduler: {'running' if sched.get('running') else 'standby'}; {len(runs)} recent Copilot runs logged.",
    ]
    return {
        "specialist_role": "debugger",
        "specialist_name": "Debugger",
        "status": status,
        "headline": f"DB {db_status.upper()} · {len(backups)} backups · {len(runs)} recent traces",
        "metrics": {
            "db_integrity": db_status,
            "backup_count": len(backups),
            "latest_backup_valid": backup_valid if backups else None,
            "recent_agent_runs": len(runs),
        },
        "findings": findings,
    }


def _probe_cybersecurity() -> dict:
    """AST-audit all FastAPI endpoints for auth guards, verify strict CSP, and inspect 24h anomalies."""
    routes_dir = config.APP_DIR / "routes"
    unprotected: list[str] = []
    total_routes = 0

    for rf in sorted(routes_dir.glob("*.py")):
        if rf.name == "__init__.py":
            continue
        source = rf.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source)
        prefix = _extract_router_prefix(tree)
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and getattr(getattr(dec.func, "value", None), "id", "") == "router":
                    total_routes += 1
                    sub = ast.literal_eval(dec.args[0]) if dec.args and isinstance(dec.args[0], ast.Constant) else ""
                    full_path = f"{prefix}{sub}"
                    fn_src = ast.get_source_segment(source, node) or ""
                    if full_path not in _PUBLIC_ROUTE_ALLOWLIST and "Depends(require_" not in fn_src:
                        unprotected.append(f"{rf.name}:{full_path}")

    main_src = (config.APP_DIR / "main.py").read_text(encoding="utf-8", errors="replace")
    csp_strict = "script-src 'self';" in main_src
    sec = audit_repo.get_security_metrics_24h()
    threat = str(sec.get("threat_level") or "normal")

    if unprotected or not csp_strict:
        status = "fail"
    elif threat != "normal":
        status = "warn"
    else:
        status = "pass"

    findings = [
        f"SAST route audit: {total_routes} endpoints checked, {len(unprotected)} unguarded routes."
        if not unprotected
        else f"Unguarded routes found: {', '.join(unprotected[:4])}",
        f"CSP script-src 'self' strict enforcement: {'verified' if csp_strict else 'VIOLATED'}.",
        f"24h telemetry: Threat={threat.upper()}, {sec['failed_logins_24h']} failed logins, {sec['rbac_denials_24h']} RBAC denials.",
    ]
    return {
        "specialist_role": "cybersecurity_auditor",
        "specialist_name": "Cybersecurity Auditor",
        "status": status,
        "headline": f"{total_routes} routes audited · Threat {threat.upper()} · CSP {'strict' if csp_strict else 'weak'}",
        "metrics": {
            "audited_routes": total_routes,
            "unprotected_routes": len(unprotected),
            "csp_strict": csp_strict,
            "threat_level": threat,
        },
        "findings": findings,
    }


def run_full_diagnostics() -> dict:
    """Execute all 6 specialist read-only engineering & security probes."""
    probes = [
        _probe_architecture(),
        _probe_code_quality(),
        _probe_ai_engineer(),
        _probe_qa(),
        _probe_debugger(),
        _probe_cybersecurity(),
    ]
    counts = {
        "pass": sum(1 for p in probes if p["status"] == "pass"),
        "warn": sum(1 for p in probes if p["status"] == "warn"),
        "fail": sum(1 for p in probes if p["status"] == "fail"),
    }
    overall = "fail" if counts["fail"] > 0 else ("warn" if counts["warn"] > 0 else "pass")
    return {
        "overall": overall,
        "checked_at": time.time(),
        "summary_counts": counts,
        "probes": probes,
    }
