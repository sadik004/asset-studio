#!/usr/bin/env python3
"""Colab Pro L4 4-Pillar Public Motion UI Research Pipeline (Zero-Login, No Local VLM).

Collects strictly public, zero-login CSS Design DNA and multi-frame motion deltas
(entrance, 5-point hover sweep, wheel scroll) across 6 top public Motion UI libraries:
  1. pro.reactbits.dev
  2. ui.aceternity.com
  3. magicui.design
  4. motion-primitives.com
  5. www.cult-ui.com
  6. eldoraui.site

Outputs:
  - /tmp/four_pillar_checkpoint.jsonl          (atomic resume log)
  - /tmp/four_pillar_motion_research.json      (full dataset + 4-pillar & site summaries)
  - /tmp/four_pillar_motion_summary.csv        (tabular summary)
  - /tmp/four_pillar_motion_summary.md         (human-readable summary)
  - /tmp/four_pillar_motion_research.tar.gz    (packaged archive)

Optional upload:
  - Reads DNA_UPLOAD_URL (POST multipart `file`) and optional DNA_UPLOAD_TOKEN (Bearer).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import logging
import os
import random
import re
import tarfile
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Literal
from urllib.parse import urljoin, urlparse, urlunparse

import numpy as np
import requests
from PIL import Image
from playwright.async_api import (
    Browser,
    BrowserContext,
    Error as PlaywrightError,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    async_playwright,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("colab_4pillar")

# ---------------------------------------------------------------------------
# 1. Configuration & Constants
# ---------------------------------------------------------------------------

Pillar = Literal["components", "blocks", "app_ui", "templates"]
PILLARS: tuple[Pillar, ...] = ("components", "blocks", "app_ui", "templates")

CONCURRENCY: int = max(1, int(os.environ.get("MOTION_CONCURRENCY", "14")))
CONTEXT_RECYCLE_EVERY: int = max(1, int(os.environ.get("MOTION_CONTEXT_RECYCLE", "40")))
PAGE_TIMEOUT_MS: int = max(5_000, int(os.environ.get("MOTION_PAGE_TIMEOUT_MS", "25000")))
MAX_URLS_PER_SITE: int = max(10, int(os.environ.get("MOTION_MAX_URLS_PER_SITE", "90")))
BLOCK_FONT_TRACKERS: bool = os.environ.get("MOTION_BLOCK_FONT_TRACKERS", "0") == "1"

CHECKPOINT_PATH = Path(os.environ.get("MOTION_CHECKPOINT_PATH", "/tmp/four_pillar_checkpoint.jsonl"))
SUMMARY_JSON_PATH = Path(os.environ.get("MOTION_SUMMARY_JSON_PATH", "/tmp/four_pillar_motion_research.json"))
SUMMARY_CSV_PATH = Path(os.environ.get("MOTION_SUMMARY_CSV_PATH", "/tmp/four_pillar_motion_summary.csv"))
SUMMARY_MD_PATH = Path(os.environ.get("MOTION_SUMMARY_MD_PATH", "/tmp/four_pillar_motion_summary.md"))
ARCHIVE_PATH = Path(os.environ.get("MOTION_ARCHIVE_PATH", "/tmp/four_pillar_motion_research.tar.gz"))

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

CHROMIUM_LAUNCH_ARGS: list[str] = [
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu-sandbox",
    "--disable-extensions",
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--disable-component-update",
    "--disable-breakpad",
    "--mute-audio",
    "--ignore-gpu-blocklist",
    "--enable-webgl",
]

DEFAULT_CONTEXT_OPTIONS: dict[str, Any] = {
    "user_agent": USER_AGENT,
    "viewport": {"width": 1280, "height": 720},
    "device_scale_factor": 1,
    "ignore_https_errors": True,
    "java_script_enabled": True,
}

BLOCKED_DOMAINS: tuple[str, ...] = (
    "google-analytics.com",
    "googletagmanager.com",
    "doubleclick.net",
    "googlesyndication.com",
    "googleadservices.com",
    "analytics.google.com",
    "connect.facebook.net",
    "analytics.tiktok.com",
    "snap.licdn.com",
    "px.ads.linkedin.com",
    "bat.bing.com",
    "hotjar.com",
    "fullstory.com",
    "clarity.ms",
    "mixpanel.com",
    "segment.io",
    "segment.com",
    "amplitude.com",
    "heapanalytics.com",
    "plausible.io",
    "us.i.posthog.com",
    "app.posthog.com",
    "sentry.io",
    "intercom.io",
    "widget.intercom.io",
    "crisp.chat",
    "js.driftt.com",
    "cdn.rudderlabs.com",
)

FONT_TRACKER_DOMAINS: tuple[str, ...] = (
    "use.typekit.net",
    "p.typekit.net",
    "fast.fonts.net",
)

# ---------------------------------------------------------------------------
# 2. Public Site Configs & 4-Pillar Auto-Discovery
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SiteConfig:
    base_url: str
    seed_paths: tuple[str, ...]
    sitemap_url: str | None = None
    include_prefixes: tuple[str, ...] = ()
    extra_exclude_prefixes: tuple[str, ...] = ()
    allow_www_alias: bool = True
    max_crawl_pages: int = 12
    wait_ms: int = 800
    notes: str = field(default="")


SITE_CONFIGS: dict[str, SiteConfig] = {
    "reactbits_pro": SiteConfig(
        base_url="https://pro.reactbits.dev",
        seed_paths=(
            "/docs/components",
            "/docs/blocks",
            "/docs/app-ui",
            "/docs/templates",
            "/blocks",
            "/components",
            "/templates",
        ),
        sitemap_url="https://pro.reactbits.dev/sitemap.xml",
        include_prefixes=(
            "/docs/components",
            "/docs/blocks",
            "/docs/app-ui",
            "/docs/templates",
            "/components",
            "/blocks",
            "/app-ui",
            "/templates",
        ),
        extra_exclude_prefixes=("/profile", "/app-ui-lab", "/particle-lab"),
    ),
    "aceternity": SiteConfig(
        base_url="https://ui.aceternity.com",
        seed_paths=("/components", "/templates", "/blocks"),
        sitemap_url="https://ui.aceternity.com/sitemap.xml",
        include_prefixes=("/components", "/templates", "/blocks"),
    ),
    "magicui": SiteConfig(
        base_url="https://magicui.design",
        seed_paths=("/docs/components", "/docs/templates"),
        sitemap_url="https://magicui.design/sitemap.xml",
        include_prefixes=("/docs/components", "/docs/templates"),
        extra_exclude_prefixes=("/_next/", "/public/", "/blog"),
    ),
    "motion_primitives": SiteConfig(
        base_url="https://motion-primitives.com",
        seed_paths=("/docs",),
        sitemap_url="https://motion-primitives.com/sitemap.xml",
        include_prefixes=("/docs/",),
    ),
    "cult_ui": SiteConfig(
        base_url="https://www.cult-ui.com",
        seed_paths=("/docs/components", "/templates"),
        sitemap_url="https://www.cult-ui.com/sitemap.xml",
        include_prefixes=("/docs/components", "/templates"),
        extra_exclude_prefixes=("/code/", "/llm/"),
    ),
    "eldoraui": SiteConfig(
        base_url="https://eldoraui.site",
        seed_paths=("/docs/components", "/docs/sections", "/docs/templates"),
        sitemap_url="https://eldoraui.site/sitemap.xml",
        include_prefixes=("/docs/components", "/docs/sections", "/docs/templates"),
        extra_exclude_prefixes=("/_next/", "/public/"),
    ),
}

SKIP_PATH_PREFIXES: tuple[str, ...] = (
    "/login",
    "/signin",
    "/sign-in",
    "/signup",
    "/sign-up",
    "/auth",
    "/pricing",
    "/checkout",
    "/account",
    "/billing",
    "/api/",
    "/_next/",
    "/cdn-cgi/",
    "/privacy",
    "/terms",
    "/changelog",
    "/installation",
    "/mcp",
    "/llms",
    "/story",
    "/legacy",
    "/theming",
)

STATIC_EXTENSIONS: tuple[str, ...] = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico",
    ".css", ".js", ".mjs", ".cjs", ".map", ".json", ".xml", ".txt",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".pdf", ".zip", ".gz", ".tar", ".mp4", ".webm", ".mov", ".mp3", ".wav",
)

_TEMPLATE_PATH_MARKERS = ("/templates/", "/template/")
_TEMPLATE_KEYWORDS = ("template", "templates", "landing", "portfolio", "saas")
_APP_UI_PATH_MARKERS = ("/app-ui/", "/app_ui/")
_APP_UI_KEYWORDS = (
    "chat", "command", "sidebar", "dashboard", "auth",
    "modal", "dock", "panel", "activity",
)
_BLOCK_PATH_MARKERS = ("/blocks/", "/block/", "/sections/", "/section/")
_BLOCK_KEYWORDS = (
    "hero", "bento", "pricing", "footer", "cta", "testimonial",
    "testimonials", "navbar", "navbars", "header", "faq", "logo-cloud",
    "feature-section", "stats",
)
_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")


def classify_pillar(url: str) -> Pillar:
    """Deterministically classify a normalized URL into one of the 4 pillars."""
    parsed = urlparse(url)
    path = f"/{parsed.path.strip('/').lower()}/"
    slug_tokens = {t for t in _TOKEN_SPLIT_RE.split(path) if t}

    if any(m in path for m in _TEMPLATE_PATH_MARKERS):
        return "templates"
    if any(m in path for m in _APP_UI_PATH_MARKERS):
        return "app_ui"
    if any(m in path for m in _BLOCK_PATH_MARKERS):
        return "blocks"

    if any(k in slug_tokens for k in _TEMPLATE_KEYWORDS):
        return "templates"
    if any(k in slug_tokens for k in _APP_UI_KEYWORDS):
        return "app_ui"
    if any(k in slug_tokens or (("-" in k) and (k in path)) for k in _BLOCK_KEYWORDS):
        return "blocks"
    return "components"


def _canonical_host(netloc: str, allow_www_alias: bool) -> str:
    host = netloc.lower().split(":")[0]
    if allow_www_alias and host.startswith("www."):
        return host[4:]
    return host


def _is_skipped_path(path: str, extra_excludes: tuple[str, ...]) -> bool:
    low = path.lower()
    if low.endswith(STATIC_EXTENSIONS):
        return True
    padded = low if low.startswith("/") else f"/{low}"
    for pref in SKIP_PATH_PREFIXES + extra_excludes:
        p = pref.lower()
        if p.endswith("/"):
            if padded.startswith(p) or f"/{p.lstrip('/')}" in padded:
                return True
        else:
            if padded == p or padded.startswith(p + "/"):
                return True
    if re.search(r"/(login|signin|signup|checkout|billing|account)(-and-|[-/])", padded):
        return True
    return False


def normalize_and_filter_url(raw_url: str, cfg: SiteConfig) -> str | None:
    """Return normalized public same-origin URL (no query/hash), or None if excluded."""
    if not raw_url:
        return None
    raw = raw_url.strip()
    if raw.startswith(("mailto:", "tel:", "javascript:", "data:", "#")):
        return None

    absolute = urljoin(cfg.base_url.rstrip("/") + "/", raw)
    parsed = urlparse(absolute)
    if parsed.scheme not in ("http", "https"):
        return None

    base_host = _canonical_host(urlparse(cfg.base_url).netloc, cfg.allow_www_alias)
    if _canonical_host(parsed.netloc, cfg.allow_www_alias) != base_host:
        return None

    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    if path == "/" or _is_skipped_path(path, cfg.extra_exclude_prefixes):
        return None

    if cfg.include_prefixes:
        if not any(
            path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/")
            for p in cfg.include_prefixes
        ):
            return None

    base_parsed = urlparse(cfg.base_url)
    return urlunparse((base_parsed.scheme, base_parsed.netloc, path, "", "", ""))


def _parse_sitemap_xml(xml_text: str) -> tuple[list[str], list[str]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return [], []
    tag = root.tag.lower().rsplit("}", 1)[-1]
    locs = [
        el.text.strip()
        for el in root.iter()
        if el.tag.lower().rsplit("}", 1)[-1] == "loc" and el.text and el.text.strip()
    ]
    if tag == "sitemapindex":
        return [], locs
    return locs, []


async def _fetch_sitemap_urls(
    context: BrowserContext, cfg: SiteConfig, max_nested: int = 8
) -> list[str]:
    if not cfg.sitemap_url:
        return []
    found: list[str] = []
    queue = [cfg.sitemap_url]
    seen_sitemaps: set[str] = set()

    while queue and len(seen_sitemaps) < max_nested:
        sm_url = queue.pop(0)
        if sm_url in seen_sitemaps:
            continue
        seen_sitemaps.add(sm_url)
        try:
            resp = await context.request.get(
                sm_url,
                timeout=15_000,
                headers={"User-Agent": USER_AGENT, "Accept": "application/xml,text/xml,*/*"},
            )
            if not resp.ok:
                continue
            page_locs, nested_locs = _parse_sitemap_xml(await resp.text())
            found.extend(page_locs)
            for nxt in nested_locs:
                if nxt not in seen_sitemaps:
                    queue.append(nxt)
        except Exception:
            continue
    return found


async def _extract_page_links(page: Page, url: str, wait_ms: int) -> list[str]:
    try:
        resp = await page.goto(url, wait_until="domcontentloaded", timeout=20_000)
        if resp is None or resp.status >= 400:
            return []
        if wait_ms > 0:
            await page.wait_for_timeout(wait_ms)
        hrefs: list[str] = await page.eval_on_selector_all(
            "a[href]",
            "els => els.map(e => e.href || e.getAttribute('href') || '').filter(Boolean)",
        )
        return hrefs
    except Exception:
        return []


def _balance_by_pillar(urls: set[str], max_urls: int) -> list[dict[str, str]]:
    """Round-robin sample across the 4 pillars so one pillar doesn't starve others."""
    buckets: dict[Pillar, list[str]] = defaultdict(list)
    for u in sorted(urls):
        buckets[classify_pillar(u)].append(u)

    selected: list[dict[str, str]] = []
    idx = 0
    while len(selected) < max_urls:
        progressed = False
        for pillar in PILLARS:
            bucket = buckets.get(pillar)
            if bucket and idx < len(bucket):
                selected.append({"url": bucket[idx], "pillar": pillar})
                progressed = True
                if len(selected) >= max_urls:
                    break
        if not progressed:
            break
        idx += 1
    return selected


