"""Colab Pro NVIDIA L4 (No Local VLM): 6-Site Public UI Motion & Design DNA Collector.

Collects strictly PUBLIC, zero-login live design tokens + multi-frame interactive
motion telemetry across 6 top motion UI libraries:
  1. React Bits (reactbits.dev)
  2. React Bits Pro Public Showcases (pro.reactbits.dev/docs/blocks public previews)
  3. Aceternity UI (ui.aceternity.com)
  4. Magic UI (magicui.design)
  5. Motion Primitives (motion-primitives.com)
  6. Cult UI (www.cult-ui.com)

Outputs:
  - /tmp/six_site_motion_dataset.json (rich empirical telemetry + motion deltas)
  - /tmp/six_site_motion_dataset.tar.gz
"""

import asyncio
import io
import json
import os
import statistics
import tarfile
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.async_api import async_playwright

OUT_JSON = Path("/tmp/six_site_motion_dataset.json")
OUT_TGZ = Path("/tmp/six_site_motion_dataset.tar.gz")
UPLOAD_URL = os.getenv("DNA_UPLOAD_URL", "").strip()
MAX_PER_SITE = int(os.getenv("MAX_PER_SITE", "16"))
CONCURRENCY = int(os.getenv("COLLECT_CONCURRENCY", "6"))

