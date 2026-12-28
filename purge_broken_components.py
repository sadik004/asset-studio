"""Strict visual + TSX component purger for Asset Studio (Round 10).

Scans E:\\Asset\\web\\public\\thumbs AND E:\\Asset\\qa_showcase_passed.csv
(also checks E:\\Asset\\verified\\qa_showcase_passed.csv if present) and optional
E:\\Asset\\components shards for broken/empty TSX.

Quarantines bad components (moves bad PNGs to E:\\Asset\\quarantine\\bad_thumbs,
writes E:\\Asset\\quarantine\\purged_component_ids.json blocklist, and backs up
CSV before writing a clean filtered CSV when --apply is passed).

Default mode is --dry-run (read-only audit + JSON report).

Usage:
  python purge_broken_components.py            # dry-run (default)
  python purge_broken_components.py --apply    # quarantine PNGs + write blocklist + filter CSV
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

DEFAULT_THUMBS_DIR = Path(r"E:\Asset\web\public\thumbs")
DEFAULT_CSV_CANDIDATES = [
    Path(r"E:\Asset\qa_showcase_passed.csv"),
    Path(r"E:\Asset\verified\qa_showcase_passed.csv"),
]
DEFAULT_COMPONENTS_DIR = Path(r"E:\Asset\components")
DEFAULT_QUARANTINE_DIR = Path(r"E:\Asset\quarantine\bad_thumbs")
DEFAULT_BLOCKLIST_PATH = Path(r"E:\Asset\quarantine\purged_component_ids.json")
DEFAULT_REPORT_PATH = Path(r"E:\Asset\quarantine\purge_report.json")

MIN_REAL_THUMB_BYTES = 4500
MIN_DIM = 64
MAX_ANALYSIS_DIM = 320
BG_DIFF_THRESHOLD = 18
MIN_FG_COVERAGE = 0.012          # < 1.2% foreground pixel coverage -> tiny speck / loading dot
MIN_BBOX_FRACTION = 0.10         # < 10% width AND < 10% height -> tiny speck
MIN_GRAY_STD = 4.2               # blank / near-solid canvas
MIN_GRAY_RANGE = 16              # flat dynamic range
DUP_MIN_COUNT = 4                # >= 4 identical/near-identical PNGs
DUP_MIN_REPOS = 2                # across >= 2 distinct repos
MIN_TSX_LINES = 8

_RE_EXPORT = re.compile(r"\bexport\b")
_RE_PURE_REEXPORT_LINE = re.compile(
    r"^(?:"
    r"['\"]use\s+(?:client|server)['\"];?"
    r"|import\b.*"
    r"|export\s+\*\s+(?:as\s+\w+\s+)?from\s+['\"][^'\"]+['\"];?"
    r"|export\s+(?:type\s+)?\{[^}]*\}\s*(?:from\s+['\"][^'\"]+['\"])?;?"
    r"|export\s+default\s+[A-Za-z_$][\w$]*;?"
    r")$"
)


def resolve_csv_paths(explicit_csv: Path | None) -> list[Path]:
    if explicit_csv is not None:
        return [explicit_csv] if explicit_csv.is_file() else []
    found = [p for p in DEFAULT_CSV_CANDIDATES if p.is_file()]
    return found


def compute_dhash64(gray_img: Image.Image) -> str:
    """Compute 64-bit difference hash (9x8 grayscale -> 64 comparison bits)."""
    small = gray_img.resize((9, 8), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = diff.flatten()
    val = 0
    for b in bits:
        val = (val << 1) | int(b)
    return f"{val:016x}"


def inspect_png(
    path: Path,
    min_bytes: int,
    min_fg_coverage: float,
    min_bbox_fraction: float,
    min_std: float,
    min_range: int,
) -> dict[str, Any]:
    """Inspect a single PNG fast with vectorized NumPy operations."""
    comp_id = path.stem
    result: dict[str, Any] = {
        "id": comp_id,
        "file": path.name,
        "path": str(path),
        "size_bytes": 0,
        "sha256": None,
        "dhash": None,
        "reason": None,
        "metrics": {},
    }

    try:
        raw = path.read_bytes()
    except OSError as exc:
        result["reason"] = f"read_error:{type(exc).__name__}"
        return result

    size = len(raw)
    result["size_bytes"] = size
    if size < min_bytes:
        result["reason"] = f"tiny_file:{size}B<{min_bytes}B"
        return result

    result["sha256"] = hashlib.sha256(raw).hexdigest()

    try:
        with Image.open(path) as img:
            img.load()
            orig_w, orig_h = img.size
            if orig_w < MIN_DIM or orig_h < MIN_DIM:
                result["reason"] = f"tiny_dims:{orig_w}x{orig_h}"
                return result

            rgb_img = img.convert("RGB")
            gray_full = rgb_img.convert("L")
            result["dhash"] = compute_dhash64(gray_full)

            # Downscale for fast vectorized foreground & blank-canvas analysis
            if max(orig_w, orig_h) > MAX_ANALYSIS_DIM:
                scale = MAX_ANALYSIS_DIM / float(max(orig_w, orig_h))
                aw = max(16, int(round(orig_w * scale)))
                ah = max(16, int(round(orig_h * scale)))
                rgb_small = rgb_img.resize((aw, ah), Image.Resampling.BILINEAR)
            else:
                rgb_small = rgb_img
                aw, ah = orig_w, orig_h

            arr = np.asarray(rgb_small, dtype=np.int16)  # shape (H, W, 3)
            gray = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2])
            std = float(gray.std())
            dyn_range = int(gray.max() - gray.min())

            # Estimate dominant canvas background from 4px border strips
            bw = max(2, min(4, ah // 8, aw // 8))
            border_pixels = np.concatenate(
                [
                    arr[:bw, :, :].reshape(-1, 3),
                    arr[-bw:, :, :].reshape(-1, 3),
                    arr[:, :bw, :].reshape(-1, 3),
                    arr[:, -bw:, :].reshape(-1, 3),
                ],
                axis=0,
            )
            bg_rgb = np.median(border_pixels, axis=0)  # shape (3,)
            diff = np.max(np.abs(arr - bg_rgb), axis=2)
            fg_mask = diff > BG_DIFF_THRESHOLD
            fg_count = int(fg_mask.sum())
            total_px = int(aw * ah)
            fg_cov = fg_count / float(total_px) if total_px > 0 else 0.0

            bbox_w_frac = 0.0
            bbox_h_frac = 0.0
            if fg_count > 0:
                ys, xs = np.nonzero(fg_mask)
                bbox_h_frac = float(int(ys.max()) - int(ys.min()) + 1) / float(ah)
                bbox_w_frac = float(int(xs.max()) - int(xs.min()) + 1) / float(aw)

            result["metrics"] = {
                "dims": f"{orig_w}x{orig_h}",
                "gray_std": round(std, 2),
                "gray_range": dyn_range,
                "fg_coverage": round(fg_cov, 5),
                "bbox_w_frac": round(bbox_w_frac, 4),
                "bbox_h_frac": round(bbox_h_frac, 4),
            }

            if std < min_std:
                result["reason"] = f"blank_canvas_low_std:{std:.2f}"
                return result
            if dyn_range < min_range:
                result["reason"] = f"blank_canvas_low_range:{dyn_range}"
                return result
            if fg_cov < min_fg_coverage:
                result["reason"] = f"tiny_speck_coverage:{fg_cov * 100:.2f}%<{min_fg_coverage * 100:.1f}%"
                return result
            if bbox_w_frac < min_bbox_fraction and bbox_h_frac < min_bbox_fraction:
                result["reason"] = (
                    f"tiny_speck_bbox:{bbox_w_frac * 100:.1f}%x{bbox_h_frac * 100:.1f}%"
                )
                return result

    except Exception as exc:
        result["reason"] = f"corrupt_png:{type(exc).__name__}"
        return result

    return result


def check_tsx_source(code: str) -> str | None:
    """Return a failure reason if TSX source is empty, broken, or a pure re-export stub."""
    if not code or not code.strip():
        return "tsx_empty"

    # Strip block comments and line comments for line-count & stub analysis
    stripped = re.sub(r"/\*[\s\S]*?\*/", "", code)
    lines = [
        ln.strip()
        for ln in stripped.splitlines()
        if ln.strip() and not ln.strip().startswith("//")
    ]
    if len(lines) < MIN_TSX_LINES:
        return f"tsx_too_short:{len(lines)}_lines"

    if not _RE_EXPORT.search(stripped):
        return "tsx_missing_export"

    # Pure re-export stub: all meaningful lines are imports/re-exports and no JSX or component body
    has_jsx_or_body = ("<" in stripped and "/>" in stripped) or ("return (" in stripped) or ("return <" in stripped)
    if not has_jsx_or_body:
        non_reexport = [ln for ln in lines if not _RE_PURE_REEXPORT_LINE.match(ln)]
        if not non_reexport:
            return "tsx_pure_reexport_stub"

    return None


def audit_tsx_shards(components_dir: Path, target_ids: set[str]) -> dict[str, str]:
    """Stream component JSONL shards and return {comp_id: reason} for broken/empty TSX."""
    bad_tsx: dict[str, str] = {}
    if not target_ids or not components_dir.is_dir():
        return bad_tsx

    index_path = components_dir / "index.json"
    if not index_path.is_file():
        return bad_tsx

    try:
        index_items = json.loads(index_path.read_text(encoding="utf-8"))
    except Exception:
        return bad_tsx

    shard_to_ids: dict[str, set[str]] = {}
    for it in index_items:
        cid = str(it.get("id") or "")
        if cid in target_ids:
            shard_name = Path(str(it.get("shard") or "")).name
            if shard_name:
                shard_to_ids.setdefault(shard_name, set()).add(cid)

    for shard_name, wanted in shard_to_ids.items():
        shard_path = components_dir / shard_name
        if not shard_path.is_file():
            continue
        try:
            with shard_path.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    cid = str(obj.get("id") or "")
                    if cid not in wanted:
                        continue
                    reason = check_tsx_source(str(obj.get("code") or ""))
                    if reason:
                        bad_tsx[cid] = reason
        except OSError:
            continue

    return bad_tsx


def load_csv_rows(csv_path: Path) -> tuple[list[str], list[list[str]], dict[str, str]]:
    """Read CSV header, rows, and id -> repo map."""
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.reader(fh)
        rows = list(reader)
    if not rows:
        return [], [], {}
    header = rows[0]
    data_rows = [r for r in rows[1:] if r]
    id_to_repo: dict[str, str] = {}
    for r in data_rows:
        if len(r) >= 5 and r[0]:
            id_to_repo[r[0].strip()] = r[4].strip().lower()
    return header, data_rows, id_to_repo


def main() -> int:
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser(description="Strict visual + TSX component purger for Asset Studio.")
    ap.add_argument("--thumbs-dir", type=Path, default=DEFAULT_THUMBS_DIR)
    ap.add_argument("--csv", type=Path, default=None, help="Explicit path to qa_showcase_passed.csv")
    ap.add_argument("--components-dir", type=Path, default=DEFAULT_COMPONENTS_DIR)
    ap.add_argument("--quarantine-dir", type=Path, default=DEFAULT_QUARANTINE_DIR)
    ap.add_argument("--blocklist", type=Path, default=DEFAULT_BLOCKLIST_PATH)
    ap.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    ap.add_argument("--min-bytes", type=int, default=MIN_REAL_THUMB_BYTES)
    ap.add_argument("--min-fg-coverage", type=float, default=MIN_FG_COVERAGE)
    ap.add_argument("--min-bbox-fraction", type=float, default=MIN_BBOX_FRACTION)
    ap.add_argument("--min-std", type=float, default=MIN_GRAY_STD)
    ap.add_argument("--min-range", type=int, default=MIN_GRAY_RANGE)
    ap.add_argument("--workers", type=int, default=min(12, max(4, (os.cpu_count() or 4) * 2)))
    ap.add_argument("--apply", action="store_true", help="Quarantine bad PNGs, write blocklist, and filter CSV.")
    args = ap.parse_args()

    if not args.thumbs_dir.is_dir():
        print(f"ERROR: Thumbs directory not found: {args.thumbs_dir}", file=sys.stderr)
        return 1

    csv_paths = resolve_csv_paths(args.csv)
    id_to_repo: dict[str, str] = {}
    csv_cache: dict[Path, tuple[list[str], list[list[str]]]] = {}
    for cp in csv_paths:
        header, rows, repo_map = load_csv_rows(cp)
        csv_cache[cp] = (header, rows)
        id_to_repo.update(repo_map)

    png_files = sorted(args.thumbs_dir.glob("*.png"))

    # Pass 1: Parallel vectorized PNG inspection
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        inspected = list(
            pool.map(
                lambda p: inspect_png(
                    p,
                    args.min_bytes,
                    args.min_fg_coverage,
                    args.min_bbox_fraction,
                    args.min_std,
                    args.min_range,
                ),
                png_files,
            )
        )

    purged_reasons: dict[str, list[str]] = {}
    sha_clusters: dict[str, list[dict[str, Any]]] = {}
    dhash_clusters: dict[str, list[dict[str, Any]]] = {}
    png_by_id: dict[str, Path] = {}

    for rec in inspected:
        cid = rec["id"]
        png_by_id[cid] = Path(rec["path"])
        if rec["reason"]:
            purged_reasons.setdefault(cid, []).append(rec["reason"])
        else:
            if rec["sha256"]:
                sha_clusters.setdefault(rec["sha256"], []).append(rec)
            if rec["dhash"]:
                dhash_clusters.setdefault(rec["dhash"], []).append(rec)

    # Pass 2: Duplicate / stub cluster detection (sha256 & 64-bit dHash: >=4 PNGs across >=2 repos)
    for label, clusters in (("dup_sha256_cluster", sha_clusters), ("dup_dhash_cluster", dhash_clusters)):
        for hval, members in clusters.items():
            if len(members) < DUP_MIN_COUNT:
                continue
            repos = {id_to_repo.get(m["id"], f"unknown:{m['id'][:6]}") for m in members}
            if len(repos) >= DUP_MIN_REPOS:
                reason = f"{label}:{hval[:12]}(n={len(members)},repos={len(repos)})"
                for m in members:
                    purged_reasons.setdefault(m["id"], []).append(reason)

    # Pass 3: Broken / empty TSX check across CSV + thumbs IDs
    all_target_ids = set(id_to_repo.keys()) | set(png_by_id.keys())
    bad_tsx = audit_tsx_shards(args.components_dir, all_target_ids)
    for cid, reason in bad_tsx.items():
        purged_reasons.setdefault(cid, []).append(reason)

    # Merge any existing blocklist IDs if running incrementally on already-quarantined folders
    existing_ids: set[str] = set()
    if args.blocklist.is_file():
        try:
            prev = json.loads(args.blocklist.read_text(encoding="utf-8"))
            if isinstance(prev, list):
                existing_ids = {str(x) for x in prev if x}
            elif isinstance(prev, dict) and isinstance(prev.get("ids"), list):
                existing_ids = {str(x) for x in prev["ids"] if x}
        except Exception:
            pass

    newly_purged_ids = sorted(purged_reasons.keys())
    combined_purged_ids = sorted(existing_ids | set(newly_purged_ids))
    combined_purged_set = set(combined_purged_ids)

    reason_breakdown: dict[str, int] = {}
    for reasons in purged_reasons.values():
        key = reasons[0].split(":", 1)[0]
        reason_breakdown[key] = reason_breakdown.get(key, 0) + 1

    moved_pngs = 0
    csv_updates: list[dict[str, Any]] = []

    if args.apply:
        args.quarantine_dir.mkdir(parents=True, exist_ok=True)
        for cid in newly_purged_ids:
            fp = png_by_id.get(cid)
            if fp and fp.is_file():
                dest = args.quarantine_dir / fp.name
                shutil.move(str(fp), str(dest))
                moved_pngs += 1

        args.blocklist.parent.mkdir(parents=True, exist_ok=True)
        blocklist_payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "count": len(combined_purged_ids),
            "ids": combined_purged_ids,
            "reasons": {cid: purged_reasons[cid] for cid in newly_purged_ids},
        }
        args.blocklist.write_text(json.dumps(blocklist_payload, indent=2), encoding="utf-8")

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        for cp, (header, rows) in csv_cache.items():
            if not header:
                continue
            backup_path = cp.with_name(f"{cp.name}.bak.{ts}")
            shutil.copy2(str(cp), str(backup_path))
            kept = [r for r in rows if r and r[0].strip() not in combined_purged_set]
            removed = len(rows) - len(kept)
            with cp.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(header)
                writer.writerows(kept)
            csv_updates.append(
                {
                    "csv": str(cp),
                    "backup": str(backup_path),
                    "before": len(rows),
                    "removed": removed,
                    "after": len(kept),
                }
            )

    elapsed = round(time.perf_counter() - t0, 2)
    report = {
        "mode": "apply" if args.apply else "dry-run",
        "elapsed_sec": elapsed,
        "thumbs_dir": str(args.thumbs_dir),
        "csv_paths": [str(p) for p in csv_paths],
        "scanned_pngs": len(png_files),
        "newly_purged_count": len(newly_purged_ids),
        "total_blocklist_count": len(combined_purged_ids),
        "moved_pngs": moved_pngs,
        "reason_breakdown": reason_breakdown,
        "csv_updates": csv_updates,
        "sample_purged": [
            {"id": cid, "reasons": purged_reasons[cid]} for cid in newly_purged_ids[:50]
        ],
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(
        f"[{report['mode']}] Scanned {len(png_files)} PNGs in {elapsed}s | "
        f"Flagged: {len(newly_purged_ids)} | Blocklist total: {len(combined_purged_ids)} | "
        f"Moved PNGs: {moved_pngs} | Breakdown: {reason_breakdown}"
    )
    if csv_updates:
        for u in csv_updates:
            print(f"  CSV {u['csv']}: {u['before']} -> {u['after']} (removed {u['removed']}, backup: {u['backup']})")
    print(f"  Report: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