async def discover_site_urls(
    browser: Browser,
    site_key: str,
    cfg: SiteConfig,
    max_urls: int = MAX_URLS_PER_SITE,
) -> list[dict[str, Any]]:
    """Discover up to max_urls public zero-login URLs per site via sitemap + DOM fallback."""
    discovered: dict[str, str] = {}
    seed_urls = [urljoin(cfg.base_url.rstrip("/") + "/", p.lstrip("/")) for p in cfg.seed_paths]
    seed_set = {
        norm for s in seed_urls if (norm := normalize_and_filter_url(s, cfg)) is not None
    }

    context = await browser.new_context(
        user_agent=USER_AGENT,
        viewport={"width": 1280, "height": 720},
        ignore_https_errors=True,
    )
    try:
        for raw in await _fetch_sitemap_urls(context, cfg):
            norm = normalize_and_filter_url(raw, cfg)
            if norm and norm not in seed_set and norm not in discovered:
                discovered[norm] = "sitemap"

        if len(discovered) < max_urls:
            page = await context.new_page()
            await page.route(
                "**/*",
                lambda route: route.abort()
                if route.request.resource_type in ("image", "media", "font")
                else route.continue_(),
            )
            crawl_queue: list[str] = list(dict.fromkeys(seed_urls))
            visited: set[str] = set()
            crawl_cap = max(cfg.max_crawl_pages, len(crawl_queue))

            while crawl_queue and len(visited) < crawl_cap and len(discovered) < max_urls * 2:
                target = crawl_queue.pop(0)
                if target in visited:
                    continue
                visited.add(target)
                for href in await _extract_page_links(page, target, cfg.wait_ms):
                    norm = normalize_and_filter_url(href, cfg)
                    if not norm:
                        continue
                    if norm not in seed_set and norm not in discovered:
                        discovered[norm] = "dom"
                    depth = len([seg for seg in urlparse(norm).path.split("/") if seg])
                    if depth <= 2 and norm not in visited and norm not in crawl_queue:
                        crawl_queue.append(norm)
            await page.close()
    finally:
        await context.close()

    pool = set(discovered.keys()) if discovered else set(seed_set)
    balanced = _balance_by_pillar(pool, max_urls=max_urls)
    logger.info("Discovered %d balanced public URLs for %s", len(balanced), site_key)
    return [
        {
            "site": site_key,
            "url": item["url"],
            "pillar": item["pillar"],
            "source": discovered.get(item["url"], "seed"),
        }
        for item in balanced
    ]


