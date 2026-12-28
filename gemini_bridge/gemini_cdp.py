# === FILE: gemini_cdp.py ===
"""Zero-token Web Gemini CDP/Profile CLI bridge for E:\\Asset.

Attaches to a running Chrome CDP session (via .cortexa_cdp_hub.json or --cdp-url)
and reuses the existing Gemini chat tab visibly on screen, falling back to
E:\\aci-gate\\src\\aci_gate\\gemini_web_bridge.py (CortexaGeminiWebBridge) when no
CDP daemon is active.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
import uuid
from pathlib import Path
from typing import Any

ACI_GATE_SRC = Path(r"E:\aci-gate\src")
if ACI_GATE_SRC.is_dir() and str(ACI_GATE_SRC) not in sys.path:
    sys.path.insert(0, str(ACI_GATE_SRC))

from aci_gate.gemini_web_bridge import (  # noqa: E402
    DEFAULT_CHROME_PROFILE_DIR,
    DEFAULT_GEMINI_WEB_URL,
    CortexaGeminiWebBridge,
    bootstrap_login,
)


LOCKED_GEMINI_CHAT_ID = "1e4646e29bf310b5"
LOCKED_GEMINI_CHAT_URL = f"https://gemini.google.com/app/{LOCKED_GEMINI_CHAT_ID}"


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def _read_prompt(args: argparse.Namespace) -> str:
    if args.prompt_file is not None:
        return args.prompt_file.read_text(encoding="utf-8-sig").strip()
    if args.prompt:
        return args.prompt.strip()
    raise SystemExit("Provide --prompt or --prompt-file.")


def _is_cdp_alive(cdp_url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{cdp_url}/json/version", timeout=1.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def _discover_cdp_url(profile_dir: Path, explicit_cdp: str | None) -> str | None:
    if explicit_cdp:
        url = explicit_cdp.strip().rstrip("/")
        if url and _is_cdp_alive(url):
            return url
        print(
            f"[gemini_cdp] Warning: explicit --cdp-url {url!r} is unreachable; falling back to profile bridge.",
            file=sys.stderr,
        )
        return None
    hub_file = profile_dir / ".cortexa_cdp_hub.json"
    if not hub_file.is_file():
        return None
    try:
        data = json.loads(hub_file.read_text(encoding="utf-8"))
        url = str(data.get("cdp_url", "")).strip().rstrip("/")
        if url and _is_cdp_alive(url):
            return url
        return None
    except Exception:
        return None


def _extract_chat_id(url: str) -> str | None:
    m = re.search(r"/app/([a-zA-Z0-9_-]+)", url)
    return m.group(1) if m else None


def _pick_gemini_page(context: Any, target_url: str, timeout_ms: int) -> Any:
    pages = list(context.pages)
    chat_id = _extract_chat_id(target_url)
    if chat_id:
        for pg in pages:
            if chat_id in (pg.url or ""):
                return pg
    for pg in pages:
        if "gemini.google.com" in (pg.url or ""):
            pg.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)
            return pg
    pg = context.new_page()
    pg.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)
    return pg


def _check_cdp_health(cdp_url: str, target_url: str) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(f"{cdp_url}/json/list", timeout=2.0) as resp:
            tabs = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return False, f"cdp_unreachable={exc}"
    chat_id = _extract_chat_id(target_url) or ""
    page_tabs = [t for t in tabs if t.get("type") == "page"]
    matched = [t for t in page_tabs if chat_id and chat_id in (t.get("url") or "")]
    gemini_tabs = [t for t in page_tabs if "gemini.google.com" in (t.get("url") or "")]
    return True, f"pages={len(page_tabs)} gemini_tabs={len(gemini_tabs)} target_tab_open={bool(matched)}"


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _wait_for_hydration(
    page: Any,
    response_locator: Any,
    user_query_locator: Any,
    timeout_ms: int = 5_000,
) -> None:
    try:
        response_locator.first.wait_for(state="attached", timeout=min(3_000, timeout_ms))
    except Exception:
        pass
    try:
        user_query_locator.first.wait_for(state="attached", timeout=min(2_000, timeout_ms))
    except Exception:
        pass
    page.evaluate("() => { window.__cdpHydrateCount = null; window.__cdpHydrateSince = null; }")
    page.wait_for_function(
        """() => {
            const c = document.querySelectorAll("user-query").length + document.querySelectorAll("model-response").length;
            const now = performance.now();
            if (window.__cdpHydrateCount !== c) {
                window.__cdpHydrateCount = c;
                window.__cdpHydrateSince = now;
                return false;
            }
            return (now - (window.__cdpHydrateSince || now)) >= 600;
        }""",
        timeout=timeout_ms,
    )


_IS_GENERATING_JS = """
function isGenerating() {
    const stopBtn = document.querySelector("button[aria-label*='Stop' i], [data-testid='stop-generating']");
    if (!stopBtn) return false;
    const style = getComputedStyle(stopBtn);
    return (
        style.visibility !== "hidden" &&
        parseFloat(style.opacity) > 0 &&
        stopBtn.getBoundingClientRect().width > 0
    );
}
"""


def _chat_turn_over_cdp(
    cdp_url: str,
    target_url: str,
    prompt_text: str,
    timeout_ms: int,
) -> str:
    from playwright.sync_api import sync_playwright

    norm_prompt = _normalize_ws(prompt_text).lower()
    prompt_sig = norm_prompt[-48:] if len(norm_prompt) > 48 else norm_prompt
    turn_id = uuid.uuid4().hex[:12]
    pw = sync_playwright().start()
    browser = None
    try:
        browser = pw.chromium.connect_over_cdp(cdp_url)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        page = _pick_gemini_page(context, target_url, timeout_ms)
        page.bring_to_front()

        prompt_box = page.locator(
            "rich-textarea div.ql-editor[role='textbox'], rich-textarea div[contenteditable='true']:not(.ql-clipboard)"
        ).first
        prompt_box.wait_for(state="visible", timeout=timeout_ms)

        # Ensure fast Chat mode is active without matching "New chat"
        chat_btn = page.locator("button:text-is('Chat')").first
        if chat_btn.count() > 0 and chat_btn.get_attribute("aria-pressed") == "false":
            chat_btn.click()

        response_locator = page.locator("model-response, [data-testid='model-response'], #response")
        user_query_locator = page.locator("user-query")
        _wait_for_hydration(page, response_locator, user_query_locator)

        # Clear stale stuck Angular streaming UI before sending a new prompt
        is_busy_now = page.evaluate(f"() => {{ {_IS_GENERATING_JS} return isGenerating(); }}")
        if is_busy_now:
            page.reload(wait_until="domcontentloaded", timeout=timeout_ms)
            prompt_box.wait_for(state="visible", timeout=timeout_ms)
            _wait_for_hydration(page, response_locator, user_query_locator)
            if page.evaluate(f"() => {{ {_IS_GENERATING_JS} return isGenerating(); }}"):
                raise RuntimeError("Gemini tab is still actively generating (visible Stop button after reload).")

        # Snapshot how many conversation-containers ALREADY match prompt_sig (handles repeated prompts too!)
        prev_match_count = page.evaluate(
            """(promptSig) => {
                const norm = (s) => (s || "").replace(/\\s+/g, " ").trim().toLowerCase();
                return [...document.querySelectorAll(".conversation-container")].filter(c => {
                    const uq = c.querySelector("user-query");
                    if (!uq) return false;
                    return !promptSig || norm(uq.innerText).includes(promptSig);
                }).length;
            }""",
            prompt_sig,
        )

        prompt_box.click()
        page.keyboard.press("Control+A")
        page.keyboard.press("Backspace")
        page.keyboard.insert_text(prompt_text)

        send_btn = page.locator(
            "button[aria-label='Send message']:not([disabled]), button[aria-label*='Send' i]:not([disabled]), button[data-testid='send-button']:not([disabled]), #sendBtn"
        ).first
        try:
            send_btn.wait_for(state="visible", timeout=5_000)
        except Exception as exc:
            raise RuntimeError(
                "Send button did not become visible after inserting prompt (composer may be blocked or Stop is active)."
            ) from exc
        send_btn.click()

        # Anchor STRICTLY by matching .conversation-container count (survives <pending-request> -> <div> swap!)
        find_match_js = """
            function findTargetContainer(prevMatchCount, promptSig) {
                const norm = (s) => (s || "").replace(/\\s+/g, " ").trim().toLowerCase();
                const matches = [...document.querySelectorAll(".conversation-container")].filter(c => {
                    const uq = c.querySelector("user-query");
                    if (!uq) return false;
                    return !promptSig || norm(uq.innerText).includes(promptSig);
                });
                if (matches.length <= prevMatchCount) return null;
                return matches[matches.length - 1];
            }
        """

        page.wait_for_function(
            f"""([prevMatchCount, promptSig]) => {{
                {find_match_js}
                return findTargetContainer(prevMatchCount, promptSig) !== null;
            }}""",
            arg=[prev_match_count, prompt_sig],
            timeout=15_000,
        )

        # Wait strictly for the PAIRED model-response inside the matching container (never a stale turn!)
        try:
            page.wait_for_function(
                f"""([prevMatchCount, promptSig]) => {{
                    {_IS_GENERATING_JS}
                    {find_match_js}
                    if (isGenerating()) return false;
                    const c = findTargetContainer(prevMatchCount, promptSig);
                    if (!c || c.tagName.toLowerCase() === "pending-request") return false;
                    const mr = c.querySelector("model-response, [data-testid='model-response'], #response");
                    if (!mr) return false;
                    const content = mr.querySelector(".markdown, message-content") || mr;
                    const txt = (content.innerText || "").trim();
                    if (!txt) return false;
                    if (txt.toLowerCase().includes("gemini is typing")) return false;
                    return true;
                }}""",
                arg=[prev_match_count, prompt_sig],
                timeout=timeout_ms,
            )
        except Exception:
            # Recover from Gemini Angular UI stalling while backend actually finished
            page.reload(wait_until="domcontentloaded", timeout=30_000)
            _wait_for_hydration(page, response_locator, user_query_locator, timeout_ms=15_000)
            found = page.evaluate(
                f"""([prevMatchCount, promptSig]) => {{
                    {find_match_js}
                    const c = findTargetContainer(prevMatchCount, promptSig);
                    if (!c || c.tagName.toLowerCase() === "pending-request") return false;
                    const mr = c.querySelector("model-response, [data-testid='model-response'], #response");
                    const content = mr ? (mr.querySelector(".markdown, message-content") || mr) : null;
                    return !!(content && (content.innerText || "").trim());
                }}""",
                [prev_match_count, prompt_sig],
            )
            if not found:
                raise RuntimeError(
                    f"No completed model-response found for prompt_sig={prompt_sig!r} (refusing to return a stale turn)."
                )

        # Wait for 2500ms stability STRICTLY inside the matching container
        page.evaluate("() => { window.__cdpLastResp = null; window.__cdpStableSince = null; }")
        page.wait_for_function(
            f"""([prevMatchCount, promptSig]) => {{
                {_IS_GENERATING_JS}
                {find_match_js}
                if (isGenerating()) return false;
                const c = findTargetContainer(prevMatchCount, promptSig);
                if (!c || c.tagName.toLowerCase() === "pending-request") return false;
                const mr = c.querySelector("model-response, [data-testid='model-response'], #response");
                if (!mr) return false;
                const content = mr.querySelector(".markdown, message-content") || mr;
                const txt = (content.innerText || "").trim();
                const now = performance.now();
                if (window.__cdpLastResp !== txt) {{
                    window.__cdpLastResp = txt;
                    window.__cdpStableSince = now;
                    return false;
                }}
                return txt.length > 0 && (now - (window.__cdpStableSince || now)) >= 2500;
            }}""",
            arg=[prev_match_count, prompt_sig],
            timeout=timeout_ms,
        )

        # Tag ONLY at the final instant after generation & stability are confirmed
        tagged = page.evaluate(
            f"""([prevMatchCount, promptSig, turnId]) => {{
                {find_match_js}
                const c = findTargetContainer(prevMatchCount, promptSig);
                if (!c) return false;
                c.setAttribute("data-cdp-turn-id", turnId);
                return true;
            }}""",
            [prev_match_count, prompt_sig, turn_id],
        )
        if not tagged:
            raise RuntimeError(f"Matching container for prompt_sig={prompt_sig!r} disappeared before extraction.")

        last_node = page.locator(
            f".conversation-container[data-cdp-turn-id='{turn_id}'] model-response, "
            f".conversation-container[data-cdp-turn-id='{turn_id}'] [data-testid='model-response']"
        ).first
        if last_node.count() > 0:
            extracted = last_node.evaluate(
                """(root) => {
                    const target = root.querySelector(".markdown, message-content") || root;
                    const SKIP_TAGS = new Set([
                        "button", "mat-icon", "model-thoughts", "message-actions",
                        "style", "script", "svg"
                    ]);
                    function serialize(node) {
                        if (node.nodeType === Node.TEXT_NODE) {
                            return node.nodeValue || "";
                        }
                        if (node.nodeType !== Node.ELEMENT_NODE) {
                            return "";
                        }
                        const tag = node.tagName.toLowerCase();
                        if (SKIP_TAGS.has(tag)) {
                            return "";
                        }
                        if (tag === "code-block") {
                            const pre = node.querySelector("pre");
                            const code = node.querySelector("code");
                            const headerSpan = node.querySelector(".code-block-decoration span, [class*='header'] span");
                            const lang = headerSpan ? (headerSpan.textContent || "").trim().toLowerCase() : "";
                            const body = code ? code.textContent : (pre ? pre.textContent : node.textContent);
                            return "\\n```" + lang + "\\n" + (body || "").replace(/\\n$/, "") + "\\n```\\n";
                        }
                        if (tag === "pre" && !node.closest("code-block")) {
                            const code = node.querySelector("code");
                            const body = code ? code.textContent : node.textContent;
                            return "\\n```\\n" + (body || "").replace(/\\n$/, "") + "\\n```\\n";
                        }
                        if (tag === "br") return "\\n";
                        let out = "";
                        for (const child of node.childNodes) {
                            out += serialize(child);
                        }
                        if (["p", "div", "li", "h1", "h2", "h3", "h4", "tr"].includes(tag)) {
                            out += "\\n";
                        }
                        return out;
                    }
                    return serialize(target).replace(/\\n{3,}/g, "\\n\\n").trim();
                }"""
            )
            if extracted:
                return extracted
            return (last_node.inner_text() or "").strip()
        raise RuntimeError(f"Tagged response container {turn_id} disappeared before extraction.")
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        pw.stop()


def main() -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Send prompts to Web Gemini via CDP or CortexaGeminiWebBridge (zero LLM screenshot tokens)."
    )
    parser.add_argument("--prompt", type=str, default="", help="Prompt text to send to Web Gemini.")
    parser.add_argument("--prompt-file", type=Path, default=None, help="UTF-8 file containing prompt text.")
    parser.add_argument("--url", type=str, default=LOCKED_GEMINI_CHAT_URL, help="Target Gemini Web URL (locked to permanent chat).")
    parser.add_argument("--cdp-url", type=str, default=None, help="Optional explicit Chrome CDP URL (e.g. http://127.0.0.1:9224).")
    parser.add_argument(
        "--profile-dir",
        type=Path,
        default=DEFAULT_CHROME_PROFILE_DIR,
        help="Dedicated Chrome profile directory.",
    )
    parser.add_argument("--timeout-ms", type=int, default=150_000, help="Response timeout in milliseconds.")
    parser.add_argument("--headless", action="store_true", help="Run Chrome headlessly (fallback mode only).")
    parser.add_argument("--health", action="store_true", help="Print bridge health status and exit.")
    parser.add_argument("--login", action="store_true", help="Open Chrome for manual Google login.")
    args = parser.parse_args()

    if LOCKED_GEMINI_CHAT_ID not in (args.url or ""):
        raise SystemExit(
            f"Blocked: Gemini chat is permanently locked to {LOCKED_GEMINI_CHAT_URL}. Refusing URL: {args.url}"
        )

    if args.login:
        bootstrap_login(chrome_profile_dir=args.profile_dir, target_url=args.url)
        return 0

    if args.health:
        cdp_url = _discover_cdp_url(args.profile_dir, args.cdp_url)
        if cdp_url:
            ok, detail = _check_cdp_health(cdp_url, args.url)
            print(f"backend=cdp ok={ok} detail={detail}")
            return 0 if ok else 1
        with CortexaGeminiWebBridge(
            repo_root=Path(__file__).resolve().parent,
            chrome_profile_dir=args.profile_dir,
            target_url=args.url,
            headless=args.headless,
            response_timeout_ms=args.timeout_ms,
            use_system_chrome=True,
        ) as bridge:
            health = bridge.health_check()
            print(f"backend={health.backend} ok={health.ok} detail={health.detail}")
            return 0 if health.ok else 1

    prompt_text = _read_prompt(args)
    cdp_url = _discover_cdp_url(args.profile_dir, args.cdp_url)
    if cdp_url:
        reply = _chat_turn_over_cdp(cdp_url, args.url, prompt_text, args.timeout_ms)
        print(reply)
        return 0

    with CortexaGeminiWebBridge(
        repo_root=Path(__file__).resolve().parent,
        chrome_profile_dir=args.profile_dir,
        target_url=args.url,
        headless=args.headless,
        response_timeout_ms=args.timeout_ms,
        use_system_chrome=True,
    ) as bridge:
        reply = bridge.chat_turn(prompt_text)
        print(reply)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())