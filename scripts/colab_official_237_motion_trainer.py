"""Colab Pro NVIDIA L4: Official 237 reactbits.dev Interactive Motion & VLM DNA Trainer.

Strictly analyzes ONLY the 237 official reactbits.dev public component pages
(excludes all local 9k components and all local Asset Studio UI).
Uses:
  - Headless Chromium Playwright (multi-frame entrance + mouse-sweep hover capture)
  - NumPy pixel-delta motion telemetry (entrance_delta, hover_delta)
  - Local Colab L4 Qwen2.5-VL-7B (http://127.0.0.1:8000/v1/ux-evaluate) for visual/motion DNA
"""

import asyncio
import base64
import io
import json
import os
import statistics
import sys
import tarfile
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.async_api import async_playwright

MANIFEST_URL = "https://raw.githubusercontent.com/sadik004/asset-studio/main/data/official_237_manifest.json"
VLM_LOCAL_URL = "http://127.0.0.1:8000/v1/ux-evaluate"
OUT_JSONL = Path("/tmp/official_237_motion_dna.jsonl")
OUT_SUMMARY = Path("/tmp/official_237_motion_summary.json")
OUT_TGZ = Path("/tmp/official_237_motion_dna.tar.gz")
UPLOAD_URL = os.getenv("DNA_UPLOAD_URL", "").strip()
CONCURRENCY = int(os.getenv("DNA_CONCURRENCY", "5"))


def img_delta(png_a: bytes, png_b: bytes) -> float:
    a = np.asarray(Image.open(io.BytesIO(png_a)).convert("RGB").resize((320, 200)), dtype=np.float32)
    b = np.asarray(Image.open(io.BytesIO(png_b)).convert("RGB").resize((320, 200)), dtype=np.float32)
    return round(float(np.mean(np.abs(a - b))), 3)