async def discover_all_sites(
    browser: Browser,
    configs: dict[str, SiteConfig] = SITE_CONFIGS,
    max_urls_per_site: int = MAX_URLS_PER_SITE,
) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(3)

    async def _run_one(key: str, cfg: SiteConfig) -> list[dict[str, Any]]:
        async with sem:
            return await discover_site_urls(browser, key, cfg, max_urls=max_urls_per_site)

    results = await asyncio.gather(*[_run_one(k, c) for k, c in configs.items()])
    return [row for batch in results for row in batch]


# ---------------------------------------------------------------------------
# 3. Single-Pass Computed CSS Design DNA + Multi-Frame Motion Delta Capture
# ---------------------------------------------------------------------------

DESIGN_DNA_JS = r"""
() => {
  const skipTransparent = (c) => {
    if (!c) return true;
    const s = c.trim().toLowerCase();
    return (
      s === "transparent" ||
      s === "none" ||
      s === "rgba(0, 0, 0, 0)" ||
      /^rgba\(\s*0\s*,\s*0\s*,\s*0\s*,\s*0(?:\.0+)?\s*\)$/.test(s) ||
      /\/\s*0(?:\.0+)?\s*\)$/.test(s)
    );
  };

  const splitCssList = (val) => {
    if (!val) return [];
    const out = [];
    let buf = "";
    let depth = 0;
    for (const ch of val) {
      if (ch === "(") depth++;
      else if (ch === ")") depth = Math.max(0, depth - 1);
      if (ch === "," && depth === 0) {
        if (buf.trim()) out.push(buf.trim());
        buf = "";
      } else {
        buf += ch;
      }
    }
    if (buf.trim()) out.push(buf.trim());
    return out;
  };

  const bump = (map, key) => {
    if (!key) return;
    map.set(key, (map.get(key) || 0) + 1);
  };

  const topKeys = (map, n) =>
    Array.from(map.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, n)
      .map(([k]) => k);

  const normalizeRadius = (r) => {
    const m = /^([0-9.eE+-]+)px$/.exec(r);
    if (m && parseFloat(m[1]) >= 9999) return "9999px";
    return r;
  };

  const isZeroDuration = (d) => {
    const m = /^([0-9.]+)(ms|s)$/.exec((d || "").trim());
    return !m || parseFloat(m[1]) === 0;
  };

  const body = document.body || document.documentElement;
  const bodyCs = body ? getComputedStyle(body) : null;
  const htmlCs = getComputedStyle(document.documentElement);

  const bodyBg =
    bodyCs && !skipTransparent(bodyCs.backgroundColor)
      ? bodyCs.backgroundColor
      : htmlCs.backgroundColor || "transparent";
  const bodyColor = bodyCs ? bodyCs.color : htmlCs.color;

  const h1 = document.querySelector("h1");
  const h1Cs = h1 ? getComputedStyle(h1) : null;

  const surfaceCounts = new Map();
  const borderCounts = new Map();
  const fontCounts = new Map();
  const blurSet = new Set();
  const radiiCounts = new Map();
  const transitionCounts = new Map();
  const keyframeSet = new Set();
  const gridColCounts = new Map();
  const sectionPadCounts = new Map();
  let transform3dCount = 0;

  const canvasCount = document.querySelectorAll("canvas").length;
  const svgCount = document.querySelectorAll("svg").length;

  const candidates = document.querySelectorAll(
    "body, main, header, nav, footer, section, article, aside, div, a, button, span, h1, h2, h3, p, ul, li, form, input, img, figure"
  );
  const limit = Math.min(candidates.length, 1200);
  const surfaceTags = new Set(["SECTION", "ARTICLE", "ASIDE", "DIV", "MAIN", "HEADER", "FOOTER", "NAV"]);
  const sectionTags = new Set(["SECTION", "ARTICLE", "MAIN", "HEADER", "FOOTER"]);

  for (let i = 0; i < limit; i++) {
    const el = candidates[i];
    const cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden") continue;

    if (surfaceTags.has(el.tagName)) {
      const bg = cs.backgroundColor;
      if (!skipTransparent(bg) && bg !== bodyBg) bump(surfaceCounts, bg);
    }

    const bSides = [
      [cs.borderTopWidth, cs.borderTopColor],
      [cs.borderRightWidth, cs.borderRightColor],
      [cs.borderBottomWidth, cs.borderBottomColor],
      [cs.borderLeftWidth, cs.borderLeftColor],
    ];
    for (const [w, c] of bSides) {
      if (parseFloat(w) > 0 && !skipTransparent(c)) bump(borderCounts, c);
    }

    if (cs.fontFamily) {
      for (const raw of splitCssList(cs.fontFamily)) {
        const clean = raw.replace(/^['"]+|['"]+$/g, "").trim();
        if (clean && !["sans-serif", "serif", "monospace", "system-ui", "cursive", "fantasy"].includes(clean.toLowerCase())) {
          bump(fontCounts, clean);
        }
      }
    }

    const bf = cs.backdropFilter || cs.webkitBackdropFilter || "";
    if (bf && bf !== "none") {
      const matches = bf.match(/blur\([^)]+\)/gi);
      if (matches) matches.forEach((m) => blurSet.add(m.replace(/\s+/g, "")));
    }

    const br = cs.borderTopLeftRadius;
    if (br && br !== "0px") {
      const norm = normalizeRadius(br.split(" ")[0]);
      if (norm !== "0px") bump(radiiCounts, norm);
    }

    const durs = splitCssList(cs.transitionDuration);
    const fns = splitCssList(cs.transitionTimingFunction);
    for (let j = 0; j < durs.length; j++) {
      const d = durs[j];
      if (!isZeroDuration(d)) {
        const fn = fns[j] || fns[fns.length - 1] || "ease";
        bump(transitionCounts, `${d} ${fn}`);
      }
    }

    const aNames = splitCssList(cs.animationName);
    const aDurs = splitCssList(cs.animationDuration);
    const aFns = splitCssList(cs.animationTimingFunction);
    for (let j = 0; j < aNames.length; j++) {
      const name = aNames[j];
      if (name && name !== "none") {
        const dur = aDurs[j] || aDurs[0] || "0s";
        const fn = aFns[j] || aFns[0] || "ease";
        keyframeSet.add(`${name} (${dur} ${fn})`);
      }
    }

    const tr = cs.transform || "";
    const persp = cs.perspective || "none";
    if (tr.includes("matrix3d") || persp !== "none" || cs.transformStyle === "preserve-3d") {
      transform3dCount++;
    }

    if (cs.display === "grid" || cs.display === "inline-grid") {
      const gtc = cs.gridTemplateColumns;
      if (gtc && gtc !== "none") {
        const cols = gtc.trim().split(/\s+(?![^(]*\))/).length;
        if (cols > 0) bump(gridColCounts, cols);
      }
    }

    if (sectionTags.has(el.tagName)) {
      const pt = parseFloat(cs.paddingTop) || 0;
      const pb = parseFloat(cs.paddingBottom) || 0;
      if (pt >= 16 || pb >= 16) bump(sectionPadCounts, `${Math.round(pt)}px / ${Math.round(pb)}px`);
    }
  }

  return {
    body_bg: bodyBg,
    body_color: bodyColor,
    surface_colors: topKeys(surfaceCounts, 8),
    border_colors: topKeys(borderCounts, 6),
    h1_size: h1Cs ? h1Cs.fontSize : null,
    h1_weight: h1Cs ? h1Cs.fontWeight : null,
    h1_tracking: h1Cs ? h1Cs.letterSpacing : null,
    font_families: topKeys(fontCounts, 8),
    backdrop_filters: Array.from(blurSet).slice(0, 12),
    border_radii: topKeys(radiiCounts, 10),
    transition_curves: topKeys(transitionCounts, 12),
    keyframe_animations: Array.from(keyframeSet).slice(0, 12),
    transform3d_count: transform3dCount,
    canvas_count: canvasCount,
    svg_count: svgCount,
    grid_columns: Array.from(gridColCounts.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, 8)
      .map(([cols, count]) => ({ columns: cols, count })),
    section_padding: topKeys(sectionPadCounts, 6),
  };
}
"""


