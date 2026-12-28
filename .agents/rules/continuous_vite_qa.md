---
description: Continuous Vite-verified UI QA must NEVER stop while repo scraping is active.
---

# Continuous Vite-Verified UI QA Rule

- **User Directive (Mandatory):** While repository scraping/extraction (`E:\Asset\verifier\run_pipeline.py`) is active or new `tier:pro` / `tier:plus` components are being added to `E:\tmp\repo_verify.db`, the isolated Vite-verified UI QA pipeline (`http://127.0.0.1:5174`, `E:\tmp\qa_render_smoke_fast.py` with `--workers 2 --resume`) **must NEVER be stopped permanently**.
- **Auto-resume & Continuous Loop:** Use `E:\tmp\qa_continuous_loop.py` so that whenever pending components hit `0`, it polls `E:\tmp\repo_verify.db`, immediately verifies newly extracted standalone `tier:pro/plus` components, and updates `E:\Asset\verified\qa_showcase_summary.json` and `E:\Asset\verified\qa_showcase_passed.csv` after every batch.
- **Port & Cache Isolation:** Never run QA against live viewer port `5173` (`E:\tmp\ui_preview_sandbox\`). Always use isolated port `5174` (`E:\tmp\ui_preview_qa\`, `cacheDir: ".vite-qa"`).
- **RAM & esbuild Guard:** Keep `WORKERS=2` (not 6) to avoid `esbuild` crashes under low free RAM. If `esbuild` crashes (`The service is no longer running`), halt that batch cleanly (never write fake `compile_error`/`timeout` rows), restart `5174` with `--force`, and resume.
