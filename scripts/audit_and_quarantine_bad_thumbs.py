"""Audit and quarantine blank, corrupt, tiny, or near-solid PNG thumbnails.


Usage:
  python audit_and_quarantine_bad_thumbs.py                 # dry-run (default)
  python audit_and_quarantine_bad_thumbs.py --apply         # move bad PNGs to quarantine
"""


from __future__ import annotations


import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any


DEFAULT_THUMBS_DIR = Path(r"E:\Asset\web\public\thumbs")
DEFAULT_QUARANTINE_DIR = Path(r"E:\Asset\quarantine\bad_thumbs")
DEFAULT_REPORT_PATH = Path(r"E:\Asset\quarantine\bad_thumbs_report.json")




def inspect_png(path: Path, min_bytes: int, min_std: float, min_range: int) -> str | None:
    try:
        size = path.stat().st_size
    except OSError:
        return "stat_error"
    if size < min_bytes:
        return f"tiny_file:{size}B"


    try:
        from PIL import Image, ImageStat
    except ImportError:
        return None  # Size check only if Pillow is unavailable


    try:
        with Image.open(path) as img:
            img.load()
            w, h = img.size
            if w < 32 or h < 32:
                return f"tiny_dims:{w}x{h}"
            gray = img.convert("L")
            stat = ImageStat.Stat(gray)
            std = float(stat.stddev[0])
            lo, hi = stat.extrema[0]
            dyn_range = int(hi - lo)
            if std < min_std:
                return f"low_stddev:{std:.2f}"
            if dyn_range < min_range:
                return f"low_range:{dyn_range}"
    except Exception as exc:
        return f"corrupt:{type(exc).__name__}"


    return None




def main() -> int:
    ap = argparse.ArgumentParser(description="Audit and quarantine bad PNG thumbnails.")
    ap.add_argument("--thumbs-dir", type=Path, default=DEFAULT_THUMBS_DIR)
    ap.add_argument("--quarantine-dir", type=Path, default=DEFAULT_QUARANTINE_DIR)
    ap.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    ap.add_argument("--min-bytes", type=int, default=1200)
    ap.add_argument("--min-std", type=float, default=3.5)
    ap.add_argument("--min-range", type=int, default=12)
    ap.add_argument("--apply", action="store_true", help="Move flagged PNGs to quarantine.")
    args = ap.parse_args()


    if not args.thumbs_dir.is_dir():
        print(f"ERROR: Thumbs directory not found: {args.thumbs_dir}", file=sys.stderr)
        return 1


    files = sorted(args.thumbs_dir.glob("*.png"))
    flagged: list[dict[str, Any]] = []
    moved = 0


    if args.apply:
        args.quarantine_dir.mkdir(parents=True, exist_ok=True)


    for fp in files:
        reason = inspect_png(fp, args.min_bytes, args.min_std, args.min_range)
        if not reason:
            continue
        entry: dict[str, Any] = {"file": fp.name, "reason": reason, "moved": False}
        if args.apply:
            dest = args.quarantine_dir / fp.name
            shutil.move(str(fp), str(dest))
            entry["moved"] = True
            moved += 1
        flagged.append(entry)


    report = {
        "mode": "apply" if args.apply else "dry-run",
        "thumbs_dir": str(args.thumbs_dir),
        "quarantine_dir": str(args.quarantine_dir),
        "scanned_count": len(files),
        "flagged_count": len(flagged),
        "moved_count": moved,
        "flagged": flagged,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")


    print(
        f"[{report['mode']}] Scanned {len(files)} PNGs | "
        f"Flagged: {len(flagged)} | Moved: {moved} | Report: {args.report}"
    )
    return 0




if __name__ == "__main__":
    raise SystemExit(main())