def _to_gray_array(png_bytes: bytes, size: tuple[int, int] = (320, 180)) -> np.ndarray:
    with Image.open(io.BytesIO(png_bytes)) as img:
        return np.asarray(
            img.convert("L").resize(size, Image.Resampling.BILINEAR),
            dtype=np.float32,
        )


def frame_diff_stats(
    before_png: bytes,
    after_png: bytes,
    size: tuple[int, int] = (320, 180),
) -> dict[str, float]:
    """Compute 320x180 grayscale mean absolute pixel diff (0..255), brightness, contrast std."""
    a = _to_gray_array(before_png, size=size)
    b = _to_gray_array(after_png, size=size)
    return {
        "delta": round(float(np.mean(np.abs(b - a))), 3),
        "mean_brightness": round(float(np.mean(b)), 2),
        "contrast_std": round(float(np.std(b)), 2),
    }


async def _get_hover_sweep_points(page: Page) -> list[tuple[float, float]]:
    box = await page.evaluate(
        """() => {
          const vw = window.innerWidth || 1280;
          const vh = window.innerHeight || 720;
          const selectors = [
            "[data-preview]", "[class*='preview']", "main section",
            "main", "[role='main']", "section", "article"
          ];
          for (const sel of selectors) {
            for (const el of document.querySelectorAll(sel)) {
              const r = el.getBoundingClientRect();
              const visTop = Math.max(0, r.top);
              const visBot = Math.min(vh, r.bottom);
              const visLeft = Math.max(0, r.left);
              const visRight = Math.min(vw, r.right);
              const w = visRight - visLeft;
              const h = visBot - visTop;
              if (w >= 260 && h >= 180) return { x: visLeft, y: visTop, w, h };
            }
          }
          return { x: vw * 0.15, y: vh * 0.15, w: vw * 0.70, h: vh * 0.65 };
        }"""
    )
    x0, y0, w, h = box["x"], box["y"], box["w"], box["h"]
    return [
        (x0 + 0.22 * w, y0 + 0.50 * h),
        (x0 + 0.50 * w, y0 + 0.50 * h),
        (x0 + 0.78 * w, y0 + 0.50 * h),
        (x0 + 0.50 * w, y0 + 0.28 * h),
        (x0 + 0.50 * w, y0 + 0.72 * h),
    ]


