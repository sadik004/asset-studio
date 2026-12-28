#!/usr/bin/env python3
"""High-performance single-Chromium async batch renderer for Asset Studio.

Renders unrendered verified components via http://127.0.0.1:8787/preview/<id>
with thin-category round-robin prioritization, allowlist-first route blocking,
event-driven readiness, pure-Pillow (with optional NumPy) visual QA + 64-bit
dHash deduplication, and 0-10 visual+DOM richness scoring.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import glob
import io
import json
import math
import os
import re
import signal
import sys
import time
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from PIL import Image, ImageChops, ImageFilter, ImageStat

try:
    import numpy as np  # type: ignore

    HAS_NUMPY = True
except ImportError:
    np = None  # type: ignore
    HAS_NUMPY = False


THIN_CATEGORIES: list[str] = [
    "pagination",
    "primitive",
    "dock",
    "popover",
    "tooltip",
    "cursor",
    "text-effect",
    "breadcrumb",
    "code-block",
    "button",
    "command",
    "skeleton",
    "toast",
    "map",
    "shader",
    "avatar",
    "header",
    "accordion",
    "icon",
    "sidebar",
]

CATEGORY_ALIASES: dict[str, str] = {
    "codeblock": "code-block",
    "code_block": "code-block",
    "text_effect": "text-effect",
    "text-effects": "text-effect",
    "text_effects": "text-effect",
    "primitives": "primitive",
    "buttons": "button",
    "icons": "icon",
    "tooltips": "tooltip",
    "breadcrumbs": "breadcrumb",
    "avatars": "avatar",
    "toasts": "toast",
    "headers": "header",
    "accordions": "accordion",
    "sidebars": "sidebar",
    "shaders": "shader",
    "maps": "map",
    "skeletons": "skeleton",
    "commands": "command",
    "popovers": "popover",
    "docks": "dock",
    "cursors": "cursor",
}

HIGH_IMPACT_WEIGHTS: dict[str, float] = {
    "hero": 3.0,
    "bento": 2.8,
    "pricing": 2.6,
    "3d": 2.9,
    "motion": 2.5,
    "webgl": 2.9,
    "dashboard": 2.4,
    "landing": 2.2,
    "card": 1.8,
    "navigation": 1.6,
    "form": 1.4,
}

TIER_RANKS: dict[str, int] = {
    "s": 4,
    "pro": 4,
    "a": 3,
    "plus": 3,
    "b": 2,
    "c": 1,
    "free": 1,
}

ALLOWED_CDN_HOSTS: set[str] = {
    "unpkg.com",
    "cdn.jsdelivr.net",
    "cdn.tailwindcss.com",
    "esm.sh",
}

BLOCKED_RESOURCE_TYPES: set[str] = {
    "font",
    "media",
    "websocket",
    "eventsource",
    "beacon",
    "ping",
}

BLOCKED_DOMAIN_FRAGMENTS: tuple[str, ...] = (
    "google-analytics.com",
    "googletagmanager.com",
    "doubleclick.net",
    "segment.io",
    "segment.com",
    "mixpanel.com",
    "amplitude.com",
    "posthog.com",
    "sentry.io",
    "hotjar.com",
    "clarity.ms",
    "intercom.io",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "use.typekit.net",
    "plausible.io",
    "umami.is",
    "vitals.vercel-insights.com",
)

LAUNCH_ARGS: list[str] = [
    "--disable-dev-shm-usage",
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-extensions",
    "--disable-sync",
    "--disable-default-apps",
    "--no-first-run",
    "--mute-audio",
    "--hide-scrollbars",
    "--use-gl=angle",
    "--use-angle=swiftshader-webgl",
    "--enable-unsafe-swiftshader",
]

INIT_READY_SCRIPT = r"""
(() => {
  if (window.__ASSET_READY_INIT__) return;
  window.__ASSET_READY_INIT__ = true;
  window.__ASSET_READY__ = false;
  window.__ASSET_READY_SOURCE__ = null;

  const markReady = (src) => {
    if (!window.__ASSET_READY__) {
      window.__ASSET_READY__ = true;
      window.__ASSET_READY_SOURCE__ = src;
    }
  };

  window.addEventListener("message", (ev) => {
    const d = ev && ev.data;
    if (d === "preview-ready" || (d && (d.type === "preview-ready" || d.event === "preview-ready"))) {
      markReady("postMessage");
    }
  }, false);

  const hasVisibleDescendant = (root) => {
    if (!root || (root.childElementCount === 0 && !(root.textContent || "").trim())) return false;
    const stack = [root];
    let seen = 0;
    while (stack.length && seen < 150) {
      const el = stack.pop();
      seen++;
      if (el !== root) {
        const r = el.getBoundingClientRect();
        if (r.width >= 12 && r.height >= 12) return true;
      }
      if (el.children) {
        for (const c of el.children) stack.push(c);
      }
    }
    return false;
  };

  const attachObserver = () => {
    const root = document.getElementById("root") || document.body;
    if (!root) return;
    if (hasVisibleDescendant(root)) return markReady("dom-initial");
    const obs = new MutationObserver(() => {
      if (hasVisibleDescendant(root)) {
        obs.disconnect();
        requestAnimationFrame(() => markReady("mutation-raf"));
      }
    });
    obs.observe(root, { childList: true, subtree: true, attributes: true });
    const tick = () => {
      if (window.__ASSET_READY__) return obs.disconnect();
      if (hasVisibleDescendant(root)) {
        obs.disconnect();
        return markReady("raf-box");
      }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", attachObserver, { once: true });
  } else {
    attachObserver();
  }
})();
"""

TELEMETRY_JS = r"""
() => {
  const root = document.getElementById("root") || document.body;
  const all = root ? root.querySelectorAll("*") : [];
  let animCount = 0;
  for (let i = 0; i < Math.min(all.length, 400); i++) {
    const el = all[i];
    const cs = getComputedStyle(el);
    if ((cs.animationName && cs.animationName !== "none") ||
        (cs.transitionDuration && parseFloat(cs.transitionDuration) > 0)) {
      animCount++;
    }
  }
  const bodyText = (document.body?.innerText || "").slice(0, 600);
  const errEl = document.getElementById("err");
  const errVisible = Boolean(errEl && (errEl.innerText || "").trim().length > 0 && getComputedStyle(errEl).display !== "none");
  return {
    dom_nodes: all.length,
    svg_count: root ? root.querySelectorAll("svg, canvas").length : 0,
    anim_count: animCount,
    text_len: root ? (root.innerText || "").trim().length : 0,
    error_banner: errVisible || (/cannot read|undefined is not|syntaxerror|referenceerror|preview error/i.test(bodyText) && all.length < 15),
    ready_source: window.__ASSET_READY_SOURCE__ || "unknown",
  };
}
"""


@dataclass(slots=True)
class ComponentItem:
    id: str
    name: str
    category: str
    tier: str
    repo: str
    stars: int
    tags_lower: str
    name_lower: str
    priority_score: float = 0.0


def utc_iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def sanitize_filename_id(comp_id: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", comp_id).replace("..", "_").strip()
    return cleaned or "component"


def normalize_category(raw: str) -> str:
    c = (raw or "").strip().lower().replace("_", "-")
    return CATEGORY_ALIASES.get(c, c or "misc")


def parse_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(val)) if val not in (None, "") else default
    except (ValueError, TypeError):
        return default


def atomic_write_bytes(dst: Path, payload: bytes) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + f".tmp.{os.getpid()}")
    tmp.write_bytes(payload)
    for attempt, delay in enumerate((0.05, 0.15, 0.35)):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if attempt == 2:
                raise
            time.sleep(delay)


def atomic_write_json(dst: Path, data: Any) -> None:
    raw = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    atomic_write_bytes(dst, raw)


def compute_priority_score(item: ComponentItem) -> float:
    star_term = math.log1p(max(0, item.stars)) * 1.4
    tier_term = float(TIER_RANKS.get(item.tier.lower(), 1))
    cat_term = HIGH_IMPACT_WEIGHTS.get(item.category, 1.0)
    tag_bonus = 0.0
    for kw in ("motion", "hero", "bento", "pricing", "3d", "framer", "three", "webgl"):
        if kw in item.tags_lower or kw in item.name_lower:
            tag_bonus += 0.6
    return round(star_term + tier_term + cat_term + min(tag_bonus, 3.0), 4)


def load_verified_corpus(csv_path: Path, jsonl_glob: str) -> tuple[dict[str, ComponentItem], int]:
    items: dict[str, ComponentItem] = {}
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cid = (row.get("id") or row.get("component_id") or row.get("slug") or "").strip()
            if not cid:
                continue
            name = (row.get("name") or cid).strip()
            cat = normalize_category(row.get("category") or row.get("cat") or "")
            tier = (row.get("tier") or row.get("quality_tier") or "plus").strip().lower()
            repo = (row.get("repo") or row.get("source_repo") or "").strip()
            stars = parse_int(row.get("stars") or row.get("github_stars"), 0)
            tags = (row.get("tags") or "").strip().lower()
            items[cid] = ComponentItem(
                id=cid,
                name=name,
                category=cat,
                tier=tier,
                repo=repo,
                stars=stars,
                tags_lower=tags,
                name_lower=name.lower(),
            )

    malformed_jsonl = 0
    for path_str in sorted(glob.glob(jsonl_glob)):
        p = Path(path_str)
        with p.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    malformed_jsonl += 1
                    continue
                cid = str(obj.get("id") or "").strip()
                if cid not in items:
                    continue
                it = items[cid]
                if obj.get("name"):
                    it.name = str(obj["name"]).strip()
                    it.name_lower = it.name.lower()
                if obj.get("category"):
                    it.category = normalize_category(str(obj["category"]))
                if obj.get("stars") is not None:
                    it.stars = max(it.stars, parse_int(obj.get("stars"), it.stars))
                if obj.get("repo") and not it.repo:
                    it.repo = str(obj["repo"]).strip()
                stack_tags = obj.get("stack_tags") or obj.get("tags") or []
                if isinstance(stack_tags, list):
                    tag_str = " ".join(str(t).lower() for t in stack_tags)
                    if tag_str:
                        it.tags_lower = f"{it.tags_lower} {tag_str}".strip()

    for it in items.values():
        it.priority_score = compute_priority_score(it)
    return items, malformed_jsonl


def compute_dhash64(img: Image.Image) -> int:
    g = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    if HAS_NUMPY and np is not None:
        arr = np.asarray(g, dtype=np.int16)
        bits = (arr[:, 1:] > arr[:, :-1]).ravel()
        val = 0
        for b in bits:
            val = (val << 1) | int(b)
        return val
    px = list(g.getdata())
    val = 0
    for y in range(8):
        row = px[y * 9 : (y + 1) * 9]
        for x in range(8):
            val = (val << 1) | (1 if row[x + 1] > row[x] else 0)
    return val


def scan_existing_thumbs(
    thumbs_dir: Path,
    dhash_cache: dict[str, dict[str, Any]],
    min_bytes: int = 4500,
    index_hashes: bool = True,
) -> tuple[set[str], list[tuple[int, str]], dict[str, dict[str, Any]]]:
    valid_ids: set[str] = set()
    dhash_index: list[tuple[int, str]] = []
    updated_cache: dict[str, dict[str, Any]] = dict(dhash_cache)
    if not thumbs_dir.exists():
        return valid_ids, dhash_index, updated_cache

    with os.scandir(thumbs_dir) as entries:
        for entry in entries:
            if not entry.is_file() or not entry.name.lower().endswith(".png"):
                continue
            try:
                st = entry.stat()
            except OSError:
                continue
            if st.st_size < min_bytes:
                continue
            cid = entry.name[:-4]
            valid_ids.add(cid)
            if not index_hashes:
                continue
            cached = updated_cache.get(entry.name)
            if (
                cached
                and cached.get("size") == st.st_size
                and cached.get("mtime_ns") == st.st_mtime_ns
                and isinstance(cached.get("dhash"), str)
            ):
                h_int = int(cached["dhash"], 16)
                dhash_index.append((h_int, cid))
            else:
                try:
                    with Image.open(entry.path) as im:
                        h_int = compute_dhash64(im)
                    updated_cache[entry.name] = {
                        "size": st.st_size,
                        "mtime_ns": st.st_mtime_ns,
                        "dhash": f"{h_int:016x}",
                    }
                    dhash_index.append((h_int, cid))
                except Exception:
                    continue
    return valid_ids, dhash_index, updated_cache


def build_priority_queue(
    candidates: list[ComponentItem],
    limit: int,
) -> tuple[list[ComponentItem], Counter[str]]:
    thin_set = set(THIN_CATEGORIES)
    buckets: dict[str, deque[ComponentItem]] = {c: deque() for c in THIN_CATEGORIES}
    tier2: list[ComponentItem] = []

    for it in candidates:
        if it.category in thin_set:
            buckets[it.category].append(it)
        else:
            tier2.append(it)

    for cat in THIN_CATEGORIES:
        sorted_bucket = sorted(
            buckets[cat],
            key=lambda x: (-x.stars, -TIER_RANKS.get(x.tier, 0), -x.priority_score, x.id),
        )
        buckets[cat] = deque(sorted_bucket)

    selected: list[ComponentItem] = []
    # Tier 1: strict round-robin across all 20 thin categories
    while len(selected) < limit:
        progressed = False
        for cat in THIN_CATEGORIES:
            if buckets[cat]:
                selected.append(buckets[cat].popleft())
                progressed = True
                if len(selected) >= limit:
                    break
        if not progressed:
            break

    # Tier 2: general high-impact components sorted by priority_score descending
    if len(selected) < limit and tier2:
        tier2.sort(key=lambda x: (-x.priority_score, -x.stars, x.id))
        selected.extend(tier2[: limit - len(selected)])

    cat_counts = Counter(it.category for it in selected)
    return selected, cat_counts


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def evaluate_visual_qa_and_score(
    png_bytes: bytes,
    telemetry: dict[str, Any],
    item: ComponentItem,
    dhash_index: list[tuple[int, str]],
    min_bytes: int = 4500,
    max_hamming: int = 4,
) -> dict[str, Any]:
    if len(png_bytes) < min_bytes:
        return {"ok": False, "reason": "too_small"}
    if telemetry.get("error_banner"):
        return {"ok": False, "reason": "dom_error"}

    with Image.open(io.BytesIO(png_bytes)) as raw_img:
        rgb_full = raw_img.convert("RGB")
        h_int = compute_dhash64(rgb_full)
        rgb = rgb_full.resize((320, 180), Image.Resampling.BILINEAR)

    w, h = rgb.size
    total_px = w * h
    gray = rgb.convert("L")
    luma_std = float(ImageStat.Stat(gray).stddev[0])
    ch_std = ImageStat.Stat(rgb).stddev
    mean_std = float(sum(ch_std[:3]) / 3.0)

    sample = rgb.resize((96, 54), Image.Resampling.NEAREST)
    unique_colors_sample = len(set(sample.getdata()))

    if (luma_std < 3.5 and mean_std < 4.0) or unique_colors_sample <= 3:
        return {"ok": False, "reason": "blank"}

    edges = gray.filter(ImageFilter.FIND_EDGES)
    if HAS_NUMPY and np is not None:
        edge_arr = np.asarray(edges, dtype=np.uint8)
        edge_density = float(np.count_nonzero(edge_arr > 25) / edge_arr.size)
    else:
        ehist = edges.histogram()
        edge_density = float(sum(ehist[26:]) / total_px)

    if (edge_density < 0.008 and mean_std < 12.0) or (unique_colors_sample < 12 and edge_density < 0.015):
        return {"ok": False, "reason": "flat"}

    # Background estimate from 4px border strips
    if HAS_NUMPY and np is not None:
        arr = np.asarray(rgb, dtype=np.int16)
        border = np.concatenate(
            [
                arr[:4, :, :].reshape(-1, 3),
                arr[-4:, :, :].reshape(-1, 3),
                arr[:, :4, :].reshape(-1, 3),
                arr[:, -4:, :].reshape(-1, 3),
            ],
            axis=0,
        )
        bg = np.median(border, axis=0).astype(np.int16)
        diff = np.abs(arr - bg).max(axis=2) > 18
        fg_ratio = float(diff.mean())
        ys, xs = np.nonzero(diff)
        if xs.size == 0:
            bbox = None
            bbox_area_ratio = 0.0
        else:
            bbox = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
            bbox_area_ratio = float(((bbox[2] - bbox[0] + 1) * (bbox[3] - bbox[1] + 1)) / total_px)
    else:
        px = rgb.load()
        b_samples: list[tuple[int, int, int]] = []
        for x in range(0, w, 2):
            for y in (0, 1, 2, h - 3, h - 2, h - 1):
                b_samples.append(px[x, y])
        for y in range(0, h, 2):
            for x in (0, 1, 2, w - 3, w - 2, w - 1):
                b_samples.append(px[x, y])
        b_samples.sort()
        mid = len(b_samples) // 2
        bg_rgb = (
            sorted(c[0] for c in b_samples)[mid],
            sorted(c[1] for c in b_samples)[mid],
            sorted(c[2] for c in b_samples)[mid],
        )
        bg_img = Image.new("RGB", (w, h), bg_rgb)
        mask = ImageChops.difference(rgb, bg_img).convert("L").point(lambda v: 255 if v > 18 else 0)
        bbox = mask.getbbox()
        fg_ratio = float(mask.histogram()[255] / total_px)
        bbox_area_ratio = float(((bbox[2] - bbox[0]) * (bbox[3] - bbox[1])) / total_px) if bbox else 0.0

    dom_nodes = parse_int(telemetry.get("dom_nodes"), 0)
    if bbox is None or fg_ratio < 0.012 or (bbox_area_ratio < 0.04 and dom_nodes < 8):
        return {"ok": False, "reason": "speck"}

    # 64-bit dHash dedupe check
    for existing_h, existing_id in dhash_index:
        ham = (h_int ^ existing_h).bit_count()
        if ham <= max_hamming:
            return {
                "ok": False,
                "reason": "duplicate_dhash",
                "matched_id": existing_id,
                "hamming": ham,
            }

    entropy = float(gray.entropy())

    # 0.0 - 10.0 Visual + DOM Richness Scorer
    c_contrast = _clamp(luma_std / 62.0)
    c_entropy = _clamp(entropy / 7.2)
    c_edge = _clamp(edge_density / 0.14)
    if edge_density > 0.38:
        c_edge = _clamp(c_edge - (edge_density - 0.38) * 0.8)

    if fg_ratio <= 0.03 or fg_ratio >= 0.96:
        fill_peak = 0.0
    elif fg_ratio < 0.38:
        fill_peak = (fg_ratio - 0.03) / 0.35
    elif fg_ratio <= 0.65:
        fill_peak = 1.0
    else:
        fill_peak = (0.96 - fg_ratio) / 0.31
    c_layout = _clamp(0.7 * fill_peak + 0.3 * bbox_area_ratio)

    svg_count = parse_int(telemetry.get("svg_count"), 0)
    anim_count = parse_int(telemetry.get("anim_count"), 0)
    text_len = parse_int(telemetry.get("text_len"), 0)
    tier_norm = TIER_RANKS.get(item.tier.lower(), 1) / 4.0

    c_dom = _clamp(math.log1p(dom_nodes) / math.log1p(180))
    c_svg = _clamp(svg_count / 6.0)
    c_anim = _clamp(anim_count / 5.0)
    c_text = _clamp(math.log1p(text_len) / math.log1p(350))
    c_meta = 0.6 * _clamp(math.log1p(max(0, item.stars)) / math.log1p(1000)) + 0.4 * tier_norm

    raw_score = 10.0 * (
        0.15 * c_contrast
        + 0.15 * c_entropy
        + 0.15 * c_edge
        + 0.15 * c_layout
        + 0.15 * c_dom
        + 0.08 * c_svg
        + 0.07 * c_anim
        + 0.05 * c_text
        + 0.05 * c_meta
    )
    if edge_density < 0.015 or dom_nodes < 10:
        raw_score = min(raw_score, 6.5)
    score = round(raw_score, 2)

    return {
        "ok": True,
        "score": score,
        "dhash_int": h_int,
        "dhash_hex": f"{h_int:016x}",
        "pixel_metrics": {
            "luma_std": round(luma_std, 2),
            "mean_std": round(mean_std, 2),
            "edge_density": round(edge_density, 4),
            "entropy": round(entropy, 2),
            "fg_ratio": round(fg_ratio, 4),
            "bbox_area_ratio": round(bbox_area_ratio, 4),
            "unique_colors_sample": unique_colors_sample,
        },
        "dom_metrics": {
            "dom_nodes": dom_nodes,
            "svg_count": svg_count,
            "anim_count": anim_count,
            "text_len": text_len,
            "ready_source": str(telemetry.get("ready_source") or "unknown"),
        },
    }


def load_checkpoint(path: Path) -> dict[str, Any]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("schema_version", 1)
                data.setdefault("done_saved", [])
                data.setdefault("rejected", {})
                data.setdefault("failed", {})
                data.setdefault("dhash_cache", {})
                return data
        except Exception:
            pass
    return {
        "schema_version": 1,
        "updated_at": utc_iso_now(),
        "done_saved": [],
        "rejected": {},
        "failed": {},
        "dhash_cache": {},
    }


def merge_and_write_curated(out_curated: Path, new_winners: list[dict[str, Any]]) -> int:
    existing_by_id: dict[str, dict[str, Any]] = {}
    if out_curated.exists():
        try:
            old = json.loads(out_curated.read_text(encoding="utf-8"))
            for it in old.get("items", []):
                if isinstance(it, dict) and it.get("id"):
                    existing_by_id[str(it["id"])] = it
        except Exception:
            pass
    for w in new_winners:
        cid = str(w["id"])
        prev = existing_by_id.get(cid)
        if not prev or float(w.get("score", 0)) >= float(prev.get("score", 0)):
            existing_by_id[cid] = w
    merged = sorted(
        existing_by_id.values(),
        key=lambda x: (-float(x.get("score", 0)), -parse_int(x.get("stars"), 0), str(x.get("id", ""))),
    )
    payload = {
        "schema_version": 1,
        "updated_at": utc_iso_now(),
        "threshold": 9.0,
        "total_curated": len(merged),
        "items": merged,
    }
    atomic_write_json(out_curated, payload)
    return len(merged)


async def run_batch_async(args: argparse.Namespace) -> int:
    run_id = datetime.now().strftime("%Y%m%dT%H%M%S")
    started_at = utc_iso_now()
    t0 = time.perf_counter()

    csv_path = Path(args.csv)
    thumbs_dir = Path(args.thumbs_dir)
    out_curated = Path(args.out_curated)
    out_report = Path(args.out_report)
    checkpoint_path = Path(args.checkpoint)

    corpus, malformed_jsonl = load_verified_corpus(csv_path, args.jsonl_glob)
    checkpoint = load_checkpoint(checkpoint_path)
    valid_ids, dhash_index, dhash_cache = scan_existing_thumbs(
        thumbs_dir,
        checkpoint.get("dhash_cache", {}),
        min_bytes=4500,
        index_hashes=not args.dry_run,
    )
    checkpoint["dhash_cache"] = dhash_cache

    skip_ids = set(valid_ids)
    skip_ids.update(checkpoint.get("done_saved", []))
    skip_ids.update(checkpoint.get("rejected", {}).keys())
    skip_ids.update(checkpoint.get("failed", {}).keys())

    candidates = [it for cid, it in corpus.items() if cid not in skip_ids]
    selected, selected_cats = build_priority_queue(candidates, args.limit)

    print(
        f"[AssetBatch] verified={len(corpus)} existing_thumbs={len(valid_ids)} "
        f"unrendered={len(candidates)} selected={len(selected)} numpy={HAS_NUMPY}"
    )

    if args.dry_run:
        print(f"[DRY-RUN] malformed_jsonl={malformed_jsonl}")
        print("[DRY-RUN] top selected categories:", dict(selected_cats.most_common(15)))
        for idx, it in enumerate(selected[:10], 1):
            print(f"  {idx:2d}. {it.category:14s} | stars={it.stars:5d} | score={it.priority_score:5.2f} | {it.id}")
        return 0

    if not selected:
        print("[AssetBatch] Nothing left to render.")
        return 0

    from playwright.async_api import async_playwright

    base_url = args.base_url.rstrip("/")
    base_host = (urlparse(base_url).hostname or "127.0.0.1").lower()
    allowed_hosts = {base_host, "127.0.0.1", "localhost"} | ALLOWED_CDN_HOSTS

    stop_event = asyncio.Event()
    interrupted = False

    def _on_sigint(_sig: int, _frame: Any) -> None:
        nonlocal interrupted
        interrupted = True
        stop_event.set()
        print("\n[AssetBatch] SIGINT received — draining workers and flushing checkpoint...", flush=True)

    signal.signal(signal.SIGINT, _on_sigint)

    queue: asyncio.Queue[ComponentItem] = asyncio.Queue()
    for it in selected:
        queue.put_nowait(it)

    outcomes: Counter[str] = Counter()
    category_saved: Counter[str] = Counter()
    render_times_ms: list[int] = []
    sample_rejections: list[dict[str, Any]] = []
    curated_winners: list[dict[str, Any]] = []
    processed_since_flush = 0
    done_saved_set = set(checkpoint.get("done_saved", []))

    def flush_checkpoint() -> None:
        checkpoint["updated_at"] = utc_iso_now()
        checkpoint["done_saved"] = sorted(done_saved_set)
        atomic_write_json(checkpoint_path, checkpoint)

    async def route_handler(route: Any) -> None:
        req = route.request
        url = req.url
        if url.startswith(("data:", "blob:", "about:")):
            await route.continue_()
            return
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        rtype = req.resource_type
        if host in {base_host, "127.0.0.1", "localhost"}:
            await route.continue_()
            return
        if rtype in BLOCKED_RESOURCE_TYPES or any(frag in host for frag in BLOCKED_DOMAIN_FRAGMENTS):
            await route.abort("blockedbyclient")
            return
        if host in ALLOWED_CDN_HOSTS:
            await route.continue_()
            return
        await route.abort("blockedbyclient")

    async def create_worker_page(browser: Any) -> tuple[Any, Any]:
        ctx = await browser.new_context(
            viewport={"width": 1280, "height": 720},
            device_scale_factor=1,
            reduced_motion="no-preference",
            color_scheme="dark",
        )
        await ctx.route("**/*", route_handler)
        await ctx.add_init_script(INIT_READY_SCRIPT)
        page = await ctx.new_page()
        return ctx, page

    async def worker(worker_idx: int, browser: Any) -> None:
        nonlocal processed_since_flush
        ctx, page = await create_worker_page(browser)
        renders_on_ctx = 0
        try:
            while not stop_event.is_set():
                try:
                    item = queue.get_nowait()
                except asyncio.QueueEmpty:
                    break

                start_ms = time.perf_counter()
                try:
                    if renders_on_ctx >= 75:
                        await ctx.close()
                        ctx, page = await create_worker_page(browser)
                        renders_on_ctx = 0

                    url = f"{base_url}/preview/{item.id}?theme=dark"
                    await page.goto(url, wait_until="domcontentloaded", timeout=args.timeout_ms)
                    elapsed_ms = int((time.perf_counter() - start_ms) * 1000)
                    rem_ms = max(500, args.timeout_ms - elapsed_ms)
                    await page.wait_for_function("() => window.__ASSET_READY__ === true", polling=50, timeout=rem_ms)
                    await page.wait_for_timeout(250)

                    telemetry = await page.evaluate(TELEMETRY_JS)
                    png_bytes = await page.screenshot(type="png", animations="allow", full_page=False, timeout=5000)
                    renders_on_ctx += 1

                    qa = evaluate_visual_qa_and_score(png_bytes, telemetry, item, dhash_index)
                    elapsed_total = int((time.perf_counter() - start_ms) * 1000)
                    render_times_ms.append(elapsed_total)

                    if not qa["ok"]:
                        reason = qa["reason"]
                        outcomes[f"rejected_{reason}"] += 1
                        checkpoint["rejected"][item.id] = reason
                        if len(sample_rejections) < 40:
                            sample_rejections.append({"id": item.id, **{k: v for k, v in qa.items() if k != "ok"}})
                    else:
                        safe_id = sanitize_filename_id(item.id)
                        dst = thumbs_dir / f"{safe_id}.png"
                        atomic_write_bytes(dst, png_bytes)
                        st = dst.stat()
                        dhash_index.append((qa["dhash_int"], item.id))
                        checkpoint["dhash_cache"][dst.name] = {
                            "size": st.st_size,
                            "mtime_ns": st.st_mtime_ns,
                            "dhash": qa["dhash_hex"],
                        }
                        done_saved_set.add(item.id)
                        outcomes["saved"] += 1
                        category_saved[item.category] += 1

                        if qa["score"] >= 9.0:
                            outcomes["curated_9plus"] += 1
                            curated_winners.append(
                                {
                                    "id": item.id,
                                    "name": item.name,
                                    "category": item.category,
                                    "stars": item.stars,
                                    "tier": item.tier,
                                    "score": qa["score"],
                                    "thumb_path": str(dst),
                                    "thumb_bytes": st.st_size,
                                    "dhash64": qa["dhash_hex"],
                                    "pixel_metrics": qa["pixel_metrics"],
                                    "dom_metrics": qa["dom_metrics"],
                                    "rendered_at": utc_iso_now(),
                                }
                            )
                except asyncio.TimeoutError:
                    outcomes["failed_timeout"] += 1
                    checkpoint["failed"][item.id] = f"timeout_{args.timeout_ms}ms"
                except Exception as exc:
                    msg = str(exc)
                    if "Timeout" in type(exc).__name__ or "Timeout" in msg:
                        outcomes["failed_timeout"] += 1
                        checkpoint["failed"][item.id] = f"timeout_{args.timeout_ms}ms"
                    else:
                        outcomes["failed_exception"] += 1
                        checkpoint["failed"][item.id] = f"{type(exc).__name__}: {msg[:120]}"
                        try:
                            await ctx.close()
                        except Exception:
                            pass
                        ctx, page = await create_worker_page(browser)
                        renders_on_ctx = 0
                finally:
                    processed_since_flush += 1
                    if processed_since_flush >= 20:
                        processed_since_flush = 0
                        flush_checkpoint()
                        total_done = sum(outcomes.values())
                        print(
                            f"[AssetBatch] progress={total_done}/{len(selected)} "
                            f"saved={outcomes['saved']} 9+={outcomes['curated_9plus']} "
                            f"dup={outcomes['rejected_duplicate_dhash']} err={outcomes['failed_timeout'] + outcomes['failed_exception']}",
                            flush=True,
                        )
                    queue.task_done()
        finally:
            try:
                await ctx.close()
            except Exception:
                pass

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=LAUNCH_ARGS)
            try:
                workers = [asyncio.create_task(worker(i, browser)) for i in range(max(1, args.workers))]
                await asyncio.gather(*workers)
            finally:
                await browser.close()
    finally:
        flush_checkpoint()
        total_curated = merge_and_write_curated(out_curated, curated_winners)
        wall_sec = round(time.perf_counter() - t0, 2)
        sorted_ms = sorted(render_times_ms)
        p50 = sorted_ms[len(sorted_ms) // 2] if sorted_ms else 0
        p95 = sorted_ms[int(len(sorted_ms) * 0.95)] if sorted_ms else 0

        report = {
            "schema_version": 1,
            "run_id": run_id,
            "started_at": started_at,
            "finished_at": utc_iso_now(),
            "interrupted": interrupted,
            "numpy_enabled": HAS_NUMPY,
            "config": {
                "limit": args.limit,
                "workers": args.workers,
                "base_url": base_url,
                "timeout_ms": args.timeout_ms,
                "settle_ms": 250,
                "min_png_bytes": 4500,
                "dhash_max_hamming": 4,
            },
            "corpus_summary": {
                "verified_total": len(corpus),
                "existing_valid_thumbs": len(valid_ids),
                "unrendered_verified": len(candidates),
                "selected_this_run": len(selected),
                "malformed_jsonl_lines": malformed_jsonl,
            },
            "outcomes": dict(outcomes),
            "total_curated_9plus": total_curated,
            "category_saved_counts": dict(category_saved.most_common()),
            "timing_ms": {"p50_render": p50, "p95_render": p95, "wall_seconds": wall_sec},
            "report_path_used": str(out_report),
            "fallback_used": False,
            "sample_rejections": sample_rejections,
        }
        try:
            atomic_write_json(out_report, report)
        except OSError:
            fallback_path = Path(r"E:\Asset\verified\batch_500_report.json")
            report["report_path_used"] = str(fallback_path)
            report["fallback_used"] = True
            atomic_write_json(fallback_path, report)
            print(f"[AssetBatch] WARNING: Could not write {out_report}; fell back to {fallback_path}")

        print(
            f"[AssetBatch] DONE wall={wall_sec}s saved={outcomes['saved']} "
            f"curated_9plus={outcomes['curated_9plus']} (total={total_curated}) "
            f"report={report['report_path_used']}"
        )
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="High-performance async batch renderer for Asset Studio.")
    p.add_argument("--limit", type=int, default=500)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--base-url", default="http://127.0.0.1:8787")
    p.add_argument("--csv", default=r"E:\Asset\verified\qa_showcase_passed.csv")
    p.add_argument("--jsonl-glob", default=r"E:\Asset\components\components_part_*.jsonl")
    p.add_argument("--thumbs-dir", default=r"E:\Asset\web\public\thumbs")
    p.add_argument("--out-curated", default=r"E:\Asset\verified\curated_9plus_showcase.json")
    p.add_argument("--out-report", default=r"G:\My Drive\Asset\qa_videos\batch_500_report.json")
    p.add_argument("--checkpoint", default=r"E:\Asset\verified\fast_batch_render_checkpoint.json")
    p.add_argument("--timeout-ms", type=int, default=8500)
    p.add_argument("--dry-run", action="store_true")
    return p.parse_args(argv)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    args = parse_args()
    if sys.platform == "win32":
        return asyncio.run(run_batch_async(args), loop_factory=asyncio.ProactorEventLoop)
    return asyncio.run(run_batch_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
