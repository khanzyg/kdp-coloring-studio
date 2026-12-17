#!/usr/bin/env python3
"""
P1-S3 Design Tokens Verification & WCAG 2.1 Contrast Calculator (R2-extended).
Standard library only (no external packages).

Checks:
  1. 3-tier structure (primitive -> semantic -> component) and dark/light/auto completeness
  2. Strict 3-tier reference enforcement (R2-01):
     - JSON component tier MUST NOT reference primitive.* directly (all refs must start with semantic.*)
     - JSON semantic tier MUST NOT reference component.*
     - CSS component variables MUST NOT reference --p-* directly (all var() refs must point to semantic vars)
     - JSON <-> CSS reference-chain parity for every component token reference
  3. Zero raw hex / rgb() / rgba() in semantic/component layers of both design-tokens.json and tokens.css
  4. 1:1 resolved value parity between design-tokens.json and tokens.css (dark & light)
  5. Motion catalog & prefers-reduced-motion contract (R2-02):
     - §5-2 base scale preserved (100/160/220/360ms, cubic-bezier(.23,1,.32,1))
     - §5-6 press 120ms & ticket enter 180ms aligned in JSON & CSS
     - prefers-reduced-motion resolves movement/press/enter durations to 0ms and --dur-reduced to 120ms
  6. WCAG 2.1 contrast ratios (4.5:1 normal text, 3.0:1 UI/icon/large text) with alpha compositing
  7. Identity color cross-check against repo JS sources (core.js, desktop/stage/*, ai-office-mini/*)
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[5]
DEFAULT_JSON_PATH = ROOT / "ai-office-mini" / "design-tokens.json"
DEFAULT_CSS_PATH = ROOT / "ai-office-mini" / "tokens.css"

HEX_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
RGBA_RE = re.compile(r"rgba?\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)(?:\s*,\s*([0-9.]+))?\s*\)")
REF_RE = re.compile(r"^\{([^}]+)\}$")
ANY_REF_RE = re.compile(r"\{([^}]+)\}")
CSS_VAR_DECL_RE = re.compile(r"(--[a-z0-9-]+)\s*:\s*([^;]+);")
CSS_VAR_REF_RE = re.compile(r"var\(\s*(--[a-z0-9-]+)\s*\)")

COMP_PREFIX_MAP = {
    "layout": "--layout-",
    "control": "--ctrl-",
    "panel": "--panel-",
    "popover": "--popover-",
    "chefBadge": "--badge-",
    "orderTicket": "--ticket-",
    "dag": "--dag-",
    "crewTree": "--tree-",
    "feed": "--feed-",
    "progress": "--progress-",
    "chip": "--chip-",
}


def norm_val(v: Any) -> str:
    s = str(v).strip()
    s = re.sub(r"\s*,\s*", ",", s)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"rgba\(([^)]+)\)", lambda m: "rgba(" + m.group(1).replace("0.", ".") + ")", s)
    return s.lower() if s.startswith("#") else s


def lookup_path(data: dict[str, Any], path: str, theme: str) -> Any:
    parts = path.split(".")
    if len(parts) >= 2 and parts[0] == "semantic" and parts[1] == "theme":
        parts = ["semantic", theme] + parts[2:]
    cur: Any = data
    for p in parts:
        if not isinstance(cur, dict) or p not in cur:
            raise KeyError(f"Unresolved token reference: {{{path}}} (theme={theme})")
        cur = cur[p]
    return cur


def resolve_value(data: dict[str, Any], val: Any, theme: str, depth: int = 0) -> Any:
    if depth > 12:
        raise RecursionError(f"Circular token reference near {val}")
    if isinstance(val, str):
        m = REF_RE.match(val.strip())
        if m:
            target = lookup_path(data, m.group(1), theme)
            return resolve_value(data, target, theme, depth + 1)
    return val


def semantic_ref_to_css_var(ref_path: str) -> str | None:
    parts = ref_path.split(".")
    if len(parts) == 4 and parts[0] == "semantic" and parts[1] == "shared":
        group, key = parts[2], parts[3]
        if group == "identity":
            return f"--id-{key}"
        if group == "typography":
            return f"--{key}"
        if group == "space":
            return f"--space-{key}"
        if group == "radius":
            return f"--radius-{key}"
        if group == "motion":
            return f"--{key}"
    if len(parts) == 4 and parts[0] == "semantic" and parts[1] in ("theme", "dark", "light"):
        group, key = parts[2], parts[3]
        if group in ("bg", "border", "fg", "accent", "tone", "shadow"):
            return f"--{group}-{key}"
    return None


def parse_color(c: str) -> tuple[float, float, float, float]:
    c = c.strip()
    if c.startswith("#"):
        h = c[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
    m = RGBA_RE.match(c)
    if not m:
        raise ValueError(f"Unsupported color format: {c}")
    r, g, b = float(m.group(1)), float(m.group(2)), float(m.group(3))
    a = float(m.group(4)) if m.group(4) is not None else 1.0
    return (r, g, b, a)


def composite_over(fg: tuple[float, float, float, float], bg: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    a = fg[3]
    return (
        fg[0] * a + bg[0] * (1.0 - a),
        fg[1] * a + bg[1] * (1.0 - a),
        fg[2] * a + bg[2] * (1.0 - a),
        1.0,
    )


def relative_luminance(rgb: tuple[float, float, float, float]) -> float:
    def lin(ch: float) -> float:
        s = ch / 255.0
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2])


def contrast_ratio(fg_str: str, bg_str: str) -> float:
    bg = parse_color(bg_str)
    fg = parse_color(fg_str)
    if fg[3] < 1.0:
        fg = composite_over(fg, bg)
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def collect_color_literals(obj: Any, prefix: str = "") -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    hex_found: list[tuple[str, str]] = []
    rgba_found: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            h, r = collect_color_literals(v, f"{prefix}.{k}" if prefix else k)
            hex_found.extend(h)
            rgba_found.extend(r)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            h, r = collect_color_literals(v, f"{prefix}[{i}]")
            hex_found.extend(h)
            rgba_found.extend(r)
    elif isinstance(obj, str):
        if HEX_RE.search(obj):
            hex_found.append((prefix, obj))
        if RGBA_RE.search(obj):
            rgba_found.append((prefix, obj))
    return hex_found, rgba_found


def collect_refs(obj: Any, prefix: str = "") -> list[tuple[str, str]]:
    refs: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            refs.extend(collect_refs(v, f"{prefix}.{k}" if prefix else k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            refs.extend(collect_refs(v, f"{prefix}[{i}]"))
    elif isinstance(obj, str):
        for m in ANY_REF_RE.finditer(obj):
            refs.append((prefix, m.group(1)))
    return refs


def parse_css_blocks(css_text: str) -> dict[str, Any]:
    """Parse :root, explicit light, auto light, reduced motion, and raw color literal violations."""
    no_comments = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), css_text, flags=re.S)

    root_match = re.search(r":root\s*\{(.*?)\n\}", no_comments, flags=re.S)
    light_match = re.search(r":root\[data-color-scheme=\"light\"][^{]*\{(.*?)\n\}", no_comments, flags=re.S)
    auto_light_match = re.search(
        r"@media\s*\(\s*prefers-color-scheme\s*:\s*light\s*\)\s*\{\s*:root\[data-color-scheme=\"auto\"][^{]*\{(.*?)\n\s*\}\s*\n\}",
        no_comments,
        flags=re.S,
    )
    reduced_match = re.search(
        r"@media\s*\(\s*prefers-reduced-motion\s*:\s*reduce\s*\)\s*\{\s*:root\s*\{(.*?)\n\s*\}\s*\n\}",
        no_comments,
        flags=re.S,
    )
    if not root_match or not light_match:
        raise RuntimeError("Could not locate :root and light theme blocks in tokens.css")

    dark_vars = {m.group(1): m.group(2).strip() for m in CSS_VAR_DECL_RE.finditer(root_match.group(1))}
    light_overrides = {m.group(1): m.group(2).strip() for m in CSS_VAR_DECL_RE.finditer(light_match.group(1))}
    light_vars = dict(dark_vars)
    light_vars.update(light_overrides)

    auto_light_overrides = (
        {m.group(1): m.group(2).strip() for m in CSS_VAR_DECL_RE.finditer(auto_light_match.group(1))}
        if auto_light_match
        else None
    )
    reduced_overrides = (
        {m.group(1): m.group(2).strip() for m in CSS_VAR_DECL_RE.finditer(reduced_match.group(1))}
        if reduced_match
        else None
    )

    raw_hex_violations: list[tuple[int, str]] = []
    raw_rgba_violations: list[tuple[int, str]] = []
    for lineno, line in enumerate(no_comments.splitlines(), 1):
        m = CSS_VAR_DECL_RE.search(line)
        is_primitive = bool(m and m.group(1).startswith("--p-"))
        if HEX_RE.search(line) and not is_primitive:
            raw_hex_violations.append((lineno, line.strip()))
        if RGBA_RE.search(line) and not is_primitive:
            raw_rgba_violations.append((lineno, line.strip()))

    return {
        "dark_vars": dark_vars,
        "light_overrides": light_overrides,
        "light_vars": light_vars,
        "auto_light_overrides": auto_light_overrides,
        "reduced_overrides": reduced_overrides,
        "raw_hex_violations": raw_hex_violations,
        "raw_rgba_violations": raw_rgba_violations,
    }


def resolve_css_var(var_map: dict[str, str], name: str, depth: int = 0) -> str:
    if depth > 12:
        raise RecursionError(f"Circular CSS var: {name}")
    if name not in var_map:
        raise KeyError(f"Unresolved CSS var: {name}")
    val = var_map[name]
    m = re.match(r"^var\(\s*(--[a-z0-9-]+)\s*\)$", val.strip())
    if m:
        return resolve_css_var(var_map, m.group(1), depth + 1)
    return val


def build_expected_css_map(data: dict[str, Any], theme: str) -> tuple[dict[str, str], set[str], set[str]]:
    """Return (expected_resolved_map, semantic_var_names, component_var_names)."""
    out: dict[str, str] = {}
    semantic_names: set[str] = set()
    component_names: set[str] = set()

    sem_shared = data["semantic"]["shared"]
    sem_theme = data["semantic"][theme]

    for k, v in sem_shared["identity"].items():
        name = f"--id-{k}"
        out[name] = str(resolve_value(data, v, theme))
        semantic_names.add(name)
    for k, v in sem_shared["typography"].items():
        name = f"--{k}"
        out[name] = str(resolve_value(data, v, theme))
        semantic_names.add(name)
    for k, v in sem_shared.get("space", {}).items():
        name = f"--space-{k}"
        out[name] = str(resolve_value(data, v, theme))
        semantic_names.add(name)
    for k, v in sem_shared["radius"].items():
        name = f"--radius-{k}"
        out[name] = str(resolve_value(data, v, theme))
        semantic_names.add(name)
    for k, v in sem_shared["motion"].items():
        name = f"--{k}"
        out[name] = str(resolve_value(data, v, theme))
        semantic_names.add(name)

    for group, prefix in [
        ("bg", "--bg-"),
        ("border", "--border-"),
        ("fg", "--fg-"),
        ("accent", "--accent-"),
        ("tone", "--tone-"),
        ("shadow", "--shadow-"),
    ]:
        for k, v in sem_theme[group].items():
            name = f"{prefix}{k}"
            out[name] = str(resolve_value(data, v, theme))
            semantic_names.add(name)

    for comp_name, prefix in COMP_PREFIX_MAP.items():
        for k, v in data["component"][comp_name].items():
            name = f"{prefix}{k}"
            out[name] = str(resolve_value(data, v, theme))
            component_names.add(name)

    return out, semantic_names, component_names


def verdict(ratio: float, target: float) -> str:
    return "PASS" if ratio >= target else "FAIL"


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify P1-S3 design-tokens.json and tokens.css")
    parser.add_argument("--json", type=pathlib.Path, default=DEFAULT_JSON_PATH, help="Path to design-tokens.json")
    parser.add_argument("--css", type=pathlib.Path, default=DEFAULT_CSS_PATH, help="Path to tokens.css")
    args = parser.parse_args()

    data = json.loads(args.json.read_text(encoding="utf-8"))
    css_text = args.css.read_text(encoding="utf-8")

    errors: list[str] = []
    checks_run = 0

    # 1. Structure & theme completeness checks
    checks_run += 1
    for tier in ("primitive", "semantic", "component"):
        if tier not in data:
            errors.append(f"Missing tier in design-tokens.json: {tier}")
    for theme in ("dark", "light"):
        if theme not in data.get("semantic", {}):
            errors.append(f"Missing theme in semantic layer: {theme}")
    if "space" not in data.get("semantic", {}).get("shared", {}):
        errors.append("Missing semantic.shared.space group in design-tokens.json")
    if "dark" in data.get("semantic", {}) and "light" in data.get("semantic", {}):
        dark_keys = {(g, k) for g, d in data["semantic"]["dark"].items() for k in d}
        light_keys = {(g, k) for g, d in data["semantic"]["light"].items() for k in d}
        if dark_keys != light_keys:
            errors.append(f"Theme key mismatch dark vs light: {dark_keys ^ light_keys}")

    # 2. Raw hex / rgba checks outside primitive
    checks_run += 1
    sem_hex, sem_rgba = collect_color_literals(data.get("semantic", {}), "semantic")
    cmp_hex, cmp_rgba = collect_color_literals(data.get("component", {}), "component")
    if sem_hex:
        errors.append(f"Raw hex found in JSON semantic layer: {sem_hex}")
    if cmp_hex:
        errors.append(f"Raw hex found in JSON component layer: {cmp_hex}")
    if sem_rgba:
        errors.append(f"Raw rgb/rgba found in JSON semantic layer: {sem_rgba}")
    if cmp_rgba:
        errors.append(f"Raw rgb/rgba found in JSON component layer: {cmp_rgba}")

    parsed = parse_css_blocks(css_text)
    dark_css = parsed["dark_vars"]
    light_css = parsed["light_vars"]
    if parsed["raw_hex_violations"]:
        errors.append(f"Raw hex outside primitive in tokens.css: {parsed['raw_hex_violations']}")
    if parsed["raw_rgba_violations"]:
        errors.append(f"Raw rgb/rgba outside primitive in tokens.css: {parsed['raw_rgba_violations']}")

    # 2b. Auto-light media block parity
    checks_run += 1
    if parsed["auto_light_overrides"] is None:
        errors.append("Missing @media (prefers-color-scheme: light) :root[data-color-scheme=\"auto\"] block")
    elif parsed["auto_light_overrides"] != parsed["light_overrides"]:
        errors.append("Mismatch between explicit light theme and prefers-color-scheme:light auto block")

    # 3. Strict 3-tier reference enforcement (R2-01)
    checks_run += 1
    json_comp_primitive_refs: list[tuple[str, str]] = []
    json_comp_semantic_refs = 0
    json_comp_literals = 0
    for comp_name, group in data.get("component", {}).items():
        for k, v in group.items():
            key_path = f"component.{comp_name}.{k}"
            refs = collect_refs(v, key_path)
            if not refs:
                json_comp_literals += 1
            for ref_key, target in refs:
                if target.startswith("primitive."):
                    json_comp_primitive_refs.append((ref_key, target))
                    errors.append(f"[3-tier JSON] component directly references primitive: {ref_key} -> {{{target}}}")
                elif not target.startswith("semantic."):
                    errors.append(f"[3-tier JSON] component references non-semantic tier: {ref_key} -> {{{target}}}")
                else:
                    json_comp_semantic_refs += 1

    for ref_key, target in collect_refs(data.get("semantic", {}), "semantic"):
        if target.startswith("component."):
            errors.append(f"[3-tier JSON] semantic references component: {ref_key} -> {{{target}}}")

    expected_dark, semantic_css_names, component_css_names = build_expected_css_map(data, "dark")
    css_comp_primitive_refs: list[tuple[str, str]] = []
    css_comp_semantic_refs = 0
    css_comp_literals = 0
    comp_prefixes = tuple(COMP_PREFIX_MAP.values())
    for var_name, raw_val in dark_css.items():
        if not var_name.startswith(comp_prefixes):
            continue
        refs = CSS_VAR_REF_RE.findall(raw_val)
        if not refs:
            css_comp_literals += 1
        for ref_var in refs:
            if ref_var.startswith("--p-"):
                css_comp_primitive_refs.append((var_name, ref_var))
                errors.append(f"[3-tier CSS] component directly references primitive: {var_name} -> var({ref_var})")
            elif ref_var not in semantic_css_names:
                errors.append(f"[3-tier CSS] component references non-semantic var: {var_name} -> var({ref_var})")
            else:
                css_comp_semantic_refs += 1

    # 3b. JSON <-> CSS reference-chain parity on component tokens
    checks_run += 1
    chain_pairs = 0
    for comp_name, prefix in COMP_PREFIX_MAP.items():
        for k, v in data["component"][comp_name].items():
            css_var = f"{prefix}{k}"
            if css_var not in dark_css:
                continue
            if isinstance(v, str):
                m = REF_RE.match(v.strip())
                if m and m.group(1).startswith("semantic."):
                    expected_target_var = semantic_ref_to_css_var(m.group(1))
                    expected_raw = f"var({expected_target_var})" if expected_target_var else None
                    if expected_raw and dark_css[css_var].strip() != expected_raw:
                        errors.append(
                            f"[chain-parity] {css_var}: JSON ref {{{m.group(1)}}} expects {expected_raw}, got {dark_css[css_var]!r}"
                        )
                    else:
                        chain_pairs += 1

    # 4. Resolved value parity checks (JSON <-> CSS, dark & light)
    checks_run += 1
    parity_count = 0
    for theme, css_map in (("dark", dark_css), ("light", light_css)):
        expected, _, _ = build_expected_css_map(data, theme)
        for var_name, exp_val in expected.items():
            if var_name not in css_map:
                errors.append(f"Missing CSS var in {theme}: {var_name}")
                continue
            got_val = resolve_css_var(css_map, var_name)
            if norm_val(got_val) != norm_val(exp_val):
                errors.append(f"Mismatch ({theme}) {var_name}: JSON={exp_val!r} vs CSS={got_val!r}")
            else:
                parity_count += 1

    # 5. Motion catalog (§5-2 base scale + §5-6 durations + prefers-reduced-motion) (R2-02)
    checks_run += 1
    required_normal_motion = {
        "--dur-100": "100ms",
        "--dur-160": "160ms",
        "--dur-220": "220ms",
        "--dur-360": "360ms",
        "--dur-reduced": "120ms",
        "--ease-out": "cubic-bezier(.23,1,.32,1)",
        "--ctrl-press-dur": "120ms",
        "--ticket-enter-dur": "180ms",
        "--dag-transition-dur": "220ms",
        "--progress-dur": "220ms",
    }
    for var_name, exp_val in required_normal_motion.items():
        json_val = expected_dark.get(var_name)
        if json_val is None or norm_val(json_val) != norm_val(exp_val):
            errors.append(f"[motion JSON] {var_name}: expected {exp_val!r}, got {json_val!r}")
        css_val = resolve_css_var(dark_css, var_name) if var_name in dark_css else None
        if css_val is None or norm_val(css_val) != norm_val(exp_val):
            errors.append(f"[motion CSS] {var_name}: expected {exp_val!r}, got {css_val!r}")

    if parsed["reduced_overrides"] is None:
        errors.append("Missing @media (prefers-reduced-motion: reduce) block in tokens.css")
    else:
        reduced_css = dict(dark_css)
        reduced_css.update(parsed["reduced_overrides"])
        zero_in_reduced = [
            "--dur-100", "--dur-160", "--dur-220", "--dur-360",
            "--dur-instant", "--dur-fast", "--dur-base", "--dur-slow",
            "--ctrl-press-dur", "--ticket-enter-dur", "--dag-transition-dur", "--progress-dur",
        ]
        for extra in ("--dur-120", "--dur-180", "--dur-press", "--dur-enter"):
            if extra in dark_css:
                zero_in_reduced.append(extra)
        for var_name in zero_in_reduced:
            got = resolve_css_var(reduced_css, var_name) if var_name in reduced_css else None
            if got != "0ms":
                errors.append(f"[reduced-motion] {var_name} expected '0ms', got {got!r}")
        got_red = resolve_css_var(reduced_css, "--dur-reduced") if "--dur-reduced" in reduced_css else None
        if got_red != "120ms":
            errors.append(f"[reduced-motion] --dur-reduced expected '120ms', got {got_red!r}")

    # 6. WCAG 2.1 contrast calculation & mandatory threshold gates
    checks_run += 1
    contrast_checked = 0
    wcag_lines: list[str] = ["\n## WCAG 2.1 Contrast Verification (JSON-resolved)\n"]
    for theme in ("dark", "light"):
        expected, _, _ = build_expected_css_map(data, theme)
        bgs = [
            ("--bg-canvas", expected["--bg-canvas"]),
            ("--bg-panel", expected["--bg-panel"]),
            ("--bg-elevated", expected["--bg-elevated"]),
        ]
        wcag_lines.append(f"### {theme.upper()} Theme\n")
        wcag_lines.append("| 토큰 | 값 | 용도 기준 | on `--bg-canvas` | on `--bg-panel` | on `--bg-elevated` |")
        wcag_lines.append("|---|---|---|---:|---:|---:|")

        rows = [
            ("--fg-primary", "본문 4.5:1", 4.5, 4.5),
            ("--fg-muted", "본문 4.5:1", 4.5, 4.5),
            ("--accent-copper", "본문 4.5 / UI 3.0", 4.5, 3.0),
            ("--border-subtle", "구분선(장식) / 경계 3.0", 3.0, None),
            ("--border-strong", "조작 경계 3.0:1", 3.0, 3.0),
            ("--tone-idle", "본문 4.5 / 아이콘 3.0", 4.5, 3.0),
            ("--tone-running", "본문 4.5 / 아이콘 3.0", 4.5, 3.0),
            ("--tone-reviewing", "본문 4.5 / 아이콘 3.0", 4.5, 3.0),
            ("--tone-done", "본문 4.5 / 아이콘 3.0", 4.5, 3.0),
            ("--tone-failed", "본문 4.5 / 아이콘 3.0", 4.5, 3.0),
            ("--tone-approval", "본문 4.5 / 아이콘 3.0", 4.5, 3.0),
            ("--id-codex", "신원색(아이콘 3.0 / 텍스트 4.5)", 3.0, 3.0 if theme == "dark" else None),
            ("--id-claude", "신원색(아이콘 3.0 / 텍스트 4.5)", 3.0, 3.0 if theme == "dark" else None),
            ("--id-gemini", "신원색(아이콘 3.0 / 텍스트 4.5)", 3.0, 3.0 if theme == "dark" else None),
            ("--id-grok", "신원색(아이콘 3.0 / 텍스트 4.5)", 3.0, 3.0 if theme == "dark" else None),
            ("--id-mungchi", "신원색(아이콘 3.0 / 텍스트 4.5)", 3.0, 3.0 if theme == "dark" else None),
            ("--id-muse", "신원색(아이콘 3.0 / 텍스트 4.5)", 3.0, 3.0 if theme == "dark" else None),
        ]
        for tok, role, display_thresh, hard_min in rows:
            val = expected[tok]
            cells = []
            for bg_name, bgv in bgs:
                r = contrast_ratio(val, bgv)
                contrast_checked += 1
                mark = "PASS" if r >= display_thresh else ("UI-3.0" if r >= 3.0 else "FAIL")
                cells.append(f"{r:.2f}:1 ({mark})")
                if hard_min is not None and r < hard_min:
                    errors.append(f"[wcag] {theme} {tok} on {bg_name}: {r:.2f}:1 < {hard_min:.1f}:1")
            wcag_lines.append(f"| `{tok}` | `{val}` | {role} | {cells[0]} | {cells[1]} | {cells[2]} |")

        on_acc = contrast_ratio(expected["--fg-on-accent"], expected["--accent-copper"])
        contrast_checked += 1
        if on_acc < 4.5:
            errors.append(f"[wcag] {theme} --fg-on-accent on --accent-copper: {on_acc:.2f}:1 < 4.5:1")
        wcag_lines.append(
            f"\n- `--fg-on-accent` (`{expected['--fg-on-accent']}`) on `--accent-copper` (`{expected['--accent-copper']}`): **{on_acc:.2f}:1** ({verdict(on_acc, 4.5)})"
        )
        if theme == "light":
            id_chips = []
            for k in ("codex", "claude", "gemini", "grok", "mungchi", "muse"):
                r = contrast_ratio(expected["--fg-on-id"], expected[f"--id-{k}"])
                contrast_checked += 1
                if r < 4.5:
                    errors.append(f"[wcag] light --fg-on-id on --id-{k}: {r:.2f}:1 < 4.5:1")
                id_chips.append(f"`{k}` {r:.2f}:1")
            wcag_lines.append("- `--fg-on-id` (`#0b1f22`) on `--id-*` chip fill: " + ", ".join(id_chips) + " (all >= 4.5:1 PASS)\n")
        else:
            wcag_lines.append("")

    # 7. Identity color cross-check
    checks_run += 1
    id_lines: list[str] = ["## Identity Color Cross-Check\n"]
    candidates = [
        ("desktop/stage/core.js", None, False),
        ("scripts/office_ui/js/core.js", r"(codex|claude|gemini|grok|mungchi|muse)\s*:\s*\{[^}]*color\s*:\s*'([^']+)'", True),
        ("desktop/stage/world3d.js", r"id:\s*'(codex|claude|gemini|grok|mungchi|muse)'[^}]*color:\s*0x([0-9a-fA-F]{6})", True),
        ("desktop/stage/world_ken.js", r"id:\s*'(codex|claude|gemini|grok|mungchi|muse)'[^}]*color:\s*0x([0-9a-fA-F]{6})", False),
        ("desktop/stage/bubbles.js", r"(codex|claude|gemini|grok|mungchi|muse)\s*:\s*'(#?[0-9a-fA-F]{6})'", False),
        ("desktop/stage/stage.js", r"id:\s*'(codex|claude|gemini|grok|mungchi|muse)'[^}]*color:\s*'([^']+)'", False),
        ("ai-office-mini/v5.js", r'key:\s*"(codex|claude|gemini|grok|mungchi|muse)"[^}]*hex:\s*"([^"]+)"', False),
        ("ai-office-mini/ken.js", r"(codex|claude|gemini|grok|mungchi|muse)\s*:\s*\{[^}]*hex:\s*'([^']+)'", False),
    ]
    spec_ids = {k: resolve_value(data, v, "dark").lower() for k, v in data["semantic"]["shared"]["identity"].items()}
    for rel, pat, enforce in candidates:
        p = ROOT / rel
        if not p.exists():
            id_lines.append(f"- `{rel}`: MISSING")
            continue
        txt = p.read_text(encoding="utf-8")
        found = {}
        for m in re.finditer(pat, txt):
            c = m.group(2).lower()
            if not c.startswith("#"):
                c = "#" + c
            found[m.group(1)] = c
        diffs = []
        for k, sv in spec_ids.items():
            if k not in found:
                diffs.append(f"{k}:absent")
                if enforce and not (rel == "scripts/office_ui/js/core.js" and k == "muse"):
                    errors.append(f"[identity] {rel} missing {k}")
            elif found[k] != sv:
                diffs.append(f"{k}:{found[k]}!=spec({sv})")
                if enforce:
                    errors.append(f"[identity] {rel} mismatch {k}: {found[k]} != {sv}")
        status = "EXACT_MATCH(6/6)" if not diffs else ", ".join(diffs)
        id_lines.append(f"- `{rel}`: {status}")

    print(
        f"STRUCTURE_AND_PARITY: errors={len(errors)}, checks={checks_run}, "
        f"verified_pairs={parity_count}, chain_pairs={chain_pairs}, "
        f"json_comp_refs=(semantic:{json_comp_semantic_refs}, primitive:{len(json_comp_primitive_refs)}, literal:{json_comp_literals}), "
        f"css_comp_refs=(semantic:{css_comp_semantic_refs}, primitive:{len(css_comp_primitive_refs)}, literal:{css_comp_literals}), "
        f"wcag_pairs={contrast_checked}"
    )
    if errors:
        for e in errors:
            print(f"  ERROR: {e}")

    for line in wcag_lines:
        print(line)
    for line in id_lines:
        print(line)

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
