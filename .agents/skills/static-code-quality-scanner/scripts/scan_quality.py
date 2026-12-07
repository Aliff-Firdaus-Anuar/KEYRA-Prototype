"""scan_quality.py - Free local AST static code quality & secret scanner (SonarQube replacement)."""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "app"

SECRET_PATTERNS = [
    ("GitHub PAT", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{30,}\b")),
    ("Private Key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack Token", re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,}\b")),
]

DANGEROUS_PY_CALLS = {"eval", "exec"}


def scan_python_file(path: Path, rel: str) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    text = path.read_text(encoding="utf-8", errors="replace")
    for label, pat in SECRET_PATTERNS:
        if pat.search(text):
            errors.append(f"[SECRET] {rel}: potential {label} detected")

    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError as exc:
        errors.append(f"[SYNTAX] {rel}:{exc.lineno}: {exc.msg}")
        return errors, warnings

    is_route = rel.replace("\\", "/").startswith("app/routes/")
    for node in ast.walk(tree):
        if is_route and isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "sqlite3":
                    errors.append(f"[ARCH] {rel}:{node.lineno}: route imports sqlite3 directly")
        if is_route and isinstance(node, ast.Attribute) and node.attr in ("connect", "execute"):
            if isinstance(node.value, ast.Name) and node.value.id == "database":
                errors.append(f"[ARCH] {rel}:{node.lineno}: route calls database.{node.attr}() directly")
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in DANGEROUS_PY_CALLS:
                errors.append(f"[SECURITY] {rel}:{node.lineno}: dangerous call {node.func.id}()")
            if isinstance(node.func, ast.Attribute) and node.func.attr in ("Popen", "run", "call"):
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        errors.append(f"[SECURITY] {rel}:{node.lineno}: subprocess with shell=True")
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_line = getattr(node, "end_lineno", node.lineno)
            length = end_line - node.lineno + 1
            if length > 110:
                warnings.append(f"[COMPLEXITY] {rel}:{node.lineno}: function '{node.name}' is {length} lines (>110)")

    return errors, warnings


def scan_js_file(path: Path, rel: str) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    text = path.read_text(encoding="utf-8", errors="replace")
    for label, pat in SECRET_PATTERNS:
        if pat.search(text):
            errors.append(f"[SECRET] {rel}: potential {label} detected")

    for lineno, line in enumerate(text.splitlines(), 1):
        if "eval(" in line or "new Function(" in line:
            errors.append(f"[SECURITY] {rel}:{lineno}: dynamic JS code execution")
    return errors, warnings


def main() -> int:
    errors, warnings = [], []
    py_count = js_count = 0
    for path in sorted(APP.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or "tests" in path.parts:
            continue
        rel = str(path.relative_to(ROOT)).replace("\\", "/")
        if path.suffix == ".py":
            py_count += 1
            e, w = scan_python_file(path, rel)
            errors.extend(e); warnings.extend(w)
        elif path.suffix == ".js":
            js_count += 1
            e, w = scan_js_file(path, rel)
            errors.extend(e); warnings.extend(w)

    print("=" * 64)
    print(f"KEYRA Static Code Quality & Secret Scan ({py_count} Python, {js_count} JS files)")
    print("=" * 64)
    for e in errors:
        print("  ERROR:  ", e)
    for w in warnings:
        print("  WARN:   ", w)
    print(f"Result: {len(errors)} error(s), {len(warnings)} warning(s)")
    print("=" * 64)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