SITES = [
    {
        "site": "reactbits",
        "index_url": "https://reactbits.dev/text-animations/split-text",
        "link_pattern": r"^/(text-animations|animations|components|backgrounds|micro)/[a-z0-9-]+$",
        "seed_urls": [
            "https://reactbits.dev/text-animations/split-text",
            "https://reactbits.dev/text-animations/blur-text",
            "https://reactbits.dev/text-animations/decrypted-text",
            "https://reactbits.dev/text-animations/shiny-text",
            "https://reactbits.dev/animations/splash-cursor",
            "https://reactbits.dev/animations/magnet",
            "https://reactbits.dev/animations/click-spark",
            "https://reactbits.dev/animations/blob-cursor",
            "https://reactbits.dev/components/dock",
            "https://reactbits.dev/components/spotlight-card",
            "https://reactbits.dev/components/tilted-card",
            "https://reactbits.dev/components/circular-gallery",
            "https://reactbits.dev/backgrounds/aurora",
            "https://reactbits.dev/backgrounds/silk",
            "https://reactbits.dev/backgrounds/iridescence",
            "https://reactbits.dev/backgrounds/hyperspeed",
        ],
    },
    {
        "site": "reactbits_pro_public",
        "index_url": "https://pro.reactbits.dev/docs/blocks",
        "link_pattern": r"^/docs/(blocks|app-ui|components)/[a-z0-9-]+(/[a-z0-9-]+)?$",
        "seed_urls": [
            "https://pro.reactbits.dev/docs/blocks/hero-section/hero-59",
            "https://pro.reactbits.dev/docs/blocks/hero-section/hero-58",
            "https://pro.reactbits.dev/docs/blocks/hero-section/hero-57",
            "https://pro.reactbits.dev/docs/blocks/hero-section/hero-56",
            "https://pro.reactbits.dev/docs/blocks/bento",
            "https://pro.reactbits.dev/docs/blocks/features",
            "https://pro.reactbits.dev/docs/blocks/pricing",
            "https://pro.reactbits.dev/docs/blocks/navigation",
            "https://pro.reactbits.dev/docs/blocks/cta",
            "https://pro.reactbits.dev/docs/blocks/social-proof",
            "https://pro.reactbits.dev/docs/app-ui/ai-chat",
            "https://pro.reactbits.dev/docs/app-ui/agent-activity",
            "https://pro.reactbits.dev/docs/app-ui/prompt-input",
            "https://pro.reactbits.dev/docs/app-ui/command-menu",
            "https://pro.reactbits.dev/docs/components/ascii-stream",
            "https://pro.reactbits.dev/docs/components/grain-mass",
        ],
    },
    {
        "site": "aceternity_ui",
        "index_url": "https://ui.aceternity.com/components",
        "link_pattern": r"^/components/[a-z0-9-]+$",
        "seed_urls": [
            "https://ui.aceternity.com/components/aurora-background",
            "https://ui.aceternity.com/components/3d-card-effect",
            "https://ui.aceternity.com/components/background-beams",
            "https://ui.aceternity.com/components/bento-grid",
            "https://ui.aceternity.com/components/floating-dock",
            "https://ui.aceternity.com/components/spotlight",
            "https://ui.aceternity.com/components/lamp-effect",
            "https://ui.aceternity.com/components/text-generate-effect",
            "https://ui.aceternity.com/components/hero-parallax",
            "https://ui.aceternity.com/components/moving-border",
            "https://ui.aceternity.com/components/sparkles",
            "https://ui.aceternity.com/components/wobble-card",
            "https://ui.aceternity.com/components/apple-cards-carousel",
            "https://ui.aceternity.com/components/macbook-scroll",
            "https://ui.aceternity.com/components/vortex",
            "https://ui.aceternity.com/components/tracing-beam",
        ],
    },
    {
        "site": "magic_ui",
        "index_url": "https://magicui.design/docs/components",
        "link_pattern": r"^/docs/components/[a-z0-9-]+$",
        "seed_urls": [
            "https://magicui.design/docs/components/marquee",
            "https://magicui.design/docs/components/bento-grid",
            "https://magicui.design/docs/components/animated-beam",
            "https://magicui.design/docs/components/border-beam",
            "https://magicui.design/docs/components/globe",
            "https://magicui.design/docs/components/dock",
            "https://magicui.design/docs/components/shimmer-button",
            "https://magicui.design/docs/components/magic-card",
            "https://magicui.design/docs/components/orbiting-circles",
            "https://magicui.design/docs/components/number-ticker",
            "https://magicui.design/docs/components/blur-fade",
            "https://magicui.design/docs/components/particles",
            "https://magicui.design/docs/components/meteors",
            "https://magicui.design/docs/components/retro-grid",
            "https://magicui.design/docs/components/animated-list",
            "https://magicui.design/docs/components/text-animate",
        ],
    },
    {
        "site": "motion_primitives",
        "index_url": "https://motion-primitives.com/docs",
        "link_pattern": r"^/docs/[a-z0-9-]+$",
        "seed_urls": [
            "https://motion-primitives.com/docs/text-effect",
            "https://motion-primitives.com/docs/text-shimmer",
            "https://motion-primitives.com/docs/text-morph",
            "https://motion-primitives.com/docs/morphing-dialog",
            "https://motion-primitives.com/docs/dock",
            "https://motion-primitives.com/docs/magnetic",
            "https://motion-primitives.com/docs/spotlight",
            "https://motion-primitives.com/docs/tilt",
            "https://motion-primitives.com/docs/glow-effect",
            "https://motion-primitives.com/docs/border-trail",
            "https://motion-primitives.com/docs/animated-background",
            "https://motion-primitives.com/docs/accordion",
            "https://motion-primitives.com/docs/carousel",
            "https://motion-primitives.com/docs/cursor",
            "https://motion-primitives.com/docs/scroll-progress",
            "https://motion-primitives.com/docs/sliding-number",
        ],
    },
    {
        "site": "cult_ui",
        "index_url": "https://www.cult-ui.com/docs/components",
        "link_pattern": r"^/docs/components/[a-z0-9-]+$",
        "seed_urls": [
            "https://www.cult-ui.com/docs/components/dynamic-island",
            "https://www.cult-ui.com/docs/components/texture-card",
            "https://www.cult-ui.com/docs/components/expandable-card",
            "https://www.cult-ui.com/docs/components/floating-panel",
            "https://www.cult-ui.com/docs/components/popover-form",
            "https://www.cult-ui.com/docs/components/direction-aware-tabs",
            "https://www.cult-ui.com/docs/components/family-button",
            "https://www.cult-ui.com/docs/components/shader-lens-blur",
            "https://www.cult-ui.com/docs/components/shift-card",
            "https://www.cult-ui.com/docs/components/text-animate",
            "https://www.cult-ui.com/docs/components/typewriter",
            "https://www.cult-ui.com/docs/components/minimal-card",
            "https://www.cult-ui.com/docs/components/side-panel",
            "https://www.cult-ui.com/docs/components/canvas-fractal-grid",
            "https://www.cult-ui.com/docs/components/bg-animate-button",
            "https://www.cult-ui.com/docs/components/gradient-heading",
        ],
    },
]


def img_delta(png_a: bytes, png_b: bytes) -> float:
    a = np.asarray(Image.open(io.BytesIO(png_a)).convert("RGB").resize((320, 200)), dtype=np.float32)
    b = np.asarray(Image.open(io.BytesIO(png_b)).convert("RGB").resize((320, 200)), dtype=np.float32)
    return round(float(np.mean(np.abs(a - b))), 3)


