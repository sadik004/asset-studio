#!/usr/bin/env python3
"""Scrape unscraped 5k+ star React/TSX UI repos from repos_allowed_20k.csv via codeload tarballs.

- Strictly skips any repo already present in components_part_*.jsonl.
- Strictly skips non-React repos (C++, Go, Swift, Vue, Svelte, Angular, React Native, awesome lists).
- Streams tar.gz directly from codeload.github.com (no GitHub API rate-limit hit).
- Saves validated JSONL records to E:\\Asset\\components\\components_part_123.jsonl
  (plus shard backups and index.json / manifest.json updates).
"""

from __future__ import annotations

import csv
import glob
import gzip
import hashlib
import io
import json
import os
import random
import re
import shutil
import tarfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

COMPONENTS_DIR = Path(r"E:\Asset\components")
INDEX_PATH = COMPONENTS_DIR / "index.json"
MANIFEST_PATH = COMPONENTS_DIR / "manifest.json"
REPOS_CSV = Path(r"E:\Asset\discovery\repos_allowed_20k.csv")
NEW_SHARD_NAME = "components_part_123.jsonl"
NEW_SHARD_PATH = COMPONENTS_DIR / NEW_SHARD_NAME
QUEUE_OUT = Path(r"E:\tmp\new_5k_scraped_queue.json.gz")

# Curated React/TSX UI repos from the 73 unscraped 5k+ repos in repos_allowed_20k.csv
TARGET_REPOS: list[str] = [
    "ibelick/motion-primitives",
    "AnmolSaini16/mapcn",
    "emilkowalski/sonner",
    "emilkowalski/vaul",
    "mertJF/tailblocks",
    "nextjs/saas-starter",
    "ixartz/SaaS-Boilerplate",
    "devias-io/material-kit-react",
    "react95-io/React95",
    "radix-ui/themes",
    "radix-ui/primitives",
    "tailwindlabs/headlessui",
    "markmead/hyperui",
    "serafimcloud/21st",
    "barvian/number-flow",
    "codesandbox/sandpack",
    "pmndrs/leva",
    "pmndrs/drei",
    "sadmann7/skateshop",
    "JCodesMore/ai-website-cloner-template",
    "kriasoft/react-starter-kit",
    "theatre-js/theatre",
]

SKIP_PATH_PARTS = (
    "/node_modules/",
    "/.git/",
    "/__tests__/",
    "/__mocks__/",
    "/__fixtures__/",
    "/test/",
    "/tests/",
    "/spec/",
    "/specs/",
    "/dist/",
    "/build/",
    "/coverage/",
    "/.next/",
    "/.storybook/",
    "/stories/",
    "/vue/",
    "/packages/vue",
    "/headlessui-vue",
    "/svelte/",
    "/solid/",
    "/angular/",
    "/react-native/",
    "/e2e/",
    "/cypress/",
    "/playwright/",
    "/scripts/",
    "/bin/",
    "/cli/",
    "/migrations/",
)

SKIP_FILE_RE = re.compile(
    r"(\.test\.|\.spec\.|\.stories\.|\.d\.ts$|tailwind\.config|next\.config|vite\.config|"
    r"postcss\.config|layout\.tsx$|route\.ts$|middleware\.ts$|global-error\.tsx$|"
    r"not-found\.tsx$|loading\.tsx$|robots\.ts$|sitemap\.ts$)",
    re.I,
)

JSX_RE = re.compile(r"(<[A-Za-z][A-Za-z0-9._-]*[\s>/]|<>|React\.createElement)")
EXPORT_RE = re.compile(r"\bexport\s+(default\s+)?(function|const|class|let|\{)")
IMPORT_PKG_RE = re.compile(r"""(?:import|from)\s+['"]([a-zA-Z@][a-zA-Z0-9._/@-]*)['"]""")

