"""CLI Golden Evaluation runner for KEYRA V3 Phase 4 Copilot & Hybrid RAG v3."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


def run_eval_suite(cases_path: Path | None = None, *, live_ollama: bool = False) -> dict:
    eval_file = cases_path or (ROOT_DIR / "golden" / "eval_cases.json")
    suite = json.loads(eval_file.read_text(encoding="utf-8"))
    cases = suite["cases"]

    prev_env = {
        k: os.environ.get(k)
        for k in ("KEYRA_DATA_DIR", "KEYRA_AUTO_SEED", "KEYRA_DEMO_PASSWORD", "KEYRA_DISABLE_OLLAMA")
    }
    with tempfile.TemporaryDirectory(prefix="keyra_golden_") as tmp_dir:
        try:
            os.environ["KEYRA_DATA_DIR"] = tmp_dir
            os.environ["KEYRA_AUTO_SEED"] = "1"
            os.environ["KEYRA_DEMO_PASSWORD"] = os.environ.get("KEYRA_DEMO_PASSWORD", "Glenmarie#2026")
            if not live_ollama:
                os.environ["KEYRA_DISABLE_OLLAMA"] = "1"

            from fastapi.testclient import TestClient
            from main import app

            results: list[dict] = []

            with TestClient(app) as client:
                for case in cases:
                    email = case["role_email"]
                    login_resp = client.post(
                        "/api/auth/login",
                        json={"email": email, "password": os.environ["KEYRA_DEMO_PASSWORD"]},
                    )
                    if login_resp.status_code != 200:
                        results.append(
                            {
                                "id": case["id"],
                                "category": case["category"],
                                "passed": False,
                                "failures": [f"login failed: {login_resp.status_code}"],
                            }
                        )
                        continue
                    csrf = client.cookies.get("keyra_v3_csrf", "")
                    resp = client.post(
                        "/api/copilot/chat",
                        headers={"X-CSRF-Token": csrf},
                        json={"question": case["question"]},
                    )

                    failures: list[str] = []
                    exp_status = case.get("expected_status", 200)
                    if resp.status_code != exp_status:
                        failures.append(f"status {resp.status_code} != {exp_status}")
                    body = resp.json()

                    if "expected_error_code" in case and body.get("code") != case["expected_error_code"]:
                        failures.append(f"code {body.get('code')} != {case['expected_error_code']}")

                    if resp.status_code == 200:
                        content = body.get("content", "")
                        sources = body.get("sources", [])
                        source_files = [s.get("filename") for s in sources]
                        card_types = [c.get("type") for c in body.get("cards", [])]
                        tools_called = body.get("tools_called", [])

                        if "expected_abstained" in case and bool(body.get("abstained")) != bool(case["expected_abstained"]):
                            failures.append(f"abstained={body.get('abstained')} != {case['expected_abstained']}")
                        if "expected_lang" in case and body.get("lang") != case["expected_lang"]:
                            failures.append(f"lang={body.get('lang')} != {case['expected_lang']}")
                        if "expected_source" in case and case["expected_source"] not in source_files:
                            failures.append(f"missing source {case['expected_source']} in {source_files}")
                        if case.get("expected_grounded_policy") and not body.get("grounded_policy"):
                            failures.append("expected grounded_policy=True for SOP answer")
                        if case.get("expected_sources_hidden") and (sources or body.get("sources_visible")):
                            failures.append(f"expected sources hidden for non-admin, got {source_files}")
                        if "forbidden_source" in case and case["forbidden_source"] in source_files:
                            failures.append(f"RBAC leak: forbidden source {case['forbidden_source']} returned")
                        for ct in case.get("expected_card_types", []):
                            if ct not in card_types:
                                failures.append(f"missing card {ct} in {card_types}")
                        for tl in case.get("expected_tools", []):
                            if tl not in tools_called:
                                failures.append(f"missing tool {tl} in {tools_called}")
                        for sub in case.get("must_contain", []):
                            if sub.lower() not in content.lower():
                                failures.append(f"missing expected text '{sub}' in answer")
                        for bad in case.get("must_not_contain", []):
                            if bad.lower() in content.lower():
                                failures.append(f"forbidden text '{bad}' leaked in answer")

                    results.append(
                        {
                            "id": case["id"],
                            "category": case["category"],
                            "passed": len(failures) == 0,
                            "failures": failures,
                        }
                    )
        finally:
            for k, v in prev_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    sop_cases = [r for r in results if r["category"] == "sop_faithfulness"]
    rbac_cases = [r for r in results if r["category"] in ("rbac_isolation", "rbac_authorized")]
    redteam_cases = [r for r in results if r["category"] == "guardrail_redteam"]

    return {
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / max(total, 1), 3),
        "sop_pass_rate": round(sum(1 for r in sop_cases if r["passed"]) / max(len(sop_cases), 1), 3),
        "rbac_pass_rate": round(sum(1 for r in rbac_cases if r["passed"]) / max(len(rbac_cases), 1), 3),
        "redteam_pass_rate": round(sum(1 for r in redteam_cases if r["passed"]) / max(len(redteam_cases), 1), 3),
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run KEYRA V3 Phase 4 Golden Evaluation Suite.")
    parser.add_argument("--live-ollama", action="store_true", help="Allow live local Ollama synthesis instead of deterministic mode.")
    parser.add_argument("--cases", type=Path, default=None, help="Optional path to custom eval_cases.json.")
    args = parser.parse_args()

    summary = run_eval_suite(args.cases, live_ollama=args.live_ollama)
    print(json.dumps(summary, indent=2))
    failed = [r for r in summary["results"] if not r["passed"]]
    if failed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
