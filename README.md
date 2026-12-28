# Asset Studio

Editorial UI Component & Motion Showcase Studio powered by a Next.js 15 frontend, a live sandboxed React/Motion preview engine (`viewer/app.py`), an async Playwright batch renderer (`scripts/fast_batch_render_500.py`), and a Google Colab Pro GPU continuous 500-wave renderer (`colab/Asset_A100_500Wave_Batch_Renderer.ipynb`).

## Architecture
- `web/` — Next.js 15 App Router frontend (Editorial Studio UI, Explore gallery across 65 categories, live interactive `/c/[id]` studio, curated `>= 9.0/10` landing showcase).
- `viewer/app.py` — Sandboxed live React + Tailwind + rAF Motion Engine preview server (`http://127.0.0.1:8787`).
- `scripts/fast_batch_render_500.py` — Single-Chromium async worker-pool batch renderer with blank/speck/64-bit dHash dedup gate and visual richness scorer.
- `colab/Asset_A100_500Wave_Batch_Renderer.ipynb` — Colab Pro GPU (A100/L4) continuous 500-wave batch rendering notebook.
- `discovery/` & `verifier/` — GitHub open-source component discovery, license verification, extraction, and retagging pipeline (`35,909` repos discovered, `2,518` yielding `121,378` components, `34,458` verified deduped across `65/65` categories).
- `verified/curated_9plus_showcase.json` — Visually audited `>= 9.0/10` flagship showcase selections.

## Quick Start
```bash
# 1. Start the live preview backend (port 8787)
cd viewer && python app.py

# 2. Build & start the Next.js frontend (port 3000)
cd web && npm install && npm run build && npm run start
```