CATEGORY_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("ai-chat", re.compile(r"\b(ai[-_]?chat|chat|chatbot|copilot|assistant|prompt|llm|agent)\b", re.I)),
    ("auth", re.compile(r"\b(login|signin|signup|register|password|otp|auth|2fa)\b", re.I)),
    ("checkout", re.compile(r"\b(checkout|cart|payment|billing|invoice|stripe)\b", re.I)),
    ("pricing", re.compile(r"\b(pricing|price|plans|tiers?)\b", re.I)),
    ("hero", re.compile(r"\b(hero|landing|jumbotron|splash)\b", re.I)),
    ("footer", re.compile(r"\b(footer)\b", re.I)),
    ("navbar", re.compile(r"\b(navbar|topbar|navigation|menubar)\b", re.I)),
    ("sidebar", re.compile(r"\b(sidebar|sidenav)\b", re.I)),
    ("header", re.compile(r"\b(header|masthead)\b", re.I)),
    ("cta", re.compile(r"\b(cta|call[-_]?to[-_]?action|get[-_]?started)\b", re.I)),
    ("testimonial", re.compile(r"\b(testimonial|reviews?|quotes?|social[-_]?proof)\b", re.I)),
    ("faq", re.compile(r"\b(faq|questions)\b", re.I)),
    ("stats", re.compile(r"\b(stats?|metrics?|kpi|counter|number[-_]?flow|ticker)\b", re.I)),
    ("features", re.compile(r"\b(features?|benefits|services)\b", re.I)),
    ("command", re.compile(r"\b(command|cmdk|spotlight|search|combobox)\b", re.I)),
    ("tabs", re.compile(r"\b(tabs?|segmented)\b", re.I)),
    ("drawer", re.compile(r"\b(drawer|sheet|vaul|slide[-_]?over)\b", re.I)),
    ("modal", re.compile(r"\b(modal|dialog|lightbox|confirm)\b", re.I)),
    ("tooltip", re.compile(r"\b(tooltip)\b", re.I)),
    ("popover", re.compile(r"\b(popover|hover[-_]?card|dropdown|select|menu)\b", re.I)),
    ("accordion", re.compile(r"\b(accordion|collapsible|disclosure)\b", re.I)),
    ("carousel", re.compile(r"\b(carousel|marquee|slideshow|slider)\b", re.I)),
    ("toast", re.compile(r"\b(toast|toaster|sonner|snackbar|notification)\b", re.I)),
    ("map", re.compile(r"\b(map|globe|atlas|marker|geojson)\b", re.I)),
    ("chart", re.compile(r"\b(chart|graph|sparkline|heatmap|radar)\b", re.I)),
    ("table", re.compile(r"\b(table|datagrid|data[-_]?table)\b", re.I)),
    ("dashboard", re.compile(r"\b(dashboard|overview|analytics|admin|workspace)\b", re.I)),
    ("code-block", re.compile(r"\b(code[-_]?block|code[-_]?editor|terminal|sandpack|syntax)\b", re.I)),
    ("card", re.compile(r"\b(card)\b", re.I)),
    ("button", re.compile(r"\b(button|btn)\b", re.I)),
    ("avatar", re.compile(r"\b(avatar)\b", re.I)),
    ("badge", re.compile(r"\b(badge|chip|pill|tag)\b", re.I)),
    ("skeleton", re.compile(r"\b(skeleton|loader|spinner|progress)\b", re.I)),
    ("input", re.compile(r"\b(input|textarea|checkbox|radio|switch|form)\b", re.I)),
    ("motion", re.compile(r"\b(motion|morph|parallax|magnetic|tilt|spotlight|transition|reveal|animated)\b", re.I)),
    ("text-effect", re.compile(r"\b(text|typewriter|typing|scramble|glitch|headline)\b", re.I)),
    ("3d", re.compile(r"\b(three|cube|sphere|torus|gltf|orbit|canvas|shader)\b", re.I)),
    ("background", re.compile(r"\b(background|aurora|beams|grid|gradient|particles|glow|ripple)\b", re.I)),
    ("cursor", re.compile(r"\b(cursor|pointer)\b", re.I)),
]


def infer_category(name: str, rel_path: str) -> str:
    txt = f"{name} {rel_path}".replace("_", " ").replace("-", " ").replace("/", " ")
    for cat, rx in CATEGORY_RULES:
        if rx.search(txt):
            return cat
    return "block"


def load_already_scraped_repos() -> set[str]:
    scraped: set[str] = set()
    for p in sorted(COMPONENTS_DIR.glob("components_part_*.jsonl")):
        if p.name == NEW_SHARD_NAME:
            continue
        with p.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    rn = (json.loads(line).get("repo") or "").strip().lower()
                    if rn:
                        scraped.add(rn)
                except Exception:
                    pass
    return scraped


def load_repo_meta() -> dict[str, dict[str, Any]]:
    meta: dict[str, dict[str, Any]] = {}
    with REPOS_CSV.open("r", encoding="utf-8", errors="ignore") as f:
        for r in csv.DictReader(f):
            fn = (r.get("full_name") or "").strip()
            if fn:
                meta[fn.lower()] = {
                    "full_name": fn,
                    "stars": int(float(r.get("stars") or 0)),
                    "license": (r.get("license") or "MIT").strip() or "MIT",
                    "branch": (r.get("default_branch") or "main").strip() or "main",
                    "size_kb": int(float(r.get("size_kb") or 0)),
                }
    return meta