def brightness_and_contrast(png_bytes: bytes) -> tuple[float, float]:
    arr = np.asarray(Image.open(io.BytesIO(png_bytes)).convert("L").resize((240, 150)), dtype=np.float32)
    return round(float(np.mean(arr)), 2), round(float(np.std(arr)), 2)


async def collect_one(sem, ctx, site: str, url: str) -> dict:
    async with sem:
        page = await ctx.new_page()
        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=22000)
            status = resp.status if resp else 0
            # Frame 1: early entrance (t=0.35s)
            await page.wait_for_timeout(350)
            f1 = await page.screenshot(type="png")

            # Frame 2: settled entrance (t=1.25s)
            await page.wait_for_timeout(900)
            f2 = await page.screenshot(type="png")

            # Human-like hover sweep across preview stage center
            for x, y in [(460, 320), (640, 360), (800, 320), (640, 420)]:
                await page.mouse.move(x, y, steps=6)
                await page.wait_for_timeout(65)
            await page.wait_for_timeout(450)
            f3 = await page.screenshot(type="png")

            telemetry = await page.evaluate(
                """() => {
                const bodyCs = getComputedStyle(document.body);
                const h1 = document.querySelector('h1');
                const h1Cs = h1 ? getComputedStyle(h1) : null;
                const allEls = Array.from(document.querySelectorAll('*')).slice(0, 600);
                const transitions = new Set();
                const animations = new Set();
                const blurs = new Set();
                const radii = new Set();
                const fonts = new Set();
                let transform3dCount = 0;

                for (const el of allEls) {
                    const cs = getComputedStyle(el);
                    if (cs.transitionTimingFunction && cs.transitionDuration !== '0s') {
                        transitions.add(`${cs.transitionDuration} ${cs.transitionTimingFunction}`.slice(0, 80));
                    }
                    if (cs.animationName && cs.animationName !== 'none') {
                        animations.add(`${cs.animationName} (${cs.animationDuration} ${cs.animationTimingFunction})`.slice(0, 90));
                    }
                    if (cs.backdropFilter && cs.backdropFilter !== 'none') {
                        blurs.add(cs.backdropFilter.slice(0, 40));
                    }
                    if (cs.borderRadius && cs.borderRadius !== '0px') {
                        radii.add(cs.borderRadius.slice(0, 24));
                    }
                    if (cs.fontFamily) {
                        fonts.add(cs.fontFamily.split(',')[0].replace(/['"]/g, '').trim());
                    }
                    if (cs.transform && cs.transform.includes('matrix3d')) {
                        transform3dCount++;
                    }
                }
                const canvases = Array.from(document.querySelectorAll('canvas'));
                let maxCanvas = {w: 0, h: 0};
                for (const c of canvases) {
                    const r = c.getBoundingClientRect();
                    if (r.width * r.height > maxCanvas.w * maxCanvas.h) {
                        maxCanvas = {w: Math.round(r.width), h: Math.round(r.height)};
                    }
                }
                return {
                    final_url: location.href,
                    title: document.title.slice(0, 90),
                    h1: h1 ? (h1.innerText || '').trim().slice(0, 80) : '',
                    body_bg: bodyCs.backgroundColor,
                    body_color: bodyCs.color,
                    h1_size: h1Cs ? h1Cs.fontSize : '',
                    h1_weight: h1Cs ? h1Cs.fontWeight : '',
                    h1_tracking: h1Cs ? h1Cs.letterSpacing : '',
                    fonts: Array.from(fonts).slice(0, 6),
                    transitions: Array.from(transitions).slice(0, 10),
                    animations: Array.from(animations).slice(0, 10),
                    backdrop_blurs: Array.from(blurs).slice(0, 6),
                    radii: Array.from(radii).slice(0, 8),
                    transform3d_nodes: transform3dCount,
                    canvas_count: canvases.length,
                    max_canvas: maxCanvas,
                    svg_count: document.querySelectorAll('svg').length,
                    iframe_count: document.querySelectorAll('iframe').length,
                    video_count: document.querySelectorAll('video').length,
                };
            }"""
            )
            ent_d = img_delta(f1, f2)
            hov_d = img_delta(f2, f3)
            bright, contrast = brightness_and_contrast(f3)
            return {
                "site": site,
                "url": url,
                "http_status": status,
                "motion": {
                    "entrance_delta": ent_d,
                    "hover_delta": hov_d,
                    "total_motion_delta": round(ent_d + hov_d, 3),
                    "mean_brightness": bright,
                    "contrast_std": contrast,
                },
                "design_tokens": telemetry,
            }
        except Exception as ex:
            return {"site": site, "url": url, "http_status": -1, "error": str(ex)[:180]}
        finally:
            await page.close()


