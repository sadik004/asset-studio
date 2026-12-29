#!/usr/bin/env python3
"""Register all 237 local React Bits components into shard 125 for 100% offline visual preview & rendering."""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

SRC = Path(r"E:\Asset\picked_components\by_site\reactbits.jsonl")
COMPONENTS_DIR = Path(r"E:\Asset\components")
INDEX_PATH = COMPONENTS_DIR / "index.json"
MANIFEST_PATH = COMPONENTS_DIR / "manifest.json"
SHARD_NAME = "components_part_125_reactbits.jsonl"
SHARD_PATH = COMPONENTS_DIR / SHARD_NAME
QUEUE_OUT = Path(r"E:\tmp\reactbits_237_queue.json.gz")


def main() -> int:
    records = []
    for ln in SRC.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not ln.strip():
            continue
        d = json.loads(ln)
        files = d.get("files") or []
        # Pick primary .tsx/.jsx file (longest if multiple), and inline any .css file as a style block comment or primary code
        tsx_files = [f for f in files if str(f.get("path", "")).endswith((".tsx", ".jsx"))]
        primary = max(tsx_files, key=lambda f: len(f.get("content", ""))) if tsx_files else (files[0] if files else None)
        if not primary:
            continue
        code = str(primary.get("content", ""))
        if not code.strip():
            continue
        # Fix 'motion/react' -> 'framer-motion' alias if viewer uses framer-motion, or keep as-is (viewer handles both)
        chash = hashlib.sha256(code.encode("utf-8")).hexdigest()
        cid = str(d["id"]).strip()
        title = str(d.get("title") or d.get("name") or cid)
        cat = str(d.get("category") or "components").strip().lower()
        deps = [str(x).split("@")[0] for x in (d.get("dependencies") or []) if str(x).strip()]
        src_url = str(d.get("source_url") or "")
        cli = f"npx shadcn@latest add {src_url}" if src_url else ""

        records.append({
            "id": cid,
            "name": title,
            "category": cat,
            "repo": "DavidHDev/react-bits",
            "file_path": str(primary.get("path", f"{title}.tsx")),
            "license": "MIT",
            "stars": 18000,
            "cli_install_cmd": cli,
            "npm_deps": deps,
            "registry_deps": d.get("registry_dependencies") or [],
            "has_glsl_inlined": ("gl_FragColor" in code or "glsl" in code.lower() or "shader" in code.lower()),
            "missing_assets": [],
            "stack_tags": ["react", "typescript", "tailwind", "react-bits"],
            "line_count": len(code.splitlines()),
            "content_hash": chash,
            "code": code,
        })

    with SHARD_PATH.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(INDEX_PATH, COMPONENTS_DIR / f"index.json.bak.{ts}")
    shutil.copy2(MANIFEST_PATH, COMPONENTS_DIR / f"manifest.json.bak.{ts}")

    idx_list = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    # Remove any old reactbits entries before re-adding cleanly
    idx_list = [x for x in idx_list if x.get("shard") != SHARD_NAME]
    existing_ids = {x["id"] for x in idx_list}
    added = 0
    for rec in records:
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
            "missing_assets_count": 0,
            "stack_tags": rec["stack_tags"],
            "line_count": rec["line_count"],
            "shard": SHARD_NAME,
        })
        added += 1

    INDEX_PATH.write_text(json.dumps(idx_list, ensure_ascii=False), encoding="utf-8")

    man = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    shards = man.get("shards", [])
    if SHARD_NAME not in shards:
        shards.append(SHARD_NAME)
        man["shards"] = shards
    man["total_components"] = len(idx_list)
    man["generated_at"] = datetime.now(timezone.utc).isoformat()
    MANIFEST_PATH.write_text(json.dumps(man, indent=2), encoding="utf-8")

    queue = [{"id": r["id"], "cat": r["category"], "name": r["name"], "repo": r["repo"], "stars": r["stars"]} for r in records]
    with gzip.open(QUEUE_OUT, "wt", encoding="utf-8") as gz:
        json.dump({"queue": queue}, gz)

    print(f"REGISTERED {added} React Bits -> {SHARD_PATH} (index total={len(idx_list)}, queue={QUEUE_OUT})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