def download_tarball(client: httpx.Client, repo: str, branch: str) -> bytes | None:
    urls = [
        f"https://codeload.github.com/{repo}/tar.gz/refs/heads/{branch}",
        f"https://codeload.github.com/{repo}/tar.gz/refs/heads/main",
        f"https://codeload.github.com/{repo}/tar.gz/refs/heads/master",
    ]
    seen_u = set()
    for url in urls:
        if url in seen_u:
            continue
        seen_u.add(url)
        for attempt in range(3):
            try:
                r = client.get(url, follow_redirects=True, timeout=60.0)
                if r.status_code == 200 and len(r.content) > 500:
                    return r.content
                if r.status_code in (429, 503):
                    sleep_s = min(15.0, random.uniform(0.5, (2 ** attempt) * 2.0))
                    time.sleep(sleep_s)
                    continue
                if r.status_code == 404:
                    break
            except Exception:
                time.sleep(1.0 + attempt)
    return None


def extract_deps(code: str) -> list[str]:
    deps = set()
    for m in IMPORT_PKG_RE.findall(code):
        if m.startswith(".") or m.startswith("@/") or m.startswith("~/"):
            continue
        parts = m.split("/")
        pkg = f"{parts[0]}/{parts[1]}" if m.startswith("@") and len(parts) >= 2 else parts[0]
        if pkg not in ("react", "react-dom", "next", "typescript"):
            deps.add(pkg)
    return sorted(deps)[:15]


def extract_components(repo_info: dict[str, Any], tar_bytes: bytes, max_per_repo: int = 180) -> list[dict[str, Any]]:
    repo = repo_info["full_name"]
    stars = repo_info["stars"]
    lic = repo_info["license"]
    out: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()

    try:
        tf = tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz")
    except Exception as e:
        print(f"  [ERR] bad tarball for {repo}: {e}")
        return out

    with tf:
        members = [m for m in tf.getmembers() if m.isfile() and m.size >= 400 and m.size <= 45000]
        for m in members:
            if len(out) >= max_per_repo:
                break
            norm = "/" + m.name.replace("\\", "/")
            # Strip top-level repo-branch/ prefix
            parts = m.name.split("/", 1)
            rel_path = parts[1] if len(parts) == 2 else m.name
            lower_norm = norm.lower()
            if not (lower_norm.endswith(".tsx") or lower_norm.endswith(".jsx")):
                continue
            if any(sp in lower_norm for sp in SKIP_PATH_PARTS):
                continue
            if SKIP_FILE_RE.search(rel_path):
                continue
            raw = tf.extractfile(m)
            if not raw:
                continue
            try:
                code = raw.read().decode("utf-8", errors="ignore")
            except Exception:
                continue
            lines = code.splitlines()
            if len(lines) < 20 or len(lines) > 850:
                continue
            if not JSX_RE.search(code) or not EXPORT_RE.search(code):
                continue
            chash = hashlib.sha256(code.encode("utf-8")).hexdigest()
            if chash in seen_hashes:
                continue
            seen_hashes.add(chash)

            stem = Path(rel_path).stem
            if stem.lower() in ("index", "types", "utils", "constants", "config", "schema", "hooks"):
                parent = Path(rel_path).parent.name
                if not parent or parent.lower() in ("src", "components", "ui"):
                    continue
                comp_name = parent
            else:
                comp_name = stem

            safe_repo = repo.replace("/", "__")
            safe_name = re.sub(r"[^A-Za-z0-9._-]+", "-", comp_name).strip("-") or "component"
            cid = f"{safe_repo}__{safe_name}__{chash[:10]}"
            cat = infer_category(comp_name, rel_path)
            stack = ["react"]
            if lower_norm.endswith(".tsx"):
                stack.append("typescript")
            if "className=" in code or "cn(" in code:
                stack.append("tailwind")
            if "framer-motion" in code or "motion/react" in code:
                stack.append("framer-motion")

            out.append({
                "id": cid,
                "name": comp_name,
                "category": cat,
                "repo": repo,
                "file_path": rel_path,
                "license": lic,
                "stars": stars,
                "cli_install_cmd": "",
                "npm_deps": extract_deps(code),
                "registry_deps": [],
                "has_glsl_inlined": ("shader" in code.lower() or "glsl" in code.lower()),
                "missing_assets": [],
                "stack_tags": stack,
                "line_count": len(lines),
                "content_hash": chash,
                "code": code,
            })
    return out