async def main():
    t0 = time.monotonic()
    jobs = []
    for cfg in SITES:
        for u in cfg["seed_urls"][:MAX_PER_SITE]:
            jobs.append((cfg["site"], u))

    print(f"Collecting public motion & design telemetry across {len(SITES)} sites ({len(jobs)} pages)...", flush=True)
    sem = asyncio.Semaphore(CONCURRENCY)
    results = []
    done = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
            ]
        )
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})

        async def wrapped(site, url):
            nonlocal done
            res = await collect_one(sem, ctx, site, url)
            results.append(res)
            done += 1
            if done % 16 == 0 or done == len(jobs):
                ok = sum(1 for r in results if r.get("http_status") == 200)
                print(f"[{done}/{len(jobs)}] http200={ok} elapsed={time.monotonic()-t0:.1f}s", flush=True)

        await asyncio.gather(*(wrapped(s, u) for s, u in jobs))
        await ctx.close()
        await browser.close()

    # Aggregate per-site empirical DNA summary
    by_site = defaultdict(list)
    all_transitions = Counter()
    all_animations = Counter()
    all_fonts = Counter()
    all_radii = Counter()
    all_blurs = Counter()

    for r in results:
        if r.get("http_status") == 200 and "design_tokens" in r:
            by_site[r["site"]].append(r)
            dt = r["design_tokens"]
            all_transitions.update(dt.get("transitions") or [])
            all_animations.update(dt.get("animations") or [])
            all_fonts.update(dt.get("fonts") or [])
            all_radii.update(dt.get("radii") or [])
            all_blurs.update(dt.get("backdrop_blurs") or [])

    site_summary = {}
    for s, rows in sorted(by_site.items()):
        ent = [r["motion"]["entrance_delta"] for r in rows]
        hov = [r["motion"]["hover_delta"] for r in rows]
        site_summary[s] = {
            "pages_ok": len(rows),
            "mean_entrance_delta": round(statistics.mean(ent), 3),
            "mean_hover_delta": round(statistics.mean(hov), 3),
            "canvas_pages": sum(1 for r in rows if r["design_tokens"]["canvas_count"] > 0),
            "transform3d_pages": sum(1 for r in rows if r["design_tokens"]["transform3d_nodes"] > 0),
            "top_bgs": Counter(r["design_tokens"]["body_bg"] for r in rows).most_common(3),
            "top_fonts": Counter(f for r in rows for f in r["design_tokens"]["fonts"]).most_common(4),
        }

    dataset = {
        "mode": "no_local_vlm_public_zero_login_telemetry",
        "elapsed_sec": round(time.monotonic() - t0, 1),
        "total_attempted": len(jobs),
        "total_http_200": sum(len(v) for v in by_site.values()),
        "site_summary": site_summary,
        "global_top_transitions": all_transitions.most_common(20),
        "global_top_animations": all_animations.most_common(20),
        "global_top_fonts": all_fonts.most_common(12),
        "global_top_radii": all_radii.most_common(12),
        "global_top_blurs": all_blurs.most_common(10),
        "records": results,
    }
    OUT_JSON.write_text(json.dumps(dataset, indent=2, ensure_ascii=False), encoding="utf-8")
    with tarfile.open(OUT_TGZ, "w:gz") as tf:
        tf.add(OUT_JSON, arcname=OUT_JSON.name)

    print(
        f"SIX_SITE_COLLECT_DONE in {dataset['elapsed_sec']}s | ok={dataset['total_http_200']}/{len(jobs)} | json_kb={OUT_JSON.stat().st_size/1024:.1f}",
        flush=True,
    )
    for s, st in site_summary.items():
        print(f"  {s}: {st}", flush=True)

    if UPLOAD_URL:
        req = urllib.request.Request(
            f"{UPLOAD_URL}/upload",
            data=OUT_TGZ.read_bytes(),
            method="POST",
            headers={"Content-Type": "application/gzip"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            print("UPLOAD_ACK:", resp.read().decode("utf-8"), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
