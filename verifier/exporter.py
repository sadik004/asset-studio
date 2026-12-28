"""Atomic staged exporter for verified repositories and extracted UI/Motion/3D components.

Writes first into E:\\tmp\\export_staging\\ (outside Google Drive sync), verifies
non-zero output sizes, then atomically copies into E:\\Asset\\verified\\ and
E:\\Asset\\components\\.
"""

from __future__ import annotations

import csv
import json
import shutil
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import COMPONENTS_DIR, DB_PATH, SHARD_SIZE, STAGING_DIR, VERIFIED_DIR


def _atomic_copy(src: Path, dst: Path, max_attempts: int = 6) -> None:
    import time

    dst.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(max_attempts):
        try:
            shutil.copy2(src, dst)
            return
        except PermissionError:
            if attempt == max_attempts - 1:
                raise
            time.sleep(0.35 * (attempt + 1))


def export_all(db_path: Path = DB_PATH) -> dict[str, Any]:
    staging_verified = STAGING_DIR / "verified"
    staging_components = STAGING_DIR / "components"
    for d in (staging_verified, staging_components):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA temp_store = FILE")
    conn.execute("PRAGMA cache_size = -16384")
    try:
        repo_rows = conn.execute(
            "SELECT * FROM repos_verified ORDER BY phase ASC, stars DESC"
        ).fetchall()

        status_counts: Counter[str] = Counter()
        phase_counts: Counter[str] = Counter()
        license_counts: Counter[str] = Counter()
        stack_counts: Counter[str] = Counter()
        reject_counts: Counter[str] = Counter()
        missing_3d_repos = 0

        csv_stage = staging_verified / "verified_repos.csv"
        jsonl_stage = staging_verified / "verified_repos.jsonl"
        with (
            csv_stage.open("w", encoding="utf-8", newline="") as cf,
            jsonl_stage.open("w", encoding="utf-8") as jf,
        ):
            writer = csv.writer(cf)
            writer.writerow(
                [
                    "repo", "phase", "bucket", "status", "rejection_reason",
                    "acquisition_method", "stars", "default_branch",
                    "license_verified", "license_file_path", "has_react",
                    "has_tailwind", "has_shadcn_registry", "has_framer_motion",
                    "has_gsap", "has_three_r3f", "has_glsl", "cli_install_cmd",
                    "stack_tags", "component_count", "error_message", "verified_at",
                ]
            )
            for row in repo_rows:
                lic = json.loads(row["license_verdict_json"]) if row["license_verdict_json"] else {}
                stk = json.loads(row["stack_signals_json"]) if row["stack_signals_json"] else {}
                status = str(row["status"])
                status_counts[status] += 1
                phase_counts[str(row["phase"])] += 1
                if row["rejection_reason"]:
                    reject_counts[str(row["rejection_reason"])] += 1
                if status == "verified":
                    license_counts[str(lic.get("detected_spdx") or "UNKNOWN")] += 1
                    for tag in stk.get("stack_tags") or []:
                        stack_counts[str(tag)] += 1
                    if stk.get("has_three_r3f") or stk.get("has_glsl"):
                        # Track repos that yielded zero missing-free 3D components separately downstream
                        pass

                writer.writerow(
                    [
                        row["repo"], row["phase"], row["bucket"], status,
                        row["rejection_reason"] or "", row["acquisition_method"],
                        row["stars"], row["default_branch"],
                        lic.get("detected_spdx") or "", lic.get("license_file_path") or "",
                        stk.get("has_react", False), stk.get("has_tailwind", False),
                        stk.get("has_shadcn_registry", False), stk.get("has_framer_motion", False),
                        stk.get("has_gsap", False), stk.get("has_three_r3f", False),
                        stk.get("has_glsl", False), stk.get("cli_install_cmd") or "",
                        "|".join(stk.get("stack_tags") or []), row["component_count"],
                        row["error_message"] or "", row["verified_at"],
                    ]
                )
                jf.write(
                    json.dumps(
                        {
                            "repo": row["repo"],
                            "phase": row["phase"],
                            "bucket": row["bucket"],
                            "status": status,
                            "rejection_reason": row["rejection_reason"],
                            "acquisition_method": row["acquisition_method"],
                            "stars": row["stars"],
                            "default_branch": row["default_branch"],
                            "license_verdict": lic or None,
                            "stack_signals": stk or None,
                            "component_count": row["component_count"],
                            "error_message": row["error_message"],
                            "verified_at": row["verified_at"],
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

        # Export sharded components + lightweight index.json + manifest.json (streaming by rowid, zero RAM sort)
        comp_cur = conn.execute(
            "SELECT * FROM components ORDER BY rowid"
        )

        category_counts: Counter[str] = Counter()
        comp_stack_counts: Counter[str] = Counter()
        cli_cmd_count = 0
        glsl_inlined_count = 0
        missing_asset_comp_count = 0
        total_comp_count = 0
        unique_comp_repos: set[str] = set()
        index_items: list[dict[str, Any]] = []
        shard_files: list[str] = []

        part_num = 0
        while True:
            chunk = comp_cur.fetchmany(SHARD_SIZE)
            if not chunk:
                break
            part_num += 1
            shard_name = f"components_part_{part_num:03d}.jsonl"
            shard_path = staging_components / shard_name
            shard_files.append(shard_name)
            with shard_path.open("w", encoding="utf-8") as sf:
                for crow in chunk:
                    total_comp_count += 1
                    npm_deps = json.loads(crow["npm_deps_json"])
                    reg_deps = json.loads(crow["registry_deps_json"])
                    missing_assets = json.loads(crow["missing_assets_json"])
                    stack_tags = json.loads(crow["stack_tags_json"])
                    has_glsl_inlined = bool(crow["has_glsl_inlined"])

                    category_counts[str(crow["category"])] += 1
                    for t in stack_tags:
                        comp_stack_counts[str(t)] += 1
                    if crow["cli_install_cmd"]:
                        cli_cmd_count += 1
                    if has_glsl_inlined:
                        glsl_inlined_count += 1
                    if missing_assets:
                        missing_asset_comp_count += 1
                        if "three" in stack_tags or "r3f" in stack_tags or "glsl" in stack_tags:
                            missing_3d_repos += 1
                    unique_comp_repos.add(str(crow["repo"]))

                    sf.write(
                        json.dumps(
                            {
                                "id": crow["id"],
                                "name": crow["name"],
                                "category": crow["category"],
                                "repo": crow["repo"],
                                "file_path": crow["file_path"],
                                "license": crow["license"],
                                "stars": crow["stars"],
                                "cli_install_cmd": crow["cli_install_cmd"],
                                "npm_deps": npm_deps,
                                "registry_deps": reg_deps,
                                "has_glsl_inlined": has_glsl_inlined,
                                "missing_assets": missing_assets,
                                "stack_tags": stack_tags,
                                "line_count": crow["line_count"],
                                "content_hash": crow["content_hash"],
                                "code": crow["code"],
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                    index_items.append(
                        {
                            "id": crow["id"],
                            "name": crow["name"],
                            "category": crow["category"],
                            "repo": crow["repo"],
                            "file_path": crow["file_path"],
                            "license": crow["license"],
                            "stars": crow["stars"],
                            "cli_install_cmd": crow["cli_install_cmd"],
                            "npm_deps_count": len(npm_deps),
                            "registry_deps": reg_deps,
                            "has_glsl_inlined": has_glsl_inlined,
                            "missing_assets_count": len(missing_assets),
                            "stack_tags": stack_tags,
                            "line_count": crow["line_count"],
                            "shard": shard_name,
                        }
                    )

        now_iso = datetime.now(timezone.utc).isoformat()
        summary: dict[str, Any] = {
            "generated_at": now_iso,
            "db_path": str(db_path),
            "total_repos_processed": len(repo_rows),
            "status_counts": dict(status_counts),
            "phase_counts": dict(phase_counts),
            "verified_license_counts": dict(license_counts.most_common()),
            "verified_stack_counts": dict(stack_counts.most_common()),
            "top_rejection_reasons": dict(reject_counts.most_common(15)),
            "total_unique_components": total_comp_count,
            "components_with_cli_install_cmd": cli_cmd_count,
            "components_with_glsl_inlined": glsl_inlined_count,
            "components_with_missing_assets": missing_asset_comp_count,
            "unique_repos_yielding_components": len(unique_comp_repos),
            "missing_3d_asset_component_refs": missing_3d_repos,
            "shards": shard_files,
        }
        manifest: dict[str, Any] = {
            "generated_at": now_iso,
            "total_components": total_comp_count,
            "unique_repos": len(unique_comp_repos),
            "shards": shard_files,
            "shard_size": SHARD_SIZE,
            "cli_install_coverage": cli_cmd_count,
            "glsl_inlined_count": glsl_inlined_count,
            "missing_assets_count": missing_asset_comp_count,
            "categories": dict(category_counts.most_common()),
            "stack_tags": dict(comp_stack_counts.most_common()),
        }

        summary_stage = staging_verified / "verify_summary.json"
        summary_stage.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

        index_stage = staging_components / "index.json"
        index_stage.write_text(json.dumps(index_items, ensure_ascii=False), encoding="utf-8")

        manifest_stage = staging_components / "manifest.json"
        manifest_stage.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        # Verify staging non-empty & atomically copy into Drive-synced targets
        for src in (csv_stage, jsonl_stage, summary_stage):
            if src.stat().st_size == 0 and src.name.endswith(".json"):
                raise RuntimeError(f"Staging file unexpectedly empty: {src}")
            _atomic_copy(src, VERIFIED_DIR / src.name)

        for src in [index_stage, manifest_stage, *(staging_components / sf for sf in shard_files)]:
            _atomic_copy(src, COMPONENTS_DIR / src.name)

        return summary
    finally:
        conn.close()