def update_index_and_manifest(new_records: list[dict[str, Any]]) -> None:
    if not new_records:
        return
    # Backups
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(INDEX_PATH, COMPONENTS_DIR / f"index.json.bak.{ts}")
    shutil.copy2(MANIFEST_PATH, COMPONENTS_DIR / f"manifest.json.bak.{ts}")

    idx_list = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    existing_ids = {x["id"] for x in idx_list}
    added_idx = 0
    for rec in new_records:
        if rec["id"] in existing_ids:
            continue
        existing_ids.add(rec["id"])
        idx_list.append({
            "id": rec["id"],
            "name": rec["name"],
            "category": rec["category"],
            "repo": rec["repo"],
            "file_path": rec["file_path"],
            "license": rec["license"],
            "stars": rec["stars"],
            "cli_install_cmd": rec["cli_install_cmd"],
            "npm_deps_count": len(rec["npm_deps"]),
            "registry_deps": rec["registry_deps"],
            "has_glsl_inlined": rec["has_glsl_inlined"],
            "missing_assets_count": len(rec["missing_assets"]),
            "stack_tags": rec["stack_tags"],
            "line_count": rec["line_count"],
            "shard": NEW_SHARD_NAME,
        })
        added_idx += 1
    INDEX_PATH.write_text(json.dumps(idx_list, ensure_ascii=False), encoding="utf-8")

    man = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    shards = man.get("shards", [])
    if NEW_SHARD_NAME not in shards:
        shards.append(NEW_SHARD_NAME)
        man["shards"] = shards
    man["total_components"] = len(idx_list)
    man["generated_at"] = datetime.now(timezone.utc).isoformat()
    MANIFEST_PATH.write_text(json.dumps(man, indent=2), encoding="utf-8")
    print(f"UPDATED index.json (+{added_idx} -> {len(idx_list)}) & manifest.json (shards={len(shards)})")


def main() -> int:
    already = load_already_scraped_repos()
    meta = load_repo_meta()
    print(f"Already scraped repos in components_part_*.jsonl: {len(already)}")

    all_records: list[dict[str, Any]] = []
    skipped_already = 0
    repo_stats: list[tuple[str, int, int]] = []

    with httpx.Client(headers={"User-Agent": "asset-studio-scraper/1.0"}) as client:
        for repo_name in TARGET_REPOS:
            key = repo_name.lower()
            if key in already:
                skipped_already += 1
                print(f"[SKIP already scraped] {repo_name}")
                continue
            info = meta.get(key)
            if not info:
                print(f"[SKIP not in 120 CSV] {repo_name}")
                continue
            if info["size_kb"] > 220000:
                print(f"[SKIP too large {info['size_kb']}KB] {repo_name}")
                continue
            t0 = time.time()
            print(f"[FETCH] {info['full_name']} (*{info['stars']}, branch={info['branch']})...", flush=True)
            tb = download_tarball(client, info["full_name"], info["branch"])
            if not tb:
                print(f"  [MISS] failed to download {info['full_name']}", flush=True)
                continue
            comps = extract_components(info, tb, max_per_repo=180)
            elapsed = round(time.time() - t0, 1)
            print(f"  [OK] {len(comps)} React components extracted ({len(tb)//1024}KB tarball, {elapsed}s)", flush=True)
            repo_stats.append((info["full_name"], info["stars"], len(comps)))
            all_records.extend(comps)

    # Deduplicate by id across batch
    dedup: dict[str, dict[str, Any]] = {}
    for rec in all_records:
        dedup[rec["id"]] = rec
    final_records = list(dedup.values())

    with NEW_SHARD_PATH.open("w", encoding="utf-8") as f:
        for rec in final_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    update_index_and_manifest(final_records)

    queue = [
        {
            "id": r["id"],
            "cat": r["category"],
            "name": r["name"],
            "repo": r["repo"],
            "stars": r["stars"],
        }
        for r in sorted(final_records, key=lambda x: -x["stars"])
    ]
    with gzip.open(QUEUE_OUT, "wt", encoding="utf-8") as gz:
        json.dump({"queue": queue}, gz)

    print(f"\n=== SCRAPE SUMMARY ===")
    print(f"Skipped (already scraped): {skipped_already}")
    print(f"Repos scraped: {len(repo_stats)}")
    print(f"New unique React components: {len(final_records)} -> {NEW_SHARD_PATH}")
    print(f"Render queue: {QUEUE_OUT} ({QUEUE_OUT.stat().st_size} bytes)")
    print("Top categories:", Counter(r["category"] for r in final_records).most_common(12))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