async def capture_page_telemetry(
    context: BrowserContext,
    item: dict[str, Any],
    timeout_ms: int = PAGE_TIMEOUT_MS,
) -> dict[str, Any]:
    """Capture 3 motion deltas (entrance, hover sweep, wheel scroll) + CSS Design DNA."""
    url = str(item["url"])
    site = str(item.get("site", "unknown"))
    pillar = str(item.get("pillar", classify_pillar(url)))
    source = str(item.get("source", "unknown"))
    t_start = time.monotonic()

    result: dict[str, Any] = {
        "site": site,
        "pillar": pillar,
        "source": source,
        "url": url,
        "final_url": None,
        "http_status": None,
        "ok": False,
        "error": None,
        "elapsed_sec": 0.0,
        "motion": None,
        "design_dna": None,
    }

    page: Page | None = None
    try:
        page = await context.new_page()
        page.set_default_timeout(timeout_ms)

        response = await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        status = response.status if response else None
        result["http_status"] = status
        result["final_url"] = page.url

        if status is None or status != 200:
            result["error"] = f"non_200_status:{status}"
            return result

        shot_opts: dict[str, Any] = {
            "type": "png",
            "animations": "allow",
            "timeout": min(timeout_ms, 10_000),
        }

        # 1) entrance_delta: t=0.35s vs t=1.25s after DOMContentLoaded
        await asyncio.sleep(0.35)
        f_t035 = await page.screenshot(**shot_opts)
        await asyncio.sleep(0.90)
        f_t125 = await page.screenshot(**shot_opts)
        entrance = frame_diff_stats(f_t035, f_t125)

        # 2) hover_delta: before vs after 5-point sweep across primary preview/hero region
        points = await _get_hover_sweep_points(page)
        f_hover_before = await page.screenshot(**shot_opts)
        for px, py in points:
            await page.mouse.move(px, py, steps=2)
            await asyncio.sleep(0.06)
        await asyncio.sleep(0.15)
        f_hover_after = await page.screenshot(**shot_opts)
        hover = frame_diff_stats(f_hover_before, f_hover_after)

        # 3) scroll_delta: before vs after wheel(0, 480) + 350ms settle
        f_scroll_before = await page.screenshot(**shot_opts)
        await page.mouse.wheel(0, 480)
        await asyncio.sleep(0.35)
        f_scroll_after = await page.screenshot(**shot_opts)
        scroll = frame_diff_stats(f_scroll_before, f_scroll_after)

        result["motion"] = {
            "entrance_delta": entrance["delta"],
            "hover_delta": hover["delta"],
            "scroll_delta": scroll["delta"],
            "total_motion_delta": round(entrance["delta"] + hover["delta"] + scroll["delta"], 3),
            "mean_brightness": entrance["mean_brightness"],
            "contrast_std": entrance["contrast_std"],
        }
        result["design_dna"] = await page.evaluate(DESIGN_DNA_JS)
        result["ok"] = True

    except PlaywrightTimeoutError as exc:
        result["error"] = f"timeout:{str(exc)[:200]}"
    except PlaywrightError as exc:
        result["error"] = f"playwright_error:{exc.__class__.__name__}: {str(exc)[:200]}"
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"unexpected:{exc.__class__.__name__}: {str(exc)[:200]}"
    finally:
        if page is not None:
            try:
                await page.close()
            except Exception:  # noqa: BLE001
                pass
        result["elapsed_sec"] = round(time.monotonic() - t_start, 2)

    return result


# ---------------------------------------------------------------------------
# 4. Atomic Checkpoint-Resume & Worker Context Recycling
# ---------------------------------------------------------------------------

def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp_path, path)