def to_jpeg_b64(png_bytes: bytes, max_w: int = 960) -> str:
    im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    if im.width > max_w:
        h = int(im.height * (max_w / im.width))
        im = im.resize((max_w, h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=76)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def call_local_vlm(item: dict, motion_metrics: dict, jpeg_b64: str) -> dict:
    dna = item.get("code_dna") or {}
    payload = json.dumps(
        {
            "route": item.get("docs_url", ""),
            "step_name": f"official_motion_{item.get('category')}_{item.get('title')}",
            "goal": (
                f"Analyze the official React Bits component '{item.get('title')}' ({item.get('category')}). "
                f"Observed live pixel motion deltas: entrance={motion_metrics['entrance_delta']}, "
                f"hover_sweep={motion_metrics['hover_delta']}. "
                f"Code physics: webgl={dna.get('uses_webgl')}, raf={dna.get('uses_raf')}, "
                f"pointer={dna.get('uses_pointer')}, gsap={dna.get('uses_gsap')}, motion={dna.get('uses_motion')}. "
                "In summary, describe its exact visual aesthetic, motion feel, color/contrast, and what makes it feel premium."
            ),
            "dom_summary": json.dumps(
                {
                    "title": item.get("title"),
                    "category": item.get("category"),
                    "easings": dna.get("easings", [])[:4],
                    "springs": dna.get("springs", [])[:4],
                    "uniforms": dna.get("shader_uniforms", [])[:6],
                }
            ),
            "metrics": motion_metrics,
            "screenshot_b64": jpeg_b64,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        VLM_LOCAL_URL,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


async def capture_one(sem, ctx, item: dict, vlm_sem) -> dict:
    url = item["docs_url"]
    async with sem:
        page = await ctx.new_page()
        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=22000)
            http_status = resp.status if resp else 0
            # Frame 1: early entrance (t=0.35s)
            await page.wait_for_timeout(350)
            f1 = await page.screenshot(type="png")

            # Frame 2: settled entrance (t=1.2s)
            await page.wait_for_timeout(850)
            f2 = await page.screenshot(type="png")

            # Synthetic human mouse sweep & click across preview stage center
            for x, y in [(480, 320), (640, 360), (780, 310), (620, 410)]:
                await page.mouse.move(x, y, steps=6)
                await page.wait_for_timeout(70)
            await page.mouse.click(640, 350)
            await page.wait_for_timeout(450)
            f3 = await page.screenshot(type="png")

            dom = await page.evaluate(
                """() => {
                const cs = Array.from(document.querySelectorAll('canvas'));
                let cb = {w:0, h:0};
                for (const c of cs) {
                    const r = c.getBoundingClientRect();
                    if (r.width * r.height > cb.w * cb.h) cb = {w: Math.round(r.width), h: Math.round(r.height)};
                }
                return {
                    canvases: cs.length,
                    canvas_w: cb.w,
                    canvas_h: cb.h,
                    svgs: document.querySelectorAll('svg').length,
                };
            }"""
            )

            ent_d = img_delta(f1, f2)
            hov_d = img_delta(f2, f3)
            motion_metrics = {
                "http_status": http_status,
                "entrance_delta": ent_d,
                "hover_delta": hov_d,
                "total_motion_delta": round(ent_d + hov_d, 3),
                **dom,
            }
            jpeg_b64 = to_jpeg_b64(f3)
        except Exception as ex:
            return {
                "id": item["id"],
                "title": item["title"],
                "category": item["category"],
                "docs_url": url,
                "error": str(ex)[:180],
                "code_dna": item.get("code_dna", {}),
            }
        finally:
            await page.close()

    # Run local L4 VLM evaluation (serialized via vlm_sem for max GPU stability)
    vlm_eval = {}
    async with vlm_sem:
        try:
            vlm_eval = await asyncio.to_thread(call_local_vlm, item, motion_metrics, jpeg_b64)
        except Exception as ex:
            vlm_eval = {"vlm_error": str(ex)[:140]}

    return {
        "id": item["id"],
        "title": item["title"],
        "category": item["category"],
        "description": item.get("description", ""),
        "docs_url": url,
        "dependencies": item.get("dependencies", []),
        "code_dna": item.get("code_dna", {}),
        "live_motion": motion_metrics,
        "vlm_analysis": vlm_eval,
    }


async def main():
    t0 = time.monotonic()
    manifest_raw = urllib.request.urlopen(MANIFEST_URL, timeout=20).read().decode("utf-8")
    manifest = json.loads(manifest_raw)
    items = manifest["items"]
    print(f"Loaded {len(items)} official reactbits.dev items (source={manifest['source']})", flush=True)

    # Verify local L4 VLM is alive
    with urllib.request.urlopen("http://127.0.0.1:8000/healthz", timeout=5) as r:
        print("LOCAL_VLM_HEALTHZ:", r.read().decode("utf-8"), flush=True)

    sem = asyncio.Semaphore(CONCURRENCY)
    vlm_sem = asyncio.Semaphore(1)
    done = 0
    results = []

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
        # Warm cache once on reactbits.dev
        wp = await ctx.new_page()
        try:
            await wp.goto(items[0]["docs_url"], wait_until="domcontentloaded", timeout=25000)
            await wp.wait_for_timeout(1200)
        except Exception:
            pass
        await wp.close()

        async def wrapped(it):
            nonlocal done
            res = await capture_one(sem, ctx, it, vlm_sem)
            results.append(res)
            done += 1
            if done % 20 == 0 or done == len(items):
                ok_cnt = sum(1 for x in results if "error" not in x)
                print(
                    f"[{done}/{len(items)}] ok={ok_cnt} elapsed={time.monotonic()-t0:.1f}s",
                    flush=True,
                )
            return res

        await asyncio.gather(*(wrapped(it) for it in items))
        await ctx.close()
        await browser.close()

    # Sort deterministically by category + title
    results.sort(key=lambda x: (x.get("category", ""), x.get("title", "")))
    OUT_JSONL.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n",
        encoding="utf-8",
    )

    # Aggregate empirical summary across all 237 official components
    valid = [r for r in results if "error" not in r and isinstance(r.get("live_motion"), dict)]
    by_cat = defaultdict(list)
    easing_counter = Counter()
    spring_counter = Counter()
    uniform_counter = Counter()
    for r in valid:
        by_cat[r["category"]].append(r)
        cd = r.get("code_dna") or {}
        easing_counter.update(cd.get("easings") or [])
        spring_counter.update(cd.get("springs") or [])
        uniform_counter.update(cd.get("shader_uniforms") or [])

    cat_stats = {}
    for cat, rows in sorted(by_cat.items()):
        ux_scores = [float(x["vlm_analysis"]["ux_score_10"]) for x in rows if isinstance(x.get("vlm_analysis"), dict) and "ux_score_10" in x["vlm_analysis"]]
        vis_scores = [float(x["vlm_analysis"]["visual_clarity_10"]) for x in rows if isinstance(x.get("vlm_analysis"), dict) and "visual_clarity_10" in x["vlm_analysis"]]
        ent_deltas = [float(x["live_motion"]["entrance_delta"]) for x in rows]
        hov_deltas = [float(x["live_motion"]["hover_delta"]) for x in rows]
        cat_stats[cat] = {
            "count": len(rows),
            "mean_ux_10": round(statistics.mean(ux_scores), 2) if ux_scores else 0.0,
            "mean_visual_10": round(statistics.mean(vis_scores), 2) if vis_scores else 0.0,
            "mean_entrance_delta": round(statistics.mean(ent_deltas), 3) if ent_deltas else 0.0,
            "mean_hover_delta": round(statistics.mean(hov_deltas), 3) if hov_deltas else 0.0,
            "webgl_pct": round(100.0 * sum(1 for x in rows if x["code_dna"].get("uses_webgl")) / len(rows), 1),
            "pointer_pct": round(100.0 * sum(1 for x in rows if x["code_dna"].get("uses_pointer")) / len(rows), 1),
            "raf_pct": round(100.0 * sum(1 for x in rows if x["code_dna"].get("uses_raf")) / len(rows), 1),
        }

    top_motion = sorted(
        valid,
        key=lambda x: (
            float((x.get("vlm_analysis") or {}).get("visual_clarity_10", 0)) * 2.0
            + min(10.0, float(x["live_motion"].get("total_motion_delta", 0))),
        ),
        reverse=True,
    )[:30]

    summary = {
        "source": "official_reactbits_dev_237_only",
        "elapsed_sec": round(time.monotonic() - t0, 1),
        "total_items": len(items),
        "captured_ok": len(valid),
        "errors": len(items) - len(valid),
        "tech_distribution": manifest["tech_distribution"],
        "category_stats": cat_stats,
        "top_easings": easing_counter.most_common(12),
        "top_springs": spring_counter.most_common(12),
        "top_shader_uniforms": uniform_counter.most_common(20),
        "top_30_motion_exemplars": [
            {
                "title": x["title"],
                "category": x["category"],
                "docs_url": x["docs_url"],
                "entrance_delta": x["live_motion"]["entrance_delta"],
                "hover_delta": x["live_motion"]["hover_delta"],
                "visual_10": (x.get("vlm_analysis") or {}).get("visual_clarity_10"),
                "ux_10": (x.get("vlm_analysis") or {}).get("ux_score_10"),
                "summary": (x.get("vlm_analysis") or {}).get("summary", ""),
            }
            for x in top_motion
        ],
    }
    OUT_SUMMARY.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    with tarfile.open(OUT_TGZ, "w:gz") as tf:
        tf.add(OUT_JSONL, arcname=OUT_JSONL.name)
        tf.add(OUT_SUMMARY, arcname=OUT_SUMMARY.name)

    print(
        f"OFFICIAL_237_DNA_DONE in {summary['elapsed_sec']}s | ok={len(valid)}/{len(items)} | tgz_kb={OUT_TGZ.stat().st_size/1024:.1f}",
        flush=True,
    )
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
