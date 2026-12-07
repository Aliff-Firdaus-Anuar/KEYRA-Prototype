---
name: impeccable-design
description: >-
  Impeccable anti-AI-slop design craft skill. Use whenever designing, auditing,
  polishing, or refactoring any UI screen, component, CSS token system, or layout
  so the interface looks intentional, human-crafted, and distinct — never generic
  AI-generated SaaS slop.
---

# Impeccable Design Craft Skill (Anti-AI-Slop)

Inspired by Paul Bakaus's open-source **Impeccable** design methodology and tailored for KEYRA's zero-build HTML/CSS architecture.

## Mandatory Pre-Flight
Before editing any UI file, ALWAYS read [DESIGN.md](../../../DESIGN.md) to align with the project's persistent visual identity, color tokens, elevation ceiling, and viewport contract.

## The 7 Impeccable Commands / Modes

Use the mode that matches the task:
1. **`shape` (Plan Before Styling)**: Define the user's primary task on the screen, visual focal point, information hierarchy (Primary / Secondary / Tertiary), and what belongs in progressive disclosure (drawers/popovers) instead of on-screen clutter.
2. **`critique` (Brutal Design Review)**: Score the current screen ruthlessly across 6 lenses:
   - Focal clarity (is there ONE obvious eye-entry point?)
   - Slop audit (generic purple/blue gradients? excessive rounded pill bloat? nested card boxes? generic centered 3-column icon grids?)
   - Typographic contrast (size, weight, tracking, line-height, `tabular-nums`)
   - Color discipline (90% neutral surfaces, 10% purposeful accent)
   - Spatial rhythm (consistent spacing scale, breathing room, optical alignment)
   - Copy sharpness (concise workplace wording, zero filler)
3. **`audit` (Technical & A11y Verification)**: Check contrast (`>= 4.5:1`), focus-visible rings, keyboard navigation (`Escape`, `Tab`, `Enter`), `aria-label` on icon buttons, `prefers-reduced-motion` + `data-motion="off"`, dark/light parity, and `375px` + `1280×720` overflow.
4. **`polish` (Ship-Ready Finish)**: Tighten alignment, optical icon centering, hover/active micro-states (`120–180ms` ease-out), loading skeletons, empty states, and error recovery states.
5. **`distill` (Subtract Clutter)**: Remove at least 20–30% of visual noise — collapse secondary controls into clean popovers, eliminate redundant borders, merge duplicate buttons.
6. **`bolder` (Break Timidity)**: When a screen feels flat or forgettable, strengthen focal typography, increase figure-ground contrast, or introduce a single unmistakable signature visual element.
7. **`quieter` (Calm Visual Noise)**: Tone down competing accents, harsh borders, or over-animated surfaces so daily staff can stare at the screen for 8 hours comfortably.

## Anti-AI-Slop Red Flags (Reject on Sight)
- **Purple-indigo SaaS cliché**: Random `#6366f1` / `#8b5cf6` gradients on dark backgrounds where the brand palette is warm stone / amber / sky.
- **Cardception**: Wrapping a card inside a bordered panel inside a shaded container.
- **Icon-box wallpaper**: Putting a tiny colored square icon above every paragraph or button.
- **Button wall**: Showing 5+ equal-weight buttons in a single row instead of 1 primary action + quiet secondary controls.
- **Pixel-locked fonts**: Using `font-size: 14px` on body text instead of `rem`, breaking user text-scaling.
- **Layout-thrashing loops**: Animating `box-shadow`, `width`, `height`, or `top/left` instead of `transform`/`opacity`.

## Mechanical Slop & Quality Check
Run the bundled scanner after every CSS/HTML change:
```bash
python .agents/skills/impeccable-design/scripts/check_slop.py
```
Fix every reported error and verify visually in Playwright at both `1280×720` and `390×844` (dark & light themes).
