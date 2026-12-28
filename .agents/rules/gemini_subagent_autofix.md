---
name: gemini-subagent-autofix
description: Always diagnose Asset Studio bugs with live Playwright/script evidence, hand off to Web Gemini (12 parallel Red-Team subagents) via gemini_cdp.py, apply plain-text patches from Google Drive, build/restart, and verify E2E automatically—even when the user forgets to ask.
---

# Mandatory Autonomous Bug-Fix Law (Web Gemini 12-Subagent Pipeline)

Whenever ANY bug, blank preview, broken motion, duplicate/broken component, or UI/API issue is reported or discovered in `E:\Asset`:

1. **Zero-Guess Live Diagnosis First:**
   - Immediately run a targeted headless Playwright / API diagnostic script (capture `iframe_src`, `window.postMessage` events, `v_status`, `rootLen`, `rootText`, `v_errs`, `v_logs`).
   - Save diagnostic JSON (and copy any user-supplied screenshot) to `G:\My Drive\Asset\qa_videos\`.
   - Strictly obey `NO-VIDEO-READ`: NEVER open or visually inspect `.mp4` videos or full-page screenshots yourself.

2. **Web Gemini = The Brain (12 Parallel Red-Team Subagents):**
   - Antigravity writes **ZERO** original product code for `E:\Asset`.
   - Dispatch the exact smoking-gun evidence to the locked Web Gemini chat (`https://gemini.google.com/app/1e4646e29bf310b5`) via:
     ```powershell
     py "E:\Asset\gemini_bridge\gemini_cdp.py" --cdp-url "http://127.0.0.1:9224" --url "https://gemini.google.com/app/1e4646e29bf310b5" --prompt-file "E:\tmp\gemini_roundN_prompt.txt" --timeout-ms 300000
     ```
   - Always instruct Web Gemini to:
     - Read `@Google Drive Asset`
     - Spawn **12 parallel Red-Team & QA subagents** in its sandbox
     - Syntax-check and unit-test every patched file
     - Upload ALL patched files to `Asset/patches/roundN/` with **`Disable conversion to google type: true`** (plain text, NO `.gdoc` conversion)
     - Reply starting with `PATCH_READY` and the exact `Drive filename -> Local E:\Asset\... path` mapping.

3. **Wait & Unblock Automatically:**
   - If `gemini_cdp.py` times out while Web Gemini is still generating, wait cleanly for `stopVis == False` (e.g., `E:\tmp\wait_round10.py`).
   - If Web Gemini pauses on a Google Drive `"Allow"` confirmation dialog, click `button:has-text('Allow')` over CDP (`E:\tmp\allow_round10.py`) and capture the final `PATCH_READY` reply.

4. **Apply, Build, Restart, Verify:**
   - Copy all patch files from `G:\My Drive\Asset\patches\roundN\` to their local `E:\Asset\...` targets (use `[System.IO.File]::Copy` for paths containing `[id]`).
   - Run `py -m py_compile` on all patched Python files.
   - Run `Set-Location "E:\Asset\web"; npm run build` and confirm exit code `0`.
   - Restart `viewer/app.py` (port `8787`) and `npm run start` (port `3000`). **NEVER touch port `5173`.**
   - Run live verification (65-category API audit + headless Playwright `/c/[id]` preview/motion check) and report **exact, honest metrics** (clearly distinguishing `LIVE_DOM` vs `SNAPSHOT` vs `BLANK`) in concise Banglish.
