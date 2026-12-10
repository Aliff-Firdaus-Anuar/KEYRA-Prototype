# Skill Security Audit — 2026-12-10

Scope: every skill installed for this system — workspace `.agents/skills/` (25 after Archify), the global `microsoft-foundry` pack (`%USERPROFILE%\.agents\skills\`), and the newly installed Archify before adoption.

Method: full inventory (files, sizes, executables), then pattern scan of all text/code files — network calls + domains, process execution, destructive ops, secret access, persistence mechanisms, obfuscation (base64/`fromCharCode`/encoded commands), prompt-injection instructions, hidden Unicode — followed by **manual review of every hit cluster**. Pattern hits alone are not verdicts; several categories matched ordinary words (`systemDark`, design `token`, "Credential Stuffing").

## Verdict summary

**No malware found. No credential exfiltration, no persistence mechanisms, no phone-home in any workspace skill.** One vendored demo tree needs pruning for hygiene (below).

| Skill | Type | Verdict |
| :--- | :--- | :--- |
| `bug-hunter` | Instructions | **Safe.** (Fixed: dangling reference to a never-shipped `second_opinion.py`.) |
| `chief-of-staff` | Instructions | **Safe** |
| `cybersecurity-24x7-guardian` | Instructions | **Safe** — defensive runbook; maps to real `auth`/`console` code |
| `dept-finance`, `dept-hr`, `dept-it`, `dept-project`, `dept-sales` | Instructions | **Safe** |
| `document-export-studio` | Instructions | **Safe** |
| `hourly-backup-guardian` | Instructions | **Safe** |
| `humanizer-voice` | Instructions | **Safe** |
| `live-task-tracker-architect` | Instructions | **Safe** |
| `longevity-10yr-architecture` | Instructions | **Safe** (`urllib.request` hit is a stdlib-preference sentence) |
| `markdown` | Instructions + lint config | **Safe** |
| `multimodal-file-ingestion` | Instructions | **Safe** |
| `offline-llm-rag-ops` | Instructions | **Safe** |
| `planner` | Instructions | **Safe** |
| `skill-orchestrator` | Instructions | **Safe** |
| `data-visualization` | Instructions | **Safe** |
| `impeccable-design` | Instructions + `scripts/check_slop.py` | **Safe** — local text scanner, no network/exec patterns |
| `sast-sca-supply-chain-auditor` | Instructions + `scripts/audit_security.py` | **Safe** — defensive local scanner (flags `eval`/`shell=True`, never executes them) |
| `static-code-quality-scanner` | Instructions + `scripts/scan_quality.py` | **Safe** — defensive AST/text scanner |
| `pentest-zero-leak-auditor` | Instructions | **Safe-with-power** — describes offensive checks by design; runs only the repo-local `run_pentest_audit.py` in isolated tmp data |
| `build-dashboard` | Instructions | **Safe-with-note** — generated *external* HTML dashboards may load Chart.js from jsDelivr; never apply that pattern inside KEYRA's offline UI |
| `design-taste-frontend` | Instructions + 36.7 MB vendored demo tree (1,631 files) | **Review — not malware, prune recommended.** Its QA scripts (`scripts/consistency.mjs` etc.) fetch target URLs and spawn Chrome by design when *run by hand*; nothing malicious found, and KEYRA never imports or executes any of it. But 36.7 MB of unreviewed third-party demo code/assets in git is needless attack surface and bloat. Recommendation: keep `SKILL.md`, remove the demo asset/effects tree from the repo |
| `microsoft-foundry` (global pack) | Vendor instructions + Azure scripts | **Safe-with-power (vendor)** — `az`/`azd` deployment tooling for Azure AI; egress only to Azure endpoints with the operator's own credentials. Governance note: KEYRA's zero-leak on-premise policy forbids using this pack to deploy KEYRA itself |
| `archify` (new) | Third-party skill (tt-a1i/archify v3.3.5) | **Safe** — see install notes below |

## Archify install (2026-12-10)

- Source: `github.com/tt-a1i/archify` @ `528adc4`, cloned and audited **before** copying (no blind `npx` installer).
- Spawns are self-subprocesses (`process.execPath`), read-only `git` (with `credential.interactive=false`), own-child `taskkill`, and optional language extractors — always arg arrays, never a shell. `fetch` occurs only against its own localhost serve UI and (optional, on-demand PR mode) `api.github.com`.
- The bundled update checker has a documented opt-out; KEYRA policy sets `ARCHIFY_UPDATE_CHECK_DISABLED=1` for every run (see local-policy addendum in the installed `SKILL.md`).
- Pruned at install: upstream test suite (`modules/code-analysis/test/`, 1.4 MB) and the 11 MB vendored TypeScript compiler (`vendor/*.cjs`, only used by the code-analysis TS extractor). All rendering runtime paths verified with `archify doctor` (all green).
- Companion `archify-pr` deliberately **not** installed (proactive PR behaviour not requested; keeps surface minimal).

## Standing rules

1. Re-run this audit after installing any new skill; never install via unpinned remote executors.
2. Never run skill scripts with network access unless the skill's purpose requires it and a human approves.
3. Keep third-party demo/asset trees out of git; instructions-only skills are the lean default.
4. Any script that reads `.env`, tokens, or `GlenmarieV3Data/` is a hard stop, regardless of author.