def load_checkpoint(checkpoint_path: Path = CHECKPOINT_PATH) -> tuple[list[dict[str, Any]], set[str]]:
    if not checkpoint_path.exists():
        return [], set()
    by_url: dict[str, dict[str, Any]] = {}
    with checkpoint_path.open("r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                logger.warning("Skipping malformed checkpoint line %d", line_no)
                continue
            if isinstance(rec, dict) and isinstance(rec.get("url"), str) and rec["url"]:
                by_url[rec["url"]] = rec
    return list(by_url.values()), set(by_url.keys())


async def append_checkpoint(
    checkpoint_path: Path,
    record: dict[str, Any],
    lock: asyncio.Lock,
) -> None:
    payload = (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")

    def _write_sync() -> None:
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(checkpoint_path), os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o644)
        try:
            os.write(fd, payload)
            os.fsync(fd)
        finally:
            os.close(fd)

    async with lock:
        await asyncio.to_thread(_write_sync)


def should_block_url(url: str, block_font_trackers: bool = BLOCK_FONT_TRACKERS) -> bool:
    lowered = url.lower()
    domains = BLOCKED_DOMAINS + (FONT_TRACKER_DOMAINS if block_font_trackers else ())
    return any(domain in lowered for domain in domains)


async def _install_route_filter(context: BrowserContext, block_font_trackers: bool = BLOCK_FONT_TRACKERS) -> None:
    async def _handle_route(route: Any) -> None:
        req = route.request
        if req.resource_type in {"media"} or should_block_url(req.url, block_font_trackers=block_font_trackers):
            await route.abort()
            return
        await route.continue_()

    await context.route("**/*", _handle_route)


class _WorkerContextHolder:
    """Owns one Playwright BrowserContext per worker and recycles it every N pages."""

    def __init__(
        self,
        browser: Browser,
        recycle_every: int = CONTEXT_RECYCLE_EVERY,
        context_options: dict[str, Any] | None = None,
        block_font_trackers: bool = BLOCK_FONT_TRACKERS,
    ) -> None:
        self._browser = browser
        self._recycle_every = max(1, recycle_every)
        self._context_options = dict(DEFAULT_CONTEXT_OPTIONS if context_options is None else context_options)
        self._block_font_trackers = block_font_trackers
        self._context: BrowserContext | None = None
        self._pages_used: int = 0

    async def get_context(self) -> BrowserContext:
        if self._context is None or self._pages_used >= self._recycle_every:
            await self.recycle()
        self._pages_used += 1
        assert self._context is not None
        return self._context

    async def recycle(self) -> None:
        if self._context is not None:
            try:
                await self._context.close()
            except Exception:  # noqa: BLE001
                pass
            finally:
                self._context = None
        self._context = await self._browser.new_context(**self._context_options)
        await _install_route_filter(self._context, block_font_trackers=self._block_font_trackers)
        self._pages_used = 0

    async def close(self) -> None:
        if self._context is not None:
            try:
                await self._context.close()
            except Exception:  # noqa: BLE001
                pass
            finally:
                self._context = None


# ---------------------------------------------------------------------------
# 5. Aggregation Summary Builder, Packager & Retrying Uploader
# ---------------------------------------------------------------------------

def _is_http_200(rec: dict[str, Any]) -> bool:
    status = rec.get("http_status", rec.get("status"))
    return status == 200 or (bool(rec.get("ok")) and status is None)


def _safe_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return None if num != num else num


def _extract_numeric(rec: dict[str, Any], *keys: str) -> float | None:
    for container in (rec, rec.get("motion")):
        if isinstance(container, dict):
            for key in keys:
                if key in container:
                    parsed = _safe_float(container[key])
                    if parsed is not None:
                        return parsed
    return None


def _has_feature_count(rec: dict[str, Any], count_key: str, bool_keys: tuple[str, ...]) -> bool:
    dna = rec.get("design_dna")
    if isinstance(dna, dict) and count_key in dna:
        try:
            return int(dna[count_key]) > 0
        except (TypeError, ValueError):
            pass
    for container in (rec, rec.get("motion"), dna):
        if isinstance(container, dict):
            for k in bool_keys:
                if k in container:
                    return bool(container[k])
    return False


def _extract_tokens(rec: dict[str, Any], *keys: str) -> Any:
    for container in (rec.get("design_dna"), rec, rec.get("design_tokens"), rec.get("tokens")):
        if isinstance(container, dict):
            for key in keys:
                if key in container and container[key] is not None:
                    return container[key]
    return None


def _update_counter(counter: Counter[str], raw: Any) -> None:
    if raw is None:
        return
    if isinstance(raw, dict):
        for k, v in raw.items():
            if k:
                try:
                    cnt = int(v)
                except (TypeError, ValueError):
                    continue
                if cnt > 0:
                    counter[str(k)] += cnt
    elif isinstance(raw, (list, tuple, set)):
        for item in raw:
            if isinstance(item, str) and item.strip():
                counter[item.strip()] += 1
            elif isinstance(item, dict):
                val = item.get("value") or item.get("name")
                if val:
                    counter[str(val)] += max(1, int(item.get("count", 1)))
    elif isinstance(raw, str) and raw.strip():
        counter[raw.strip()] += 1


def _top_list(counter: Counter[str], limit: int = 15) -> list[dict[str, Any]]:
    return [{"value": k, "count": v} for k, v in counter.most_common(limit)]


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _pct(hits: int, total: int) -> float:
    return round((hits / total) * 100.0, 2) if total else 0.0


def _summarize_group(rows: list[dict[str, Any]], top_n: int = 15) -> dict[str, Any]:
    ok_rows = [r for r in rows if _is_http_200(r)]
    pages_ok = len(ok_rows)

    entrance_vals: list[float] = []
    hover_vals: list[float] = []
    scroll_vals: list[float] = []
    canvas_hits = 0
    transform3d_hits = 0

    transitions: Counter[str] = Counter()
    radii: Counter[str] = Counter()
    fonts: Counter[str] = Counter()

    for r in ok_rows:
        if (v := _extract_numeric(r, "entrance_delta")) is not None:
            entrance_vals.append(v)
        if (v := _extract_numeric(r, "hover_delta")) is not None:
            hover_vals.append(v)
        if (v := _extract_numeric(r, "scroll_delta")) is not None:
            scroll_vals.append(v)

        if _has_feature_count(r, "canvas_count", ("has_canvas", "canvas", "webgl")):
            canvas_hits += 1
        if _has_feature_count(r, "transform3d_count", ("has_transform3d", "transform3d")):
            transform3d_hits += 1

        _update_counter(transitions, _extract_tokens(r, "transition_curves", "transitions"))
        _update_counter(radii, _extract_tokens(r, "border_radii", "radii"))
        _update_counter(fonts, _extract_tokens(r, "font_families", "fonts"))

    return {
        "pages_ok": pages_ok,
        "mean_entrance_delta": _mean(entrance_vals),
        "mean_hover_delta": _mean(hover_vals),
        "mean_scroll_delta": _mean(scroll_vals),
        "canvas_pct": _pct(canvas_hits, pages_ok),
        "transform3d_pct": _pct(transform3d_hits, pages_ok),
        "top_transitions": _top_list(transitions, top_n),
        "top_radii": _top_list(radii, top_n),
        "top_fonts": _top_list(fonts, top_n),
    }


def build_summary(
    records: Iterable[dict[str, Any]],
    *,
    mode: str = "no_local_vlm_4pillar_public_zero_login_telemetry",
    elapsed_sec: float = 0.0,
    total_discovered: int | None = None,
    concurrency: int = CONCURRENCY,
    output_path: Path = SUMMARY_JSON_PATH,
    top_n: int = 20,
) -> dict[str, Any]:
    rec_list = list(records)
    total_attempted = len(rec_list)
    total_http_200 = sum(1 for r in rec_list if _is_http_200(r))
    discovered = total_discovered if total_discovered is not None else total_attempted

    pillar_buckets: dict[str, list[dict[str, Any]]] = {p: [] for p in PILLARS}
    site_buckets: dict[str, list[dict[str, Any]]] = {}

    global_transitions: Counter[str] = Counter()
    global_animations: Counter[str] = Counter()
    global_fonts: Counter[str] = Counter()
    global_radii: Counter[str] = Counter()
    global_blurs: Counter[str] = Counter()
    global_surfaces: Counter[str] = Counter()
    global_borders: Counter[str] = Counter()

    for rec in rec_list:
        pillar = str(rec.get("pillar") or "components").lower()
        pillar_buckets.setdefault(pillar, []).append(rec)
        site = str(rec.get("site") or "unknown")
        site_buckets.setdefault(site, []).append(rec)

        if _is_http_200(rec):
            _update_counter(global_transitions, _extract_tokens(rec, "transition_curves", "transitions"))
            _update_counter(global_animations, _extract_tokens(rec, "keyframe_animations", "animations"))
            _update_counter(global_fonts, _extract_tokens(rec, "font_families", "fonts"))
            _update_counter(global_radii, _extract_tokens(rec, "border_radii", "radii"))
            _update_counter(global_blurs, _extract_tokens(rec, "backdrop_filters", "backdrop_blurs", "blurs"))
            _update_counter(global_surfaces, _extract_tokens(rec, "surface_colors", "surfaces"))
            _update_counter(global_borders, _extract_tokens(rec, "border_colors", "borders"))

    pillar_summary = {
        pillar: _summarize_group(rows, top_n=min(top_n, 15))
        for pillar, rows in pillar_buckets.items()
    }
    site_summary: dict[str, dict[str, Any]] = {}
    for site in sorted(site_buckets):
        rows = site_buckets[site]
        stats = _summarize_group(rows, top_n=10)
        stats["pages_attempted"] = len(rows)
        stats["pillars"] = sorted({str(r.get("pillar") or "unknown").lower() for r in rows})
        site_summary[site] = stats

    summary: dict[str, Any] = {
        "meta": {
            "mode": mode,
            "elapsed_sec": round(float(elapsed_sec), 2),
            "total_discovered": int(discovered),
            "total_attempted": int(total_attempted),
            "total_http_200": int(total_http_200),
            "concurrency": int(concurrency),
        },
        "pillar_summary": pillar_summary,
        "site_summary": site_summary,
        "global_top_transitions": _top_list(global_transitions, top_n),
        "global_top_animations": _top_list(global_animations, top_n),
        "global_top_fonts": _top_list(global_fonts, top_n),
        "global_top_radii": _top_list(global_radii, top_n),
        "global_top_blurs": _top_list(global_blurs, top_n),
        "global_top_surfaces": _top_list(global_surfaces, top_n),
        "global_top_borders": _top_list(global_borders, top_n),
        "records": rec_list,
    }
    _atomic_write_text(output_path, json.dumps(summary, ensure_ascii=False, indent=2))
    logger.info("Wrote summary JSON to %s (%d/%d HTTP 200)", output_path, total_http_200, total_attempted)
    return summary


def _fmt_top_values(items: list[dict[str, Any]], limit: int = 5) -> str:
    return "; ".join(f"{item['value']} ({item['count']})" for item in items[:limit])


def _write_summary_csv(summary: dict[str, Any], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = csv_path.with_suffix(csv_path.suffix + ".tmp")
    fieldnames = [
        "scope", "name", "pages_ok", "mean_entrance_delta", "mean_hover_delta",
        "mean_scroll_delta", "canvas_pct", "transform3d_pct",
        "top_transitions", "top_radii", "top_fonts",
    ]
    with tmp_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for scope, group in (("pillar", summary["pillar_summary"]), ("site", summary["site_summary"])):
            for name, stats in group.items():
                writer.writerow({
                    "scope": scope,
                    "name": name,
                    "pages_ok": stats["pages_ok"],
                    "mean_entrance_delta": stats["mean_entrance_delta"],
                    "mean_hover_delta": stats["mean_hover_delta"],
                    "mean_scroll_delta": stats["mean_scroll_delta"],
                    "canvas_pct": stats["canvas_pct"],
                    "transform3d_pct": stats["transform3d_pct"],
                    "top_transitions": _fmt_top_values(stats["top_transitions"]),
                    "top_radii": _fmt_top_values(stats["top_radii"]),
                    "top_fonts": _fmt_top_values(stats["top_fonts"]),
                })
    os.replace(tmp_path, csv_path)


def _write_summary_md(summary: dict[str, Any], md_path: Path) -> None:
    meta = summary["meta"]
    lines = [
        "# 4-Pillar Motion Research Summary",
        "",
        f"- **Mode**: `{meta['mode']}`",
        f"- **Elapsed**: `{meta['elapsed_sec']}s` | **Concurrency**: `{meta['concurrency']}`",
        f"- **Discovered**: `{meta['total_discovered']}` | **Attempted**: `{meta['total_attempted']}` | **HTTP 200**: `{meta['total_http_200']}`",
        "",
        "## Pillar Summary",
        "| Pillar | Pages OK | Entrance Δ | Hover Δ | Scroll Δ | Canvas % | 3D % | Top Fonts |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for pillar, stats in summary["pillar_summary"].items():
        lines.append(
            f"| `{pillar}` | {stats['pages_ok']} | {stats['mean_entrance_delta']} | "
            f"{stats['mean_hover_delta']} | {stats['mean_scroll_delta']} | "
            f"{stats['canvas_pct']}% | {stats['transform3d_pct']}% | "
            f"{_fmt_top_values(stats['top_fonts'], 3) or '-'} |"
        )
    lines.extend([
        "",
        "## Site Summary",
        "| Site | Attempted | Pages OK | Entrance Δ | Hover Δ | Scroll Δ | Canvas % | 3D % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for site, stats in summary["site_summary"].items():
        lines.append(
            f"| `{site}` | {stats.get('pages_attempted', 0)} | {stats['pages_ok']} | "
            f"{stats['mean_entrance_delta']} | {stats['mean_hover_delta']} | "
            f"{stats['mean_scroll_delta']} | {stats['canvas_pct']}% | {stats['transform3d_pct']}% |"
        )
    lines.extend(["", "## Global Top Tokens"])
    for key, label in (
        ("global_top_transitions", "Transitions"),
        ("global_top_animations", "Animations"),
        ("global_top_fonts", "Fonts"),
        ("global_top_radii", "Radii"),
        ("global_top_blurs", "Blurs"),
        ("global_top_surfaces", "Surfaces"),
        ("global_top_borders", "Borders"),
    ):
        lines.append(f"- **{label}**: {_fmt_top_values(summary.get(key, []), 8) or '-'}")
    _atomic_write_text(md_path, "\n".join(lines) + "\n")


def package_outputs(
    summary: dict[str, Any],
    *,
    json_path: Path = SUMMARY_JSON_PATH,
    csv_path: Path = SUMMARY_CSV_PATH,
    md_path: Path = SUMMARY_MD_PATH,
    archive_path: Path = ARCHIVE_PATH,
) -> Path:
    if not json_path.exists():
        _atomic_write_text(json_path, json.dumps(summary, ensure_ascii=False, indent=2))
    _write_summary_csv(summary, csv_path)
    _write_summary_md(summary, md_path)

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_archive = archive_path.with_suffix(archive_path.suffix + ".tmp")
    with tarfile.open(tmp_archive, "w:gz") as tf:
        for artifact in (json_path, csv_path, md_path):
            tf.add(artifact, arcname=artifact.name)
    os.replace(tmp_archive, archive_path)
    logger.info("Packaged archive at %s (%.1f KB)", archive_path, archive_path.stat().st_size / 1024.0)
    return archive_path


def upload_artifact(
    archive_path: Path = ARCHIVE_PATH,
    *,
    upload_url: str | None = None,
    upload_token: str | None = None,
    max_retries: int = 4,
    base_backoff_sec: float = 2.0,
    timeout_sec: float = 120.0,
) -> dict[str, Any]:
    target_url = (upload_url if upload_url is not None else os.environ.get("DNA_UPLOAD_URL", "")).strip()
    if not target_url:
        logger.info("DNA_UPLOAD_URL not set; skipping upload.")
        return {"status": "skipped", "reason": "DNA_UPLOAD_URL not set"}
    if not archive_path.exists():
        raise FileNotFoundError(f"Archive not found: {archive_path}")

    token = (upload_token if upload_token is not None else os.environ.get("DNA_UPLOAD_TOKEN", "")).strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    last_error = ""

    for attempt in range(max_retries + 1):
        try:
            with archive_path.open("rb") as fh:
                resp = requests.post(
                    target_url,
                    headers=headers,
                    files={"file": (archive_path.name, fh, "application/gzip")},
                    timeout=timeout_sec,
                )
            if 200 <= resp.status_code < 300:
                logger.info("Uploaded %s (HTTP %d, attempt %d)", archive_path.name, resp.status_code, attempt + 1)
                return {"status": "uploaded", "http_status": resp.status_code, "attempts": attempt + 1}
            retryable = resp.status_code in {408, 429} or resp.status_code >= 500
            last_error = f"HTTP {resp.status_code}: {resp.text[:240]}"
            if not retryable:
                return {"status": "failed", "http_status": resp.status_code, "error": last_error}
        except (requests.ConnectionError, requests.Timeout, OSError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"

        if attempt < max_retries:
            delay = base_backoff_sec * (2 ** attempt) + random.uniform(0.0, 0.5)
            logger.warning("Upload attempt %d failed (%s); retrying in %.2fs", attempt + 1, last_error, delay)
            time.sleep(delay)

    return {"status": "failed", "attempts": max_retries + 1, "error": last_error}


# ---------------------------------------------------------------------------
# 6. Concurrent Worker Pool & CLI Entrypoint
# ---------------------------------------------------------------------------

async def _worker_loop(
    worker_id: int,
    queue: asyncio.Queue[dict[str, Any]],
    holder: _WorkerContextHolder,
    checkpoint_path: Path,
    checkpoint_lock: asyncio.Lock,
    results: list[dict[str, Any]],
    results_lock: asyncio.Lock,
    timeout_ms: int,
    progress_state: dict[str, int],
) -> None:
    while True:
        try:
            item = queue.get_nowait()
        except asyncio.QueueEmpty:
            break

        try:
            context = await holder.get_context()
            rec = await capture_page_telemetry(context, item, timeout_ms=timeout_ms)
        except Exception as exc:  # noqa: BLE001
            rec = {
                "site": item.get("site", "unknown"),
                "pillar": item.get("pillar", "components"),
                "source": item.get("source", "unknown"),
                "url": item.get("url", ""),
                "http_status": None,
                "ok": False,
                "error": f"worker_{worker_id}:{type(exc).__name__}:{str(exc)[:180]}",
                "elapsed_sec": 0.0,
                "motion": None,
                "design_dna": None,
            }
            await holder.recycle()

        await append_checkpoint(checkpoint_path, rec, checkpoint_lock)
        async with results_lock:
            results.append(rec)
            progress_state["done"] += 1
            if progress_state["done"] % 20 == 0 or progress_state["done"] == progress_state["total"]:
                logger.info(
                    "Progress: %d/%d pages (last=%s ok=%s)",
                    progress_state["done"],
                    progress_state["total"],
                    rec.get("url"),
                    rec.get("ok"),
                )
        queue.task_done()


async def run_pipeline(
    *,
    site_keys: list[str] | None = None,
    concurrency: int = CONCURRENCY,
    max_urls_per_site: int = MAX_URLS_PER_SITE,
    timeout_ms: int = PAGE_TIMEOUT_MS,
    fresh: bool = False,
    skip_upload: bool = False,
) -> dict[str, Any]:
    t0 = time.monotonic()

    if fresh and CHECKPOINT_PATH.exists():
        CHECKPOINT_PATH.unlink()
        logger.info("Removed existing checkpoint (--fresh): %s", CHECKPOINT_PATH)

    existing_records, done_urls = load_checkpoint(CHECKPOINT_PATH)
    if existing_records:
        logger.info("Resuming from checkpoint: %d URLs already captured", len(existing_records))

    selected_configs = (
        {k: SITE_CONFIGS[k] for k in site_keys if k in SITE_CONFIGS}
        if site_keys
        else SITE_CONFIGS
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=CHROMIUM_LAUNCH_ARGS)
        try:
            discovered = await discover_all_sites(
                browser, configs=selected_configs, max_urls_per_site=max_urls_per_site
            )
            pending = [item for item in discovered if item["url"] not in done_urls]
            logger.info(
                "Total discovered=%d | already_done=%d | pending=%d | concurrency=%d",
                len(discovered),
                len(done_urls),
                len(pending),
                concurrency,
            )

            queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
            for item in pending:
                queue.put_nowait(item)

            results: list[dict[str, Any]] = list(existing_records)
            checkpoint_lock = asyncio.Lock()
            results_lock = asyncio.Lock()
            progress_state = {"done": 0, "total": len(pending)}

            holders = [
                _WorkerContextHolder(browser, recycle_every=CONTEXT_RECYCLE_EVERY)
                for _ in range(min(concurrency, max(1, len(pending))))
            ]
            try:
                workers = [
                    asyncio.create_task(
                        _worker_loop(
                            idx,
                            queue,
                            holder,
                            CHECKPOINT_PATH,
                            checkpoint_lock,
                            results,
                            results_lock,
                            timeout_ms,
                            progress_state,
                        )
                    )
                    for idx, holder in enumerate(holders)
                ]
                if workers:
                    await asyncio.gather(*workers)
            finally:
                for h in holders:
                    await h.close()
        finally:
            await browser.close()

    elapsed = time.monotonic() - t0
    summary = build_summary(
        results,
        elapsed_sec=elapsed,
        total_discovered=len(discovered),
        concurrency=concurrency,
        output_path=SUMMARY_JSON_PATH,
    )
    archive = package_outputs(summary)
    upload_res = {"status": "skipped"} if skip_upload else upload_artifact(archive)
    logger.info("Pipeline finished in %.1fs | upload=%s", elapsed, upload_res.get("status"))
    return {"summary_meta": summary["meta"], "archive": str(archive), "upload": upload_res}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Colab Pro L4 4-Pillar Public Motion UI Research Pipeline")
    parser.add_argument("--concurrency", type=int, default=CONCURRENCY, help="Concurrent Playwright tabs (default: 14)")
    parser.add_argument("--max-urls-per-site", type=int, default=MAX_URLS_PER_SITE, help="Max public URLs per site (default: 90)")
    parser.add_argument("--timeout-ms", type=int, default=PAGE_TIMEOUT_MS, help="Per-page timeout in ms (default: 25000)")
    parser.add_argument("--sites", nargs="*", choices=list(SITE_CONFIGS.keys()), help="Optional subset of sites")
    parser.add_argument("--fresh", action="store_true", help="Ignore existing checkpoint and start fresh")
    parser.add_argument("--skip-upload", action="store_true", help="Skip DNA_UPLOAD_URL upload step")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    outcome = asyncio.run(
        run_pipeline(
            site_keys=args.sites,
            concurrency=args.concurrency,
            max_urls_per_site=args.max_urls_per_site,
            timeout_ms=args.timeout_ms,
            fresh=args.fresh,
            skip_upload=args.skip_upload,
        )
    )
    print(json.dumps(outcome, indent=2))


if __name__ == "__main__":
    main()
