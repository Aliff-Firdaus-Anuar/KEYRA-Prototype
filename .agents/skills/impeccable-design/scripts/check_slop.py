"""check_slop.py - Mechanical Impeccable anti-AI-slop & accessibility auditor for HTML/CSS."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "app" / "static"

PURPLE_SLOP_RE = re.compile(r"#(?:7c3aed|8b5cf6|a855f7|9333ea|6d28d9)", re.I)
INLINE_STYLE_RE = re.compile(r'\sstyle="[^"]{80,}"', re.I)
ICON_BTN_NO_ARIA_RE = re.compile(
    r"<button\b(?![^>]*(?:aria-label|title)=)[^>]*>\s*<svg\b[^>]*>(?:(?!</svg>).)*</svg>\s*</button>",
    re.I | re.S,
)
PX_FONT_RE = re.compile(r"font-size\s*:\s*(\d+)px", re.I)
KEYFRAME_BLOCK_RE = re.compile(r"@keyframes\s+[^{]+\{(?:[^{}]|\{[^{}]*\})*\}", re.I)
LAYOUT_PROP_RE = re.compile(r"\b(?:width|height|top|left|margin|padding)\s*:", re.I)


def scan() -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not ROOT.is_dir():
        return [f"Static directory not found: {ROOT}"], []

    for path in sorted(ROOT.rglob("*")):
        if path.suffix.lower() not in {".html", ".css"}:
            continue
        rel = path.relative_to(ROOT.parent.parent).as_posix()
        text = path.read_text(encoding="utf-8", errors="ignore")

        if path.suffix.lower() == ".css":
            for m in PURPLE_SLOP_RE.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                warnings.append(f"[SLOP-COLOR] {rel}:{line}: generic violet/purple '{m.group(0)}' — use brand tokens")
            for m in KEYFRAME_BLOCK_RE.finditer(text):
                if LAYOUT_PROP_RE.search(m.group(0)):
                    line = text.count("\n", 0, m.start()) + 1
                    warnings.append(f"[MOTION] {rel}:{line}: keyframe animates layout property; prefer transform/opacity")
            px_hits = [int(m.group(1)) for m in PX_FONT_RE.finditer(text) if int(m.group(1)) >= 12]
            if len(px_hits) > 10:
                warnings.append(f"[TYPE-SCALE] {rel}: {len(px_hits)} hardcoded px font-sizes; prefer rem for scaling")
        else:
            for m in ICON_BTN_NO_ARIA_RE.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                errors.append(f"[A11Y] {rel}:{line}: icon-only <button> missing aria-label or title")
            for m in INLINE_STYLE_RE.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                warnings.append(f"[INLINE-CSS] {rel}:{line}: heavy inline style block; move to stylesheet")

    return errors, warnings


def main() -> int:
    errors, warnings = scan()
    print("=" * 64)
    print("KEYRA Impeccable Anti-AI-Slop & Design Hygiene Audit")
    print("=" * 64)
    for e in errors:
        print("  ERROR: ", e)
    for w in warnings:
        print("  WARN:  ", w)
    print(f"Result: {len(errors)} error(s), {len(warnings)} warning(s)")
    print("=" * 64)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
