"""Deterministic component-level re-tagger & quality scorer for E:\\tmp\\repo_verify.db.

Fixes two audit findings without re-fetching tarballs:
1. Replaces loose substring category matching (which over-tagged `navbar`) with
   strict word-boundary priority on `name`/`file_path` first, then component code.
2. Replaces repo-level stack tag leakage (e.g., `framer-motion` on static components)
   with true component-level import/usage tags (`react`, `typescript`, `tailwind`,
   `shadcn`, `radix`, `framer-motion`, `gsap`, `r3f`, `three`, `glsl`, `spline`).
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import DB_PATH
from exporter import export_all

# Gemini-approved strict word-boundary priority order on (name + file_path) FIRST:
# shader -> 3d -> hero -> pricing -> bento -> dashboard -> table -> modal -> form -> navbar -> motion -> primitive -> block
PATH_CATEGORY_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("shader", re.compile(r"\b(?:shader|glsl|frag|vert|raymarch|noise[-_]?bg|aurora|mesh[-_]?gradient)\b", re.I)),
    ("3d", re.compile(r"\b(?:3d|three|r3f|canvas|globe|scene|orbit|gltf|spline|webgl|sphere|torus|particles?)\b", re.I)),
    ("hero", re.compile(r"\b(?:hero|banner|jumbotron|landing|cta|call[-_]?to[-_]?action)\b", re.I)),
    ("pricing", re.compile(r"\b(?:pricing|price|plan|tier|billing|subscription|checkout)\b", re.I)),
    ("bento", re.compile(r"\b(?:bento|masonry|feature[-_]?grid|metrics[-_]?grid)\b", re.I)),
    ("dashboard", re.compile(r"\b(?:dashboard|analytics|chart|graph|metric|kpi|stats?|overview|demographics|traffic)\b", re.I)),
    ("table", re.compile(r"\b(?:table|data[-_]?grid|datatable|column|pagination)\b", re.I)),
    ("modal", re.compile(r"\b(?:modal|dialog|drawer|sheet|popover|alert[-_]?dialog|tooltip|command)\b", re.I)),
    ("form", re.compile(r"\b(?:form|input|select|checkbox|radio|switch|slider|textarea|date[-_]?picker|login|signup|auth|otp)\b", re.I)),
    ("navbar", re.compile(r"\b(?:navbar|topbar|sidebar|menubar|breadcrumb|navigation\s+menu|site\s+header|mega\s+menu)\b", re.I)),
    ("motion", re.compile(r"\b(?:motion|marquee|spotlight|parallax|reveal|scroll|transition|ripple|sparkles?|meteors?|beam|shimmer|dock|accordion|carousel|tabs?)\b", re.I)),
    ("primitive", re.compile(r"\b(?:button|badge|avatar|card|chip|tag|alert|toast|skeleton|progress|separator|divider|spinner|loader|icon|label)\b", re.I)),
]

# Fallback code-level category signals when path/name is generic
CODE_CATEGORY_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("shader", re.compile(r"\b(?:gl_FragColor|ShaderMaterial|shaderMaterial|onBeforeCompile)\b")),
    ("3d", re.compile(r"@react-three/|from\s+['\"]three['\"]|<Canvas\b|OrbitControls|useFrame\(")),
    ("table", re.compile(r"@tanstack/react-table|<table\b|<thead\b")),
    ("modal", re.compile(r"DialogContent|SheetContent|DrawerContent|AlertDialogContent")),
    ("form", re.compile(r"react-hook-form|zodResolver|<form\b|FormField")),
    ("motion", re.compile(r"\b(?:AnimatePresence|useScroll|useTransform|useSpring|ScrollTrigger|gsap\.timeline)\b")),
]

# Component-level stack detectors (strictly checked against component's OWN code!)
STACK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("react", re.compile(r"from\s+['\"]react['\"]|['\"]use client['\"]|className=|<[A-Z][A-Za-z0-9]*")),
    ("typescript", re.compile(r"\b(?:interface|type)\s+\w+|:\s*(?:string|number|boolean|React\.|FC<|JSX\.Element)")),
    ("tailwind", re.compile(r"className\s*=|\b(?:cn|cva|twMerge)\(")),
    ("shadcn", re.compile(r"@/components/ui/|class-variance-authority|from\s+['\"]@/lib/utils['\"]")),
    ("radix", re.compile(r"@radix-ui/|from\s+['\"]radix-ui['\"]")),
    ("framer-motion", re.compile(r"from\s+['\"](?:framer-motion|motion/react|motion)['\"]")),
    ("gsap", re.compile(r"from\s+['\"]gsap['\"]|ScrollTrigger|gsap\.to\(")),
    ("r3f", re.compile(r"@react-three/(?:fiber|drei|postprocessing)")),
    ("three", re.compile(r"from\s+['\"]three['\"]|THREE\.")),
    ("glsl", re.compile(r"\b(?:gl_FragColor|gl_Position|ShaderMaterial|shaderMaterial|uniform\s+float|vec[234])\b")),
    ("spline", re.compile(r"@splinetool/|\.splinecode")),
]

_MOTION_PRO_RE = re.compile(r"\b(?:useScroll|useTransform|useSpring|AnimatePresence|gsap\.timeline|ScrollTrigger|requestAnimationFrame|layoutId)\b")
_3D_PRO_RE = re.compile(r"\b(?:useFrame|ShaderMaterial|shaderMaterial|Canvas|OrbitControls|EffectComposer|gl_FragColor|Environment|InstancedMesh)\b")
_TW_PRO_RE = re.compile(r"\b(?:backdrop-blur|bg-gradient|bg-linear|animate-|group-hover:|data-\[state=|hover:scale-|ring-1)\b")


def classify_component(name: str, file_path: str, code: str) -> tuple[str, list[str]]:
    # Split camelCase/kebab/snake/slash tokens for clean word-boundary matching
    path_tokens = re.sub(r"([a-z])([A-Z])", r"\1 \2", f"{name} {file_path}")
    path_tokens = re.sub(r"[/_\-.]", " ", path_tokens)

    category = "block"
    for cat, pat in PATH_CATEGORY_RULES:
        if pat.search(path_tokens):
            category = cat
            break
    else:
        for cat, pat in CODE_CATEGORY_RULES:
            if pat.search(code):
                category = cat
                break

    tags: list[str] = []
    for tag, pat in STACK_PATTERNS:
        if pat.search(code):
            tags.append(tag)

    # Add quality tier tag without changing DB schema
    score = 0
    if _3D_PRO_RE.search(code):
        score += 4
    if _MOTION_PRO_RE.search(code):
        score += 3
    tw_hits = len(_TW_PRO_RE.findall(code))
    score += min(3, tw_hits)
    if "shadcn" in tags or "radix" in tags:
        score += 1
    if score >= 6:
        tags.append("tier:pro")
    elif score >= 3:
        tags.append("tier:plus")

    return category, tags


def main() -> int:
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT content_hash, name, file_path, code FROM components").fetchall()
    updates: list[tuple[str, str, str]] = []
    cat_counts: Counter[str] = Counter()
    tag_counts: Counter[str] = Counter()

    for r in rows:
        cat, tags = classify_component(r["name"], r["file_path"], r["code"])
        cat_counts[cat] += 1
        for t in tags:
            tag_counts[t] += 1
        updates.append((cat, json.dumps(tags), r["content_hash"]))

    with conn:
        conn.executemany(
            "UPDATE components SET category = ?, stack_tags_json = ? WHERE content_hash = ?",
            updates,
        )
    conn.close()

    summary = export_all(DB_PATH)
    print(f"RETAGGED={len(updates)}")
    print(f"CATEGORIES={dict(cat_counts.most_common())}")
    print(f"STACK_TAGS={dict(tag_counts.most_common())}")
    print(f"EXPORTED_TOTAL_COMPS={summary['total_unique_components']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
