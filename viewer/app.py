"""Lightweight local Component Browser & Installer server for E:\\Asset\\components\\.

Serves a fast dark-mode UI at http://127.0.0.1:8787 with O(1) component lookup,
instant search/filtering, 1-click CLI command copy, lazy code loading from sharded
JSONL files, and safe local file copy into any user-specified project folder.

Round 10 fixes in _build_preview_html:
  - Full sandbox bootstrap wrapped in try/catch + window.onerror + window.onunhandledrejection
  - Non-colliding __SHIMS__ Proxy + with(__SHIMS__) scope (eliminates Identifier already declared)
  - Fixed isIcon regex (never turns Box/Flex/Checkbox/Combobox/Lightbox/Matrix/Parallax/Vertex into <svg>)
  - Full shadcn :root + .dark CSS variables & Tailwind theme mappings
  - Fixed prepareSource for export default class, memo(...), unnamed arrow/function, export { Foo as default }
  - 1200ms post-mount Blank-DOM Watchdog posting preview-empty / preview-ready
Round 11 fixes in _build_preview_html:
 - Bidirectional preview-ping / fast preview-ready handshake (zero missed ready signals)
 - Real Framer Motion & motion/react animation engine (WAAPI + CSS transitions, keyframes, springs, repeat, whileHover, whileTap, variants, reactive MotionValues)
 - Deep safe Proxy with [Symbol.toPrimitive]/toString/valueOf (eliminates primitive coercion & undefined .small crashes)
 - Smart Image shim with non-string/broken-src SVG fallback & cx alias
"""

from __future__ import annotations

import html
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from categories import CATEGORY_GROUPS, classify_component

VIEWER_DIR = Path(__file__).resolve().parent
COMPONENTS_DIR = Path(r"E:\Asset\components")
INDEX_PATH = COMPONENTS_DIR / "index.json"
MANIFEST_PATH = COMPONENTS_DIR / "manifest.json"
VITE_SANDBOX_DIR = Path(r"E:\tmp\ui_preview_sandbox")
VITE_TARGET_FILE = VITE_SANDBOX_DIR / "src" / "preview" / "TargetComponent.tsx"
VITE_PREVIEW_URL = "http://127.0.0.1:5173"
QA_JSONL_PATH = Path(r"E:\tmp\qa_render_smoke.jsonl")
QA_SHARD_PATHS = [
    QA_JSONL_PATH,
    Path(r"E:\tmp\qa_shard_0.jsonl"),
    Path(r"E:\tmp\qa_shard_1.jsonl"),
]
HOST = os.environ.get("ASSET_VIEWER_HOST", "127.0.0.1")
PORT = int(os.environ.get("ASSET_VIEWER_PORT", "8787"))


class ComponentCatalog:
    """In-memory O(1) index over E:\\Asset\\components\\index.json with lazy shard reads."""

    def __init__(self) -> None:
        self._mtime: float = 0.0
        self._qa_mtime: tuple[float, ...] = ()
        self.items: list[dict[str, Any]] = []
        self.by_id: dict[str, dict[str, Any]] = {}
        self.manifest: dict[str, Any] = {}
        self.qa_pass_ids: set[str] = set()
        self.qa_metrics: dict[str, dict[str, int]] = {}
        self.fine_categories: dict[str, int] = {}
        self._shard_lock = threading.Lock()
        self._reload_lock = threading.Lock()
        self._comp_cache: dict[str, dict[str, Any]] = {}
        self.reload_if_changed()

    def reload_qa_if_changed(self) -> None:
        mtimes: list[float] = []
        for p in QA_SHARD_PATHS:
            if p.is_file():
                try:
                    mtimes.append(p.stat().st_mtime)
                except OSError:
                    mtimes.append(0.0)
            else:
                mtimes.append(0.0)
        sig = tuple(mtimes)
        if sig == self._qa_mtime and self.qa_pass_ids:
            return
        passed: set[str] = set()
        metrics: dict[str, dict[str, int]] = {}
        for p in QA_SHARD_PATHS:
            if not p.is_file():
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for line in text.splitlines():
                if not line.strip():
                    continue
                try:
                    d = json.loads(line)
                    dom_nodes = int(d.get("dom_nodes") or 0)
                    if d.get("status") == "pass" and dom_nodes >= 3:
                        cid = str(d["id"])
                        passed.add(cid)
                        metrics[cid] = {
                            "dom_nodes": dom_nodes,
                            "text_len": int(d.get("text_len") or 0),
                        }
                except Exception:
                    pass
        self.qa_pass_ids = passed
        self.qa_metrics = metrics
        self._qa_mtime = sig

    def reload_if_changed(self) -> None:
        with self._reload_lock:
            self.reload_qa_if_changed()
            if not INDEX_PATH.is_file():
                return
            mtime = INDEX_PATH.stat().st_mtime
            if mtime == self._mtime and self.items:
                return
            raw_items = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
            fine_counts: dict[str, int] = {}
            for it in raw_items:
                base_cat = str(it.get("category") or "block")
                fine_cat = classify_component(
                    str(it.get("name") or ""),
                    str(it.get("file_path") or ""),
                    base_cat,
                )
                it["base_category"] = base_cat
                it["category"] = fine_cat
                fine_counts[fine_cat] = fine_counts.get(fine_cat, 0) + 1
            self.fine_categories = dict(sorted(fine_counts.items(), key=lambda kv: (-kv[1], kv[0])))
            self.items = raw_items
            self.by_id = {str(it["id"]): it for it in raw_items}
            self.manifest = (
                json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
                if MANIFEST_PATH.is_file()
                else {}
            )
            self._mtime = mtime

    def search(
        self,
        q: str = "",
        category: str = "",
        tag: str = "",
        tier: str = "",
        sort: str = "best",
        min_stars: int = 0,
        only_cli: bool = False,
        standalone_only: bool = False,
        verified_only: bool = False,
        diverse: bool = True,
        offset: int = 0,
        limit: int = 48,
    ) -> dict[str, Any]:
        self.reload_if_changed()
        ql = q.strip().lower()
        cat = category.strip().lower()
        tg = tag.strip().lower()
        tr = tier.strip().lower()
        matched: list[dict[str, Any]] = []

        for it in self.items:
            cid = str(it.get("id", ""))
            is_verified = cid in self.qa_pass_ids
            if verified_only and not is_verified:
                continue
            if cat and str(it.get("category", "")).lower() != cat:
                continue
            tags_lower = [str(t).lower() for t in (it.get("stack_tags") or [])]
            if tg and tg not in tags_lower:
                continue
            if tr:
                if tr == "pro" and "tier:pro" not in tags_lower:
                    continue
                if tr == "plus" and "tier:plus" not in tags_lower:
                    continue
                if tr == "pro_plus" and not ("tier:pro" in tags_lower or "tier:plus" in tags_lower):
                    continue
            if int(it.get("stars") or 0) < min_stars:
                continue
            if only_cli and not it.get("cli_install_cmd"):
                continue
            if standalone_only:
                fp = str(it.get("file_path") or "").lower().replace("\\", "/")
                if any(bad in fp for bad in ("/app/", "/(app)/", "/(create)/", "/(marketing)/", "/docs/", "/www/", "/examples/", "/preview/", "playground", "customizer", "site-")):
                    continue
            if ql:
                hay = f"{it.get('name', '')} {it.get('repo', '')} {it.get('file_path', '')} {it.get('cli_install_cmd') or ''}".lower()
                if ql not in hay:
                    continue
            qm = self.qa_metrics.get(cid, {})
            tier_rank = 3 if "tier:pro" in tags_lower else (2 if "tier:plus" in tags_lower else 1)
            matched.append({
                **it,
                "verified": is_verified,
                "dom_nodes": qm.get("dom_nodes", 0),
                "_tier_rank": tier_rank,
            })

        if sort == "best":
            matched.sort(
                key=lambda x: (x["_tier_rank"], x.get("dom_nodes", 0), int(x.get("stars") or 0)),
                reverse=True,
            )

        if diverse and len(matched) > 1:
            by_repo: dict[str, list[dict[str, Any]]] = {}
            for item in matched:
                rk = str(item.get("repo") or "").lower()
                by_repo.setdefault(rk, []).append(item)
            interleaved: list[dict[str, Any]] = []
            round_idx = 0
            while len(interleaved) < len(matched):
                added = False
                for bucket in by_repo.values():
                    if round_idx < len(bucket):
                        interleaved.append(bucket[round_idx])
                        added = True
                if not added:
                    break
                round_idx += 1
            matched = interleaved

        total = len(matched)
        page_items = [{k: v for k, v in it.items() if k != "_tier_rank"} for it in matched[offset : offset + limit]]
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "qa_verified_count": len(self.qa_pass_ids),
            "items": page_items,
        }

    def get_full_component(self, comp_id: str) -> dict[str, Any] | None:
        self.reload_if_changed()
        cached = self._comp_cache.get(comp_id)
        if cached is not None:
            return cached
        meta = self.by_id.get(comp_id)
        if not meta:
            return None
        shard_name = str(meta.get("shard") or "")
        shard_path = COMPONENTS_DIR / Path(shard_name).name
        if not shard_path.is_file():
            return None
        with self._shard_lock:
            cached = self._comp_cache.get(comp_id)
            if cached is not None:
                return cached
            with shard_path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    if comp_id in line:
                        obj = json.loads(line)
                        if str(obj.get("id")) == comp_id:
                            if len(self._comp_cache) >= 128:
                                oldest_key = next(iter(self._comp_cache))
                                self._comp_cache.pop(oldest_key, None)
                            self._comp_cache[comp_id] = obj
                            return obj
        return None


CATALOG = ComponentCatalog()


def _build_preview_html(obj: dict[str, Any], thumb: bool = False, theme: str = "dark") -> str:
    """Build a self-contained sandboxed iframe preview page with real motion & crash-proof shims."""
    comp_id = str(obj.get("id") or "")
    raw_code = str(obj.get("code") or "")
    name = str(obj.get("name") or "Component")
    repo = str(obj.get("repo") or "")
    file_path = str(obj.get("file_path") or "")
    payload_json = json.dumps(
        {"id": comp_id, "code": raw_code, "name": name, "repo": repo, "file_path": file_path}
    )
    # Prevent accidental </script> termination inside inline JSON
    payload_json = payload_json.replace("</", "<\\/")
    overflow_css = "overflow: hidden;" if thumb else "overflow: auto;"
    pad_css = "padding: 16px;" if thumb else "padding: 28px;"
    err_css = (
        "display: none; max-width: 420px; text-align: center; font-size: 13px; color: #64748b; "
        "font-family: system-ui, sans-serif; padding: 20px;"
        if thumb
        else "display: none; max-width: 760px; width: 100%; background: var(--card); border: 1px solid #f59e0b; "
        "border-radius: 12px; padding: 16px; font-family: ui-monospace, Consolas, monospace; font-size: 12px; "
        "color: var(--foreground); white-space: pre-wrap;"
    )
    err_js = (
        'if (el) { el.style.display = "block"; el.textContent = "Open Vite Live for full render"; }'
        if thumb
        else 'if (el) { el.style.display = "block"; el.textContent = "Preview notice (complex external/3D imports need Vite sandbox):\\n\\n" + msg; }'
    )

    return f"""<!DOCTYPE html>
<html lang="en" class="{'' if theme == 'light' else 'dark'}" data-theme="{'light' if theme == 'light' else 'dark'}" style="color-scheme: {'light' if theme == 'light' else 'dark'};">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Preview: {html.escape(name)}</title>
  <script>
    (function installOpaqueOriginGuards() {{
      function makeMemStorage() {{
        var store = Object.create(null);
        return {{
          get length() {{ return Object.keys(store).length; }},
          key: function(i) {{ var k = Object.keys(store); return i >= 0 && i < k.length ? k[i] : null; }},
          getItem: function(k) {{ k = String(k); return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; }},
          setItem: function(k, v) {{ store[String(k)] = String(v); }},
          removeItem: function(k) {{ delete store[String(k)]; }},
          clear: function() {{ store = Object.create(null); }}
        }};
      }}
      ["localStorage", "sessionStorage"].forEach(function(prop) {{
        try {{
          var s = window[prop];
          var t = "__asset_probe__";
          s.setItem(t, "1");
          s.removeItem(t);
        }} catch (_e) {{
          try {{
            Object.defineProperty(window, prop, {{ value: makeMemStorage(), configurable: true, writable: true }});
          }} catch (_e2) {{}}
        }}
      }});
      try {{
        if (window.history) {{
          ["pushState", "replaceState"].forEach(function(fn) {{
            var orig = window.history[fn];
            if (typeof orig === "function") {{
              window.history[fn] = function() {{
                try {{ return orig.apply(window.history, arguments); }} catch (_e) {{ return undefined; }}
              }};
            }}
          }});
        }}
      }} catch (_e) {{}}
    }})();
  </script>
  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {{
      darkMode: 'class',
      theme: {{
        extend: {{
          colors: {{
            border: 'hsl(var(--border-hsl) / <alpha-value>)',
            input: 'hsl(var(--input-hsl) / <alpha-value>)',
            ring: 'hsl(var(--ring-hsl) / <alpha-value>)',
            background: 'hsl(var(--background-hsl) / <alpha-value>)',
            foreground: 'hsl(var(--foreground-hsl) / <alpha-value>)',
            primary: {{
              DEFAULT: 'hsl(var(--primary-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--primary-foreground-hsl) / <alpha-value>)',
            }},
            secondary: {{
              DEFAULT: 'hsl(var(--secondary-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--secondary-foreground-hsl) / <alpha-value>)',
            }},
            destructive: {{
              DEFAULT: 'hsl(var(--destructive-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--destructive-foreground-hsl) / <alpha-value>)',
            }},
            muted: {{
              DEFAULT: 'hsl(var(--muted-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--muted-foreground-hsl) / <alpha-value>)',
            }},
            accent: {{
              DEFAULT: 'hsl(var(--accent-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--accent-foreground-hsl) / <alpha-value>)',
            }},
            popover: {{
              DEFAULT: 'hsl(var(--popover-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--popover-foreground-hsl) / <alpha-value>)',
            }},
            card: {{
              DEFAULT: 'hsl(var(--card-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--card-foreground-hsl) / <alpha-value>)',
            }},
            line: 'hsl(var(--line-hsl) / <alpha-value>)',
            edge: 'hsl(var(--edge-hsl) / <alpha-value>)',
            surface: {{
              DEFAULT: 'hsl(var(--surface-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--surface-foreground-hsl) / <alpha-value>)',
              muted: 'hsl(var(--surface-muted-hsl) / <alpha-value>)',
              secondary: 'hsl(var(--surface-secondary-hsl) / <alpha-value>)',
              sunken: 'hsl(var(--surface-sunken-hsl) / <alpha-value>)',
            }},
            dimension: {{
              DEFAULT: 'hsl(var(--dimension-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--dimension-foreground-hsl) / <alpha-value>)',
            }},
            code: {{
              DEFAULT: 'hsl(var(--code-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--code-foreground-hsl) / <alpha-value>)',
            }},
            selection: {{
              DEFAULT: 'hsl(var(--selection-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--selection-foreground-hsl) / <alpha-value>)',
            }},
            link: 'hsl(var(--link-hsl) / <alpha-value>)',
            success: {{
              DEFAULT: 'hsl(var(--success-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--success-foreground-hsl) / <alpha-value>)',
            }},
            warning: {{
              DEFAULT: 'hsl(var(--warning-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--warning-foreground-hsl) / <alpha-value>)',
            }},
            info: {{
              DEFAULT: 'hsl(var(--info-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--info-foreground-hsl) / <alpha-value>)',
            }},
            chart: {{
              1: 'hsl(var(--chart-1-hsl) / <alpha-value>)',
              2: 'hsl(var(--chart-2-hsl) / <alpha-value>)',
              3: 'hsl(var(--chart-3-hsl) / <alpha-value>)',
              4: 'hsl(var(--chart-4-hsl) / <alpha-value>)',
              5: 'hsl(var(--chart-5-hsl) / <alpha-value>)',
            }},
            sidebar: {{
              DEFAULT: 'hsl(var(--sidebar-hsl) / <alpha-value>)',
              foreground: 'hsl(var(--sidebar-foreground-hsl) / <alpha-value>)',
              primary: 'hsl(var(--sidebar-primary-hsl) / <alpha-value>)',
              'primary-foreground': 'hsl(var(--sidebar-primary-foreground-hsl) / <alpha-value>)',
              accent: 'hsl(var(--sidebar-accent-hsl) / <alpha-value>)',
              'accent-foreground': 'hsl(var(--sidebar-accent-foreground-hsl) / <alpha-value>)',
              border: 'hsl(var(--sidebar-border-hsl) / <alpha-value>)',
              ring: 'hsl(var(--sidebar-ring-hsl) / <alpha-value>)',
            }},
          }},
          borderRadius: {{
            lg: 'var(--radius)',
            md: 'calc(var(--radius) - 2px)',
            sm: 'calc(var(--radius) - 4px)',
          }},
        }},
      }},
    }};
  </script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/react/18.3.1/umd/react.production.min.js"></script>
  <script>
    if (!window.React) {{
      document.write('<script src="https://cdn.jsdelivr.net/npm/react@18.3.1/umd/react.production.min.js"><\/script>');
    }}
  </script>
  <script>
    if (!window.React) {{
      document.write('<script src="https://unpkg.com/react@18.3.1/umd/react.production.min.js"><\/script>');
    }}
  </script>
  <script>
    if (window.React) {{
      document.write('<script src="https://cdnjs.cloudflare.com/ajax/libs/react-dom/18.3.1/umd/react-dom.production.min.js"><\/script>');
    }}
  </script>
  <script>
    if (window.React && !window.ReactDOM) {{
      document.write('<script src="https://cdn.jsdelivr.net/npm/react-dom@18.3.1/umd/react-dom.production.min.js"><\/script>');
    }}
  </script>
  <script>
    if (window.React && !window.ReactDOM) {{
      document.write('<script src="https://unpkg.com/react-dom@18.3.1/umd/react-dom.production.min.js"><\/script>');
    }}
  </script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/babel-standalone/7.26.4/babel.min.js"></script>
  <script>
    if (!window.Babel) {{
      document.write('<script src="https://cdn.jsdelivr.net/npm/@babel/standalone@7.26.4/babel.min.js"><\/script>');
    }}
  </script>
  <script>
    if (!window.Babel) {{
      document.write('<script src="https://unpkg.com/@babel/standalone@7.26.4/babel.min.js"><\/script>');
    }}
  </script>
  <script type="module">
    (async () => {{
      const _patchOgl = (m) => {{
        try {{
          if (m && m.Program && m.Program.prototype) {{
            if (typeof m.Program.prototype.setBlendFunc !== "function") {{
              m.Program.prototype.setBlendFunc = function(src, dst, srcAlpha, dstAlpha) {{
                this.blendFunc = {{ src: src, dst: dst, srcAlpha: srcAlpha, dstAlpha: dstAlpha }};
                return this;
              }};
            }}
            if (typeof m.Program.prototype.setBlendEquation !== "function") {{
              m.Program.prototype.setBlendEquation = function(modeRGB, modeAlpha) {{
                this.blendEquation = {{ modeRGB: modeRGB, modeAlpha: modeAlpha }};
                return this;
              }};
            }}
          }}
        }} catch (_pe) {{}}
        return m;
      }};
      try {{
        const mod = await import("https://esm.sh/ogl@1.0.11");
        window.__OGL__ = _patchOgl(mod);
        window.dispatchEvent(new Event("rb-ogl-ready"));
      }} catch (_e) {{
        try {{
          const mod2 = await import("https://cdn.jsdelivr.net/npm/ogl@1.0.11/+esm");
          window.__OGL__ = _patchOgl(mod2);
          window.dispatchEvent(new Event("rb-ogl-ready"));
        }} catch (_e2) {{}}
      }}
    }})();
  </script>
  <style>
    :root {{
      color-scheme: light;
      --background-hsl: 0 0% 100%;
      --foreground-hsl: 222.2 84% 4.9%;
      --card-hsl: 0 0% 100%;
      --card-foreground-hsl: 222.2 84% 4.9%;
      --popover-hsl: 0 0% 100%;
      --popover-foreground-hsl: 222.2 84% 4.9%;
      --primary-hsl: 222.2 47.4% 11.2%;
      --primary-foreground-hsl: 210 40% 98%;
      --secondary-hsl: 210 40% 96.1%;
      --secondary-foreground-hsl: 222.2 47.4% 11.2%;
      --muted-hsl: 210 40% 96.1%;
      --muted-foreground-hsl: 215.4 16.3% 46.9%;
      --accent-hsl: 210 40% 96.1%;
      --accent-foreground-hsl: 222.2 47.4% 11.2%;
      --destructive-hsl: 0 84.2% 60.2%;
      --destructive-foreground-hsl: 210 40% 98%;
      --border-hsl: 214.3 31.8% 91.4%;
      --input-hsl: 214.3 31.8% 91.4%;
      --ring-hsl: 222.2 84% 4.9%;
      --line-hsl: 214.3 31.8% 86%;
      --edge-hsl: 214.3 31.8% 88%;
      --surface-hsl: 0 0% 98%;
      --surface-foreground-hsl: 222.2 84% 4.9%;
      --surface-muted-hsl: 210 40% 96.1%;
      --surface-secondary-hsl: 210 40% 94%;
      --surface-sunken-hsl: 210 40% 93%;
      --dimension-hsl: 215.4 16.3% 56%;
      --dimension-foreground-hsl: 215.4 16.3% 42%;
      --code-hsl: 210 40% 96.1%;
      --code-foreground-hsl: 222.2 84% 4.9%;
      --selection-hsl: 222.2 47.4% 11.2%;
      --selection-foreground-hsl: 210 40% 98%;
      --link-hsl: 221.2 83.2% 53.3%;
      --success-hsl: 142.1 76.2% 36.3%;
      --success-foreground-hsl: 355.7 100% 97.3%;
      --warning-hsl: 38 92% 50%;
      --warning-foreground-hsl: 48 96% 89%;
      --info-hsl: 199 89% 48%;
      --info-foreground-hsl: 210 40% 98%;
      --chart-1-hsl: 12 76% 61%;
      --chart-2-hsl: 173 58% 39%;
      --chart-3-hsl: 197 37% 24%;
      --chart-4-hsl: 43 74% 66%;
      --chart-5-hsl: 27 87% 67%;
      --sidebar-hsl: 0 0% 98%;
      --sidebar-foreground-hsl: 240 5.3% 26.1%;
      --sidebar-primary-hsl: 240 5.9% 10%;
      --sidebar-primary-foreground-hsl: 0 0% 98%;
      --sidebar-accent-hsl: 240 4.8% 95.9%;
      --sidebar-accent-foreground-hsl: 240 5.9% 10%;
      --sidebar-border-hsl: 220 13% 91%;
      --sidebar-ring-hsl: 217.2 91.2% 59.8%;
      --radius: 0.5rem;

      /* Tailwind v4 palette custom properties */
      --color-white: #ffffff;
      --color-black: #000000;
      --color-zinc-50: #fafafa; --color-zinc-100: #f4f4f5; --color-zinc-200: #e4e4e7; --color-zinc-300: #d4d4d8; --color-zinc-400: #a1a1aa; --color-zinc-500: #71717a; --color-zinc-600: #52525b; --color-zinc-700: #3f3f46; --color-zinc-800: #27272a; --color-zinc-900: #18181b; --color-zinc-950: #09090b;
      --color-slate-50: #f8fafc; --color-slate-100: #f1f5f9; --color-slate-200: #e2e8f0; --color-slate-300: #cbd5e1; --color-slate-400: #94a3b8; --color-slate-500: #64748b; --color-slate-600: #475569; --color-slate-700: #334155; --color-slate-800: #1e293b; --color-slate-900: #0f172a; --color-slate-950: #020617;
      --color-gray-50: #f9fafb; --color-gray-100: #f3f4f6; --color-gray-200: #e5e7eb; --color-gray-300: #d1d5db; --color-gray-400: #9ca3af; --color-gray-500: #6b7280; --color-gray-600: #4b5563; --color-gray-700: #374151; --color-gray-800: #1f2937; --color-gray-900: #111827; --color-gray-950: #030712;
      --color-neutral-50: #fafafa; --color-neutral-100: #f5f5f5; --color-neutral-200: #e5e5e5; --color-neutral-300: #d4d4d4; --color-neutral-400: #a3a3a3; --color-neutral-500: #737373; --color-neutral-600: #525252; --color-neutral-700: #404040; --color-neutral-800: #262626; --color-neutral-900: #171717; --color-neutral-950: #0a0a0a;
      --color-stone-50: #fafaf9; --color-stone-100: #f5f5f4; --color-stone-200: #e7e5e4; --color-stone-300: #d6d3d1; --color-stone-400: #a8a29e; --color-stone-500: #78716c; --color-stone-600: #57534e; --color-stone-700: #44403c; --color-stone-800: #292524; --color-stone-900: #1c1917; --color-stone-950: #0c0a09;
      --color-blue-50: #eff6ff; --color-blue-100: #dbeafe; --color-blue-200: #bfdbfe; --color-blue-300: #93c5fd; --color-blue-400: #60a5fa; --color-blue-500: #3b82f6; --color-blue-600: #2563eb; --color-blue-700: #1d4ed8; --color-blue-800: #1e40af; --color-blue-900: #1e3a8a; --color-blue-950: #172554;
      --color-indigo-50: #eef2ff; --color-indigo-100: #e0e7ff; --color-indigo-200: #c7d2fe; --color-indigo-300: #a5b4fc; --color-indigo-400: #818cf8; --color-indigo-500: #6366f1; --color-indigo-600: #4f46e5; --color-indigo-700: #4338ca; --color-indigo-800: #3730a3; --color-indigo-900: #312e81; --color-indigo-950: #1e1b4b;
      --color-violet-50: #f5f3ff; --color-violet-100: #ede9fe; --color-violet-200: #ddd6fe; --color-violet-300: #c4b5fd; --color-violet-400: #a78bfa; --color-violet-500: #8b5cf6; --color-violet-600: #7c3aed; --color-violet-700: #6d28d9; --color-violet-800: #5b21b6; --color-violet-900: #4c1d95; --color-violet-950: #2e1065;
      --color-purple-50: #faf5ff; --color-purple-100: #f3e8ff; --color-purple-200: #e9d5ff; --color-purple-300: #d8b4fe; --color-purple-400: #c084fc; --color-purple-500: #a855f7; --color-purple-600: #9333ea; --color-purple-700: #7e22ce; --color-purple-800: #6b21a8; --color-purple-900: #581c87; --color-purple-950: #3b0764;
      --color-emerald-50: #ecfdf5; --color-emerald-100: #d1fae5; --color-emerald-200: #a7f3d0; --color-emerald-300: #6ee7b7; --color-emerald-400: #34d399; --color-emerald-500: #10b981; --color-emerald-600: #059669; --color-emerald-700: #047857; --color-emerald-800: #065f46; --color-emerald-900: #064e3b; --color-emerald-950: #022c22;
      --color-green-50: #f0fdf4; --color-green-100: #dcfce7; --color-green-200: #bbf7d0; --color-green-300: #86efac; --color-green-400: #4ade80; --color-green-500: #22c55e; --color-green-600: #16a34a; --color-green-700: #15803d; --color-green-800: #166534; --color-green-900: #14532d; --color-green-950: #052e16;
      --color-red-50: #fef2f2; --color-red-100: #fee2e2; --color-red-200: #fecaca; --color-red-300: #fca5a5; --color-red-400: #f87171; --color-red-500: #ef4444; --color-red-600: #dc2626; --color-red-700: #b91c1c; --color-red-800: #991b1b; --color-red-900: #7f1d1d; --color-red-950: #450a0a;
      --color-amber-50: #fffbeb; --color-amber-100: #fef3c7; --color-amber-200: #fde68a; --color-amber-300: #fcd34d; --color-amber-400: #fbbf24; --color-amber-500: #f59e0b; --color-amber-600: #d97706; --color-amber-700: #b45309; --color-amber-800: #92400e; --color-amber-900: #78350f; --color-amber-950: #451a03;
      --color-orange-50: #fff7ed; --color-orange-100: #ffedd5; --color-orange-200: #fed7aa; --color-orange-300: #fdba74; --color-orange-400: #fb923c; --color-orange-500: #f97316; --color-orange-600: #ea580c; --color-orange-700: #c2410c; --color-orange-800: #9a3412; --color-orange-900: #7c2d12; --color-orange-950: #431407;
      --color-rose-50: #fff1f2; --color-rose-100: #ffe4e6; --color-rose-200: #fecdd3; --color-rose-300: #fda4af; --color-rose-400: #fb7185; --color-rose-500: #f43f5e; --color-rose-600: #e11d48; --color-rose-700: #be123c; --color-rose-800: #9f1239; --color-rose-900: #881337; --color-rose-950: #4c0519;
      --color-cyan-50: #ecfeff; --color-cyan-100: #cffafe; --color-cyan-200: #a5f3fc; --color-cyan-300: #67e8f9; --color-cyan-400: #22d3ee; --color-cyan-500: #06b6d4; --color-cyan-600: #0891b2; --color-cyan-700: #0e7490; --color-cyan-800: #155e75; --color-cyan-900: #164e63; --color-cyan-950: #083344;
      --color-sky-50: #f0f9ff; --color-sky-100: #e0f2fe; --color-sky-200: #bae6fd; --color-sky-300: #7dd3fc; --color-sky-400: #38bdf8; --color-sky-500: #0ea5e9; --color-sky-600: #0284c7; --color-sky-700: #0369a1; --color-sky-800: #075985; --color-sky-900: #0c4a6e; --color-sky-950: #082f49;
      --color-teal-50: #f0fdfa; --color-teal-100: #ccfbf1; --color-teal-200: #99f6e4; --color-teal-300: #5eead4; --color-teal-400: #2dd4bf; --color-teal-500: #14b8a6; --color-teal-600: #0d9488; --color-teal-700: #0f766e; --color-teal-800: #115e59; --color-teal-900: #134e4a; --color-teal-950: #042f2e;
    }}
    .dark {{
      color-scheme: dark;
      --background-hsl: 222.2 84% 4.9%;
      --foreground-hsl: 210 40% 98%;
      --card-hsl: 222.2 84% 6.5%;
      --card-foreground-hsl: 210 40% 98%;
      --popover-hsl: 222.2 84% 6.5%;
      --popover-foreground-hsl: 210 40% 98%;
      --primary-hsl: 210 40% 98%;
      --primary-foreground-hsl: 222.2 47.4% 11.2%;
      --secondary-hsl: 217.2 32.6% 17.5%;
      --secondary-foreground-hsl: 210 40% 98%;
      --muted-hsl: 217.2 32.6% 17.5%;
      --muted-foreground-hsl: 215 20.2% 65.1%;
      --accent-hsl: 217.2 32.6% 17.5%;
      --accent-foreground-hsl: 210 40% 98%;
      --destructive-hsl: 0 62.8% 40.6%;
      --destructive-foreground-hsl: 210 40% 98%;
      --border-hsl: 217.2 32.6% 20%;
      --input-hsl: 217.2 32.6% 20%;
      --ring-hsl: 212.7 26.8% 83.9%;
      --line-hsl: 217.2 32.6% 24%;
      --edge-hsl: 217.2 32.6% 22%;
      --surface-hsl: 222.2 84% 6.5%;
      --surface-foreground-hsl: 210 40% 98%;
      --surface-muted-hsl: 217.2 32.6% 15%;
      --surface-secondary-hsl: 217.2 32.6% 17.5%;
      --surface-sunken-hsl: 222.2 84% 3.5%;
      --dimension-hsl: 215 20.2% 52%;
      --dimension-foreground-hsl: 215 20.2% 68%;
      --code-hsl: 217.2 32.6% 14%;
      --code-foreground-hsl: 210 40% 98%;
      --selection-hsl: 210 40% 98%;
      --selection-foreground-hsl: 222.2 47.4% 11.2%;
      --link-hsl: 217.2 91.2% 59.8%;
      --success-hsl: 142.1 70.6% 45.3%;
      --success-foreground-hsl: 144.9 80.4% 10%;
      --warning-hsl: 48 96% 53%;
      --warning-foreground-hsl: 26 83% 14%;
      --info-hsl: 199 89% 56%;
      --info-foreground-hsl: 222.2 47.4% 11.2%;
      --chart-1-hsl: 220 70% 50%;
      --chart-2-hsl: 160 60% 45%;
      --chart-3-hsl: 30 80% 55%;
      --chart-4-hsl: 280 65% 60%;
      --chart-5-hsl: 340 75% 55%;
      --sidebar-hsl: 240 5.9% 10%;
      --sidebar-foreground-hsl: 240 4.8% 95.9%;
      --sidebar-primary-hsl: 224.3 76.3% 48%;
      --sidebar-primary-foreground-hsl: 0 0% 100%;
      --sidebar-accent-hsl: 240 3.7% 15.9%;
      --sidebar-accent-foreground-hsl: 240 4.8% 95.9%;
      --sidebar-border-hsl: 240 3.7% 15.9%;
      --sidebar-ring-hsl: 217.2 91.2% 59.8%;
      --radius: 0.5rem;
    }}
    :root, .dark {{
      /* Resolved CSS <color> tokens (re-evaluated on both :root and .dark) */
      --background: hsl(var(--background-hsl));
      --foreground: hsl(var(--foreground-hsl));
      --card: hsl(var(--card-hsl));
      --card-foreground: hsl(var(--card-foreground-hsl));
      --popover: hsl(var(--popover-hsl));
      --popover-foreground: hsl(var(--popover-foreground-hsl));
      --primary: hsl(var(--primary-hsl));
      --primary-foreground: hsl(var(--primary-foreground-hsl));
      --secondary: hsl(var(--secondary-hsl));
      --secondary-foreground: hsl(var(--secondary-foreground-hsl));
      --muted: hsl(var(--muted-hsl));
      --muted-foreground: hsl(var(--muted-foreground-hsl));
      --accent: hsl(var(--accent-hsl));
      --accent-foreground: hsl(var(--accent-foreground-hsl));
      --destructive: hsl(var(--destructive-hsl));
      --destructive-foreground: hsl(var(--destructive-foreground-hsl));
      --border: hsl(var(--border-hsl));
      --input: hsl(var(--input-hsl));
      --ring: hsl(var(--ring-hsl));
      --line: hsl(var(--line-hsl));
      --edge: hsl(var(--edge-hsl));
      --surface: hsl(var(--surface-hsl));
      --surface-foreground: hsl(var(--surface-foreground-hsl));
      --surface-muted: hsl(var(--surface-muted-hsl));
      --surface-secondary: hsl(var(--surface-secondary-hsl));
      --surface-sunken: hsl(var(--surface-sunken-hsl));
      --dimension: hsl(var(--dimension-hsl));
      --dimension-foreground: hsl(var(--dimension-foreground-hsl));
      --code: hsl(var(--code-hsl));
      --code-foreground: hsl(var(--code-foreground-hsl));
      --selection: hsl(var(--selection-hsl));
      --selection-foreground: hsl(var(--selection-foreground-hsl));
      --link: hsl(var(--link-hsl));
      --success: hsl(var(--success-hsl));
      --success-foreground: hsl(var(--success-foreground-hsl));
      --warning: hsl(var(--warning-hsl));
      --warning-foreground: hsl(var(--warning-foreground-hsl));
      --info: hsl(var(--info-hsl));
      --info-foreground: hsl(var(--info-foreground-hsl));
      --chart-1: hsl(var(--chart-1-hsl));
      --chart-2: hsl(var(--chart-2-hsl));
      --chart-3: hsl(var(--chart-3-hsl));
      --chart-4: hsl(var(--chart-4-hsl));
      --chart-5: hsl(var(--chart-5-hsl));
      --sidebar: hsl(var(--sidebar-hsl));
      --sidebar-background: var(--sidebar);
      --sidebar-foreground: hsl(var(--sidebar-foreground-hsl));
      --sidebar-primary: hsl(var(--sidebar-primary-hsl));
      --sidebar-primary-foreground: hsl(var(--sidebar-primary-foreground-hsl));
      --sidebar-accent: hsl(var(--sidebar-accent-hsl));
      --sidebar-accent-foreground: hsl(var(--sidebar-accent-foreground-hsl));
      --sidebar-border: hsl(var(--sidebar-border-hsl));
      --sidebar-ring: hsl(var(--sidebar-ring-hsl));
      --color-background: var(--background);
      --color-foreground: var(--foreground);
      --color-card: var(--card);
      --color-primary: var(--primary);
      --color-secondary: var(--secondary);
      --color-muted: var(--muted);
      --color-accent: var(--accent);
      --color-border: var(--border);
      --color-sidebar: var(--sidebar);
    }}
    * {{ scrollbar-width: none; border-color: var(--border); }}
    *::-webkit-scrollbar {{ display: none; }}
    html, body {{
      margin: 0;
      padding: 0;
      {overflow_css}
      background: var(--background);
      color: var(--foreground);
    }}
    body {{
      min-height: 100vh;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      display: flex;
      align-items: center;
      justify-content: center;
      {pad_css}
    }}
    #root {{
      position: relative;
      width: 100%;
      height: 100vh;
      min-height: 100vh;
      box-sizing: border-box;
    }}
    #err {{ {err_css} }}
  </style>
</head>
<body>
  <div id="root" class="w-full flex items-center justify-center"></div>
  <div id="err"></div>

  <script>
    (function() {{
      var __reportedError = false;
      var __readyPayload = null;
      var __errorPayload = null;
      var __DATA__ = {payload_json};
      var __COMP_ID__ = (__DATA__ && __DATA__.id) || "";

      function postParent(payload) {{
        try {{
          if (window.parent && window.parent !== window) {{
            if (payload && typeof payload === "object" && !payload.componentId && __COMP_ID__) {{
              payload.componentId = __COMP_ID__;
            }}
            window.parent.postMessage(payload, "*");
          }}
        }} catch (_) {{}}
      }}

      function showErr(msg) {{
        __reportedError = true;
        var text = String(msg || "Preview error");
        __errorPayload = {{ type: "preview-error", componentId: __COMP_ID__, message: text }};
        var el = document.getElementById("err");
        postParent(__errorPayload);
        postParent({{ type: "asset-preview-error", componentId: __COMP_ID__, message: text }});
        {err_js}
      }}

      var __triggerReplay__ = null;

      function __isBenignPreviewError(msg) {{
        var s = String(msg || "");
        return /ResizeObserver loop|SecurityError|localStorage|sessionStorage|history\\.(push|replace)State|document\\.cookie|Script error\\.?/i.test(s);
      }}

      function __measureDescendantRect(root, includeAriaHidden) {{
        var best = {{ width: 0, height: 0 }};
        if (!root) return best;
        try {{
          var all = root.querySelectorAll("*");
          var limit = Math.min(all.length, 500);
          for (var i = 0; i < limit; i++) {{
            var el = all[i];
            if (!el || el.hidden) continue;
            if (!includeAriaHidden && el.getAttribute("aria-hidden") === "true") continue;
            var tag = (el.tagName || "").toLowerCase();
            var r = el.getBoundingClientRect();
            if (tag === "svg" && (r.width < 2 || r.height < 2)) continue;
            if (r.width >= 8 && r.height >= 8) {{
              var cs = window.getComputedStyle ? window.getComputedStyle(el) : null;
              if (cs && cs.display === "none") continue;
              if (!includeAriaHidden && cs && cs.visibility === "hidden") continue;
              if (r.width > best.width) best.width = r.width;
              if (r.height > best.height) best.height = r.height;
            }}
          }}
        }} catch (_e) {{}}
        return best;
      }}

      function __hasLiveDom() {{
        try {{
          var root = document.getElementById("root");
          if (!root) return false;
          var textLen = (root.innerText || "").trim().length;
          var visualEls = root.querySelectorAll("svg,img,canvas,input,button,video,iframe,table,form,hr").length;
          var styledEls = root.querySelectorAll("[style],[class]").length;
          if (!(textLen > 0 || visualEls > 0 || styledEls >= 2)) return false;
          var rect = root.getBoundingClientRect();
          if (rect.height >= 8 && rect.width >= 8) return true;
          var desc = __measureDescendantRect(root, false);
          if (desc.height >= 8 && desc.width >= 8) return true;
          var descFallback = __measureDescendantRect(root, true);
          return descFallback.height >= 8 && descFallback.width >= 8;
        }} catch (_e) {{
          return false;
        }}
      }}

      function probeDomAndReport(allowEmptyReport) {{
        if (__reportedError && !__readyPayload) {{
          if (__errorPayload) postParent(__errorPayload);
          return true;
        }}
        try {{
          var root = document.getElementById("root");
          var textLen = root ? (root.innerText || "").trim().length : 0;
          var visualEls = root ? root.querySelectorAll("svg,img,canvas,input,button,video,iframe,table,form,hr").length : 0;
          var styledEls = root ? root.querySelectorAll("[style],[class]").length : 0;
          var rect = root ? root.getBoundingClientRect() : {{ width: 0, height: 0 }};
          var effW = rect.width;
          var effH = rect.height;
          if (effW < 8 || effH < 8) {{
            var desc = __measureDescendantRect(root, false);
            effW = Math.max(effW, desc.width);
            effH = Math.max(effH, desc.height);
          }}
          if (effW < 8 || effH < 8) {{
            var descFallback = __measureDescendantRect(root, true);
            effW = Math.max(effW, descFallback.width);
            effH = Math.max(effH, descFallback.height);
          }}
          if ((textLen > 0 || visualEls > 0 || styledEls >= 2) && effH >= 8 && effW >= 8) {{
            __readyPayload = {{
              type: "preview-ready",
              componentId: __COMP_ID__,
              height: Math.round(effH),
              textLen: textLen,
              visualEls: visualEls,
              styledEls: styledEls
            }};
            postParent(__readyPayload);
            return true;
          }}
          if (allowEmptyReport) {{
            postParent({{ type: "preview-empty", componentId: __COMP_ID__, message: "Sandbox rendered empty DOM" }});
            return true;
          }}
        }} catch (wdErr) {{
          showErr((wdErr && wdErr.message) || String(wdErr));
          return true;
        }}
        return false;
      }}

      // Respond immediately to parent preview-ping and preview-replay
      window.addEventListener("message", function(ev) {{
        var d = ev && ev.data;
        if (typeof d === "string") {{
          try {{ d = JSON.parse(d); }} catch (_e) {{ return; }}
        }}
        if (!d || typeof d !== "object") return;
        if (d.type === "preview-ping") {{
          if (__readyPayload) {{
            postParent(__readyPayload);
          }} else if (__errorPayload) {{
            postParent(__errorPayload);
          }} else {{
            probeDomAndReport(false);
          }}
        }} else if (d.type === "preview-visible") {{
          if (!window.__HAS_HANDLED_VISIBLE__ && typeof __triggerReplay__ === "function") {{
            window.__HAS_HANDLED_VISIBLE__ = true;
            try {{ __triggerReplay__("visible"); }} catch (_) {{}}
          }}
        }} else if (d.type === "preview-replay" || d.type === "replay-motion") {{
          if (typeof __triggerReplay__ === "function") {{
            try {{ __triggerReplay__("replay"); }} catch (_) {{}}
          }}
        }} else if (d.type === "set-theme" || d.type === "preview-theme") {{
          var nextTheme = String(d.theme || "").trim().toLowerCase() === "light" ? "light" : "dark";
          var isDark = nextTheme === "dark";
          try {{
            document.documentElement.classList.toggle("dark", isDark);
            document.documentElement.dataset.theme = nextTheme;
            document.documentElement.style.colorScheme = nextTheme;
          }} catch (_) {{}}
        }}
      }});

      window.onerror = function(message, _src, _line, _col, err) {{
        var msg = (err && err.message) || message || "Runtime error";
        if (__isBenignPreviewError(msg) || __readyPayload || __hasLiveDom()) {{
          try {{ console.warn("[preview non-fatal]", msg); }} catch (_) {{}}
          return true;
        }}
        showErr(msg);
        return true;
      }};
      window.onunhandledrejection = function(ev) {{
        var reason = ev && ev.reason;
        var msg = (reason && reason.message) || String(reason || "Unhandled promise rejection");
        if (__isBenignPreviewError(msg) || __readyPayload || __hasLiveDom()) {{
          try {{ console.warn("[preview non-fatal rejection]", msg); }} catch (_) {{}}
          return;
        }}
        showErr(msg);
      }};

      try {{
        if (typeof window.React === "undefined" || typeof window.ReactDOM === "undefined" || typeof window.Babel === "undefined") {{
          throw new Error("Sandbox runtime CDN (React/ReactDOM/Babel) failed to load");
        }}

        var React = window.React;
        var ReactDOM = window.ReactDOM;
        var Babel = window.Babel;

        var SAFE_PROXY_TAG = Symbol("SAFE_PROXY_TAG");
        var MOTION_VALUE_TAG = Symbol("MOTION_VALUE_TAG");

        function isSafeProxy(v) {{
          return Boolean(v && (typeof v === "object" || typeof v === "function") && v[SAFE_PROXY_TAG] === true);
        }}

        function isMotionValue(v) {{
          return Boolean(v && typeof v === "object" && v[MOTION_VALUE_TAG] === true);
        }}

        function safeToString(v) {{
          if (v === null || v === undefined) return "";
          if (typeof v === "string") return v;
          if (typeof v === "number" || typeof v === "boolean" || typeof v === "bigint") return String(v);
          if (typeof v === "symbol") return "";
          try {{
            var prim = v[Symbol.toPrimitive];
            if (typeof prim === "function") {{
              var r = prim.call(v, "string");
              if (r === null || (typeof r !== "object" && typeof r !== "function")) return r == null ? "" : String(r);
            }}
          }} catch (_) {{}}
          try {{
            if (typeof v.toString === "function") {{
              var s = v.toString();
              if (s === null || (typeof s !== "object" && typeof s !== "function")) return s == null ? "" : String(s);
            }}
          }} catch (_) {{}}
          return "";
        }}

        function safeToNumber(v) {{
          if (v === null || v === undefined) return 0;
          if (typeof v === "number") return isFinite(v) ? v : 0;
          if (typeof v === "boolean") return v ? 1 : 0;
          if (typeof v === "symbol") return 0;
          try {{
            var n = Number(v);
            return isFinite(n) ? n : 0;
          }} catch (_) {{
            return 0;
          }}
        }}

        function unwrapMotionVal(v) {{
          var depth = 0;
          while (isMotionValue(v) && depth < 8) {{
            v = v.get();
            depth++;
          }}
          return v;
        }}

        function sanitizeStyleValue(v) {{
          v = unwrapMotionVal(v);
          if (v === null || v === undefined) return undefined;
          if (typeof v === "string" || typeof v === "number") return v;
          if (typeof v === "boolean" || typeof v === "symbol") return undefined;
          if (isSafeProxy(v)) return "";
          return undefined;
        }}

        function sanitizeStyleObj(rawStyle) {{
          if (!rawStyle || typeof rawStyle !== "object" || isSafeProxy(rawStyle)) return undefined;
          var out = {{}};
          var keys = Object.keys(rawStyle);
          for (var i = 0; i < keys.length; i++) {{
            var k = keys[i];
            var sv = sanitizeStyleValue(rawStyle[k]);
            if (sv !== undefined) out[k] = sv;
          }}
          return out;
        }}

        var ARRAY_EMPTY_RET = {{
          map: 1, filter: 1, slice: 1, flatMap: 1, concat: 1,
          sort: 1, reverse: 1, flat: 1, splice: 1, split: 1
        }};
        var ARRAY_FALSE_RET = {{ some: 1, every: 1, includes: 1 }};
        var ARRAY_MINUS1_RET = {{ findIndex: 1, indexOf: 1, lastIndexOf: 1 }};
        var ARRAY_UNDEF_RET = {{ find: 1, at: 1, pop: 1, shift: 1 }};
        var ARRAY_ZERO_RET = {{ push: 1, unshift: 1, fill: 1, copyWithin: 1 }};
        var EMPTY_ITER = function() {{
          return {{ next: function() {{ return {{ done: true, value: undefined }}; }} }};
        }};

        function handleArrayProp(prop) {{
          if (prop === Symbol.iterator || prop === "entries" || prop === "keys" || prop === "values") return EMPTY_ITER;
          if (prop === "length") return 0;
          if (prop in ARRAY_EMPTY_RET) return function() {{ return []; }};
          if (prop in ARRAY_FALSE_RET) return function() {{ return false; }};
          if (prop in ARRAY_MINUS1_RET) return function() {{ return -1; }};
          if (prop in ARRAY_UNDEF_RET) return function() {{ return undefined; }};
          if (prop === "forEach") return function() {{}};
          if (prop in ARRAY_ZERO_RET) return function() {{ return 0; }};
          if (prop === "reduce" || prop === "reduceRight") {{
            return function(_cb, init) {{ return init !== undefined ? init : undefined; }};
          }}
          if (prop === "join") return function() {{ return ""; }};
          return undefined;
        }}

        function makeDeepSafeProxy(label) {{
          var fn = function() {{ return proxy; }};
          var proxy = new Proxy(fn, {{
            get: function(_target, prop) {{
              if (prop === SAFE_PROXY_TAG) return true;
              if (prop === Symbol.toPrimitive) {{
                return function(hint) {{ return hint === "number" ? 0 : ""; }};
              }}
              if (prop === "toString" || prop === "toJSON") return function() {{ return ""; }};
              if (prop === "valueOf") return function() {{ return 0; }};
              if (prop === Symbol.toStringTag) return label || "SafeProxy";
              if (prop === "then") return undefined;
              if (prop === "current") return null;
              var arrRes = handleArrayProp(prop);
              if (arrRes !== undefined || prop === "length") return arrRes;
              if (prop === "trim" || prop === "toLowerCase" || prop === "toUpperCase" || prop === "replace") {{
                return function() {{ return ""; }};
              }}
              return proxy;
            }},
            apply: function() {{ return proxy; }},
            construct: function() {{ return proxy; }}
          }});
          return proxy;
        }}

        function splitVariantPrefix(token) {{
          var bracketDepth = 0;
          var parenDepth = 0;
          var lastColon = -1;
          for (var i = 0; i < token.length; i++) {{
            var ch = token[i];
            if (ch === "[") bracketDepth++;
            else if (ch === "]" && bracketDepth > 0) bracketDepth--;
            else if (ch === "(" && bracketDepth === 0) parenDepth++;
            else if (ch === ")" && bracketDepth === 0 && parenDepth > 0) parenDepth--;
            else if (ch === ":" && bracketDepth === 0 && parenDepth === 0) lastColon = i;
          }}
          if (lastColon === -1) return {{ variants: "", body: token }};
          return {{ variants: token.slice(0, lastColon + 1), body: token.slice(lastColon + 1) }};
        }}

        var TW_V4_VAR_RE = /^(!?)(-?)([a-z][a-z0-9]*(?:-[a-z0-9]+)*)-\((?:([a-z-]+):)?(--[A-Za-z0-9_-]+)(?:,([^)]+))?\)(?:\/(\[[^\]]+\]|\(--[A-Za-z0-9_-]+\)|[0-9.]+))?(!?)$/;
        var TW_COLOR_UTILS = new Set([
          "bg", "text", "border", "border-t", "border-r", "border-b", "border-l",
          "border-x", "border-y", "border-s", "border-e", "divide", "outline", "ring",
          "ring-offset", "inset-ring", "shadow", "inset-shadow", "fill", "stroke",
          "decoration", "accent", "caret", "from", "via", "to"
        ]);

        function normalizeTwV4Token(token) {{
          if (token.indexOf("-(") === -1) return token;
          var parts = splitVariantPrefix(token);
          var variants = parts.variants;
          var body = parts.body;
          if (!body || body.charAt(0) === "[") return token;
          var m = body.match(TW_V4_VAR_RE);
          if (!m) return token;
          var leadImp = m[1], neg = m[2], util = m[3], typeHint = m[4] || "";
          var varName = m[5];
          var fallback = m[6] ? m[6].trim().replace(/\s+/g, "_") : "";
          var mod = m[7] || "", trailImp = m[8];
          var imp = (leadImp || trailImp) ? "!" : "";
          var varExpr = "var(" + varName + (fallback ? "," + fallback : "") + ")";
          if (mod && !neg && TW_COLOR_UTILS.has(util) && (!typeHint || typeHint === "color")) {{
            if (/^[0-9]+(?:\.[0-9]+)?$/.test(mod)) {{
              var pct = parseFloat(mod);
              if (pct >= 0 && pct <= 100) {{
                return variants + imp + util + "-[color-mix(in_srgb," + varExpr + "_" + mod + "%,transparent)]";
              }}
            }} else if (/^\[([0-9]*\.?[0-9]+)\]$/.test(mod)) {{
              var pctDec = Math.round(parseFloat(mod.slice(1, -1)) * 10000) / 100;
              if (pctDec >= 0 && pctDec <= 100) {{
                return variants + imp + util + "-[color-mix(in_srgb," + varExpr + "_" + pctDec + "%,transparent)]";
              }}
            }}
          }}
          var modOut = "";
          if (mod) {{
            modOut = (mod.indexOf("(--") === 0 && mod.charAt(mod.length - 1) === ")")
              ? "/[var(" + mod.slice(1, -1) + ")]"
              : "/" + mod;
          }}
          return variants + imp + neg + util + "-[" + (typeHint ? typeHint + ":" : "") + varExpr + "]" + modOut;
        }}

        function normalizeTwV4Classes(cls) {{
          if (typeof cls !== "string" || cls.indexOf("-(") === -1) return cls;
          return cls.replace(/\S+/g, normalizeTwV4Token);
        }}

        function cn() {{
          var out = [];
          for (var i = 0; i < arguments.length; i++) {{
            var a = arguments[i];
            if (!a || isSafeProxy(a)) continue;
            if (Array.isArray(a)) {{
              var nested = cn.apply(null, a);
              if (nested) out.push(nested);
            }} else if (typeof a === "object") {{
              if (isMotionValue(a)) {{
                var mvStr = safeToString(unwrapMotionVal(a));
                if (mvStr) out.push(mvStr);
              }} else {{
                for (var k in a) {{
                  if (Object.prototype.hasOwnProperty.call(a, k) && a[k]) out.push(k);
                }}
              }}
            }} else if (typeof a === "string" || typeof a === "number") {{
              out.push(String(a));
            }}
          }}
          return normalizeTwV4Classes(out.join(" "));
        }}

        // Fallback SVG placeholder for broken/non-string static image imports (e.g. hero-video)
        var FALLBACK_IMG_SVG =
          "data:image/svg+xml;charset=utf-8," +
          encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720">' +
            '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">' +
            '<stop offset="0%" stop-color="#0f172a"/><stop offset="50%" stop-color="#1e293b"/><stop offset="100%" stop-color="#334155"/>' +
            '</linearGradient></defs><rect width="1280" height="720" fill="url(#g)"/>' +
            '<circle cx="640" cy="360" r="180" fill="#38bdf8" fill-opacity="0.12"/>' +
            '<circle cx="640" cy="360" r="105" fill="#818cf8" fill-opacity="0.16"/>' +
            '</svg>'
          );

        function sanitizeImageSrc(src) {{
          if (typeof src === "string") {{
            var trimmed = src.trim();
            if (/^(https?:\\/\\/|data:image\\/|blob:)/i.test(trimmed)) return trimmed;
            return FALLBACK_IMG_SVG;
          }}
          if (src && typeof src === "object" && typeof src.src === "string") {{
            return sanitizeImageSrc(src.src);
          }}
          return FALLBACK_IMG_SVG;
        }}

        // =========================================================================
        // REAL FRAMER MOTION & MOTION/REACT ANIMATION ENGINE (WAAPI + CSS)
        // =========================================================================
        var __ACTIVE_RAF_ANIMS__ = new Set();
        function __STOP_ALL_MOTION__() {{
          __ACTIVE_RAF_ANIMS__.forEach(function(ctrl) {{
            try {{ if (ctrl && typeof ctrl.stop === "function") ctrl.stop(); }} catch (_) {{}}
          }});
          __ACTIVE_RAF_ANIMS__.clear();
        }}
        window.__STOP_ALL_MOTION__ = __STOP_ALL_MOTION__;

        function __nowMs() {{
          return (typeof performance !== "undefined" && typeof performance.now === "function")
            ? performance.now()
            : Date.now();
        }}

        function createMotionValue(initialVal) {{
          var _val = initialVal !== undefined ? initialVal : 0;
          var _prev = _val;
          var _listeners = new Set();
          var _eventMap = Object.create(null);
          var _samples = [];
          var _activeCtrl = null;
          var _now0 = __nowMs();
          if (typeof _val === "number" && isFinite(_val)) {{
            _samples.push({{ v: _val, t: _now0 }});
          }}

          function _emit(evName, payload) {{
            var set = _eventMap[evName];
            if (set) {{
              set.forEach(function(cb) {{ try {{ cb(payload); }} catch (_) {{}} }});
            }}
          }}

          function _rawSet(next, notify) {{
            if (next === _val) return;
            _prev = _val;
            _val = next;
            var t = __nowMs();
            if (typeof next === "number" && isFinite(next)) {{
              _samples.push({{ v: next, t: t }});
              if (_samples.length > 6) _samples.shift();
            }} else {{
              _samples.length = 0;
            }}
            if (notify !== false) {{
              _listeners.forEach(function(cb) {{
                try {{ cb(_val); }} catch (_) {{}}
              }});
              _emit("change", _val);
            }}
          }}

          var mv = {{
            _rawSet: _rawSet,
            _onExternalSet: null,
            _onExternalJump: null,
            _setActiveCtrl: function(ctrl) {{
              if (_activeCtrl && _activeCtrl !== ctrl) {{
                try {{ _activeCtrl.stop(); }} catch (_) {{}}
              }}
              _activeCtrl = ctrl;
            }},
            _emitEvent: _emit,
            get: function() {{ return _val; }},
            getPrevious: function() {{ return _prev; }},
            getVelocity: function() {{
              if (_samples.length < 2) return 0;
              var last = _samples[_samples.length - 1];
              var now = __nowMs();
              if (now - last.t > 140) return 0;
              var first = _samples[0];
              for (var i = _samples.length - 2; i >= 0; i--) {{
                if (last.t - _samples[i].t >= 16) {{
                  first = _samples[i];
                  break;
                }}
              }}
              var dt = (last.t - first.t) / 1000;
              if (dt <= 0.0005) return 0;
              var vel = (last.v - first.v) / dt;
              return isFinite(vel) ? vel : 0;
            }},
            set: function(next, render) {{
              if (typeof mv._onExternalSet === "function") {{
                mv._onExternalSet(next);
                return;
              }}
              _rawSet(next, render);
            }},
            jump: function(next) {{
              if (_activeCtrl) {{
                try {{ _activeCtrl.stop(); }} catch (_) {{}}
                _activeCtrl = null;
              }}
              if (typeof mv._onExternalJump === "function") {{
                mv._onExternalJump(next);
                return;
              }}
              _samples.length = 0;
              _rawSet(next, true);
            }},
            stop: function() {{
              if (_activeCtrl) {{
                try {{ _activeCtrl.stop(); }} catch (_) {{}}
                _activeCtrl = null;
              }}
            }},
            isAnimating: function() {{ return Boolean(_activeCtrl); }},
            on: function(ev, cb) {{
              if (typeof ev === "function") {{
                cb = ev;
                ev = "change";
              }}
              if (typeof cb !== "function") return function() {{}};
              if (ev === "change") {{
                _listeners.add(cb);
                return function() {{ _listeners.delete(cb); }};
              }}
              if (!_eventMap[ev]) _eventMap[ev] = new Set();
              _eventMap[ev].add(cb);
              return function() {{ if (_eventMap[ev]) _eventMap[ev].delete(cb); }};
            }},
            onChange: function(cb) {{ return mv.on("change", cb); }},
            clearListeners: function() {{ _listeners.clear(); _eventMap = Object.create(null); }},
            destroy: function() {{ mv.stop(); mv.clearListeners(); }},
            toString: function() {{ return safeToString(_val); }},
            valueOf: function() {{ return safeToNumber(_val); }}
          }};
          mv[MOTION_VALUE_TAG] = true;
          mv[Symbol.toPrimitive] = function(hint) {{
            if (hint === "number") return safeToNumber(_val);
            return safeToString(_val);
          }};
          return mv;
        }}

        var MOTION_STRIP_PROPS = [
          "initial", "animate", "exit", "transition", "variants",
          "whileHover", "whileTap", "whileFocus", "whileDrag", "whileInView",
          "viewport", "layout", "layoutId", "layoutDependency", "layoutScroll", "layoutRoot",
          "drag", "dragConstraints", "dragElastic", "dragMomentum", "dragTransition",
          "dragSnapToOrigin", "dragPropagation", "dragListener", "dragControls",
          "onHoverStart", "onHoverEnd", "onTap", "onTapStart", "onTapCancel",
          "onPan", "onPanStart", "onPanSessionStart", "onPanEnd",
          "onDrag", "onDragStart", "onDragEnd", "onDirectionLock",
          "onViewportEnter", "onViewportLeave", "onAnimationStart", "onAnimationComplete",
          "onUpdate", "onLayoutAnimationStart", "onLayoutAnimationComplete",
          "onBeforeLayoutMeasure", "onLayoutMeasure", "onMeasureDragConstraints",
          "custom", "inherit", "transformTemplate", "transitionEnd", "transformValues",
          "values", "forwardMotionProps", "reducedMotion", "features", "strict",
          "transformTiming", "spinTiming", "opacityTiming", "willChange"
        ];
        var MOTION_STRIP_SET = new Set(MOTION_STRIP_PROPS);

        function stripMotionProps(obj) {{
          if (!obj || typeof obj !== "object") return obj;
          var keys = Object.keys(obj);
          for (var i = 0; i < keys.length; i++) {{
            var k = keys[i];
            if (k !== "style" && MOTION_STRIP_SET.has(k)) delete obj[k];
          }}
          return obj;
        }}

        function fmtLen(v) {{
          v = unwrapMotionVal(v);
          if (typeof v === "number") return v + "px";
          return safeToString(v);
        }}

        function fmtDeg(v) {{
          v = unwrapMotionVal(v);
          if (typeof v === "number") return v + "deg";
          return safeToString(v);
        }}

        function resolveEase(ease, type) {{
          if (type === "spring") return "cubic-bezier(0.22, 1.18, 0.36, 1)";
          if (Array.isArray(ease) && ease.length === 4) {{
            return "cubic-bezier(" + ease.join(",") + ")";
          }}
          if (ease === "linear") return "linear";
          if (ease === "easeIn") return "ease-in";
          if (ease === "easeOut") return "ease-out";
          if (ease === "easeInOut") return "ease-in-out";
          if (ease === "circIn") return "cubic-bezier(0.55, 0, 1, 0.45)";
          if (ease === "circOut") return "cubic-bezier(0, 0.55, 0.45, 1)";
          if (ease === "circInOut") return "cubic-bezier(0.85, 0, 0.15, 1)";
          if (ease === "backIn") return "cubic-bezier(0.36, 0, 0.66, -0.56)";
          if (ease === "backOut") return "cubic-bezier(0.34, 1.56, 0.64, 1)";
          if (ease === "backInOut") return "cubic-bezier(0.68, -0.6, 0.32, 1.6)";
          return "cubic-bezier(0.22, 1, 0.36, 1)";
        }}

        function resolveDurationMs(tr) {{
          if (tr && tr.duration != null && isFinite(tr.duration)) {{
            return Math.max(150, Math.round(tr.duration * 1000));
          }}
          if (tr && tr.type === "spring") {{
            var k = tr.stiffness > 0 ? tr.stiffness : 260;
            var d = tr.damping > 0 ? tr.damping : 22;
            var m = tr.mass > 0 ? tr.mass : 1;
            var zeta = d / (2 * Math.sqrt(k * m));
            var omega = Math.sqrt(k / m);
            var estSec = zeta < 1 ? (4 / (zeta * omega)) : (4.5 / omega);
            return Math.max(250, Math.min(1800, Math.round(estSec * 1000)));
          }}
          return 550;
        }}

        function buildTransformFromObj(st) {{
          if (!st || typeof st !== "object") return "";
          var parts = [];
          if (st.x !== undefined || st.y !== undefined || st.z !== undefined) {{
            var x = st.x !== undefined ? fmtLen(st.x) : "0px";
            var y = st.y !== undefined ? fmtLen(st.y) : "0px";
            if (st.z !== undefined) {{
              parts.push("translate3d(" + x + "," + y + "," + fmtLen(st.z) + ")");
            }} else {{
              parts.push("translate(" + x + "," + y + ")");
            }}
          }}
          if (st.scale !== undefined) parts.push("scale(" + safeToNumber(unwrapMotionVal(st.scale)) + ")");
          if (st.scaleX !== undefined) parts.push("scaleX(" + safeToNumber(unwrapMotionVal(st.scaleX)) + ")");
          if (st.scaleY !== undefined) parts.push("scaleY(" + safeToNumber(unwrapMotionVal(st.scaleY)) + ")");
          if (st.rotate !== undefined) parts.push("rotate(" + fmtDeg(st.rotate) + ")");
          if (st.rotateX !== undefined) parts.push("rotateX(" + fmtDeg(st.rotateX) + ")");
          if (st.rotateY !== undefined) parts.push("rotateY(" + fmtDeg(st.rotateY) + ")");
          if (st.skewX !== undefined) parts.push("skewX(" + fmtDeg(st.skewX) + ")");
          if (st.skewY !== undefined) parts.push("skewY(" + fmtDeg(st.skewY) + ")");
          return parts.join(" ");
        }}

        var DIRECT_CSS_PROPS = [
          "opacity", "backgroundColor", "background", "backgroundPosition", "backgroundSize",
          "color", "borderColor", "borderRadius", "borderWidth", "outlineColor",
          "width", "height", "minWidth", "minHeight", "maxWidth", "maxHeight",
          "top", "left", "right", "bottom", "filter", "backdropFilter", "clipPath",
          "boxShadow", "textShadow", "letterSpacing", "fontSize", "lineHeight",
          "padding", "margin", "gap", "transformOrigin",
          "flex", "flexGrow", "flexShrink", "zIndex", "order",
          "fill", "stroke", "strokeWidth", "strokeDasharray", "strokeDashoffset"
        ];

        var PX_CSS_PROPS = {{
          width: 1, height: 1, minWidth: 1, minHeight: 1, maxWidth: 1, maxHeight: 1,
          top: 1, left: 1, right: 1, bottom: 1, borderRadius: 1, borderWidth: 1,
          padding: 1, margin: 1, gap: 1, fontSize: 1
        }};

        var NON_ANIM_KEYS = {{ transition: 1, transitionEnd: 1, times: 1, ease: 1 }};

        var SVG_ATTR_PROPS = [
          "d", "cx", "cy", "r", "rx", "ry",
          "x1", "y1", "x2", "y2", "viewBox", "points",
          "pathLength", "pathOffset", "pathSpacing",
          "stopColor", "stopOpacity"
        ];
        var SVG_ATTR_TO_KEBAB = {{
          strokeWidth: "stroke-width",
          strokeDasharray: "stroke-dasharray",
          strokeDashoffset: "stroke-dashoffset",
          strokeLinecap: "stroke-linecap",
          strokeLinejoin: "stroke-linejoin",
          stopColor: "stop-color",
          stopOpacity: "stop-opacity",
          fillOpacity: "fill-opacity",
          strokeOpacity: "stroke-opacity"
        }};
        var SVG_GEOM_ONLY_ATTRS = {{
          d: 1, cx: 1, cy: 1, r: 1, rx: 1, ry: 1,
          x1: 1, y1: 1, x2: 1, y2: 1, viewBox: 1, points: 1,
          pathLength: 1, pathOffset: 1, pathSpacing: 1
        }};
        var SVG_PATH_TAGS = {{
          path: 1, circle: 1, rect: 1, line: 1, polygon: 1, polyline: 1, ellipse: 1
        }};

        function isSvgTagName(tag) {{
          return typeof tag === "string" && (
            tag === "svg" || tag === "path" || tag === "circle" || tag === "ellipse" ||
            tag === "rect" || tag === "line" || tag === "polygon" || tag === "polyline" ||
            tag === "g" || tag === "defs" || tag === "linearGradient" || tag === "radialGradient" ||
            tag === "stop" || tag === "clipPath" || tag === "mask" || tag === "pattern" ||
            tag === "text" || tag === "tspan" || tag === "use" || tag === "filter"
          );
        }}

        function setSvgAttr(el, key, val) {{
          if (!el || val === undefined || val === null) return;
          if (key === "pathOffset" || key === "pathSpacing") return;
          var attrName = SVG_ATTR_TO_KEBAB[key] || key;
          try {{
            if (key === "strokeDasharray" || key === "strokeDashoffset" ||
                key === "strokeWidth" || key === "fill" || key === "stroke" ||
                key === "stopColor" || key === "stopOpacity") {{
              if (el.style) el.style[key] = String(val);
            }}
            el.setAttribute(attrName, String(val));
          }} catch (_) {{}}
        }}

        function motionStateToFrame(st, isSvg) {{
          if (!st || typeof st !== "object") return {{}};
          var frame = {{}};
          var tf = buildTransformFromObj(st);
          if (tf) frame.transform = tf;
          for (var i = 0; i < DIRECT_CSS_PROPS.length; i++) {{
            var p = DIRECT_CSS_PROPS[i];
            var val = st[p];
            if (val !== undefined && val !== null && !Array.isArray(val)) {{
              var unwrapped = unwrapMotionVal(val);
              frame[p] = (typeof unwrapped === "number" && PX_CSS_PROPS[p] && !isSvg)
                ? (unwrapped + "px")
                : safeToString(unwrapped);
            }}
          }}
          for (var j = 0; j < SVG_ATTR_PROPS.length; j++) {{
            var sp = SVG_ATTR_PROPS[j];
            if (sp === "pathLength" || sp === "pathOffset" || sp === "pathSpacing") continue;
            var sv = st[sp];
            if (sv !== undefined && sv !== null && !Array.isArray(sv)) {{
              frame[sp] = safeToString(unwrapMotionVal(sv));
            }}
          }}
          if (st.pathLength !== undefined && !Array.isArray(st.pathLength)) {{
            var pl = safeToNumber(unwrapMotionVal(st.pathLength));
            var pOff = st.pathOffset !== undefined ? safeToNumber(unwrapMotionVal(st.pathOffset)) : null;
            var pSp = st.pathSpacing !== undefined ? safeToNumber(unwrapMotionVal(st.pathSpacing)) : 1;
            if (isFinite(pl)) {{
              var clampedLen = Math.max(0, Math.min(1, pl));
              frame.__svgPathLengthAttr = "1";
              if (pOff !== null && isFinite(pOff)) {{
                frame.strokeDasharray = clampedLen + " " + (isFinite(pSp) ? pSp : 1);
                frame.strokeDashoffset = String(-pOff);
              }} else {{
                frame.strokeDasharray = "1";
                frame.strokeDashoffset = String(Math.max(0, 1 - clampedLen));
              }}
            }}
          }}
          return frame;
        }}

        function isSvgNode(el) {{
          return Boolean(el && (el.namespaceURI === "http://www.w3.org/2000/svg" || (typeof SVGElement !== "undefined" && el instanceof SVGElement)));
        }}

        var NON_WAAPI_LAYOUT_PROPS = {{
          flex: 1, display: 1, position: 1, visibility: 1,
          pointerEvents: 1, overflow: 1, overflowX: 1, overflowY: 1
        }};

        function normalizeCssCompareVal(v) {{
          return String(v == null ? "" : v).trim().toLowerCase().replace(/\\s+/g, " ");
        }}

        function framesAreNoop(frames) {{
          if (!frames || frames.length < 2) return true;
          var allKeys = Object.create(null);
          for (var i = 0; i < frames.length; i++) {{
            var f = frames[i];
            if (!f || typeof f !== "object") continue;
            var ks = Object.keys(f);
            for (var j = 0; j < ks.length; j++) allKeys[ks[j]] = 1;
          }}
          var unionKeys = Object.keys(allKeys);
          if (!unionKeys.length) return true;
          var base = frames[0] || {{}};
          for (var fi = 1; fi < frames.length; fi++) {{
            var cur = frames[fi] || {{}};
            for (var ki = 0; ki < unionKeys.length; ki++) {{
              var k = unionKeys[ki];
              if (normalizeCssCompareVal(base[k]) !== normalizeCssCompareVal(cur[k])) {{
                return false;
              }}
            }}
          }}
          return true;
        }}

        function sanitizeWaapiFrames(frames, el) {{
          if (!frames || !frames.length) return [];
          var measuredH = 0;
          var measuredW = 0;
          if (el && typeof el.getBoundingClientRect === "function") {{
            try {{
              var rect = el.getBoundingClientRect();
              measuredH = Math.max(el.scrollHeight || 0, Math.ceil(rect.height || 0));
              measuredW = Math.max(el.scrollWidth || 0, Math.ceil(rect.width || 0));
            }} catch (_) {{}}
          }}
          var cleaned = [];
          var hasAnyTransform = false;
          for (var i = 0; i < frames.length; i++) {{
            var src = frames[i];
            if (!src || typeof src !== "object") continue;
            var dst = {{}};
            var ks = Object.keys(src);
            for (var j = 0; j < ks.length; j++) {{
              var k = ks[j];
              if (NON_WAAPI_LAYOUT_PROPS[k] || SVG_GEOM_ONLY_ATTRS[k] || k === "__svgPathLengthAttr") continue;
              var val = src[k];
              if (val === undefined || val === null || val === "") continue;
              if (k === "height" && String(val).trim().toLowerCase() === "auto") {{
                if (measuredH > 0) dst.height = measuredH + "px";
                continue;
              }}
              if (k === "width" && String(val).trim().toLowerCase() === "auto") {{
                if (measuredW > 0) dst.width = measuredW + "px";
                continue;
              }}
              dst[k] = String(val);
            }}
            if (dst.transform) hasAnyTransform = true;
            if (Object.keys(dst).length > 0) cleaned.push(dst);
          }}
          if (hasAnyTransform) {{
            for (var ti = 0; ti < cleaned.length; ti++) {{
              if (!cleaned[ti].transform) cleaned[ti].transform = "none";
            }}
          }}
          return cleaned;
        }}

        function buildKeyframes(fromState, toState, skipSynthesize, isSvg) {{
          var maxSteps = 1;
          var keys = toState && typeof toState === "object" ? Object.keys(toState) : [];
          for (var i = 0; i < keys.length; i++) {{
            var key = keys[i];
            if (NON_ANIM_KEYS[key]) continue;
            var v = toState[key];
            if (Array.isArray(v) && v.length > maxSteps) maxSteps = v.length;
          }}
          if (maxSteps > 1) {{
            var frames = [];
            var hasAnyTransform = false;
            var prevSnap = {{}};
            for (var step = 0; step < maxSteps; step++) {{
              var snap = {{}};
              for (var j = 0; j < keys.length; j++) {{
                var k = keys[j];
                if (NON_ANIM_KEYS[k]) continue;
                var val = toState[k];
                if (Array.isArray(val)) {{
                  var raw = val[Math.min(step, val.length - 1)];
                  if (raw !== null && raw !== undefined) snap[k] = raw;
                  else if (prevSnap[k] !== undefined) snap[k] = prevSnap[k];
                }} else if (val !== null && val !== undefined) {{
                  snap[k] = val;
                }}
              }}
              prevSnap = snap;
              var f = motionStateToFrame(snap, isSvg);
              if (f.transform) hasAnyTransform = true;
              if (Object.keys(f).length > 0) frames.push(f);
            }}
            if (hasAnyTransform) {{
              for (var fi = 0; fi < frames.length; fi++) {{
                if (!frames[fi].transform) frames[fi].transform = "none";
              }}
            }}
            return frames;
          }}
          var fromF = motionStateToFrame(fromState, isSvg);
          var toF = motionStateToFrame(toState, isSvg);
          if (Object.keys(toF).length === 0) return [];
          if (Object.keys(fromF).length === 0) {{
            if (skipSynthesize) return [toF];
            fromF = {{}};
            if (toF.opacity !== undefined) fromF.opacity = "0";
            if (toF.transform !== undefined) fromF.transform = "none";
            if (Object.keys(fromF).length === 0) return [toF];
          }} else {{
            if (fromF.transform && !toF.transform) toF.transform = "translate(0px,0px) scale(1) rotate(0deg)";
            if (!fromF.transform && toF.transform) fromF.transform = "translate(0px,0px) scale(1) rotate(0deg)";
          }}
          return [fromF, toF];
        }}

        function synthesizeFallbackVariant(label) {{
          var k = String(label || "").toLowerCase();
          if (/^(hidden|initial|closed|exit|collapsed|offscreen|inactive)$/.test(k)) {{
            return {{ opacity: 0, y: 16 }};
          }}
          if (/^(visible|show|shown|animate|open|expanded|enter|onscreen|active)$/.test(k)) {{
            return {{ opacity: 1, y: 0 }};
          }}
          if (/^(hover|hovered)$/.test(k)) return {{ y: -2, scale: 1.01 }};
          if (/^(tap|pressed)$/.test(k)) return {{ scale: 0.98 }};
          return null;
        }}

        function resolveVariantObj(state, variants, custom) {{
          if (!state) return null;
          if (typeof state === "string") {{
            if (isSafeProxy(variants)) return synthesizeFallbackVariant(state);
            if (!variants || !variants[state]) return null;
            var v = variants[state];
            if (isSafeProxy(v)) return synthesizeFallbackVariant(state);
            if (typeof v === "function") {{
              try {{
                var fnRes = v(custom);
                return (fnRes && typeof fnRes === "object" && !isSafeProxy(fnRes)) ? fnRes : null;
              }} catch (_) {{ return null; }}
            }}
            return (v && typeof v === "object" && !isSafeProxy(v)) ? v : null;
          }}
          if (Array.isArray(state)) {{
            var merged = {{}};
            for (var i = 0; i < state.length; i++) {{
              var sub = resolveVariantObj(state[i], variants, custom);
              if (sub && typeof sub === "object") Object.assign(merged, sub);
            }}
            return Object.keys(merged).length ? merged : null;
          }}
          if (typeof state === "object" && !isSafeProxy(state)) return state;
          return null;
        }}

        function applyFrameToEl(el, frame) {{
          if (!el || !frame) return;
          var svgEl = isSvgNode(el);
          var keys = Object.keys(frame);
          for (var i = 0; i < keys.length; i++) {{
            var k = keys[i];
            var v = frame[k];
            if (v === undefined || v === null) continue;
            if (svgEl && k === "__svgPathLengthAttr") {{
              try {{ el.setAttribute("pathLength", String(v)); }} catch (_) {{}}
              continue;
            }}
            if (svgEl && (SVG_GEOM_ONLY_ATTRS[k] || SVG_ATTR_TO_KEBAB[k])) {{
              setSvgAttr(el, k, v);
              continue;
            }}
            if (el.style) {{
              try {{ el.style[k] = v; }} catch (_) {{}}
            }}
          }}
        }}

        function safeAnimSig(initObj, animObj, trObj, extraFlag) {{
          var seen = typeof WeakSet !== "undefined" ? new WeakSet() : null;
          try {{
            return JSON.stringify([initObj, animObj, trObj, extraFlag], function(_, v) {{
              if (v === Infinity) return "__INF__";
              if (v === -Infinity) return "__NINF__";
              if (typeof v === "function") return "[fn]";
              if (v && typeof v === "object" && seen) {{
                if (seen.has(v)) return "[cyc]";
                seen.add(v);
              }}
              return v;
            }});
          }} catch (_) {{
            return String(Boolean(initObj)) + "|" + String(Boolean(animObj)) + "|" + String(Boolean(extraFlag));
          }}
        }}

        function isVariantLabel(v) {{
          return typeof v === "string" || (Array.isArray(v) && v.length > 0 && v.every(function(x) {{ return typeof x === "string"; }}));
        }}

        function isInPreviewOrViewport(el, viewportOpts) {{
          if (!el || typeof el.getBoundingClientRect !== "function") return true;
          try {{
            var rect = el.getBoundingClientRect();
            var vh = window.innerHeight || document.documentElement.clientHeight || 800;
            var vw = window.innerWidth || document.documentElement.clientWidth || 1200;
            if (rect.width === 0 && rect.height === 0) return true;
            var margin = 0;
            if (viewportOpts && typeof viewportOpts.margin === "string") {{
              var m = parseFloat(viewportOpts.margin);
              if (isFinite(m)) margin = m;
            }}
            var amount = (viewportOpts && viewportOpts.amount) || "some";
            var topVisible = rect.top < vh - margin;
            var bottomVisible = rect.bottom > margin;
            var horizVisible = rect.left < vw && rect.right > 0;
            if (!topVisible || !bottomVisible || !horizVisible) {{
              return window.self !== window.top && rect.top < Math.max(vh * 2.5, 2000);
            }}
            if (amount === "all") return rect.top >= 0 && rect.bottom <= vh;
            if (typeof amount === "number") {{
              var visibleH = Math.min(rect.bottom, vh) - Math.max(rect.top, 0);
              return visibleH >= Math.max(1, rect.height * amount);
            }}
            return true;
          }} catch (_) {{
            return true;
          }}
        }}

        var MotionConfigContext = React.createContext({{
          transition: null,
          reducedMotion: "never"
        }});

        var PresenceContext = React.createContext({{
          isPresent: true,
          initial: undefined,
          onExitComplete: null
        }});

        var MotionVariantContext = React.createContext({{
          initial: undefined,
          animate: undefined,
          whileInView: undefined,
          exit: undefined,
          activeGestureLabel: null,
          hasGestureLabels: false,
          custom: undefined,
          staggerStep: 0,
          staggerDirection: 1,
          delayChildren: 0,
          siblingCounter: null
        }});

        function makeMotionComponent(tag) {{
          var isSvgEl = isSvgTagName(tag);
          var Comp = React.forwardRef(function(props, forwardedRef) {{
            var p = props || {{}};
            var parentCtx = React.useContext(MotionVariantContext);
            var configCtx = React.useContext(MotionConfigContext);
            var presenceCtx = React.useContext(PresenceContext);
            var localRef = React.useRef(null);
            var activeAnimRef = React.useRef(null);
            var hoverAnimRef = React.useRef(null);
            var tapAnimRef = React.useRef(null);
            var focusAnimRef = React.useRef(null);
            var baseFrameRef = React.useRef({{}});
            var inViewFiredRef = React.useRef(false);
            var tapActiveRef = React.useRef(false);
            var hoverActiveRef = React.useRef(false);
            var focusActiveRef = React.useRef(false);
            var activeGestureState = React.useState(null);
            var activeGestureLabel = activeGestureState[0];
            var setActiveGestureLabel = activeGestureState[1];

            var siblingIdxRef = React.useRef(null);
            if (siblingIdxRef.current === null && parentCtx.siblingCounter) {{
              siblingIdxRef.current = parentCtx.siblingCounter.current++;
            }}
            var myStaggerIdx = siblingIdxRef.current !== null ? siblingIdxRef.current : 0;

            var setCombinedRef = React.useCallback(function(node) {{
              localRef.current = node;
              if (typeof forwardedRef === "function") forwardedRef(node);
              else if (forwardedRef && typeof forwardedRef === "object") forwardedRef.current = node;
            }}, [forwardedRef]);

            var effCustom = p.custom !== undefined ? p.custom : parentCtx.custom;
            var inheritAllowed = p.inherit !== false;

            var effInitial = p.initial !== undefined
              ? p.initial
              : (presenceCtx.initial === false ? false : (inheritAllowed && p.variants ? parentCtx.initial : undefined));

            var inheritedTarget = parentCtx.activeGestureLabel
              ? parentCtx.activeGestureLabel
              : (parentCtx.animate !== undefined
                  ? parentCtx.animate
                  : (parentCtx.whileInView !== undefined
                      ? parentCtx.whileInView
                      : (parentCtx.hasGestureLabels ? parentCtx.initial : undefined)));

            var effAnimate = p.animate !== undefined
              ? p.animate
              : (p.whileInView !== undefined
                  ? p.whileInView
                  : (inheritAllowed && p.variants ? inheritedTarget : undefined));

            var inViewState = React.useState(true);
            var inViewActive = inViewState[0];
            var setInViewActive = inViewState[1];

            var skipSynthesize = (effInitial === false || effInitial === null);
            var resolvedInitial = skipSynthesize ? null : resolveVariantObj(effInitial, p.variants, effCustom);
            var resolvedAnimate = resolveVariantObj(effAnimate, p.variants, effCustom);
            var resolvedHover = resolveVariantObj(p.whileHover, p.variants, effCustom);
            var resolvedTap = resolveVariantObj(p.whileTap, p.variants, effCustom);
            var resolvedFocus = resolveVariantObj(p.whileFocus, p.variants, effCustom);

            // Immediate whileInView mount check + IntersectionObserver for scroll updates
            React.useEffect(function() {{
              if (p.whileInView === undefined) return;
              inViewFiredRef.current = false;
              var el = localRef.current;
              if (!el) return;
              var vp = p.viewport || {{}};
              var fireEnter = function() {{
                if (!inViewFiredRef.current || !vp.once) {{
                  inViewFiredRef.current = true;
                  setInViewActive(true);
                  if (typeof p.onViewportEnter === "function") {{
                    try {{ p.onViewportEnter(); }} catch (_) {{}}
                  }}
                }}
              }};
              if (isInPreviewOrViewport(el, vp)) {{
                fireEnter();
                if (vp.once) return;
              }}
              if (typeof IntersectionObserver !== "function") {{
                fireEnter();
                return;
              }}
              var obsOpts = {{
                root: vp.root && vp.root.current ? vp.root.current : null,
                rootMargin: typeof vp.margin === "string" ? vp.margin : "0px",
                threshold: typeof vp.amount === "number" ? vp.amount : (vp.amount === "all" ? 0.99 : 0.01)
              }};
              var isInIframe = false;
              try {{ isInIframe = window.self !== window.top; }} catch (_) {{ isInIframe = true; }}
              var obs = new IntersectionObserver(function(entries) {{
                entries.forEach(function(entry) {{
                  if (entry.isIntersecting) {{
                    fireEnter();
                    if (vp.once) obs.disconnect();
                  }} else if (!vp.once && !isInIframe && inViewFiredRef.current) {{
                    setInViewActive(false);
                    if (typeof p.onViewportLeave === "function") {{
                      try {{ p.onViewportLeave(entry); }} catch (_) {{}}
                    }}
                  }}
                }});
              }}, obsOpts);
              obs.observe(el);
              var fallbackInViewTimer = isInIframe
                ? window.setTimeout(function() {{ fireEnter(); }}, 450)
                : null;
              return function() {{
                obs.disconnect();
                if (fallbackInViewTimer !== null) window.clearTimeout(fallbackInViewTimer);
              }};
            }}, [p.whileInView !== undefined, p.viewport && p.viewport.once]);

            // Subscribe to AnimationControls if animate is a controls object
            React.useEffect(function() {{
              if (effAnimate && typeof effAnimate === "object" && typeof effAnimate._subscribe === "function") {{
                return effAnimate._subscribe(function(cmd, def) {{
                  var el = localRef.current;
                  if (!el) return;
                  var target = resolveVariantObj(def, p.variants, effCustom);
                  if (!target) return;
                  if (cmd === "set") {{
                    var f = motionStateToFrame(target, isSvgEl);
                    applyFrameToEl(el, f);
                    baseFrameRef.current = Object.assign({{}}, baseFrameRef.current, f);
                    return;
                  }}
                  var frames = buildKeyframes(baseFrameRef.current, target, false, isSvgEl);
                  var lastCtrlF = frames.length ? frames[frames.length - 1] : null;
                  if (lastCtrlF && isSvgNode(el)) {{
                    if (lastCtrlF.__svgPathLengthAttr !== undefined) {{
                      try {{ el.setAttribute("pathLength", String(lastCtrlF.__svgPathLengthAttr)); }} catch (_) {{}}
                    }}
                    Object.keys(lastCtrlF).forEach(function(fk) {{
                      if (SVG_GEOM_ONLY_ATTRS[fk]) setSvgAttr(el, fk, lastCtrlF[fk]);
                    }});
                  }}
                  var wCtrlFrames = sanitizeWaapiFrames(frames, el);
                  if (wCtrlFrames.length >= 2 && typeof el.animate === "function") {{
                    var tr = Object.assign({{}}, configCtx.transition || {{}}, p.transition || {{}}, target.transition || {{}});
                    var dur = resolveDurationMs(tr);
                    var del = Math.max(0, Math.round((tr.delay || 0) * 1000));
                    var iters = tr.repeat === Infinity ? Infinity : (typeof tr.repeat === "number" && tr.repeat > 0 ? tr.repeat + 1 : 1);
                    var dir = (tr.repeatType === "reverse" || tr.repeatType === "mirror") ? "alternate" : "normal";
                    try {{
                      if (activeAnimRef.current) {{
                        try {{ activeAnimRef.current.onfinish = null; activeAnimRef.current.cancel(); }} catch (_) {{}}
                        activeAnimRef.current = null;
                      }}
                      var anim = el.animate(wCtrlFrames, {{ duration: dur, delay: del, easing: resolveEase(tr.ease, tr.type), iterations: iters, direction: dir, fill: "both" }});
                      activeAnimRef.current = anim;
                      if (iters !== Infinity) {{
                        anim.onfinish = function() {{
                          var lastF = frames[frames.length - 1];
                          applyFrameToEl(el, lastF);
                          baseFrameRef.current = Object.assign({{}}, baseFrameRef.current, lastF);
                        }};
                      }}
                    }} catch (_) {{
                      applyFrameToEl(el, frames[frames.length - 1]);
                    }}
                  }}
                }});
              }}
            }}, [effAnimate]);

            // Run entrance / reactive / looping animations via Web Animations API
            var animSig = safeAnimSig(resolvedInitial, resolvedAnimate, p.transition, inViewActive);

            var dragAnimRef = React.useRef(null);
            var dragOffsetRef = React.useRef({{ x: 0, y: 0 }});
            var TF_STYLE_KEYS = {{
              x: 1, y: 1, z: 1, scale: 1, scaleX: 1, scaleY: 1,
              rotate: 1, rotateX: 1, rotateY: 1, skewX: 1, skewY: 1
            }};

            React.useEffect(function() {{
              var el = localRef.current;
              if (!el) return;
              if (!resolvedAnimate) {{
                if (resolvedInitial) {{
                  var initF = motionStateToFrame(resolvedInitial, isSvgEl);
                  if (Object.keys(initF).length > 0) {{
                    applyFrameToEl(el, initF);
                    baseFrameRef.current = Object.assign({{}}, initF);
                    if (initF.transform && isSvgNode(el) && el.style) {{
                      try {{
                        el.style.transformBox = "fill-box";
                        if (!el.style.transformOrigin && !initF.transformOrigin) el.style.transformOrigin = "center";
                      }} catch (_) {{}}
                    }}
                  }}
                }}
                return;
              }}
              if (p.whileInView !== undefined && !inViewActive) return;
              if (effAnimate && typeof effAnimate._subscribe === "function") return;

              var tr = Object.assign({{}}, configCtx.transition || {{}}, p.transition || {{}}, (resolvedAnimate && resolvedAnimate.transition) || {{}});
              var fromSrc = Object.keys(baseFrameRef.current || {{}}).length > 0 && parentCtx.hasGestureLabels
                ? baseFrameRef.current
                : resolvedInitial;
              var frames = buildKeyframes(fromSrc, resolvedAnimate, skipSynthesize, isSvgEl);
              if (!frames.length) return;

              var finalF = frames[frames.length - 1];
              baseFrameRef.current = Object.assign({{}}, finalF);

              try {{
                el.dataset.motionEl = "1";
                var intentionalCollapsed = (
                  String(finalF.opacity) === "0" &&
                  (finalF.height === "0px" || finalF.height === "0" || finalF.width === "0px" || finalF.width === "0")
                );
                if (intentionalCollapsed) el.dataset.motionHidden = "1";
                else delete el.dataset.motionHidden;
              }} catch (_) {{}}

              // Apply layout-only props (like flex) and SVG geometry / pathLength="1" immediately
              if (finalF.flex !== undefined && el.style) {{
                try {{ el.style.flex = String(finalF.flex); }} catch (_) {{}}
              }}
              if (isSvgNode(el)) {{
                if (finalF.__svgPathLengthAttr !== undefined) {{
                  try {{ el.setAttribute("pathLength", String(finalF.__svgPathLengthAttr)); }} catch (_) {{}}
                }}
                Object.keys(finalF).forEach(function(fk) {{
                  if (SVG_GEOM_ONLY_ATTRS[fk]) setSvgAttr(el, fk, finalF[fk]);
                }});
              }}

              var waapiFrames = sanitizeWaapiFrames(frames, el);
              var isNoop = framesAreNoop(waapiFrames);

              var hasTransform = waapiFrames.some(function(f) {{ return Boolean(f && f.transform); }});
              if (hasTransform && isSvgNode(el) && el.style) {{
                try {{
                  el.style.transformBox = "fill-box";
                  if (!el.style.transformOrigin && !finalF.transformOrigin) el.style.transformOrigin = "center";
                }} catch (_) {{}}
              }}

              if (activeAnimRef.current) {{
                try {{
                  activeAnimRef.current.onfinish = null;
                  activeAnimRef.current.cancel();
                }} catch (_) {{}}
                activeAnimRef.current = null;
              }}

              if (isNoop || typeof el.animate !== "function" || waapiFrames.length < 2) {{
                applyFrameToEl(el, finalF);
                return;
              }}

              var staggerOffset = (parentCtx.staggerStep || 0) * myStaggerIdx;
              var baseDelaySec = (tr.delay || 0) + (parentCtx.delayChildren || 0) + staggerOffset;
              var durMs = resolveDurationMs(tr);
              var delMs = Math.max(0, Math.round(baseDelaySec * 1000));
              var iters = tr.repeat === Infinity ? Infinity : (typeof tr.repeat === "number" && tr.repeat > 0 ? tr.repeat + 1 : 1);
              var dir = (tr.repeatType === "reverse" || tr.repeatType === "mirror") ? "alternate" : "normal";
              var easing = resolveEase(tr.ease, tr.type);

              if (resolvedInitial) applyFrameToEl(el, waapiFrames[0]);

              try {{
                if (typeof p.onAnimationStart === "function") {{
                  try {{ p.onAnimationStart(); }} catch (_) {{}}
                }}
                var anim = el.animate(waapiFrames, {{
                  duration: durMs,
                  delay: delMs,
                  easing: easing,
                  iterations: iters,
                  direction: dir,
                  fill: "both"
                }});
                activeAnimRef.current = anim;
                var finishSafetyTimer = null;
                if (iters !== Infinity) {{
                  var commitFinish = function() {{
                    if (finishSafetyTimer !== null) {{
                      window.clearTimeout(finishSafetyTimer);
                      finishSafetyTimer = null;
                    }}
                    if (el && el.isConnected) {{
                      applyFrameToEl(el, finalF);
                      baseFrameRef.current = Object.assign({{}}, finalF);
                    }}
                    try {{ anim.cancel(); }} catch (_) {{}}
                    if (activeAnimRef.current === anim) activeAnimRef.current = null;
                    if (typeof p.onAnimationComplete === "function") {{
                      try {{ p.onAnimationComplete(); }} catch (_) {{}}
                    }}
                  }};
                  anim.onfinish = commitFinish;
                  finishSafetyTimer = window.setTimeout(commitFinish, durMs + delMs + 260);
                }} else {{
                  if (waapiFrames[0] && String(waapiFrames[0].opacity) !== "0" && String(waapiFrames[0].strokeDashoffset) !== "1") {{
                    baseFrameRef.current = Object.assign({{}}, waapiFrames[0]);
                  }}
                }}
              }} catch (_) {{
                applyFrameToEl(el, finalF);
              }}

              return function() {{
                if (typeof finishSafetyTimer === "number") {{
                  window.clearTimeout(finishSafetyTimer);
                  finishSafetyTimer = null;
                }}
                if (activeAnimRef.current) {{
                  try {{
                    activeAnimRef.current.onfinish = null;
                    activeAnimRef.current.cancel();
                  }} catch (_) {{}}
                  activeAnimRef.current = null;
                }}
                if (el && el.isConnected && (!el.dataset || el.dataset.motionHidden !== "1")) {{
                  applyFrameToEl(el, finalF);
                }}
              }};
            }}, [animSig]);

            // Resolve live MotionValues in props.style + sanitize non-primitive style values
            var rawStyle = p.style;
            var mvEntries = [];
            var resolvedStyle = undefined;
            if (rawStyle && typeof rawStyle === "object" && !isSafeProxy(rawStyle)) {{
              resolvedStyle = {{}};
              var tfInitObj = {{}};
              var hasTfInit = false;
              var sKeys = Object.keys(rawStyle);
              for (var si = 0; si < sKeys.length; si++) {{
                var sk = sKeys[si];
                var sv = rawStyle[sk];
                if (isMotionValue(sv)) {{
                  mvEntries.push([sk, sv]);
                  if (TF_STYLE_KEYS[sk]) {{
                    tfInitObj[sk] = unwrapMotionVal(sv);
                    hasTfInit = true;
                  }} else {{
                    var cleanV = sanitizeStyleValue(sv);
                    if (cleanV !== undefined) resolvedStyle[sk] = cleanV;
                  }}
                }} else if (TF_STYLE_KEYS[sk]) {{
                  tfInitObj[sk] = sv;
                  hasTfInit = true;
                }} else {{
                  var cleanPlain = sanitizeStyleValue(sv);
                  if (cleanPlain !== undefined) resolvedStyle[sk] = cleanPlain;
                }}
              }}
              if (hasTfInit) {{
                var tfInit = buildTransformFromObj(tfInitObj);
                if (tfInit) resolvedStyle.transform = tfInit;
              }}
            }}

            // Helper to recompute transform from all style MV entries + plain transform keys
            var writeTransformFromStyle = React.useCallback(function(el) {{
              if (!el || !el.style || !rawStyle || typeof rawStyle !== "object") return;
              var tfObj = {{}};
              var hasAny = false;
              var keys = Object.keys(rawStyle);
              for (var i = 0; i < keys.length; i++) {{
                var k = keys[i];
                if (TF_STYLE_KEYS[k]) {{
                  tfObj[k] = unwrapMotionVal(rawStyle[k]);
                  hasAny = true;
                }}
              }}
              if (hasAny) {{
                var tfStr = buildTransformFromObj(tfObj);
                if (tfStr) el.style.transform = tfStr;
              }}
            }}, [rawStyle]);

            // Subscribe to live MotionValue updates on style
            React.useEffect(function() {{
              if (!mvEntries.length || !localRef.current) return;
              var el = localRef.current;
              var unsubs = mvEntries.map(function(pair) {{
                var propName = pair[0];
                var mv = pair[1];
                return mv.on("change", function(nextVal) {{
                  if (!el || !el.style) return;
                  if (TF_STYLE_KEYS[propName]) {{
                    writeTransformFromStyle(el);
                  }} else {{
                    var safeNext = sanitizeStyleValue(nextVal);
                    if (safeNext !== undefined) {{
                      try {{ el.style[propName] = safeNext; }} catch (_) {{}}
                    }}
                  }}
                }});
              }});
              return function() {{
                unsubs.forEach(function(u) {{ try {{ u(); }} catch (_) {{}} }});
              }};
            }}, [rawStyle, writeTransformFromStyle]);

            // Collect top-level MotionValue props (e.g. <motion.radialGradient cx/cy>)
            var propMvEntries = [];
            var pKeys = Object.keys(p);
            for (var pki = 0; pki < pKeys.length; pki++) {{
              var pk = pKeys[pki];
              if (pk === "style" || pk === "children" || pk === "ref" || pk === "key" || /^on[A-Z]/.test(pk) || MOTION_STRIP_SET[pk]) continue;
              if (isMotionValue(p[pk])) {{
                propMvEntries.push([pk, p[pk]]);
              }}
            }}
            var propMvSig = propMvEntries.map(function(x) {{ return x[0]; }}).join(",");

            React.useEffect(function() {{
              if (!propMvEntries.length || !localRef.current) return;
              var el = localRef.current;
              var unsubs = propMvEntries.map(function(pair) {{
                var attrName = pair[0];
                var mv = pair[1];
                return mv.on("change", function(nextVal) {{
                  if (!el) return;
                  var strVal = safeToString(nextVal);
                  if (isSvgNode(el)) {{
                    setSvgAttr(el, attrName, strVal);
                  }} else {{
                    try {{ el.setAttribute(attrName, strVal); }} catch (_) {{}}
                  }}
                }});
              }});
              return function() {{
                unsubs.forEach(function(u) {{ try {{ u(); }} catch (_) {{}} }});
              }};
            }}, [propMvSig, tag]);

            // Cancel gesture animations cleanly on unmount
            React.useEffect(function() {{
              return function() {{
                [hoverAnimRef, tapAnimRef, focusAnimRef].forEach(function(r) {{
                  if (r && r.current) {{
                    try {{ r.current.onfinish = null; r.current.cancel(); }} catch (_) {{}}
                    r.current = null;
                  }}
                }});
              }};
            }}, []);

            // Real pointer-capture drag support (for polaroid-drag, liquid-glass, etc.)
            var dragEnabled = Boolean(p.drag);
            React.useEffect(function() {{
              if (!dragEnabled || !localRef.current) return;
              var el = localRef.current;
              var axis = p.drag === "x" ? "x" : (p.drag === "y" ? "y" : "both");
              var elastic = typeof p.dragElastic === "number" ? p.dragElastic : 0.2;
              var hasMomentum = p.dragMomentum !== false;
              var dragging = false;
              var startClientX = 0;
              var startClientY = 0;
              var startX = 0;
              var startY = 0;
              var lastX = 0;
              var lastY = 0;
              var lastT = 0;
              var vx = 0;
              var vy = 0;
              var momCtrl = null;

              function getBounds() {{
                var c = p.dragConstraints;
                if (!c) return null;
                if (c && c.current && typeof c.current.getBoundingClientRect === "function") {{
                  try {{
                    var cr = c.current.getBoundingClientRect();
                    var er = el.getBoundingClientRect();
                    var halfW = Math.max(0, (cr.width - er.width) / 2);
                    var halfH = Math.max(0, (cr.height - er.height) / 2);
                    return {{ left: -halfW, right: halfW, top: -halfH, bottom: halfH }};
                  }} catch (_) {{ return null; }}
                }}
                if (typeof c === "object") return c;
                return null;
              }}

              function clampCoord(val, minV, maxV, allowElastic) {{
                var lo = typeof minV === "number" ? minV : -Infinity;
                var hi = typeof maxV === "number" ? maxV : Infinity;
                if (val < lo) return allowElastic ? lo + (val - lo) * elastic : lo;
                if (val > hi) return allowElastic ? hi + (val - hi) * elastic : hi;
                return val;
              }}

              function applyPos(nx, ny) {{
                var xMv = rawStyle && isMotionValue(rawStyle.x) ? rawStyle.x : null;
                var yMv = rawStyle && isMotionValue(rawStyle.y) ? rawStyle.y : null;
                dragOffsetRef.current.x = nx;
                dragOffsetRef.current.y = ny;
                if (xMv) xMv.set(nx);
                if (yMv) yMv.set(ny);
                if (!xMv && !yMv && el.style) {{
                  el.style.transform = "translate(" + nx + "px," + ny + "px)";
                }} else {{
                  writeTransformFromStyle(el);
                }}
              }}

              function onPointerDown(e) {{
                if (e.button !== 0 && e.pointerType === "mouse") return;
                if (momCtrl) {{ try {{ momCtrl.stop(); }} catch (_) {{}} momCtrl = null; }}
                dragging = true;
                startClientX = e.clientX;
                startClientY = e.clientY;
                var xMv = rawStyle && isMotionValue(rawStyle.x) ? rawStyle.x : null;
                var yMv = rawStyle && isMotionValue(rawStyle.y) ? rawStyle.y : null;
                startX = xMv ? safeToNumber(xMv.get()) : dragOffsetRef.current.x;
                startY = yMv ? safeToNumber(yMv.get()) : dragOffsetRef.current.y;
                lastX = startX;
                lastY = startY;
                lastT = __nowMs();
                vx = 0;
                vy = 0;
                try {{ if (typeof el.setPointerCapture === "function") el.setPointerCapture(e.pointerId); }} catch (_) {{}}
                var info = {{ point: {{ x: e.clientX, y: e.clientY }}, delta: {{ x: 0, y: 0 }}, offset: {{ x: 0, y: 0 }}, velocity: {{ x: 0, y: 0 }} }};
                if (typeof p.onDragStart === "function") {{ try {{ p.onDragStart(e, info); }} catch (_) {{}} }}
                if (p.whileDrag) {{
                  var wd = resolveVariantObj(p.whileDrag, p.variants, effCustom);
                  if (wd) runGestureAnim(dragAnimRef, wd, 140, "ease-out");
                }}
              }}

              function onPointerMove(e) {{
                if (!dragging) return;
                var dx = axis === "y" ? 0 : (e.clientX - startClientX);
                var dy = axis === "x" ? 0 : (e.clientY - startClientY);
                var bounds = getBounds();
                var nx = startX + dx;
                var ny = startY + dy;
                if (bounds) {{
                  nx = clampCoord(nx, bounds.left, bounds.right, true);
                  ny = clampCoord(ny, bounds.top, bounds.bottom, true);
                }}
                var now = __nowMs();
                var dt = Math.max(0.004, (now - lastT) / 1000);
                vx = (nx - lastX) / dt;
                vy = (ny - lastY) / dt;
                var stepDx = nx - lastX;
                var stepDy = ny - lastY;
                lastX = nx;
                lastY = ny;
                lastT = now;
                applyPos(nx, ny);
                var info = {{ point: {{ x: e.clientX, y: e.clientY }}, delta: {{ x: stepDx, y: stepDy }}, offset: {{ x: dx, y: dy }}, velocity: {{ x: vx, y: vy }} }};
                if (typeof p.onDrag === "function") {{ try {{ p.onDrag(e, info); }} catch (_) {{}} }}
              }}

              function onPointerUp(e) {{
                if (!dragging) return;
                dragging = false;
                try {{ if (typeof el.releasePointerCapture === "function") el.releasePointerCapture(e.pointerId); }} catch (_) {{}}
                clearGestureAnim(dragAnimRef);
                var info = {{ point: {{ x: e.clientX, y: e.clientY }}, delta: {{ x: 0, y: 0 }}, offset: {{ x: lastX - startX, y: lastY - startY }}, velocity: {{ x: vx, y: vy }} }};
                if (typeof p.onDragEnd === "function") {{ try {{ p.onDragEnd(e, info); }} catch (_) {{}} }}

                var bounds = getBounds();
                if (p.dragSnapToOrigin) {{
                  var snapX = rawStyle && isMotionValue(rawStyle.x) ? rawStyle.x : null;
                  var snapY = rawStyle && isMotionValue(rawStyle.y) ? rawStyle.y : null;
                  if (snapX) animateGlobal(snapX, 0, {{ type: "spring", stiffness: 300, damping: 28 }});
                  if (snapY) animateGlobal(snapY, 0, {{ type: "spring", stiffness: 300, damping: 28 }});
                  return;
                }}
                if (hasMomentum && (Math.abs(vx) > 40 || Math.abs(vy) > 40)) {{
                  var cx = lastX, cy = lastY, cvx = vx, cvy = vy;
                  var stopped = false;
                  var rafId = 0;
                  var prevT = __nowMs();
                  momCtrl = {{ stop: function() {{ stopped = true; if (rafId) cancelAnimationFrame(rafId); __ACTIVE_RAF_ANIMS__.delete(momCtrl); }} }};
                  __ACTIVE_RAF_ANIMS__.add(momCtrl);
                  function glide() {{
                    if (stopped) return;
                    var now = __nowMs();
                    var dt = Math.min(0.05, Math.max(0.004, (now - prevT) / 1000));
                    prevT = now;
                    var decay = Math.exp(-5.5 * dt);
                    cvx *= decay;
                    cvy *= decay;
                    cx += cvx * dt;
                    cy += cvy * dt;
                    if (bounds) {{
                      cx = clampCoord(cx, bounds.left, bounds.right, false);
                      cy = clampCoord(cy, bounds.top, bounds.bottom, false);
                    }}
                    applyPos(cx, cy);
                    if (Math.abs(cvx) < 12 && Math.abs(cvy) < 12) {{
                      momCtrl.stop();
                      return;
                    }}
                    rafId = requestAnimationFrame(glide);
                  }}
                  rafId = requestAnimationFrame(glide);
                }} else if (bounds) {{
                  var fx = clampCoord(lastX, bounds.left, bounds.right, false);
                  var fy = clampCoord(lastY, bounds.top, bounds.bottom, false);
                  if (fx !== lastX || fy !== lastY) applyPos(fx, fy);
                }}
              }}

              el.addEventListener("pointerdown", onPointerDown);
              window.addEventListener("pointermove", onPointerMove);
              window.addEventListener("pointerup", onPointerUp);
              window.addEventListener("pointercancel", onPointerUp);
              return function() {{
                if (momCtrl) {{ try {{ momCtrl.stop(); }} catch (_) {{}} }}
                el.removeEventListener("pointerdown", onPointerDown);
                window.removeEventListener("pointermove", onPointerMove);
                window.removeEventListener("pointerup", onPointerUp);
                window.removeEventListener("pointercancel", onPointerUp);
              }};
            }}, [dragEnabled, p.drag, p.dragElastic, p.dragMomentum, p.dragSnapToOrigin]);

            // Build clean DOM props + interactive whileHover / whileTap / whileFocus handlers
            var rest = Object.assign({{}}, p);
            var userOnMouseEnter = p.onMouseEnter;
            var userOnMouseLeave = p.onMouseLeave;
            var userOnMouseDown = p.onMouseDown;
            var userOnMouseUp = p.onMouseUp;
            var userOnPointerDown = p.onPointerDown;
            var userOnPointerUp = p.onPointerUp;
            var userOnPointerCancel = p.onPointerCancel;
            var userOnFocus = p.onFocus;
            var userOnBlur = p.onBlur;
            var onHoverStart = p.onHoverStart;
            var onHoverEnd = p.onHoverEnd;
            var onTapStart = p.onTapStart;
            var onTap = p.onTap;
            var onTapCancel = p.onTapCancel;

            stripMotionProps(rest);
            if (resolvedStyle !== undefined) rest.style = resolvedStyle;
            else if (rest.style !== undefined) rest.style = sanitizeStyleObj(rest.style);
            if (typeof rest.className === "string" && rest.className.indexOf("-(") !== -1) {{
              rest.className = normalizeTwV4Classes(rest.className);
            }}
            // Unwrap direct MotionValue props so React receives primitives
            for (var rmi = 0; rmi < propMvEntries.length; rmi++) {{
              rest[propMvEntries[rmi][0]] = safeToString(unwrapMotionVal(propMvEntries[rmi][1]));
            }}
            // Seed SVG pathLength="1" and resolved SVG geometry (d, cx, cy, etc.) on initial React render
            if (isSvgEl) {{
              if (SVG_PATH_TAGS[tag]) {{
                var hasPathLenAnim = Boolean(
                  (resolvedInitial && resolvedInitial.pathLength !== undefined) ||
                  (resolvedAnimate && resolvedAnimate.pathLength !== undefined) ||
                  p.pathLength !== undefined
                );
                if (hasPathLenAnim && rest.pathLength === undefined) {{
                  rest.pathLength = "1";
                }}
              }}
              var seedSrc = resolvedAnimate || resolvedInitial;
              if (seedSrc && typeof seedSrc === "object") {{
                for (var sgi = 0; sgi < SVG_ATTR_PROPS.length; sgi++) {{
                  var sg = SVG_ATTR_PROPS[sgi];
                  if (sg === "pathLength" || sg === "pathOffset" || sg === "pathSpacing") continue;
                  if (rest[sg] === undefined && seedSrc[sg] !== undefined && !Array.isArray(seedSrc[sg])) {{
                    rest[sg] = safeToString(unwrapMotionVal(seedSrc[sg]));
                  }}
                }}
              }}
            }}
            rest.ref = setCombinedRef;

            var hasHoverLabel = isVariantLabel(p.whileHover);
            var hasTapLabel = isVariantLabel(p.whileTap);
            var hasFocusLabel = isVariantLabel(p.whileFocus);

            function syncGestureCtx() {{
              var nextLbl = null;
              if (tapActiveRef.current && hasTapLabel) nextLbl = p.whileTap;
              else if (hoverActiveRef.current && hasHoverLabel) nextLbl = p.whileHover;
              else if (focusActiveRef.current && hasFocusLabel) nextLbl = p.whileFocus;
              setActiveGestureLabel(function(prev) {{ return prev === nextLbl ? prev : nextLbl; }});
            }}

            function runGestureAnim(refSlot, targetObj, fallbackDurMs, fallbackEaseStr) {{
              var el = localRef.current;
              if (!targetObj || !el) return;
              var gf = motionStateToFrame(targetObj, isSvgEl);
              var gfKeys = Object.keys(gf);
              if (!gfKeys.length) return;
              if (isSvgNode(el)) {{
                for (var gi = 0; gi < gfKeys.length; gi++) {{
                  if (SVG_GEOM_ONLY_ATTRS[gfKeys[gi]]) setSvgAttr(el, gfKeys[gi], gf[gfKeys[gi]]);
                }}
              }}
              if (typeof el.animate !== "function") {{
                applyFrameToEl(el, gf);
                return;
              }}
              try {{
                if (activeAnimRef.current && activeAnimRef.current.playState === "finished") {{
                  applyFrameToEl(el, baseFrameRef.current);
                  activeAnimRef.current.cancel();
                  activeAnimRef.current = null;
                }}
                var gTr = targetObj.transition || p.transition || configCtx.transition;
                var durMs = gTr ? resolveDurationMs(gTr) : fallbackDurMs;
                var easeStr = (gTr && (gTr.ease || gTr.type)) ? resolveEase(gTr.ease, gTr.type) : fallbackEaseStr;
                var fromF = {{}};
                var cs = window.getComputedStyle(el);
                for (var i = 0; i < gfKeys.length; i++) {{
                  var k = gfKeys[i];
                  if (baseFrameRef.current[k] !== undefined) fromF[k] = baseFrameRef.current[k];
                  else if (cs && cs[k] !== undefined && cs[k] !== "") fromF[k] = cs[k];
                  else if (k === "transform") fromF[k] = "none";
                  else if (k === "opacity") fromF[k] = "1";
                }}
                var gFrames = sanitizeWaapiFrames([fromF, gf], el);
                if (framesAreNoop(gFrames) || gFrames.length < 2) return;
                if (refSlot.current) {{
                  refSlot.current.onfinish = null;
                  refSlot.current.cancel();
                }}
                refSlot.current = el.animate(gFrames, {{
                  duration: durMs, easing: easeStr, fill: "forwards"
                }});
              }} catch (_) {{}}
            }}

            function clearGestureAnim(refSlot) {{
              var el = localRef.current;
              if (!el) return;
              if (!refSlot.current) {{
                if (isSvgNode(el) && baseFrameRef.current) applyFrameToEl(el, baseFrameRef.current);
                return;
              }}
              try {{
                var prev = refSlot.current;
                prev.onfinish = null;
                prev.cancel();
                refSlot.current = null;
                var restoreKeys = Object.keys(baseFrameRef.current || {{}});
                if (restoreKeys.length && typeof el.animate === "function") {{
                  var cTr = p.transition || configCtx.transition;
                  var backDur = cTr ? resolveDurationMs(cTr) : 150;
                  var backEase = (cTr && (cTr.ease || cTr.type)) ? resolveEase(cTr.ease, cTr.type) : "cubic-bezier(0.22, 1, 0.36, 1)";
                  var cs = window.getComputedStyle(el);
                  var curF = {{}};
                  var tgtF = {{}};
                  for (var i = 0; i < restoreKeys.length; i++) {{
                    var k = restoreKeys[i];
                    tgtF[k] = baseFrameRef.current[k];
                    curF[k] = (cs && cs[k]) || tgtF[k];
                  }}
                  var rFrames = sanitizeWaapiFrames([curF, tgtF], el);
                  if (!framesAreNoop(rFrames) && rFrames.length >= 2) {{
                    var backAnim = el.animate(rFrames, {{
                      duration: backDur, easing: backEase, fill: "forwards"
                    }});
                    backAnim.onfinish = function() {{
                      applyFrameToEl(el, baseFrameRef.current);
                      try {{ backAnim.cancel(); }} catch (_) {{}}
                    }};
                    return;
                  }}
                }}
                applyFrameToEl(el, baseFrameRef.current);
              }} catch (_) {{
                applyFrameToEl(el, baseFrameRef.current);
              }}
            }}

            if (resolvedHover || hasHoverLabel || onHoverStart || onHoverEnd || resolvedTap || hasTapLabel || onTapCancel) {{
              rest.onMouseEnter = function(e) {{
                if (typeof userOnMouseEnter === "function") userOnMouseEnter(e);
                hoverActiveRef.current = true;
                if (hasHoverLabel) syncGestureCtx();
                if (typeof onHoverStart === "function") onHoverStart(e, {{ point: {{ x: e.clientX, y: e.clientY }} }});
                if (resolvedHover) runGestureAnim(hoverAnimRef, resolvedHover, 200, "cubic-bezier(0.22, 1, 0.36, 1)");
              }};
              rest.onMouseLeave = function(e) {{
                if (typeof userOnMouseLeave === "function") userOnMouseLeave(e);
                hoverActiveRef.current = false;
                if (typeof onHoverEnd === "function") onHoverEnd(e, {{ point: {{ x: e.clientX, y: e.clientY }} }});
                clearGestureAnim(hoverAnimRef);
                if (tapActiveRef.current || tapAnimRef.current) {{
                  tapActiveRef.current = false;
                  if (typeof onTapCancel === "function") onTapCancel(e, {{ point: {{ x: e.clientX, y: e.clientY }} }});
                  clearGestureAnim(tapAnimRef);
                }}
                if (hasHoverLabel || hasTapLabel) syncGestureCtx();
              }};
            }}

            if (resolvedTap || hasTapLabel || onTapStart || onTap || onTapCancel) {{
              var handleTapDown = function(e) {{
                if (tapActiveRef.current) return;
                tapActiveRef.current = true;
                if (hasTapLabel) syncGestureCtx();
                if (typeof onTapStart === "function") onTapStart(e, {{ point: {{ x: e.clientX, y: e.clientY }} }});
                if (resolvedTap) runGestureAnim(tapAnimRef, resolvedTap, 120, "ease-out");
              }};
              var handleTapUp = function(e) {{
                if (!tapActiveRef.current) return;
                tapActiveRef.current = false;
                if (hasTapLabel) syncGestureCtx();
                if (typeof onTap === "function") {{
                  try {{ onTap(e, {{ point: {{ x: e.clientX, y: e.clientY }} }}); }} catch (_) {{}}
                }}
                clearGestureAnim(tapAnimRef);
              }};
              var handleTapAbort = function(e) {{
                if (!tapActiveRef.current) return;
                tapActiveRef.current = false;
                if (hasTapLabel) syncGestureCtx();
                if (typeof onTapCancel === "function") onTapCancel(e, {{ point: {{ x: e.clientX, y: e.clientY }} }});
                clearGestureAnim(tapAnimRef);
              }};
              rest.onPointerDown = function(e) {{
                if (typeof userOnPointerDown === "function") userOnPointerDown(e);
                handleTapDown(e);
              }};
              rest.onPointerUp = function(e) {{
                if (typeof userOnPointerUp === "function") userOnPointerUp(e);
                handleTapUp(e);
              }};
              rest.onPointerCancel = function(e) {{
                if (typeof userOnPointerCancel === "function") userOnPointerCancel(e);
                handleTapAbort(e);
              }};
              rest.onMouseDown = function(e) {{
                if (typeof userOnMouseDown === "function") userOnMouseDown(e);
                handleTapDown(e);
              }};
              rest.onMouseUp = function(e) {{
                if (typeof userOnMouseUp === "function") userOnMouseUp(e);
                handleTapUp(e);
              }};
            }}

            if (resolvedFocus || hasFocusLabel) {{
              rest.onFocus = function(e) {{
                if (typeof userOnFocus === "function") userOnFocus(e);
                focusActiveRef.current = true;
                if (hasFocusLabel) syncGestureCtx();
                if (resolvedFocus) runGestureAnim(focusAnimRef, resolvedFocus, 160, "ease-out");
              }};
              rest.onBlur = function(e) {{
                if (typeof userOnBlur === "function") userOnBlur(e);
                focusActiveRef.current = false;
                if (hasFocusLabel) syncGestureCtx();
                clearGestureAnim(focusAnimRef);
              }};
            }}

            var elNode = React.createElement(tag, rest, p.children);

            // Propagate variant labels, gesture labels, whileInView, custom, staggerChildren, delayChildren
            var animTr = (resolvedAnimate && resolvedAnimate.transition) || p.transition || {{}};
            var hasOwnGestureLabels = hasHoverLabel || hasTapLabel || hasFocusLabel;
            var providesCtx = (
              isVariantLabel(p.initial) ||
              isVariantLabel(p.animate) ||
              isVariantLabel(p.whileInView) ||
              hasOwnGestureLabels ||
              p.custom !== undefined ||
              Boolean(animTr.staggerChildren) ||
              Boolean(animTr.delayChildren)
            );
            if (providesCtx) {{
              var counterRef = {{ current: 0 }};
              var nextCtx = {{
                initial: isVariantLabel(p.initial) ? p.initial : parentCtx.initial,
                animate: isVariantLabel(p.animate) ? p.animate : parentCtx.animate,
                whileInView: isVariantLabel(p.whileInView) ? p.whileInView : parentCtx.whileInView,
                exit: isVariantLabel(p.exit) ? p.exit : parentCtx.exit,
                activeGestureLabel: hasOwnGestureLabels ? activeGestureLabel : parentCtx.activeGestureLabel,
                hasGestureLabels: hasOwnGestureLabels || parentCtx.hasGestureLabels,
                custom: effCustom,
                staggerStep: animTr.staggerChildren || 0,
                staggerDirection: animTr.staggerDirection || 1,
                delayChildren: animTr.delayChildren || 0,
                siblingCounter: animTr.staggerChildren ? counterRef : null
              }};
              return React.createElement(MotionVariantContext.Provider, {{ value: nextCtx }}, elNode);
            }}
            return elNode;
          }});
          Comp.displayName = "motion." + (typeof tag === "string" ? tag : (tag && tag.displayName) || "Component");
          return Comp;
        }}

        var _motionCache = Object.create(null);
        var _motionCompCache = typeof WeakMap !== "undefined" ? new WeakMap() : null;
        var _motionFnTarget = function(CustomComp) {{
          if (!CustomComp) return makeMotionComponent("div");
          if (_motionCompCache && (typeof CustomComp === "object" || typeof CustomComp === "function")) {{
            if (!_motionCompCache.has(CustomComp)) _motionCompCache.set(CustomComp, makeMotionComponent(CustomComp));
            return _motionCompCache.get(CustomComp);
          }}
          return makeMotionComponent(CustomComp);
        }};
        var _stableMotion = new Proxy(_motionFnTarget, {{
          get: function(_, prop) {{
            if (prop === "create") return _motionFnTarget;
            if (prop === Symbol.toPrimitive) return function(hint) {{ return hint === "number" ? 0 : ""; }};
            if (prop === "toString" || prop === "toJSON") return function() {{ return ""; }};
            if (prop === "valueOf") return function() {{ return 0; }};
            if (prop === Symbol.toStringTag) return "motion";
            if (prop === "then") return undefined;
            if (typeof prop !== "string") return undefined;
            if (!_motionCache[prop]) _motionCache[prop] = makeMotionComponent(prop);
            return _motionCache[prop];
          }}
        }});

        function makeShim(tag, defaultCls, displayName) {{
          var Comp = React.forwardRef(function(props, ref) {{
            var p = props || {{}};
            var className = p.className;
            var variant = p.variant;
            var children = p.children;
            var rest = Object.assign({{}}, p);
            delete rest.className;
            delete rest.variant;
            delete rest.size;
            delete rest.asChild;
            delete rest.children;
            delete rest.iconOnly;
            delete rest.leadingIcon;
            delete rest.trailingIcon;
            delete rest.fieldClassName;
            stripMotionProps(rest);
            if (rest.style !== undefined) rest.style = sanitizeStyleObj(rest.style);

            var vCls = variant === "outline"
              ? "border border-border bg-transparent text-foreground hover:bg-accent"
              : variant === "ghost"
              ? "bg-transparent text-foreground hover:bg-accent"
              : variant === "destructive"
              ? "bg-destructive text-destructive-foreground"
              : variant === "secondary"
              ? "bg-secondary text-secondary-foreground"
              : "";
            rest.ref = ref;
            rest.className = cn(defaultCls, vCls, className);
            return React.createElement(tag, rest, children);
          }});
          Comp.displayName = displayName || tag;
          return Comp;
        }}

        var ImageShim = React.forwardRef(function(props, ref) {{
          var p = props || {{}};
          var rest = Object.assign({{}}, p);
          var rawSrc = rest.src;
          delete rest.priority;
          delete rest.fill;
          delete rest.quality;
          delete rest.placeholder;
          delete rest.blurDataURL;
          delete rest.unoptimized;
          delete rest.loader;
          stripMotionProps(rest);
          rest.ref = ref;
          rest.src = sanitizeImageSrc(rawSrc);
          rest.className = cn("max-w-full rounded-md", p.className);
          var userOnErr = p.onError;
          rest.onError = function(e) {{
            if (e && e.currentTarget && e.currentTarget.src !== FALLBACK_IMG_SVG) {{
              e.currentTarget.src = FALLBACK_IMG_SVG;
            }}
            if (typeof userOnErr === "function") userOnErr(e);
          }};
          return React.createElement("img", rest);
        }});
        ImageShim.displayName = "Image";

        var _stableRouter = {{ push: function() {{}}, replace: function() {{}}, back: function() {{}}, refresh: function() {{}}, prefetch: function() {{}} }};
        var _stableSearchParams = new URLSearchParams();
        var _stableZeroMV = createMotionValue(0);
        var _stableRefObj = {{ current: null }};
        var _hookStubCache = Object.create(null);

        function useMotionValueHook(initialVal) {{
          var ref = React.useRef(null);
          if (!ref.current) ref.current = createMotionValue(initialVal);
          return ref.current;
        }}

        function evalEase(ease, t) {{
          if (t <= 0) return 0;
          if (t >= 1) return 1;
          if (typeof ease === "function") {{
            try {{ return ease(t); }} catch (_) {{ return t; }}
          }}
          if (ease === "linear") return t;
          if (ease === "easeIn") return t * t * t;
          if (ease === "easeOut") return 1 - Math.pow(1 - t, 3);
          if (ease === "easeInOut") return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
          if (ease === "circOut") return Math.sqrt(1 - Math.pow(t - 1, 2));
          if (ease === "circIn") return 1 - Math.sqrt(1 - t * t);
          if (ease === "backOut") {{
            var c1 = 1.70158, c3 = c1 + 1;
            return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
          }}
          if (Array.isArray(ease) && ease.length === 4) {{
            var x1 = ease[0], y1 = ease[1], x2 = ease[2], y2 = ease[3];
            var u = t;
            for (var it = 0; it < 5; it++) {{
              var mu = 1 - u;
              var bx = 3 * mu * mu * u * x1 + 3 * mu * u * u * x2 + u * u * u;
              var dbx = 3 * mu * mu * x1 + 6 * mu * u * (x2 - x1) + 3 * u * u * (1 - x2);
              if (Math.abs(dbx) < 1e-5) break;
              u = Math.max(0, Math.min(1, u - (bx - t) / dbx));
            }}
            var m2 = 1 - u;
            return 3 * m2 * m2 * u * y1 + 3 * m2 * u * u * y2 + u * u * u;
          }}
          return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
        }}

        function parseColorRgba(str) {{
          if (typeof str !== "string") return null;
          var s = str.trim();
          var hex = s.match(/^#([0-9a-f]{{3}}|[0-9a-f]{{6}}|[0-9a-f]{{8}})$/i);
          if (hex) {{
            var h = hex[1];
            if (h.length === 3) {{
              return [parseInt(h[0] + h[0], 16), parseInt(h[1] + h[1], 16), parseInt(h[2] + h[2], 16), 1];
            }}
            var r = parseInt(h.slice(0, 2), 16);
            var g = parseInt(h.slice(2, 4), 16);
            var b = parseInt(h.slice(4, 6), 16);
            var a = h.length === 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1;
            return [r, g, b, a];
          }}
          var rgb = s.match(/^rgba?\\(\\s*([\\d.]+)\\s*,\\s*([\\d.]+)\\s*,\\s*([\\d.]+)(?:\\s*,\\s*([\\d.]+))?\\s*\\)$/i);
          if (rgb) {{
            return [parseFloat(rgb[1]), parseFloat(rgb[2]), parseFloat(rgb[3]), rgb[4] != null ? parseFloat(rgb[4]) : 1];
          }}
          return null;
        }}

        function lerpSingle(a, b, t) {{
          if (typeof a === "number" && typeof b === "number") return a + (b - a) * t;
          if (typeof a === "string" && typeof b === "string") {{
            var ca = parseColorRgba(a), cb = parseColorRgba(b);
            if (ca && cb) {{
              var rr = Math.round(ca[0] + (cb[0] - ca[0]) * t);
              var gg = Math.round(ca[1] + (cb[1] - ca[1]) * t);
              var bb = Math.round(ca[2] + (cb[2] - ca[2]) * t);
              var aa = +(ca[3] + (cb[3] - ca[3]) * t).toFixed(3);
              return "rgba(" + rr + "," + gg + "," + bb + "," + aa + ")";
            }}
            var ua = a.match(/^(-?[\\d.]+)([a-z%]*)$/i);
            var ub = b.match(/^(-?[\\d.]+)([a-z%]*)$/i);
            if (ua && ub && ua[2] === ub[2]) {{
              return (parseFloat(ua[1]) + (parseFloat(ub[1]) - parseFloat(ua[1])) * t) + ua[2];
            }}
          }}
          return t < 0.5 ? a : b;
        }}

        function runSpringLoop(getCurrent, setCurrent, getTarget, cfg, onDone) {{
          var stiffness = (cfg && cfg.stiffness > 0) ? cfg.stiffness : 170;
          var damping = (cfg && cfg.damping > 0) ? cfg.damping : 26;
          var mass = (cfg && cfg.mass > 0) ? cfg.mass : 1;
          var restDelta = (cfg && cfg.restDelta > 0) ? cfg.restDelta : 0.01;
          var restSpeed = (cfg && cfg.restSpeed > 0) ? cfg.restSpeed : 0.01;
          var vel = (cfg && typeof cfg.velocity === "number") ? cfg.velocity : 0;
          var stopped = false;
          var rafId = 0;
          var lastT = __nowMs();

          var ctrl = {{
            stop: function() {{
              stopped = true;
              if (rafId) cancelAnimationFrame(rafId);
              __ACTIVE_RAF_ANIMS__.delete(ctrl);
            }},
            cancel: function() {{ ctrl.stop(); }}
          }};
          __ACTIVE_RAF_ANIMS__.add(ctrl);

          function step() {{
            if (stopped) return;
            var now = __nowMs();
            var dt = Math.min(0.032, Math.max(0.001, (now - lastT) / 1000));
            lastT = now;
            var cur = safeToNumber(getCurrent());
            var tgt = safeToNumber(getTarget());
            var force = -stiffness * (cur - tgt);
            var damp = -damping * vel;
            var acc = (force + damp) / mass;
            vel += acc * dt;
            var next = cur + vel * dt;
            if (Math.abs(vel) < restSpeed && Math.abs(tgt - next) < restDelta) {{
              setCurrent(tgt);
              ctrl.stop();
              if (typeof onDone === "function") onDone();
              return;
            }}
            setCurrent(next);
            rafId = requestAnimationFrame(step);
          }}

          if (typeof requestAnimationFrame === "function") {{
            rafId = requestAnimationFrame(step);
          }} else {{
            setCurrent(safeToNumber(getTarget()));
            ctrl.stop();
            if (typeof onDone === "function") onDone();
          }}
          return ctrl;
        }}

        function animateMotionValue(mv, keyframes, opts) {{
          var tr = opts || {{}};
          var stopped = false;
          var rafId = 0;
          var delayTimer = null;
          var resolveDone;
          var finished = new Promise(function(res) {{ resolveDone = res; }});

          var ctrl = {{
            stop: function() {{
              if (stopped) return;
              stopped = true;
              if (delayTimer) clearTimeout(delayTimer);
              if (rafId) cancelAnimationFrame(rafId);
              __ACTIVE_RAF_ANIMS__.delete(ctrl);
              if (resolveDone) resolveDone();
            }},
            cancel: function() {{ ctrl.stop(); }},
            finished: finished,
            then: function(res, rej) {{ return finished.then(res, rej); }}
          }};
          mv._setActiveCtrl(ctrl);
          __ACTIVE_RAF_ANIMS__.add(ctrl);

          var isArr = Array.isArray(keyframes);
          var startVal = mv.get();
          var targetVal = isArr ? keyframes[keyframes.length - 1] : keyframes;

          function finishAll() {{
            if (stopped) return;
            stopped = true;
            __ACTIVE_RAF_ANIMS__.delete(ctrl);
            mv._emitEvent("animationComplete", targetVal);
            if (typeof tr.onComplete === "function") {{ try {{ tr.onComplete(); }} catch (_) {{}} }}
            if (resolveDone) resolveDone();
          }}

          function begin() {{
            if (stopped) return;
            mv._emitEvent("animationStart", startVal);
            if (!isArr && tr.type === "spring" && typeof targetVal === "number") {{
              var spCtrl = runSpringLoop(
                function() {{ return mv.get(); }},
                function(v) {{
                  mv._rawSet(v, true);
                  if (typeof tr.onUpdate === "function") {{ try {{ tr.onUpdate(v); }} catch (_) {{}} }}
                }},
                function() {{ return targetVal; }},
                Object.assign({{ velocity: mv.getVelocity() }}, tr),
                finishAll
              );
              var origStop = ctrl.stop;
              ctrl.stop = function() {{ spCtrl.stop(); origStop(); }};
              return;
            }}

            var seq = isArr ? keyframes.slice() : [startVal, targetVal];
            if (seq.length === 1) seq.unshift(startVal);
            if (seq[0] === null || seq[0] === undefined) seq[0] = startVal;
            var durMs = Math.max(16, Math.round(((tr.duration != null && isFinite(tr.duration)) ? tr.duration : 0.45) * 1000));
            var times = Array.isArray(tr.times) && tr.times.length === seq.length
              ? tr.times
              : seq.map(function(_, idx) {{ return seq.length > 1 ? idx / (seq.length - 1) : 1; }});
            var repeatMax = tr.repeat === Infinity ? Infinity : (typeof tr.repeat === "number" && tr.repeat > 0 ? tr.repeat : 0);
            var repeatDelayMs = Math.max(0, Math.round((tr.repeatDelay || 0) * 1000));
            var repeatType = tr.repeatType || "loop";
            var iter = 0;
            var iterStart = __nowMs();

            function tick() {{
              if (stopped) return;
              var elapsed = __nowMs() - iterStart;
              var rawP = Math.min(1, Math.max(0, elapsed / durMs));
              var p = (repeatType === "reverse" || repeatType === "mirror") && (iter % 2 === 1) ? (1 - rawP) : rawP;
              var segIdx = 0;
              for (var s = 0; s < times.length - 1; s++) {{
                if (p >= times[s] && p <= times[s + 1]) {{ segIdx = s; break; }}
                if (p > times[s + 1]) segIdx = s + 1;
              }}
              segIdx = Math.min(segIdx, seq.length - 2);
              var t0 = times[segIdx], t1 = times[segIdx + 1];
              var localT = t1 > t0 ? (p - t0) / (t1 - t0) : 1;
              var segEase = Array.isArray(tr.ease) && typeof tr.ease[0] !== "number" ? tr.ease[Math.min(segIdx, tr.ease.length - 1)] : tr.ease;
              var easedT = evalEase(segEase, localT);
              var curVal = lerpSingle(seq[segIdx], seq[segIdx + 1], easedT);
              mv._rawSet(curVal, true);
              if (typeof tr.onUpdate === "function") {{ try {{ tr.onUpdate(curVal); }} catch (_) {{}} }}

              if (rawP >= 1) {{
                if (iter < repeatMax) {{
                  iter++;
                  if (repeatDelayMs > 0) {{
                    delayTimer = setTimeout(function() {{
                      iterStart = __nowMs();
                      rafId = requestAnimationFrame(tick);
                    }}, repeatDelayMs);
                  }} else {{
                    iterStart = __nowMs();
                    rafId = requestAnimationFrame(tick);
                  }}
                  return;
                }}
                finishAll();
                return;
              }}
              rafId = requestAnimationFrame(tick);
            }}

            if (typeof requestAnimationFrame === "function") {{
              rafId = requestAnimationFrame(tick);
            }} else {{
              mv._rawSet(targetVal, true);
              finishAll();
            }}
          }}

          var delayMs = Math.max(0, Math.round((tr.delay || 0) * 1000));
          if (delayMs > 0) delayTimer = setTimeout(begin, delayMs);
          else begin();
          return ctrl;
        }}

        function animateGlobal(target, keyframes, opts) {{
          if (isMotionValue(target)) {{
            return animateMotionValue(target, keyframes, opts);
          }}
          if (typeof target === "number" && (typeof keyframes === "number" || Array.isArray(keyframes))) {{
            var tmpMv = createMotionValue(target);
            return animateMotionValue(tmpMv, keyframes, opts);
          }}
          try {{
            var els = [];
            if (typeof target === "string") els = Array.from(document.querySelectorAll(target));
            else if (target && target.nodeType === 1) els = [target];
            else if (Array.isArray(target)) els = target.filter(function(n) {{ return n && n.nodeType === 1; }});
            var frames = sanitizeWaapiFrames(buildKeyframes(null, keyframes, false), els[0]);
            var dur = resolveDurationMs(opts || {{}});
            var anims = [];
            els.forEach(function(el) {{
              if (typeof el.animate === "function" && !framesAreNoop(frames) && frames.length >= 2) {{
                anims.push(el.animate(frames, {{ duration: dur, easing: resolveEase(opts && opts.ease, opts && opts.type), fill: "forwards" }}));
              }}
            }});
            var fin = Promise.all(anims.map(function(a) {{ return a.finished.catch(function() {{}}); }}));
            return {{
              stop: function() {{ anims.forEach(function(a) {{ try {{ a.cancel(); }} catch (_) {{}} }}); }},
              cancel: function() {{ anims.forEach(function(a) {{ try {{ a.cancel(); }} catch (_) {{}} }}); }},
              finished: fin,
              then: function(res, rej) {{ return fin.then(res, rej); }}
            }};
          }} catch (_) {{
            return {{ stop: function() {{}}, cancel: function() {{}}, finished: Promise.resolve(), then: function(cb) {{ if (cb) cb(); }} }};
          }}
        }}

        function useVelocityHook(source) {{
          var velMv = useMotionValueHook(0);
          React.useEffect(function() {{
            if (!isMotionValue(source)) return;
            var decayRaf = 0;
            var lastChangeT = 0;
            var stopped = false;
            function decayTick() {{
              if (stopped) return;
              var elapsed = __nowMs() - lastChangeT;
              if (elapsed > 60) {{
                var cur = safeToNumber(velMv.get());
                var next = cur * 0.72;
                if (Math.abs(next) < 1) {{
                  velMv._rawSet(0, true);
                  decayRaf = 0;
                  return;
                }}
                velMv._rawSet(next, true);
              }}
              decayRaf = requestAnimationFrame(decayTick);
            }}
            var unsub = source.on("change", function() {{
              lastChangeT = __nowMs();
              velMv._rawSet(source.getVelocity(), true);
              if (!decayRaf && typeof requestAnimationFrame === "function") {{
                decayRaf = requestAnimationFrame(decayTick);
              }}
            }});
            return function() {{
              stopped = true;
              if (decayRaf) cancelAnimationFrame(decayRaf);
              unsub();
            }};
          }}, [source]);
          return velMv;
        }}

        function useSpringHook(source, cfg) {{
          var init = isMotionValue(source) ? source.get() : (source != null ? source : 0);
          var mv = useMotionValueHook(init);
          var cfgRef = React.useRef(cfg);
          cfgRef.current = cfg;
          var targetRef = React.useRef(safeToNumber(init));
          var loopRef = React.useRef(null);

          var kickSpring = React.useCallback(function(nextVal) {{
            if (typeof nextVal !== "number" || !isFinite(nextVal)) {{
              mv._rawSet(nextVal, true);
              return;
            }}
            targetRef.current = nextVal;
            if (!loopRef.current) {{
              loopRef.current = runSpringLoop(
                function() {{ return mv.get(); }},
                function(v) {{ mv._rawSet(v, true); }},
                function() {{ return targetRef.current; }},
                cfgRef.current || {{}},
                function() {{ loopRef.current = null; }}
              );
            }}
          }}, [mv]);

          React.useEffect(function() {{
            mv._onExternalSet = function(nextVal) {{ kickSpring(nextVal); }};
            mv._onExternalJump = function(nextVal) {{
              if (loopRef.current) {{ loopRef.current.stop(); loopRef.current = null; }}
              targetRef.current = safeToNumber(nextVal);
              mv._rawSet(nextVal, true);
            }};
            var unsub = null;
            if (isMotionValue(source)) {{
              kickSpring(source.get());
              unsub = source.on("change", function(v) {{ kickSpring(v); }});
            }} else if (source != null && source !== targetRef.current) {{
              kickSpring(source);
            }}
            return function() {{
              if (unsub) unsub();
              if (loopRef.current) {{ loopRef.current.stop(); loopRef.current = null; }}
              mv._onExternalSet = null;
              mv._onExternalJump = null;
            }};
          }}, [source, mv, kickSpring]);
          return mv;
        }}

        function interpolateValue(v, inRange, outRange) {{
          if (!Array.isArray(inRange) || !Array.isArray(outRange) || inRange.length < 2 || outRange.length < 2) {{
            return Array.isArray(outRange) ? outRange[0] : v;
          }}
          var n = safeToNumber(unwrapMotionVal(v));
          if (!isFinite(n)) return outRange[0];
          if (n <= inRange[0]) return outRange[0];
          if (n >= inRange[inRange.length - 1]) return outRange[outRange.length - 1];
          for (var i = 0; i < inRange.length - 1; i++) {{
            var a = inRange[i], b = inRange[i + 1];
            if (n >= a && n <= b) {{
              var t = b === a ? 0 : (n - a) / (b - a);
              return lerpSingle(outRange[i], outRange[i + 1], t);
            }}
          }}
          return outRange[0];
        }}

        function useTransformHook(source, arg2, arg3) {{
          var fnRef = React.useRef(arg2);
          fnRef.current = arg2;
          var outRef = React.useRef(arg3);
          outRef.current = arg3;

          var readInput = function() {{
            if (Array.isArray(source)) {{
              return source.map(function(s) {{ return isMotionValue(s) ? s.get() : s; }});
            }}
            return isMotionValue(source) ? source.get() : source;
          }};
          var compute = function() {{
            var val = readInput();
            if (typeof fnRef.current === "function") {{
              try {{ return fnRef.current(val); }} catch (_) {{ return 0; }}
            }}
            return interpolateValue(val, fnRef.current, outRef.current);
          }};

          var outMv = useMotionValueHook(compute());
          var depList = Array.isArray(source) ? source : [source];
          React.useEffect(function() {{
            outMv._rawSet(compute(), true);
            var unsubs = [];
            for (var i = 0; i < depList.length; i++) {{
              if (isMotionValue(depList[i])) {{
                unsubs.push(depList[i].on("change", function() {{
                  outMv._rawSet(compute(), true);
                }}));
              }}
            }}
            return function() {{
              unsubs.forEach(function(u) {{ try {{ u(); }} catch (_) {{}} }});
            }};
          }}, depList);
          return outMv;
        }}

        function useMotionTemplateHook(strings) {{
          var values = Array.prototype.slice.call(arguments, 1);
          var build = function() {{
            var res = "";
            for (var i = 0; i < strings.length; i++) {{
              res += safeToString(strings[i]);
              if (i < values.length) {{
                res += safeToString(unwrapMotionVal(values[i]));
              }}
            }}
            return res;
          }};
          var outMv = useMotionValueHook(build());
          React.useEffect(function() {{
            outMv.set(build());
            var unsubs = [];
            for (var i = 0; i < values.length; i++) {{
              if (isMotionValue(values[i])) {{
                unsubs.push(values[i].on("change", function() {{ outMv.set(build()); }}));
              }}
            }}
            return function() {{
              unsubs.forEach(function(u) {{ try {{ u(); }} catch (_) {{}} }});
            }};
          }}, values);
          return outMv;
        }}

        function useScrollHook(opts) {{
          var scrollY = useMotionValueHook(0);
          var scrollYProgress = useMotionValueHook(0);
          var scrollX = useMotionValueHook(0);
          var scrollXProgress = useMotionValueHook(0);
          var targetRef = opts && opts.target ? opts.target : null;
          React.useEffect(function() {{
            var userInteracted = false;
            var demoStopped = false;
            var demoRaf = 0;

            function computeProgress() {{
              var sy = window.scrollY || document.documentElement.scrollTop || 0;
              var maxY = Math.max(0, (document.documentElement.scrollHeight || 0) - window.innerHeight);
              var sx = window.scrollX || document.documentElement.scrollLeft || 0;
              var maxX = Math.max(0, (document.documentElement.scrollWidth || 0) - window.innerWidth);
              scrollY._rawSet(sy, true);
              scrollX._rawSet(sx, true);
              scrollXProgress._rawSet(maxX > 1 ? Math.min(1, Math.max(0, sx / maxX)) : 0, true);

              var targetEl = targetRef && targetRef.current;
              if (targetEl && typeof targetEl.getBoundingClientRect === "function" && maxY > 24) {{
                var rect = targetEl.getBoundingClientRect();
                var total = Math.max(1, rect.height + window.innerHeight);
                var prog = (window.innerHeight - rect.top) / total;
                scrollYProgress._rawSet(Math.min(1, Math.max(0, prog)), true);
              }} else if (maxY > 24) {{
                scrollYProgress._rawSet(Math.min(1, Math.max(0, sy / maxY)), true);
              }}
            }}

            function stopDemo() {{
              userInteracted = true;
              demoStopped = true;
              if (demoRaf) {{ cancelAnimationFrame(demoRaf); demoRaf = 0; }}
              __ACTIVE_RAF_ANIMS__.delete(demoCtrl);
            }}

            var demoCtrl = {{ stop: stopDemo }};
            var onUserScroll = function() {{
              stopDemo();
              computeProgress();
            }};

            computeProgress();
            window.addEventListener("scroll", onUserScroll, {{ passive: true }});
            window.addEventListener("wheel", stopDemo, {{ passive: true }});
            window.addEventListener("touchstart", stopDemo, {{ passive: true }});
            window.addEventListener("resize", computeProgress, {{ passive: true }});

            // Gentle auto-demo sweep inside preview iframe until user interacts
            var startTimer = window.setTimeout(function() {{
              if (userInteracted || demoStopped || typeof requestAnimationFrame !== "function") return;
              var t0 = __nowMs();
              __ACTIVE_RAF_ANIMS__.add(demoCtrl);
              function sweep() {{
                if (demoStopped || userInteracted) return;
                var phase = ((__nowMs() - t0) % 8000) / 8000;
                var wave = 0.5 * (1 - Math.cos(phase * Math.PI * 2)) * 0.68;
                scrollYProgress._rawSet(wave, true);
                scrollY._rawSet(Math.round(wave * 600), true);
                demoRaf = requestAnimationFrame(sweep);
              }}
              demoRaf = requestAnimationFrame(sweep);
            }}, 350);

            return function() {{
              window.clearTimeout(startTimer);
              stopDemo();
              window.removeEventListener("scroll", onUserScroll);
              window.removeEventListener("wheel", stopDemo);
              window.removeEventListener("touchstart", stopDemo);
              window.removeEventListener("resize", computeProgress);
            }};
          }}, []);
          return {{ scrollY: scrollY, scrollYProgress: scrollYProgress, scrollX: scrollX, scrollXProgress: scrollXProgress }};
        }}

        function useAnimationHook() {{
          var ref = React.useRef(null);
          if (!ref.current) {{
            var subs = new Set();
            ref.current = {{
              _subscribe: function(cb) {{
                subs.add(cb);
                return function() {{ subs.delete(cb); }};
              }},
              start: function(def) {{
                subs.forEach(function(cb) {{ try {{ cb("start", def); }} catch (_) {{}} }});
                return Promise.resolve();
              }},
              set: function(def) {{
                subs.forEach(function(cb) {{ try {{ cb("set", def); }} catch (_) {{}} }});
              }},
              stop: function() {{}},
              mount: function() {{ return function() {{}}; }}
            }};
          }}
          return ref.current;
        }}

        function useAnimateHook() {{
          var scopeRef = React.useRef(null);
          var animateFn = React.useCallback(function(target, keyframes, opts) {{
            try {{
              var els = [];
              if (typeof target === "string" && scopeRef.current) {{
                els = Array.from(scopeRef.current.querySelectorAll(target));
              }} else if (target && target.nodeType === 1) {{
                els = [target];
              }} else if (scopeRef.current) {{
                els = [scopeRef.current];
              }}
              var frames = buildKeyframes(null, keyframes);
              var dur = Math.max(120, Math.round(((opts && opts.duration) || 0.4) * 1000));
              els.forEach(function(el) {{
                if (typeof el.animate === "function" && frames.length >= 2) {{
                  el.animate(frames, {{ duration: dur, fill: "forwards" }});
                }}
              }});
            }} catch (_) {{}}
            return Promise.resolve();
          }}, []);
          return [scopeRef, animateFn];
        }}

        var __GENERIC_COMPONENT__ = React.forwardRef(function __DynamicImportStub__(_props, _ref) {{
          return null;
        }});
        __GENERIC_COMPONENT__.displayName = "DynamicImportStub";

        var _dynamicImportCache = Object.create(null);

        function __DYNAMIC_IMPORT_SHIM__(specifier) {{
          var key = typeof specifier === "string" ? specifier : "__dynamic__";
          if (_dynamicImportCache[key]) return _dynamicImportCache[key];
          var modProxy = new Proxy(
            {{ default: __GENERIC_COMPONENT__, __esModule: true }},
            {{
              get: function(target, prop) {{
                if (prop === "then" || prop === "catch" || prop === "finally") return undefined;
                if (prop === Symbol.toStringTag) return "Module";
                if (prop === "__esModule") return true;
                if (prop === "default") return __GENERIC_COMPONENT__;
                if (typeof prop === "symbol") return undefined;
                if (Object.prototype.hasOwnProperty.call(target, prop)) return target[prop];
                return __GENERIC_COMPONENT__;
              }}
            }}
          );
          _dynamicImportCache[key] = modProxy;
          return modProxy;
        }}

        function dynamicShim(loaderOrOpts, _opts) {{
          var loader = typeof loaderOrOpts === "function"
            ? loaderOrOpts
            : (loaderOrOpts && typeof loaderOrOpts.loader === "function" ? loaderOrOpts.loader : null);
          return React.lazy(function() {{
            try {{
              var res = loader ? loader() : Promise.resolve(__DYNAMIC_IMPORT_SHIM__("dynamic"));
              return Promise.resolve(res).then(function(mod) {{
                if (!mod) return {{ default: __GENERIC_COMPONENT__, __esModule: true }};
                if (typeof mod === "function" || mod.$$typeof) return {{ default: mod, __esModule: true }};
                return mod.default ? mod : Object.assign({{ default: __GENERIC_COMPONENT__, __esModule: true }}, mod);
              }}, function() {{
                return {{ default: __GENERIC_COMPONENT__, __esModule: true }};
              }});
            }} catch (_) {{
              return Promise.resolve(__DYNAMIC_IMPORT_SHIM__("dynamic"));
            }}
          }});
        }}

        var REACT_CONTEXT_TYPE = Symbol.for("react.context");
        var _FallbackSafeContext = React.createContext(makeDeepSafeProxy("FallbackContext"));

        function safeCva(base, cfg) {{
          return function(opts) {{
            opts = opts || {{}};
            var out = base || "";
            var vs = (cfg && typeof cfg === "object" && cfg.variants && typeof cfg.variants === "object") ? cfg.variants : {{}};
            var defs = (cfg && typeof cfg === "object" && cfg.defaultVariants && typeof cfg.defaultVariants === "object") ? cfg.defaultVariants : {{}};
            for (var k of Object.keys(vs)) {{
              var vMap = vs[k];
              if (!vMap || typeof vMap !== "object") continue;
              var val = opts[k] != null ? opts[k] : defs[k];
              if (val != null && vMap[val]) out += " " + vMap[val];
            }}
            return cn(out, opts.className, opts.class);
          }};
        }}

        function safeTv(cfg) {{
          if (cfg && typeof cfg === "object" && cfg.slots && typeof cfg.slots === "object") {{
            return function(opts) {{
              opts = opts || {{}};
              var outSlots = {{}};
              var keys = Object.keys(cfg.slots);
              for (var i = 0; i < keys.length; i++) {{
                (function(sk) {{
                  outSlots[sk] = function(slotOpts) {{
                    slotOpts = slotOpts || {{}};
                    var base = cfg.slots[sk] || "";
                    var vs = (cfg.variants && typeof cfg.variants === "object") ? cfg.variants : {{}};
                    var defs = (cfg.defaultVariants && typeof cfg.defaultVariants === "object") ? cfg.defaultVariants : {{}};
                    for (var k of Object.keys(vs)) {{
                      var vMap = vs[k];
                      if (!vMap || typeof vMap !== "object") continue;
                      var val = slotOpts[k] != null ? slotOpts[k] : (opts[k] != null ? opts[k] : defs[k]);
                      var entry = val != null ? vMap[val] : null;
                      if (typeof entry === "string") base += " " + entry;
                      else if (entry && typeof entry === "object" && entry[sk]) base += " " + entry[sk];
                    }}
                    return cn(base, slotOpts.className, slotOpts.class);
                  }};
                }})(keys[i]);
              }}
              return new Proxy(outSlots, {{
                get: function(t, p) {{
                  return Object.prototype.hasOwnProperty.call(t, p) ? t[p] : function() {{ return ""; }};
                }}
              }});
            }};
          }}
          return safeCva(cfg && cfg.base, cfg);
        }}

        function AnimatePresenceShim(p) {{
          var ctx = React.useMemo(function() {{
            return {{
              isPresent: true,
              initial: p && p.initial === false ? false : undefined,
              onExitComplete: (p && p.onExitComplete) || null
            }};
          }}, [p && p.initial, p && p.onExitComplete]);
          return React.createElement(PresenceContext.Provider, {{ value: ctx }}, p && p.children);
        }}

        function MotionConfigShim(p) {{
          var ctx = React.useMemo(function() {{
            return {{
              transition: (p && p.transition) || null,
              reducedMotion: (p && p.reducedMotion) || "never"
            }};
          }}, [p && p.transition, p && p.reducedMotion]);
          return React.createElement(MotionConfigContext.Provider, {{ value: ctx }}, p && p.children);
        }}

        function useInViewHook(ref, opts) {{
          var vp = opts || {{}};
          var st = React.useState(true);
          var inView = st[0];
          var setInView = st[1];
          React.useEffect(function() {{
            var el = ref && ref.current;
            if (!el) {{ setInView(true); return; }}
            if (isInPreviewOrViewport(el, vp)) {{
              setInView(true);
              if (vp.once) return;
            }}
            if (typeof IntersectionObserver !== "function") return;
            var obs = new IntersectionObserver(function(entries) {{
              var hit = entries.some(function(en) {{ return en.isIntersecting; }});
              if (hit) {{
                setInView(true);
                if (vp.once) obs.disconnect();
              }} else if (!vp.once) {{
                setInView(false);
              }}
            }}, {{
              root: vp.root && vp.root.current ? vp.root.current : null,
              rootMargin: typeof vp.margin === "string" ? vp.margin : "0px",
              threshold: typeof vp.amount === "number" ? vp.amount : (vp.amount === "all" ? 0.99 : 0.01)
            }});
            obs.observe(el);
            return function() {{ obs.disconnect(); }};
          }}, [ref, vp.once, vp.margin, vp.amount]);
          return inView;
        }}

        var __MOTION_UTILS_SHIM__ = (function() {{
          var defaultViewport = {{ once: true, amount: 0.15 }};
          var fadeUp = {{
            hidden: {{ opacity: 0, y: 24 }},
            visible: {{ opacity: 1, y: 0, transition: {{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }} }}
          }};
          var fadeDown = {{
            hidden: {{ opacity: 0, y: -24 }},
            visible: {{ opacity: 1, y: 0, transition: {{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }} }}
          }};
          var fadeIn = {{
            hidden: {{ opacity: 0 }},
            visible: {{ opacity: 1, transition: {{ duration: 0.5, ease: "easeOut" }} }}
          }};
          var scaleIn = {{
            hidden: {{ opacity: 0, scale: 0.94 }},
            visible: {{ opacity: 1, scale: 1, transition: {{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }} }}
          }};
          var staggerContainer = {{
            hidden: {{ opacity: 0 }},
            visible: {{ opacity: 1, transition: {{ staggerChildren: 0.08, delayChildren: 0.05 }} }}
          }};
          var staggerContainerWide = {{
            hidden: {{ opacity: 0 }},
            visible: {{ opacity: 1, transition: {{ staggerChildren: 0.14, delayChildren: 0.08 }} }}
          }};
          function scrollRevealProps(variants, reducedMotion) {{
            if (reducedMotion) return {{}};
            return {{
              variants: variants || fadeUp,
              initial: "hidden",
              whileInView: "visible",
              viewport: defaultViewport
            }};
          }}
          return {{
            fadeUp: fadeUp,
            fadeDown: fadeDown,
            fadeIn: fadeIn,
            scaleIn: scaleIn,
            staggerContainer: staggerContainer,
            staggerContainerWide: staggerContainerWide,
            defaultViewport: defaultViewport,
            scrollRevealProps: scrollRevealProps
          }};
        }})();
        window.__MOTION_UTILS_SHIM__ = __MOTION_UTILS_SHIM__;

        var SHIMS = Object.assign({{}}, React, __MOTION_UTILS_SHIM__, {{
          createPortal: function(children, container, key) {{
            if (ReactDOM && typeof ReactDOM.createPortal === "function" && container) {{
              return ReactDOM.createPortal(children, container, key);
            }}
            return children || null;
          }},
          flushSync: function(fn) {{
            if (ReactDOM && typeof ReactDOM.flushSync === "function") {{
              return ReactDOM.flushSync(fn);
            }}
            return typeof fn === "function" ? fn() : undefined;
          }},
          useGesture: function(handlers, config) {{
            var targetRef = config && config.target;
            var eventOpts = (config && config.eventOptions) || {{ passive: false }};
            React.useEffect(function() {{
              var el = targetRef && targetRef.current;
              if (!el || !handlers) return;
              var active = false;
              var sx = 0, sy = 0, lx = 0, ly = 0, lt = 0;
              function onDown(e) {{
                active = true;
                sx = lx = e.clientX; sy = ly = e.clientY;
                lt = performance.now();
                if (typeof handlers.onDragStart === "function") {{
                  handlers.onDragStart({{ event: e, first: true, last: false, movement: [0, 0], velocity: [0, 0], direction: [0, 0] }});
                }}
              }}
              function onMove(e) {{
                if (!active) return;
                var now = performance.now();
                var dt = Math.max(1, now - lt);
                var dx = e.clientX - lx, dy = e.clientY - ly;
                var mx = e.clientX - sx, my = e.clientY - sy;
                lx = e.clientX; ly = e.clientY; lt = now;
                if (typeof handlers.onDrag === "function") {{
                  handlers.onDrag({{
                    event: e, first: false, last: false,
                    movement: [mx, my],
                    velocity: [Math.abs(dx / dt), Math.abs(dy / dt)],
                    direction: [dx < 0 ? -1 : (dx > 0 ? 1 : 0), dy < 0 ? -1 : (dy > 0 ? 1 : 0)]
                  }});
                }}
              }}
              function onUp(e) {{
                if (!active) return;
                active = false;
                var now = performance.now();
                var dt = Math.max(1, now - lt);
                var dx = e.clientX - lx, dy = e.clientY - ly;
                var mx = e.clientX - sx, my = e.clientY - sy;
                if (typeof handlers.onDrag === "function") {{
                  handlers.onDrag({{
                    event: e, first: false, last: true,
                    movement: [mx, my],
                    velocity: [Math.abs(dx / dt), Math.abs(dy / dt)],
                    direction: [dx < 0 ? -1 : (dx > 0 ? 1 : 0), dy < 0 ? -1 : (dy > 0 ? 1 : 0)]
                  }});
                }}
                if (typeof handlers.onDragEnd === "function") {{
                  handlers.onDragEnd({{ event: e, last: true, movement: [mx, my] }});
                }}
              }}
              el.addEventListener("pointerdown", onDown, eventOpts);
              window.addEventListener("pointermove", onMove, eventOpts);
              window.addEventListener("pointerup", onUp);
              window.addEventListener("pointercancel", onUp);
              return function() {{
                el.removeEventListener("pointerdown", onDown, eventOpts);
                window.removeEventListener("pointermove", onMove, eventOpts);
                window.removeEventListener("pointerup", onUp);
                window.removeEventListener("pointercancel", onUp);
              }};
            }}, [targetRef]);
            return function() {{
              return {{
                onPointerDown: function(e) {{
                  if (handlers && typeof handlers.onDragStart === "function") {{
                    handlers.onDragStart({{ event: e, first: true, last: false, movement: [0, 0], velocity: [0, 0], direction: [0, 0] }});
                  }}
                }}
              }};
            }};
          }},
          useDrag: function(handler, config) {{
            return SHIMS.useGesture({{ onDrag: handler }}, config);
          }},
          cn: cn,
          clsx: cn,
          cx: cn,
          twMerge: function() {{ return cn.apply(null, arguments); }},
          cva: safeCva,
          tv: safeTv,
          useContext: function(ctx) {{
            var isRealCtx = Boolean(ctx && typeof ctx === "object" && ctx.$$typeof === REACT_CONTEXT_TYPE);
            return React.useContext(isRealCtx ? ctx : _FallbackSafeContext);
          }},
          __GENERIC_COMPONENT__: __GENERIC_COMPONENT__,
          __DYNAMIC_IMPORT_SHIM__: __DYNAMIC_IMPORT_SHIM__,
          dynamic: dynamicShim,
          Button: makeShim("button", "inline-flex items-center justify-center rounded-md bg-primary text-primary-foreground text-sm font-medium px-4 py-2 transition hover:opacity-90", "Button"),
          Badge: makeShim("span", "inline-flex items-center rounded-full border border-border bg-secondary px-2.5 py-0.5 text-xs font-semibold text-secondary-foreground", "Badge"),
          Card: makeShim("div", "rounded-xl border border-border bg-card text-card-foreground shadow-sm", "Card"),
          CardHeader: makeShim("div", "flex flex-col space-y-1.5 p-6", "CardHeader"),
          CardTitle: makeShim("h3", "text-xl font-semibold leading-none tracking-tight", "CardTitle"),
          CardDescription: makeShim("p", "text-sm text-muted-foreground", "CardDescription"),
          CardContent: makeShim("div", "p-6 pt-0", "CardContent"),
          CardFooter: makeShim("div", "flex items-center p-6 pt-0", "CardFooter"),
          Input: makeShim("input", "flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground", "Input"),
          Label: makeShim("label", "text-sm font-medium leading-none text-foreground", "Label"),
          Textarea: makeShim("textarea", "flex min-h-[80px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground", "Textarea"),
          Separator: makeShim("hr", "border-border my-2", "Separator"),
          Avatar: makeShim("div", "relative flex h-10 w-10 shrink-0 overflow-hidden rounded-full bg-muted items-center justify-center", "Avatar"),
          AvatarImage: makeShim("img", "aspect-square h-full w-full object-cover", "AvatarImage"),
          AvatarFallback: makeShim("span", "flex h-full w-full items-center justify-center text-xs text-muted-foreground", "AvatarFallback"),
          Breadcrumb: makeShim("nav", "flex items-center text-sm text-muted-foreground", "Breadcrumb"),
          BreadcrumbList: makeShim("ol", "flex flex-wrap items-center gap-1.5 break-words text-sm text-muted-foreground", "BreadcrumbList"),
          BreadcrumbItem: makeShim("li", "inline-flex items-center gap-1.5", "BreadcrumbItem"),
          BreadcrumbLink: makeShim("a", "transition-colors hover:text-foreground text-muted-foreground", "BreadcrumbLink"),
          BreadcrumbPage: makeShim("span", "font-medium text-foreground", "BreadcrumbPage"),
          BreadcrumbSeparator: function() {{ return React.createElement("span", {{ className: "text-muted-foreground px-1" }}, "/"); }},
          Dialog: function(p) {{ return React.createElement("div", {{ className: "relative" }}, p && p.children); }},
          DialogTrigger: function(p) {{ return React.createElement(React.Fragment, null, p && p.children); }},
          DialogContent: makeShim("div", "rounded-xl border border-border bg-card text-card-foreground p-6 shadow-xl max-w-lg w-full", "DialogContent"),
          DialogHeader: makeShim("div", "flex flex-col space-y-1.5 text-left mb-4", "DialogHeader"),
          DialogTitle: makeShim("h2", "text-lg font-semibold leading-none tracking-tight text-foreground", "DialogTitle"),
          DialogDescription: makeShim("p", "text-sm text-muted-foreground", "DialogDescription"),
          DialogFooter: makeShim("div", "flex justify-end gap-2 mt-4", "DialogFooter"),
          Tabs: makeShim("div", "w-full space-y-3", "Tabs"),
          TabsList: makeShim("div", "inline-flex h-10 items-center justify-center rounded-md bg-muted p-1 text-muted-foreground", "TabsList"),
          TabsTrigger: makeShim("button", "inline-flex items-center justify-center rounded-sm px-3 py-1.5 text-sm font-medium text-foreground hover:bg-background", "TabsTrigger"),
          TabsContent: makeShim("div", "mt-2", "TabsContent"),
          Tooltip: function(p) {{ return React.createElement(React.Fragment, null, p && p.children); }},
          TooltipProvider: function(p) {{ return React.createElement(React.Fragment, null, p && p.children); }},
          TooltipTrigger: function(p) {{ return React.createElement(React.Fragment, null, p && p.children); }},
          TooltipContent: makeShim("span", "inline-block rounded-md border border-border bg-popover px-2.5 py-1 text-xs text-popover-foreground shadow-md", "TooltipContent"),
          Alert: makeShim("div", "relative w-full rounded-lg border border-border bg-card p-4 text-sm text-card-foreground", "Alert"),
          AlertTitle: makeShim("h5", "mb-1 font-medium leading-none tracking-tight", "AlertTitle"),
          AlertDescription: makeShim("div", "text-sm text-muted-foreground", "AlertDescription"),
          Table: makeShim("table", "w-full caption-bottom text-sm border-collapse", "Table"),
          TableHeader: makeShim("thead", "border-b border-border text-muted-foreground", "TableHeader"),
          TableBody: makeShim("tbody", "divide-y divide-border", "TableBody"),
          TableRow: makeShim("tr", "hover:bg-muted/50 transition", "TableRow"),
          TableHead: makeShim("th", "h-10 px-3 text-left font-medium text-muted-foreground", "TableHead"),
          TableCell: makeShim("td", "p-3 align-middle text-foreground", "TableCell"),
          Link: makeShim("a", "text-primary hover:underline", "Link"),
          Image: ImageShim,
          useRouter: function() {{ return _stableRouter; }},
          usePathname: function() {{ return "/"; }},
          useSearchParams: function() {{ return _stableSearchParams; }},
          AnimatePresence: AnimatePresenceShim,
          MotionConfig: MotionConfigShim,
          LayoutGroup: function(p) {{ return React.createElement(React.Fragment, null, p && p.children); }},
          LazyMotion: function(p) {{ return React.createElement(React.Fragment, null, p && p.children); }},
          domAnimation: {{}},
          domMax: {{}},
          motion: _stableMotion,
          m: _stableMotion,
          useScroll: useScrollHook,
          useTransform: useTransformHook,
          useSpring: useSpringHook,
          useMotionTemplate: useMotionTemplateHook,
          useVelocity: useVelocityHook,
          useInView: useInViewHook,
          useReducedMotion: function() {{ return false; }},
          useIsPresent: function() {{ return true; }},
          usePresence: function() {{ return [true, function() {{}}]; }},
          useMotionValueEvent: function(mv, ev, cb) {{
            React.useEffect(function() {{
              if (isMotionValue(mv) && typeof cb === "function") return mv.on(ev, cb);
            }}, [mv, ev]);
          }},
          useAnimation: useAnimationHook,
          useAnimationControls: useAnimationHook,
          useAnimate: useAnimateHook,
          useMotionValue: useMotionValueHook,
          useHotkeys: function() {{ return _stableRefObj; }},
          useSound: function() {{
            var playFn = function() {{}};
            return [playFn, {{ sound: null, stop: function() {{}}, pause: function() {{}}, duration: 0, isPlaying: false }}];
          }},
          stagger: function(step) {{ return step || 0.08; }},
          cubicBezier: function(x1, y1, x2, y2) {{
            var pts = [Number(x1) || 0, Number(y1) || 0, Number(x2) || 0, Number(y2) || 0];
            return function(t) {{ return evalEase(pts, t); }};
          }},
          animate: animateGlobal,
        }});

        function createImportMeta() {{
          var rawEnv = {{
            MODE: "production",
            DEV: false,
            PROD: true,
            SSR: false,
            BASE_URL: "/"
          }};
          var safeEnv = new Proxy(rawEnv, {{
            get: function(target, prop) {{
              if (typeof prop === "symbol") {{
                if (prop === Symbol.toPrimitive) {{
                  return function(hint) {{ return hint === "number" ? 0 : ""; }};
                }}
                return target[prop];
              }}
              if (prop === "then") return undefined;
              if (prop === "toJSON") return function() {{ return target; }};
              if (prop in target) return target[prop];
              return "";
            }},
            has: function(target, prop) {{
              return prop in target;
            }}
          }});
          var safeUrl = (typeof location !== "undefined" && location && typeof location.href === "string" && /^https?:\\/\\//i.test(location.href))
            ? location.href
            : "http://127.0.0.1:3000/";
          return {{
            env: safeEnv,
            url: safeUrl,
            hot: undefined,
            glob: function() {{ return {{}}; }},
            globEager: function() {{ return {{}}; }}
          }};
        }}
        var __IMPORT_META__ = createImportMeta();
        if (typeof window !== "undefined") window.__IMPORT_META__ = __IMPORT_META__;

        function rewriteImportMeta(src) {{
          if (!src || src.indexOf("import") === -1) return src;
          var out = "";
          var i = 0;
          var n = src.length;
          var templateBraceStack = [];

          function isIdStart(ch) {{
            return (ch >= "a" && ch <= "z") || (ch >= "A" && ch <= "Z") || ch === "_" || ch === "$";
          }}
          function isIdPart(ch) {{
            return isIdStart(ch) || (ch >= "0" && ch <= "9");
          }}
          function skipWsAndComments(idx) {{
            while (idx < n) {{
              var c = src[idx];
              if (c === " " || c === "\\t" || c === "\\r" || c === "\\n" || c === "\\f" || c === "\\v") {{
                idx++;
              }} else if (c === "/" && src[idx + 1] === "/") {{
                idx += 2;
                while (idx < n && src[idx] !== "\\n") idx++;
              }} else if (c === "/" && src[idx + 1] === "*") {{
                idx += 2;
                while (idx < n && !(src[idx] === "*" && src[idx + 1] === "/")) idx++;
                idx += 2;
              }} else {{
                break;
              }}
            }}
            return idx;
          }}
          function prevNonWsChar(str) {{
            for (var k = str.length - 1; k >= 0; k--) {{
              var c = str[k];
              if (c !== " " && c !== "\\t" && c !== "\\r" && c !== "\\n") return c;
            }}
            return "";
          }}
          function scanTemplateText() {{
            while (i < n) {{
              var ch = src[i];
              if (ch === "\\\\") {{
                out += src.slice(i, i + 2);
                i += 2;
              }} else if (ch === "`") {{
                out += "`";
                i++;
                return;
              }} else if (ch === "$" && src[i + 1] === "{{") {{
                out += "${{";
                i += 2;
                templateBraceStack.push(0);
                return;
              }} else {{
                out += ch;
                i++;
              }}
            }}
          }}

          while (i < n) {{
            var ch = src[i];
            if (templateBraceStack.length > 0) {{
              if (ch === "{{") {{
                templateBraceStack[templateBraceStack.length - 1]++;
                out += ch; i++; continue;
              }} else if (ch === "}}") {{
                if (templateBraceStack[templateBraceStack.length - 1] === 0) {{
                  templateBraceStack.pop();
                  out += ch; i++;
                  scanTemplateText();
                  continue;
                }} else {{
                  templateBraceStack[templateBraceStack.length - 1]--;
                  out += ch; i++; continue;
                }}
              }}
            }}
            if (ch === "/" && src[i + 1] === "/") {{
              var endLine = src.indexOf("\\n", i + 2);
              if (endLine === -1) {{ out += src.slice(i); break; }}
              out += src.slice(i, endLine + 1); i = endLine + 1; continue;
            }}
            if (ch === "/" && src[i + 1] === "*") {{
              var endBlk = src.indexOf("*/", i + 2);
              if (endBlk === -1) {{ out += src.slice(i); break; }}
              out += src.slice(i, endBlk + 2); i = endBlk + 2; continue;
            }}
            if (ch === '"' || ch === "'") {{
              var quote = ch; out += ch; i++;
              while (i < n) {{
                var sc = src[i];
                if (sc === "\\\\") {{ out += src.slice(i, i + 2); i += 2; }}
                else if (sc === quote) {{ out += sc; i++; break; }}
                else {{ out += sc; i++; }}
              }}
              continue;
            }}
            if (ch === "`") {{
              out += "`"; i++; scanTemplateText(); continue;
            }}
            if (ch === "i" && src.slice(i, i + 6) === "import") {{
              var prevChar = i > 0 ? src[i - 1] : "";
              var afterImportChar = i + 6 < n ? src[i + 6] : "";
              var prevNonWs = prevNonWsChar(out);
              if (!isIdPart(prevChar) && !isIdPart(afterImportChar) && prevNonWs !== ".") {{
                var p1 = skipWsAndComments(i + 6);
                if (src[p1] === ".") {{
                  var p2 = skipWsAndComments(p1 + 1);
                  if (src.slice(p2, p2 + 4) === "meta") {{
                    var afterMetaChar = p2 + 4 < n ? src[p2 + 4] : "";
                    if (!isIdPart(afterMetaChar)) {{
                      out += "__IMPORT_META__";
                      i = p2 + 4;
                      continue;
                    }}
                  }}
                }}
              }}
            }}
            out += ch;
            i++;
          }}
          return out;
        }}

        function rewriteDynamicImports(src) {{
          if (!src || src.indexOf("import") === -1) return src;
          var len = src.length;
          var out = "";
          var i = 0;
          function isIdentChar(ch) {{
            return (ch >= "a" && ch <= "z") || (ch >= "A" && ch <= "Z") ||
                   (ch >= "0" && ch <= "9") || ch === "_" || ch === "$";
          }}
          function isWhitespace(ch) {{
            return ch === " " || ch === "\\t" || ch === "\\n" || ch === "\\r" || ch === "\\f" || ch === "\\v";
          }}
          function prevSignificantChar(str) {{
            var k = str.length - 1;
            while (k >= 0) {{
              var c = str[k];
              if (isWhitespace(c)) {{ k--; continue; }}
              if (c === "/" && k > 0 && str[k - 1] === "*") {{
                k -= 2;
                while (k > 0 && !(str[k - 1] === "/" && str[k] === "*")) k--;
                k -= 2;
                continue;
              }}
              return c;
            }}
            return "";
          }}
          function skipWsAndComments(pos) {{
            while (pos < len) {{
              var c = src[pos];
              if (isWhitespace(c)) {{ pos++; continue; }}
              if (c === "/" && src[pos + 1] === "/") {{
                pos += 2;
                while (pos < len && src[pos] !== "\\n") pos++;
                continue;
              }}
              if (c === "/" && src[pos + 1] === "*") {{
                pos += 2;
                while (pos < len && !(src[pos] === "*" && src[pos + 1] === "/")) pos++;
                pos = Math.min(len, pos + 2);
                continue;
              }}
              break;
            }}
            return pos;
          }}
          function findMatchingParen(openIdx) {{
            var depth = 0, p = openIdx, tDepths = [];
            while (p < len) {{
              var ch = src[p];
              if (ch === "'" || ch === '"') {{
                var q = ch; p++;
                while (p < len) {{
                  if (src[p] === "\\\\") {{ p += 2; continue; }}
                  if (src[p] === q) {{ p++; break; }}
                  p++;
                }}
                continue;
              }}
              if (ch === "`") {{
                p++;
                while (p < len) {{
                  if (src[p] === "\\\\") {{ p += 2; continue; }}
                  if (src[p] === "$" && src[p + 1] === "{{") {{ tDepths.push(depth); p += 2; break; }}
                  if (src[p] === "`") {{ p++; break; }}
                  p++;
                }}
                continue;
              }}
              if (ch === "/" && src[p + 1] === "/") {{
                p += 2;
                while (p < len && src[p] !== "\\n") p++;
                continue;
              }}
              if (ch === "/" && src[p + 1] === "*") {{
                p += 2;
                while (p < len && !(src[p] === "*" && src[p + 1] === "/")) p++;
                p = Math.min(len, p + 2);
                continue;
              }}
              if (ch === "(") depth++;
              else if (ch === ")") {{
                depth--;
                if (depth === 0 && tDepths.length === 0) return p;
              }} else if (ch === "}}" && tDepths.length > 0 && depth === tDepths[tDepths.length - 1]) {{
                tDepths.pop(); p++;
                while (p < len) {{
                  if (src[p] === "\\\\") {{ p += 2; continue; }}
                  if (src[p] === "$" && src[p + 1] === "{{") {{ tDepths.push(depth); p += 2; break; }}
                  if (src[p] === "`") {{ p++; break; }}
                  p++;
                }}
                continue;
              }}
              p++;
            }}
            return -1;
          }}

          var braceStack = [];
          while (i < len) {{
            var ch = src[i];
            if (ch === "'" || ch === '"') {{
              var q = ch; out += ch; i++;
              while (i < len) {{
                if (src[i] === "\\\\") {{ out += src.slice(i, i + 2); i += 2; continue; }}
                out += src[i];
                if (src[i] === q) {{ i++; break; }}
                i++;
              }}
              continue;
            }}
            if (ch === "`") {{
              out += ch; i++;
              while (i < len) {{
                if (src[i] === "\\\\") {{ out += src.slice(i, i + 2); i += 2; continue; }}
                if (src[i] === "$" && src[i + 1] === "{{") {{ out += "${{"; i += 2; braceStack.push(0); break; }}
                out += src[i];
                if (src[i] === "`") {{ i++; break; }}
                i++;
              }}
              continue;
            }}
            if (ch === "/" && src[i + 1] === "/") {{
              var nl = src.indexOf("\\n", i);
              if (nl === -1) {{ out += src.slice(i); break; }}
              out += src.slice(i, nl + 1); i = nl + 1; continue;
            }}
            if (ch === "/" && src[i + 1] === "*") {{
              var endC = src.indexOf("*/", i + 2);
              if (endC === -1) {{ out += src.slice(i); break; }}
              out += src.slice(i, endC + 2); i = endC + 2; continue;
            }}
            if (braceStack.length > 0) {{
              if (ch === "{{") braceStack[braceStack.length - 1]++;
              else if (ch === "}}") {{
                if (braceStack[braceStack.length - 1] === 0) {{
                  braceStack.pop(); out += "}}"; i++;
                  while (i < len) {{
                    if (src[i] === "\\\\") {{ out += src.slice(i, i + 2); i += 2; continue; }}
                    if (src[i] === "$" && src[i + 1] === "{{") {{ out += "${{"; i += 2; braceStack.push(0); break; }}
                    out += src[i];
                    if (src[i] === "`") {{ i++; break; }}
                    i++;
                  }}
                  continue;
                }} else {{
                  braceStack[braceStack.length - 1]--;
                }}
              }}
            }}
            if (
              ch === "i" &&
              src.slice(i, i + 6) === "import" &&
              (i === 0 || !isIdentChar(src[i - 1])) &&
              (i + 6 >= len || !isIdentChar(src[i + 6]))
            ) {{
              if (prevSignificantChar(out) !== ".") {{
                var afterKw = skipWsAndComments(i + 6);
                if (afterKw < len && src[afterKw] === "(") {{
                  var closeParen = findMatchingParen(afterKw);
                  if (closeParen !== -1) {{
                    var afterClose = skipWsAndComments(closeParen + 1);
                    if (!(afterClose < len && src[afterClose] === "{{")) {{
                      var inner = src.slice(afterKw + 1, closeParen);
                      out += "Promise.resolve(__DYNAMIC_IMPORT_SHIM__(" + rewriteDynamicImports(inner) + "))";
                      i = closeParen + 1;
                      continue;
                    }}
                  }}
                }}
              }}
            }}
            out += ch;
            i++;
          }}
          return out;
        }}

        function prepareSource(src) {{
          var exportsFound = [];
          var defaultName = null;
          var importedIds = new Set();

          src = src.replace(/^\\s*["']use (?:client|server)["'];?\\s*/gm, "");
          src = src.replace(/^\\s*import\\s+type\\s+[\\s\\S]*?from\\s+["'][^"']+["'];?\\s*$/gm, "");
          src = src.replace(/^\\s*import\\s+([\\s\\S]*?)\\s+from\\s+["'][^"']+["'];?\\s*$/gm, function(_, clause) {{
            var def = clause.match(/^([A-Za-z_$][\\w$]*)\\s*(?:,|$)/);
            if (def) importedIds.add(def[1]);
            var ns = clause.match(/\\*\\s+as\\s+([A-Za-z_$][\\w$]*)/);
            if (ns) importedIds.add(ns[1]);
            var braces = clause.match(/\\{{([\\s\\S]*?)\\}}/);
            if (braces) {{
              braces[1].split(",").forEach(function(part) {{
                var cleaned = part.replace(/\\btype\\s+/, "").trim();
                if (!cleaned) return;
                var alias = cleaned.split(/\\s+as\\s+/).pop().trim();
                if (/^[A-Za-z_$][\\w$]*$/.test(alias)) importedIds.add(alias);
              }});
            }}
            return "";
          }});
          src = src.replace(/^\\s*import\\s+["'][^"']+["'];?\\s*$/gm, "");

          // Capture `export {{ Foo as default }}` before stripping export lists
          src = src.replace(/export\\s+\\{{([^}}]*)\\}};?/g, function(_, body) {{
            body.split(",").forEach(function(part) {{
              var m = part.trim().match(/^([A-Za-z_$][\\w$]*)\\s+as\\s+default$/);
              if (m) {{
                defaultName = m[1];
                exportsFound.push(m[1]);
              }} else {{
                var clean = part.replace(/\\btype\\s+/, "").trim().split(/\\s+as\\s+/)[0].trim();
                if (/^[A-Za-z_$][\\w$]*$/.test(clean)) exportsFound.push(clean);
              }}
            }});
            return "";
          }});

          // Named `export default [async] function Name`
          src = src.replace(/export\\s+default\\s+(async\\s+)?function\\s+([A-Za-z_$][\\w$]*)/g, function(_, asy, n) {{
            defaultName = n;
            exportsFound.push(n);
            return (asy || "") + "function " + n;
          }});

          // Unnamed `export default [async] function(`
          src = src.replace(/export\\s+default\\s+(async\\s+)?function\\s*\\(/g, function(_, asy) {{
            defaultName = "__DefaultExport__";
            exportsFound.push("__DefaultExport__");
            return "const __DefaultExport__ = " + (asy || "") + "function(";
          }});

          // Named `export default class Name`
          src = src.replace(/export\\s+default\\s+class\\s+([A-Za-z_$][\\w$]*)/g, function(_, n) {{
            defaultName = n;
            exportsFound.push(n);
            return "class " + n;
          }});

          // Unnamed `export default class {{` or `export default class extends`
          src = src.replace(/export\\s+default\\s+class\\b/g, function() {{
            defaultName = "__DefaultExport__";
            exportsFound.push("__DefaultExport__");
            return "const __DefaultExport__ = class";
          }});

          // `export default memo(...)` / `export default forwardRef(...)` / `export default () => ...` / any expression
          src = src.replace(/export\\s+default\\s+([A-Za-z_$][\\w$]*)\\s*(?=;|\\r?\\n|$)/g, function(_, n) {{
            defaultName = n;
            exportsFound.push(n);
            return "";
          }});
          src = src.replace(/export\\s+default\\s+/g, function() {{
            defaultName = "__DefaultExport__";
            exportsFound.push("__DefaultExport__");
            return "const __DefaultExport__ = ";
          }});

          src = src.replace(/export\\s+(async\\s+)?function\\s+([A-Za-z_$][\\w$]*)/g, function(_, asy, n) {{
            exportsFound.push(n);
            return (asy || "") + "function " + n;
          }});
          src = src.replace(/export\\s+class\\s+([A-Za-z_$][\\w$]*)/g, function(_, n) {{
            exportsFound.push(n);
            return "class " + n;
          }});
          src = src.replace(/export\\s+(const|let|var)\\s+([A-Za-z_$][\\w$]*)/g, function(_, kw, n) {{
            exportsFound.push(n);
            return kw + " " + n;
          }});
          src = src.replace(/export\\s+interface\\s+/g, "interface ");
          src = src.replace(/export\\s+type\\s+/g, "type ");
          src = src.replace(/export\\s+enum\\s+/g, "enum ");

          src = rewriteImportMeta(src);
          src = rewriteDynamicImports(src);

          // Rewrite legacy shadcn v3 hsl(var(--token)) so dual-compatible full-color :root tokens never nest hsl(hsl(...))
          src = src.replace(
            /hsla?\(\s*var\((--[a-zA-Z0-9_-]+)\)\s*\/\s*([0-9]*\.?[0-9]+)(%?)\s*\)/g,
            function(_m, vname, alpha, pct) {{
              var num = parseFloat(alpha);
              var pctStr = pct === "%" ? (alpha + "%") : (num <= 1 ? (Math.round(num * 10000) / 100) + "%" : (alpha + "%"));
              return "color-mix(in srgb, var(" + vname + ") " + pctStr + ", transparent)";
            }}
          );
          src = src.replace(
            /hsla?\(\s*var\((--(?:background|foreground|card|card-foreground|popover|popover-foreground|primary|primary-foreground|secondary|secondary-foreground|muted|muted-foreground|accent|accent-foreground|destructive|destructive-foreground|border|input|ring|line|edge|surface|surface-foreground|surface-muted|surface-secondary|surface-sunken|dimension|dimension-foreground|code|code-foreground|selection|selection-foreground|link|success|success-foreground|warning|warning-foreground|info|info-foreground|chart-[1-5]|sidebar(?:-[a-z-]+)?))\)\s*\)/g,
            "var($1)"
          );

          var entry = defaultName || exportsFound.find(function(n) {{ return /^[A-Z]/.test(n); }}) || exportsFound[0] || null;
          return {{ code: src, entry: entry, importedIds: Array.from(importedIds) }};
        }}

        function makeSafeHookStub(name) {{
          if (_hookStubCache[name]) return _hookStubCache[name];
          var deepProxy = makeDeepSafeProxy(name);
          var safeParams = makeDeepSafeProxy(name + ".params");
          var baseResult = {{
            current: null,
            params: safeParams,
            value: "",
            setValue: function() {{}},
            isOpen: true,
            setOpen: function() {{}},
            open: function() {{}},
            close: function() {{}},
            toggle: function() {{}},
            direction: "ltr"
          }};
          var callableTarget = function() {{ return deepProxy; }};
          var stableResult = new Proxy(callableTarget, {{
            get: function(_target, prop) {{
              if (prop === SAFE_PROXY_TAG) return true;
              if (prop === Symbol.toPrimitive) return function(hint) {{ return hint === "number" ? 0 : ""; }};
              if (prop === "toString" || prop === "toJSON") return function() {{ return ""; }};
              if (prop === "valueOf") return function() {{ return 0; }};
              if (prop === "then") return undefined;
              var arrRes = handleArrayProp(prop);
              if (arrRes !== undefined || prop === "length") return arrRes;
              if (Object.prototype.hasOwnProperty.call(baseResult, prop)) return baseResult[prop];
              return deepProxy;
            }},
            apply: function() {{ return deepProxy; }},
            construct: function() {{ return deepProxy; }}
          }});
          var fn = new Proxy(function() {{ return stableResult; }}, {{
            get: function(target, prop) {{
              if (prop === SAFE_PROXY_TAG) return true;
              if (prop === "then") return undefined;
              if (prop === "length" || prop === "name") return target[prop];
              return deepProxy;
            }},
            apply: function() {{ return stableResult; }}
          }});
          _hookStubCache[name] = fn;
          return fn;
        }}

        var NON_ICON_NAMES = /^(?:Box|Flex|Checkbox|Combobox|Lightbox|Matrix|Parallax|Vertex|Vortex|Index|Prefix|Suffix|Helix|Apex|Context|Syntax|Complex|Convex|Duplex|Reflex|Hex|Tex|Next|Text|Select|Input|Button|Card|Modal|Dialog|Drawer|Sheet|Popover|Tooltip|Accordion|Carousel|Tabs|Table|Form|Badge|Avatar|Alert|Toast|Banner|Navbar|Sidebar|Header|Footer|Hero|Section|Container|Wrapper|Layout|Grid|Stack|List|Item|Row|Col|Column|Panel|Canvas|Scene|Mesh|Group|Shader|Background|Gradient|Aurora|Beams|Spotlight|Cursor|Scroll|Timeline|Stepper|Wizard|Calendar|Chart|Graph|Map|Globe|Editor|Terminal|CodeBlock|Player|Gallery|Profile|Pricing|Testimonial|Feature|Features|Stats|Bento|Dock|Kanban|Command|Pagination|Breadcrumb|Separator|Divider|Skeleton|Spinner|Progress|Slider|Switch|Radio|Textarea|Label)$/i;

        var EXACT_ICON_NAMES = /^(?:X|XCircle|XSquare|XOctagon|XMark|Plus|Minus|Check|Close|Search|Menu|Home|User|Users|Settings|Bell|Star|Heart|Trash|Trash2|Edit|Edit2|Edit3|Pencil|Copy|ExternalLink|Download|Upload|Mail|Lock|Unlock|Eye|EyeOff|Calendar|Clock|Sun|Moon|Loader|Loader2|Sparkles|Globe|Zap|Play|Pause|Volume2|VolumeX|Share|Share2|Send|Filter|Sliders|LogIn|LogOut|Info|HelpCircle|AlertCircle|AlertTriangle|CheckCircle|CheckCircle2|ArrowUp|ArrowDown|ArrowLeft|ArrowRight|ArrowUpRight|ChevronUp|ChevronDown|ChevronLeft|ChevronRight|ChevronsUpDown|MoreHorizontal|MoreVertical|Github|Twitter|Linkedin|Instagram|Youtube|Facebook|Figma|Chrome|Code|Code2|Folder|File|FileText|Video|Music|Phone|MapPin|Compass|Award|Gift|Tag|Bookmark|Flag|Shield|ShieldCheck|Key|Cpu|Database|Server|Cloud|Wifi|Battery|Camera|Mic|Headphones|Monitor|Tablet|Smartphone|Laptop|Watch|Layers|LayoutGrid|Maximize|Minimize|RefreshCw|RotateCw|Undo|Redo|Save|Scissors|Paperclip|Link2|Unlink)$/;

        var ICON_SUFFIX_RE = /(?:Icon|Arrow|Chevron|Checkmark|Line|Fill)$/;
        var UPPER_DATA_CONST_RE = /^[A-Z][A-Z0-9_]*$/;
        var REACT_META_PROPS = new Set([
          "defaultProps", "propTypes", "PropTypes", "contextType", "contextTypes",
          "childContextTypes", "getDerivedStateFromProps", "getDerivedStateFromError",
          "getDefaultProps", "getChildContext", "displayName", "isReactComponent",
          "render", "mixins", "$$typeof",
          "compare", "type", "_payload", "_init", "__proto__", "then"
        ]);

        function wrapComponentWithSafeProxy(comp, name) {{
          var deepProxy = makeDeepSafeProxy(name);
          return new Proxy(comp, {{
            get: function(target, prop) {{
              if (prop === SAFE_PROXY_TAG) return true;
              if (Object.prototype.hasOwnProperty.call(target, prop)) return target[prop];
              if (typeof prop === "string" && REACT_META_PROPS.has(prop)) return undefined;
              if (prop === Symbol.toPrimitive) return function(hint) {{ return hint === "number" ? 0 : ""; }};
              if (prop === "toString" || prop === "toJSON") return function() {{ return ""; }};
              if (prop === "valueOf") return function() {{ return 0; }};
              return deepProxy;
            }}
          }});
        }}

        function makeSafeThreeShim() {{
          var base = makeDeepSafeProxy("THREE");
          function SafeWebGLRenderer(opts) {{
            var canvas = (opts && opts.canvas) ? opts.canvas : (typeof document !== "undefined" ? document.createElement("canvas") : null);
            if (canvas) {{
              canvas.width = canvas.width || 640;
              canvas.height = canvas.height || 360;
              if (canvas.style && !canvas.style.display) canvas.style.display = "block";
            }}
            this.domElement = canvas;
            this.shadowMap = {{ enabled: false, type: 0 }};
            this.capabilities = {{ getMaxAnisotropy: function() {{ return 1; }}, isWebGL2: false }};
            this.extensions = {{ has: function() {{ return false; }}, get: function() {{ return null; }} }};
            this.toneMapping = 0;
            this.toneMappingExposure = 1;
            this.outputColorSpace = "srgb";
            this.setSize = function(w, h) {{ if (canvas && w > 0 && h > 0) {{ canvas.width = Math.round(w); canvas.height = Math.round(h); }} }};
            this.setPixelRatio = function() {{}};
            this.setClearColor = function() {{}};
            this.setViewport = function() {{}};
            this.setScissor = function() {{}};
            this.setScissorTest = function() {{}};
            this.setRenderTarget = function() {{}};
            this.clear = function() {{}};
            this.render = function() {{}};
            this.compile = function() {{}};
            this.dispose = function() {{}};
            this.forceContextLoss = function() {{}};
            this.getContext = function() {{ return canvas ? (canvas.getContext("webgl2") || canvas.getContext("webgl") || canvas.getContext("2d")) : null; }};
            this.getSize = function(target) {{ if (target && typeof target.set === "function") return target.set(canvas ? canvas.width : 640, canvas ? canvas.height : 360); return {{ x: canvas ? canvas.width : 640, y: canvas ? canvas.height : 360 }}; }};
            this.getPixelRatio = function() {{ return 1; }};
            this.getDrawingBufferSize = this.getSize;
          }}
          return new Proxy(base, {{
            get: function(target, prop) {{
              if (prop === "WebGLRenderer") return SafeWebGLRenderer;
              return target[prop];
            }}
          }});
        }}

        function makeSafeOglRenderer(opts) {{
          var canvas = (opts && opts.canvas) ? opts.canvas : (typeof document !== "undefined" ? document.createElement("canvas") : null);
          var gl = null;
          if (canvas) {{
            try {{ gl = canvas.getContext("webgl2", opts) || canvas.getContext("webgl", opts); }} catch (_e) {{}}
          }}
          if (!gl) {{
            gl = makeDeepSafeProxy("ogl.gl");
          }}
          this.gl = gl;
          this.gl.canvas = canvas;
          this.canvas = canvas;
          this.dpr = (opts && opts.dpr) || 1;
          this.width = (opts && opts.width) || 640;
          this.height = (opts && opts.height) || 360;
          this.isWebgl2 = Boolean(typeof WebGL2RenderingContext !== "undefined" && gl instanceof WebGL2RenderingContext);
          this.setSize = function(w, h) {{ this.width = w || 640; this.height = h || 360; if (canvas) {{ canvas.width = Math.round(this.width * this.dpr); canvas.height = Math.round(this.height * this.dpr); }} }};
          this.render = function() {{}};
          this.bindFramebuffer = function() {{}};
          this.getExtension = function() {{ return null; }};
        }}

        function SafeGenericClass() {{
          var opts = arguments.length > 1 ? arguments[1] : arguments[0];
          var p = makeDeepSafeProxy("ogl.instance");
          this.gl = p;
          this.uniforms = new Proxy({{}}, {{ get: function(t, k) {{ if (!(k in t)) t[k] = {{ value: 0 }}; return t[k]; }} }});
          this.attributes = new Proxy({{}}, {{ get: function(t, k) {{ if (!(k in t)) t[k] = {{ needsUpdate: false }}; return t[k]; }} }});
          this.geometry = (opts && opts.geometry) ? opts.geometry : p;
          this.program = (opts && opts.program) ? opts.program : {{
            uniforms: this.uniforms,
            setBlendFunc: function() {{ return this; }},
            setBlendEquation: function() {{ return this; }},
            use: function() {{}},
            remove: function() {{}}
          }};
          this.texture = p;
          this.textures = [p, p];
          this.buffer = null;
          this.width = 640;
          this.height = 360;
          this.scale = {{ set: function() {{}} }};
          this.position = {{ set: function() {{}} }};
          this.rotation = {{ set: function() {{}} }};
          this.setParent = function() {{}};
          this.setSize = function() {{}};
          this.setBlendFunc = function() {{ return this; }};
          this.setBlendEquation = function() {{ return this; }};
          this.use = function() {{}};
          this.remove = function() {{}};
          this.update = function() {{}};
          this.dispose = function() {{}};
          this.addAttribute = function() {{}};
        }}

        var __OGL_FALLBACK_SET__ = new Set(["Renderer", "Program", "Mesh", "Triangle", "Geometry", "RenderTarget", "Texture", "Camera", "Transform", "Plane", "Vec2", "Vec3", "Color", "Post", "RoomEnvironment"]);

        var __R3F_DROP_PROPS__ = new Set(["frameloop", "dpr", "camera", "gl", "shadows", "orthographic", "linear", "flat", "legacy", "onCreated", "resize", "events", "raycaster", "performance", "fallback"]);

        function SafeR3FCanvas(props) {{
          var rest = {{}};
          var keys = Object.keys(props || {{}});
          for (var i = 0; i < keys.length; i++) {{
            var k = keys[i];
            if (k === "children" || __R3F_DROP_PROPS__.has(k)) continue;
            rest[k] = props[k];
          }}
          rest.className = cn("relative flex items-center justify-center overflow-hidden rounded-xl border border-white/10 bg-zinc-950/60", rest.className);
          if (rest.style && rest.style.opacity === 0) {{
            rest.style = Object.assign({{}}, rest.style, {{ opacity: 1 }});
          }}
          return React.createElement(
            "div",
            rest,
            React.createElement(
              "div",
              {{ className: "pointer-events-none flex flex-col items-center justify-center gap-2 p-6 text-center text-white/80" }},
              React.createElement("span", {{ className: "rounded-full border border-violet-400/30 bg-violet-500/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-violet-300" }}, "3D Preview"),
              React.createElement("p", {{ className: "text-sm font-medium text-white/90" }}, "Interactive 3D Scene"),
              React.createElement("p", {{ className: "max-w-xs text-xs text-white/55" }}, "Open in Vite sandbox for full WebGL model rendering.")
            )
          );
        }}

        function makeGenericStub(name) {{
          if (Object.prototype.hasOwnProperty.call(SHIMS, name)) return SHIMS[name];
          if (name === "THREE") return makeSafeThreeShim();
          if (name === "Canvas") return SafeR3FCanvas;
          if (name === "Renderer") return makeSafeOglRenderer;
          if (__OGL_FALLBACK_SET__.has(name)) return SafeGenericClass;
          if (/^use[A-Z]/.test(name)) return makeSafeHookStub(name);
          if (/Context$/.test(name)) return React.createContext(makeDeepSafeProxy(name));
          if (/^[a-z]/.test(name)) return makeDeepSafeProxy(name);
          if (UPPER_DATA_CONST_RE.test(name) && !EXACT_ICON_NAMES.test(name)) {{
            return makeDeepSafeProxy(name);
          }}
          var isIcon = !NON_ICON_NAMES.test(name) && (EXACT_ICON_NAMES.test(name) || ICON_SUFFIX_RE.test(name));
          if (isIcon) {{
            var IconComp = function(props) {{
              return React.createElement("svg", {{
                viewBox: "0 0 24 24",
                fill: "none",
                stroke: "currentColor",
                strokeWidth: 2,
                strokeLinecap: "round",
                strokeLinejoin: "round",
                className: cn("inline-block h-4 w-4 shrink-0 opacity-80", props && props.className)
              }}, React.createElement("circle", {{ cx: 12, cy: 12, r: 9 }}), React.createElement("path", {{ d: "M12 8v8M8 12h8" }}));
            }};
            return wrapComponentWithSafeProxy(IconComp, name);
          }}
          return wrapComponentWithSafeProxy(makeShim("div", "", name), name);
        }}

        // Smart default-props injector for components expecting array/list props
        var __ARRAY_PROP_NAMES = [
          "plans", "tiers", "items", "features", "data", "rows", "columns",
          "faqItems", "faqs", "testimonials", "members", "cards", "tabs",
          "steps", "slides", "images", "links", "options", "pricing",
          "products", "categories", "messages", "comments", "events",
          "posts", "metrics", "stats", "logos"
        ];
        var __ARRAY_PROP_SET = new Set(__ARRAY_PROP_NAMES.map(function(n) {{ return n.toLowerCase(); }}));
        var __ARRAY_SUFFIX_RE = /(?:items|list|rows|cols|columns|plans|tiers|cards|tabs|steps|faqs|features|links|images|slides|options|metrics|stats|categories|products|members|testimonials|messages|comments|events|posts|logos)$/i;
        var __RESERVED_PROP_RE = /^(?:children|className|style|id|key|ref|type|role|name|value|defaultValue|checked|defaultChecked|disabled|readOnly|open|defaultOpen|on[A-Z].*|is[A-Z].*|has[A-Z].*|show[A-Z].*|enable[A-Z].*|disable[A-Z].*)$/;
        var __RECOVERABLE_PROP_ERR_RE = /Cannot read properties of undefined \\(reading '(?:length|map|filter|slice|forEach|reduce|find|some|every|includes|flatMap|toLowerCase|toUpperCase|trim|split)'\\)|is not a function/i;

        function isArrayLikeProp(name) {{
          if (!name || __RESERVED_PROP_RE.test(name)) return false;
          return __ARRAY_PROP_SET.has(name.toLowerCase()) || __ARRAY_SUFFIX_RE.test(name);
        }}

        function makeRichMockArray(propName) {{
          var p = String(propName || "").toLowerCase();
          if (p === "columns" || p === "cols") {{
            return [
              {{ id: "name", key: "name", accessorKey: "name", field: "name", label: "Name", header: "Name", title: "Name", type: "text", width: 180, sortable: true, filterable: true, editable: true }},
              {{ id: "status", key: "status", accessorKey: "status", field: "status", label: "Status", header: "Status", title: "Status", type: "text", width: 120, sortable: true, filterable: true, editable: true }},
              {{ id: "price", key: "price", accessorKey: "price", field: "price", label: "Price", header: "Price", title: "Price", type: "number", width: 120, sortable: true, filterable: true, editable: true }},
              {{ id: "role", key: "role", accessorKey: "role", field: "role", label: "Role", header: "Role", title: "Role", type: "text", width: 180, sortable: true, filterable: true, editable: true }}
            ];
          }}
          var base = [
            {{
              id: "1",
              name: "Starter",
              title: "Starter Plan",
              description: "Essential tools for individuals and small teams getting started.",
              price: 19,
              monthlyPrice: "19",
              yearlyPrice: "190",
              annualPrice: "190",
              currency: "$",
              period: "month",
              interval: "monthly",
              features: ["Up to 3 projects", "Core analytics", "Email support", "API access"],
              included: true,
              highlighted: false,
              popular: false,
              isPopular: false,
              recommended: false,
              badge: "Starter",
              cta: "Get Started",
              ctaText: "Get Started",
              buttonText: "Get Started",
              question: "How does the free trial work?",
              answer: "Start with full access for 14 days. No credit card required.",
              category: "General",
              label: "Starter",
              value: "starter",
              icon: "sparkles",
              href: "#starter",
              url: "#starter",
              src: FALLBACK_IMG_SVG,
              image: FALLBACK_IMG_SVG,
              img: FALLBACK_IMG_SVG,
              avatar: "",
              author: "Alex Morgan",
              role: "Product Lead",
              company: "Acme Corp",
              rating: 5,
              date: "2026-01-15",
              status: "active",
              count: 12,
              change: "+14%",
              trend: "up"
            }},
            {{
              id: "2",
              name: "Pro",
              title: "Pro Plan",
              description: "Advanced workflows, automation, and priority support for growing teams.",
              price: 49,
              monthlyPrice: "49",
              yearlyPrice: "490",
              annualPrice: "490",
              currency: "$",
              period: "month",
              interval: "monthly",
              features: ["Unlimited projects", "Advanced analytics", "Priority support", "Custom domains", "Team collaboration"],
              included: true,
              highlighted: true,
              popular: true,
              isPopular: true,
              recommended: true,
              badge: "Most Popular",
              cta: "Start Pro Trial",
              ctaText: "Start Pro Trial",
              buttonText: "Start Pro Trial",
              question: "Can I switch plans later?",
              answer: "Yes, you can upgrade or downgrade your plan at any time from billing settings.",
              category: "Billing",
              label: "Pro",
              value: "pro",
              icon: "zap",
              href: "#pro",
              url: "#pro",
              src: FALLBACK_IMG_SVG,
              image: FALLBACK_IMG_SVG,
              img: FALLBACK_IMG_SVG,
              avatar: "",
              author: "Jordan Lee",
              role: "Engineering Manager",
              company: "Northstar Labs",
              rating: 5,
              date: "2026-02-01",
              status: "active",
              count: 48,
              change: "+28%",
              trend: "up"
            }},
            {{
              id: "3",
              name: "Enterprise",
              title: "Enterprise Plan",
              description: "Dedicated infrastructure, SSO, and custom SLAs for large organizations.",
              price: 129,
              monthlyPrice: "129",
              yearlyPrice: "1290",
              annualPrice: "1290",
              currency: "$",
              period: "month",
              interval: "monthly",
              features: ["Everything in Pro", "SSO / SAML", "Dedicated account manager", "99.99% uptime SLA", "Audit logs"],
              included: true,
              highlighted: false,
              popular: false,
              isPopular: false,
              recommended: false,
              badge: "Enterprise",
              cta: "Contact Sales",
              ctaText: "Contact Sales",
              buttonText: "Contact Sales",
              question: "Do you offer custom enterprise pricing?",
              answer: "Yes, contact our sales team for volume discounts and annual invoicing.",
              category: "Enterprise",
              label: "Enterprise",
              value: "enterprise",
              icon: "shield",
              href: "#enterprise",
              url: "#enterprise",
              src: FALLBACK_IMG_SVG,
              image: FALLBACK_IMG_SVG,
              img: FALLBACK_IMG_SVG,
              avatar: "",
              author: "Sam Rivera",
              role: "VP of Operations",
              company: "Summit Systems",
              rating: 5,
              date: "2026-02-20",
              status: "active",
              count: 120,
              change: "+9%",
              trend: "up"
            }}
          ];
          if (p === "features") {{
            return base.map(function(item) {{ return Object.assign({{}}, item, {{ name: item.title, text: item.description }}); }});
          }}
          return base.map(function(item) {{ return Object.assign({{}}, item, {{ features: item.features.slice() }}); }});
        }}

        function splitTopLevelCommas(str) {{
          var out = [];
          var depth = 0;
          var start = 0;
          for (var i = 0; i < str.length; i++) {{
            var ch = str[i];
            if (ch === "(" || ch === "[" || ch === "{{") depth++;
            else if (ch === ")" || ch === "]" || ch === "}}") depth = Math.max(0, depth - 1);
            else if (ch === "," && depth === 0) {{
              out.push(str.slice(start, i));
              start = i + 1;
            }}
          }}
          out.push(str.slice(start));
          return out;
        }}

        var __ROW_ID_FN_RE = /^(?:getRowId|getItemId|getKey|keyExtractor|rowKey|itemKey)$/i;
        var __CALLBACK_PROP_RE = /^on[A-Z]/;
        var __SAFE_NOOP__ = function() {{}};
        var __SAFE_GET_ROW_ID__ = function(row, idx) {{
          if (row && typeof row === "object") {{
            var candidate = row.id != null ? row.id : (row.key != null ? row.key : (row._id != null ? row._id : row.name));
            if (candidate != null && String(candidate) !== "") return String(candidate);
          }}
          return String(idx != null ? idx : 0);
        }};

        function makeSamplePreviewChildren() {{
          return React.createElement(
            "div",
            {{ className: "flex min-w-[260px] max-w-[360px] flex-col gap-3 p-6 text-foreground" }},
            React.createElement("span", {{ className: "w-fit rounded-full border border-white/20 bg-white/10 px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-wider" }}, "Live Preview"),
            React.createElement("div", {{ className: "space-y-1" }},
              React.createElement("h3", {{ className: "text-lg font-semibold leading-tight" }}, "Glass Surface"),
              React.createElement("p", {{ className: "text-sm text-muted-foreground" }}, "Interactive container preview with live motion and backdrop blur.")
            ),
            React.createElement("div", {{ className: "flex items-center justify-between border-t border-white/10 pt-3 text-xs" }},
              React.createElement("span", {{ className: "text-muted-foreground" }}, "Latency"),
              React.createElement("span", {{ className: "font-mono font-semibold" }}, "12 ms")
            )
          );
        }}

        function addDestructuredKeys(body, found) {{
          var parts = splitTopLevelCommas(body);
          for (var i = 0; i < parts.length; i++) {{
            var tok = parts[i].trim();
            if (!tok || tok.indexOf("...") === 0) continue;
            var noDefault = tok.split("=")[0].trim();
            var key = noDefault.split(":")[0].trim();
            if (/^[A-Za-z_$][\\w$]*$/.test(key)) found.add(key);
          }}
        }}

        function extractPropNamesFromFn(target, fallbackSource) {{
          var found = new Set();
          var targetFn = target;
          if (targetFn && typeof targetFn === "object") {{
            if (typeof targetFn.type === "function") targetFn = targetFn.type;
            else if (typeof targetFn.render === "function") targetFn = targetFn.render;
          }}
          var src = "";
          try {{ src = Function.prototype.toString.call(targetFn); }} catch (_e) {{}}
          if ((!src || src.length < 16) && fallbackSource) src = String(fallbackSource);

          var paramMatch = src.match(/^(?:async\\s+)?(?:function(?:\\s+[A-Za-z_$][\\w$]*)?\\s*)?\\(\\s*\\{{([\\s\\S]*?)\\}}/);
          if (paramMatch && paramMatch[1]) addDestructuredKeys(paramMatch[1], found);

          var bodyDestructureRe = /\\b(?:var|let|const)\\s*\\{{([\\s\\S]*?)\\}}\\s*=\\s*(?:_ref\\d*|_props\\d*|props)\\b/g;
          var m;
          while ((m = bodyDestructureRe.exec(src)) !== null) addDestructuredKeys(m[1], found);

          var usageRe = /\\bprops\\.([A-Za-z_$][\\w$]*)\\s*\\.\\s*(?:length|map|filter|slice|forEach|reduce|find|some|every|includes|flatMap)\\b/g;
          while ((m = usageRe.exec(src)) !== null) found.add(m[1]);

          var compiledRe = /\\b_(?:ref\\d*|props\\d*)\\.([A-Za-z_$][\\w$]*)\\b/g;
          while ((m = compiledRe.exec(src)) !== null) found.add(m[1]);

          return Array.from(found);
        }}

        function buildSmartDefaultProps(target, fallbackSource, includeAllKnown, forceChildren) {{
          var props = {{}};
          var detected = extractPropNamesFromFn(target, fallbackSource);
          var hasDataProp = false;
          var hasChildrenProp = false;

          for (var i = 0; i < detected.length; i++) {{
            var name = detected[i];
            if (name === "children") {{
              hasChildrenProp = true;
            }} else if (isArrayLikeProp(name)) {{
              props[name] = makeRichMockArray(name);
              hasDataProp = true;
            }} else if (__ROW_ID_FN_RE.test(name)) {{
              props[name] = __SAFE_GET_ROW_ID__;
            }} else if (__CALLBACK_PROP_RE.test(name)) {{
              props[name] = __SAFE_NOOP__;
            }}
          }}

          if (includeAllKnown) {{
            for (var j = 0; j < __ARRAY_PROP_NAMES.length; j++) {{
              var k = __ARRAY_PROP_NAMES[j];
              if (!(k in props)) props[k] = makeRichMockArray(k);
            }}
            if (!("getRowId" in props)) props.getRowId = __SAFE_GET_ROW_ID__;
            if (!("getItemId" in props)) props.getItemId = __SAFE_GET_ROW_ID__;
            if (!("getKey" in props)) props.getKey = __SAFE_GET_ROW_ID__;
            if (!("keyExtractor" in props)) props.keyExtractor = __SAFE_GET_ROW_ID__;
            if (!("onDataChange" in props)) props.onDataChange = __SAFE_NOOP__;
            if (!("onChange" in props)) props.onChange = __SAFE_NOOP__;
          }}

          if (detected.indexOf("intensity") !== -1 && !("intensity" in props)) {{
            if (!/\bintensity\s*=\s*-?\d/.test(String(fallbackSource || ""))) {{
              props.intensity = "medium";
            }}
          }}

          if ((hasChildrenProp && !hasDataProp) || (forceChildren && hasChildrenProp)) {{
            props.children = makeSamplePreviewChildren();
          }}

          return props;
        }}
        class Boundary extends React.Component {{
          constructor(p) {{
            super(p);
            this.state = {{ err: null, retryStage: 0 }};
          }}
          static getDerivedStateFromError(err) {{
            return {{ err: err }};
          }}
          componentDidCatch(err) {{
            var msg = (err && err.message) || String(err);
            if (this.state.retryStage < 1 && __RECOVERABLE_PROP_ERR_RE.test(msg)) {{
              this.setState(function(prev) {{
                return {{ err: null, retryStage: prev.retryStage + 1 }};
              }});
              return;
            }}
            showErr(msg);
          }}
          render() {{
            if (this.state.err) {{
              return null;
            }}
            if (this.state.retryStage > 0 && this.props.fallbackTarget) {{
              var retryProps = buildSmartDefaultProps(this.props.fallbackTarget, this.props.fallbackSource, true);
              retryProps.key = "retry-" + this.state.retryStage;
              return React.createElement(this.props.fallbackTarget, retryProps);
            }}
            return this.props.children;
          }}
        }}

        var prep = prepareSource(__DATA__.code);
        if (!prep.entry) {{
          throw new Error("Could not find an exported React component in " + __DATA__.file_path);
        }}
        var transformed = Babel.transform(prep.code, {{
          filename: "component.tsx",
          presets: [["react", {{ runtime: "classic" }}], "typescript"],
        }}).code;
        transformed = rewriteImportMeta(transformed);
        transformed = rewriteDynamicImports(transformed);

        // Build non-colliding scope object for `with (__SHIMS__)`
        var shimScopeTarget = Object.create(null);
        var shimKeys = Object.keys(SHIMS);
        var importsImage = prep.importedIds.indexOf("Image") !== -1;
        for (var si = 0; si < shimKeys.length; si++) {{
          var sk = shimKeys[si];
          if (sk === "Image" && !importsImage) continue;
          shimScopeTarget[sk] = SHIMS[sk];
        }}
        var __gsapShim = (typeof window !== "undefined" && window.__RB_GSAP_SHIM__) || null;
        var __oglShim = (typeof window !== "undefined" && (window.__OGL__ || window.ogl)) || null;
        for (var ii = 0; ii < prep.importedIds.length; ii++) {{
          var idName = prep.importedIds[ii];
          if (idName === "React") continue;
          if (!(idName in shimScopeTarget)) {{
            if (__gsapShim) {{
              if (idName === "gsap" && __gsapShim.gsap) {{ shimScopeTarget[idName] = __gsapShim.gsap; continue; }}
              if (idName === "ScrollTrigger" && __gsapShim.ScrollTrigger) {{ shimScopeTarget[idName] = __gsapShim.ScrollTrigger; continue; }}
              if ((idName === "SplitText" || idName === "GSAPSplitText") && __gsapShim.SplitText) {{ shimScopeTarget[idName] = __gsapShim.SplitText; continue; }}
              if (idName === "useGSAP" && __gsapShim.useGSAP) {{ shimScopeTarget[idName] = __gsapShim.useGSAP; continue; }}
            }}
            if (__oglShim && Object.prototype.hasOwnProperty.call(__oglShim, idName)) {{
              if (idName === "Program" && __oglShim.Program && __oglShim.Program.prototype) {{
                if (typeof __oglShim.Program.prototype.setBlendFunc !== "function") {{
                  __oglShim.Program.prototype.setBlendFunc = function(src, dst, srcAlpha, dstAlpha) {{
                    this.blendFunc = {{ src: src, dst: dst, srcAlpha: srcAlpha, dstAlpha: dstAlpha }};
                    return this;
                  }};
                }}
                if (typeof __oglShim.Program.prototype.setBlendEquation !== "function") {{
                  __oglShim.Program.prototype.setBlendEquation = function(modeRGB, modeAlpha) {{
                    this.blendEquation = {{ modeRGB: modeRGB, modeAlpha: modeAlpha }};
                    return this;
                  }};
                }}
              }}
              shimScopeTarget[idName] = __oglShim[idName];
              continue;
            }}
            if (idName === "gsap" && typeof window !== "undefined" && window.gsap) {{
              shimScopeTarget[idName] = window.gsap;
              continue;
            }}
            shimScopeTarget[idName] = makeGenericStub(idName);
          }}
        }}
        var shimScopeProxy = new Proxy(shimScopeTarget, {{
          has: function(target, prop) {{
            if (prop === Symbol.unscopables) return false;
            return prop in target;
          }},
          get: function(target, prop) {{
            if (prop === Symbol.unscopables) return undefined;
            if (prop === Symbol.toPrimitive) return function(hint) {{ return hint === "number" ? 0 : ""; }};
            if (prop === "toString" || prop === "toJSON") return function() {{ return ""; }};
            if (prop === "valueOf") return function() {{ return 0; }};
            return target[prop];
          }},
        }});

        var factoryBody =
          "with (__SHIMS__) {{\\n" +
          transformed +
          "\\nreturn (typeof " + prep.entry + " !== 'undefined' ? " + prep.entry + " : null);\\n}}";
        var origCreateElement = React.createElement;
        var safeReact = Object.assign({{}}, React, {{
          createElement: function(type, props) {{
            if (props && typeof props.className === "string" && props.className.indexOf("-(") !== -1) {{
              props = Object.assign({{}}, props, {{ className: normalizeTwV4Classes(props.className) }});
            }}
            var args = [type, props];
            for (var i = 2; i < arguments.length; i++) args.push(arguments[i]);
            return origCreateElement.apply(React, args);
          }}
        }});
        var factory = new Function("React", "__SHIMS__", "__IMPORT_META__", factoryBody);
        var Comp = factory(safeReact, shimScopeProxy, __IMPORT_META__);
        if (!Comp) throw new Error("Component '" + prep.entry + "' resolved to null.");

        var initialProps = buildSmartDefaultProps(Comp, prep.code, false);

        function restartCssAnimations() {{
          try {{
            var root = document.getElementById("root");
            if (!root) return;
            var all = root.querySelectorAll("*");
            for (var i = 0; i < all.length; i++) {{
              var el = all[i];
              var cs = window.getComputedStyle(el);
              if (cs && cs.animationName && cs.animationName !== "none") {{
                var prevAnim = el.style.animation;
                el.style.animation = "none";
                void el.offsetWidth;
                el.style.animation = prevAnim || "";
              }}
            }}
          }} catch (_) {{}}
        }}

        function sweepStuckMotionOpacity() {{
          try {{
            var root = document.getElementById("root");
            if (!root) return;
            var els = root.querySelectorAll('[data-motion-el="1"]');
            for (var i = 0; i < els.length; i++) {{
              var el = els[i];
              if (el.dataset && el.dataset.motionHidden === "1") continue;
              if (el.getAttribute("aria-hidden") === "true" || el.hidden) continue;
              var cls = typeof el.className === "string" ? el.className : (el.getAttribute ? (el.getAttribute("class") || "") : "");
              if (/(group-hover|hover|peer-hover|focus):opacity-100/.test(cls)) continue;
              if (typeof el.getAnimations === "function") {{
                var running = el.getAnimations({{ subtree: false }}).some(function(a) {{ return a.playState === "running"; }});
                if (running) continue;
              }}
              var cs = window.getComputedStyle(el);
              if (cs && cs.opacity === "0") {{
                var r = el.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) {{
                  el.style.opacity = "1";
                }}
              }}
            }}
          }} catch (_) {{}}
        }}

        function ReplayHost() {{
          var st = React.useState(0);
          var replayKey = st[0];
          var setReplayKey = st[1];
          var lastReplayReasonRef = React.useRef("init");
          React.useEffect(function() {{
            var sweepT1 = window.setTimeout(sweepStuckMotionOpacity, 1100);
            var sweepT2 = window.setTimeout(sweepStuckMotionOpacity, 2200);
            return function() {{
              window.clearTimeout(sweepT1);
              window.clearTimeout(sweepT2);
            }};
          }}, [replayKey]);
          React.useEffect(function() {{
            if (replayKey === 0) return;
            var reason = lastReplayReasonRef.current;
            var rafId = null;
            var cssTimer = window.setTimeout(function() {{
              restartCssAnimations();
              try {{ window.dispatchEvent(new Event("resize")); }} catch (_) {{}}
            }}, 35);
            if (reason !== "visible") {{
              var notify = function() {{
                postParent({{ type: "preview-replayed", componentId: __COMP_ID__, replayKey: replayKey }});
              }};
              if (typeof window.requestAnimationFrame === "function") {{
                rafId = window.requestAnimationFrame(notify);
              }} else {{
                notify();
              }}
            }}
            return function() {{
              window.clearTimeout(cssTimer);
              if (rafId !== null && typeof window.cancelAnimationFrame === "function") {{
                window.cancelAnimationFrame(rafId);
              }}
            }};
          }}, [replayKey]);
          React.useEffect(function() {{
            __triggerReplay__ = function(reason) {{
              lastReplayReasonRef.current = reason || "replay";
              try {{ __STOP_ALL_MOTION__(); }} catch (_) {{}}
              try {{
                var root = document.getElementById("root");
                if (root && typeof root.getAnimations === "function") {{
                  root.getAnimations({{ subtree: true }}).forEach(function(a) {{
                    try {{ a.cancel(); }} catch (_) {{}}
                  }});
                }}
              }} catch (_) {{}}
              setReplayKey(function(prev) {{ return prev + 1; }});
            }};
            return function() {{ __triggerReplay__ = null; }};
          }}, []);
          return React.createElement(
            Boundary,
            {{ key: "b-" + replayKey, fallbackTarget: Comp, fallbackSource: prep.code }},
            React.createElement(Comp, Object.assign({{ key: "c-" + replayKey }}, initialProps))
          );
        }}

        var rootEl = document.getElementById("root");
        ReactDOM.createRoot(rootEl).render(React.createElement(ReplayHost));

        // Extended Round 14 watchdog: 250ms poll up to 10000ms, soft probe at 3500ms, final preview-empty only at 10000ms
        if (typeof window.requestAnimationFrame === "function") {{
          window.requestAnimationFrame(function() {{ if (!__readyPayload) probeDomAndReport(false); }});
        }}
        var __wdPolls = 0;
        var __wdTimer = window.setInterval(function() {{
          __wdPolls++;
          if (__readyPayload || __reportedError) {{
            window.clearInterval(__wdTimer);
            return;
          }}
          var ok = probeDomAndReport(false);
          if (ok || __wdPolls >= 40) {{
            window.clearInterval(__wdTimer);
            if (!ok && !__readyPayload && !__reportedError) {{
              probeDomAndReport(true);
            }}
          }}
        }}, 250);
        window.setTimeout(function() {{ if (!__readyPayload && !__reportedError) probeDomAndReport(false); }}, 3500);
      }} catch (e) {{
        showErr((e && e.message) || String(e));
      }}
    }})();
  </script>
</body>
</html>"""


def _safe_filename(name: str, file_path: str) -> str:
    ext = Path(file_path).suffix or ".tsx"
    if ext.lower() not in {".tsx", ".jsx", ".ts", ".js", ".glsl", ".vert", ".frag"}:
        ext = ".tsx"
    clean = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-") or "component"
    return clean if clean.lower().endswith(ext.lower()) else f"{clean}{ext}"


def _strip_directives(code: str) -> str:
    return re.sub(r'^\s*["\']use (?:client|server)["\'];?\s*\r?\n', "", code, flags=re.M)


_VITE_LOCK = threading.Lock()


def _parse_int(val: str | None, default: int = 0) -> int:
    try:
        return int(val) if val not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _materialize_vite_preview(obj: dict[str, Any]) -> dict[str, Any]:
    """Write TargetComponent.tsx + resolve same-repo sibling imports from repo_verify.db."""
    import sqlite3

    preview_dir = VITE_TARGET_FILE.parent
    siblings_dir = preview_dir / "siblings"
    preview_dir.mkdir(parents=True, exist_ok=True)
    if siblings_dir.exists():
        for old in siblings_dir.glob("*"):
            try:
                old.unlink()
            except Exception:
                pass
    siblings_dir.mkdir(parents=True, exist_ok=True)

    repo = str(obj.get("repo") or "")
    root_code = _strip_directives(str(obj.get("code") or ""))
    db_path = Path(r"E:\tmp\repo_verify.db")
    resolved_count = 0
    written_map: dict[str, str] = {}  # spec -> sib_name (basename inside siblings/)

    if repo and db_path.is_file():
        con = sqlite3.connect(str(db_path))
        try:
            imp_re = re.compile(r'((?:import|export)\s+[\s\S]*?\s+from\s+["\'])([^"\']+)(["\'])')

            def resolve_file(src_code: str, cur_rel: str, depth: int) -> str:
                nonlocal resolved_count
                if depth > 2 or resolved_count >= 12:
                    return src_code

                def repl(m: re.Match[str]) -> str:
                    nonlocal resolved_count
                    prefix, spec, suffix = m.group(1), m.group(2), m.group(3)
                    if not (spec.startswith("@/") or spec.startswith("./") or spec.startswith("../")):
                        return m.group(0)
                    if spec.startswith("@/components/ui/") or spec == "@/lib/utils":
                        return m.group(0)
                    base_name = spec.rstrip("/").split("/")[-1]
                    base_name = re.sub(r"\.(tsx|ts|jsx|js)$", "", base_name)
                    if not base_name or base_name == "index":
                        return m.group(0)
                    if spec in written_map:
                        sib_file = written_map[spec]
                        rel_existing = f"./siblings/{sib_file}" if cur_rel == "root" else f"./{sib_file}"
                        return f"{prefix}{rel_existing}{suffix}"
                    if resolved_count >= 12:
                        return m.group(0)

                    # Match exact file_path suffix first (O(1) per-repo query), fallback to name match
                    tail = re.sub(r"^@/", "", spec)
                    tail = re.sub(r"^\.+/", "", tail)
                    row = con.execute(
                        """
                        SELECT name, file_path, code FROM components
                        WHERE repo = ? AND (
                            file_path LIKE ? OR file_path LIKE ? OR file_path LIKE ? OR name = ?
                        )
                        ORDER BY CASE WHEN file_path LIKE ? THEN 0 ELSE 1 END, LENGTH(code) DESC
                        LIMIT 1
                        """,
                        (repo, f"%{tail}.tsx", f"%{tail}.ts", f"%{tail}/index.tsx", base_name, f"%{tail}.tsx"),
                    ).fetchone()
                    if not row or not row[2]:
                        return m.group(0)

                    resolved_count += 1
                    sib_name = f"sib_{resolved_count}_{re.sub(r'[^A-Za-z0-9_]', '_', base_name)}.tsx"
                    rel_from_cur = f"./siblings/{sib_name}" if cur_rel == "root" else f"./{sib_name}"
                    written_map[spec] = sib_name
                    sib_code = _strip_directives(str(row[2]))
                    sib_code = resolve_file(sib_code, "sib", depth + 1)
                    (siblings_dir / sib_name).write_text(sib_code, encoding="utf-8")
                    return f"{prefix}{rel_from_cur}{suffix}"

                return imp_re.sub(repl, src_code)

            root_code = resolve_file(root_code, "root", 0)
        finally:
            con.close()

    VITE_TARGET_FILE.write_text(root_code, encoding="utf-8")
    return {"siblings_resolved": resolved_count}


class ViewerHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            html_bytes = (VIEWER_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store, must-revalidate")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)
            return

        if parsed.path.startswith("/assets/"):
            fname = Path(parsed.path.split("/assets/", 1)[1]).name
            asset_path = VIEWER_DIR / fname
            ext = asset_path.suffix.lower()
            mime_map = {
                ".svg": "image/svg+xml",
                ".png": "image/png",
                ".webp": "image/webp",
                ".jpg": "image/jpeg",
                ".ico": "image/x-icon",
            }
            if ext not in mime_map or not asset_path.is_file():
                self._send_json({"error": "Asset not found"}, status=404)
                return
            raw = asset_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime_map[ext])
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if parsed.path == "/api/manifest":
            CATALOG.reload_if_changed()
            self._send_json({
                **CATALOG.manifest,
                "categories": CATALOG.fine_categories,
                "category_groups": CATEGORY_GROUPS,
                "qa_verified_count": len(CATALOG.qa_pass_ids),
            })
            return

        if parsed.path == "/api/components":
            qs = parse_qs(parsed.query)
            res = CATALOG.search(
                q=(qs.get("q") or [""])[0],
                category=(qs.get("category") or [""])[0],
                tag=(qs.get("tag") or [""])[0],
                tier=(qs.get("tier") or [""])[0],
                sort=(qs.get("sort") or ["best"])[0],
                min_stars=max(0, _parse_int((qs.get("min_stars") or ["0"])[0], 0)),
                only_cli=(qs.get("only_cli") or ["0"])[0] == "1",
                standalone_only=(qs.get("standalone") or ["0"])[0] == "1",
                verified_only=(qs.get("verified") or ["0"])[0] == "1",
                diverse=(qs.get("diverse") or ["1"])[0] == "1",
                offset=max(0, _parse_int((qs.get("offset") or ["0"])[0], 0)),
                limit=min(120, max(1, _parse_int((qs.get("limit") or ["48"])[0], 48))),
            )
            self._send_json(res)
            return

        if parsed.path.startswith("/preview/"):
            qs = parse_qs(parsed.query)
            thumb = (qs.get("thumb") or ["0"])[0] == "1"
            comp_id = unquote(parsed.path.split("/preview/", 1)[1].strip("/"))
            obj = CATALOG.get_full_component(comp_id)
            if obj is None:
                self._send_json({"error": "Component not found"}, status=404)
                return
            theme = "light" if (qs.get("theme") or ["dark"])[0].strip().lower() == "light" else "dark"
            html_bytes = _build_preview_html(obj, thumb=thumb, theme=theme).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.send_header("X-Viewer-Build", "r18-svg-tw4-v3")
            self.end_headers()
            self.wfile.write(html_bytes)
            return

        if parsed.path.startswith("/api/component/"):
            comp_id = unquote(parsed.path.split("/api/component/", 1)[1].strip("/"))
            obj = CATALOG.get_full_component(comp_id)
            if obj is None:
                self._send_json({"error": "Component not found"}, status=404)
                return
            self._send_json(obj)
            return

        self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path not in ("/api/install", "/api/vite-preview"):
            self._send_json({"error": "Not found"}, status=404)
            return
        length = _parse_int(self.headers.get("Content-Length"), 0)
        if length <= 0 or length > 2_000_000:
            self._send_json({"error": "Invalid Content-Length"}, status=400)
            return
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            self._send_json({"error": "Invalid JSON body"}, status=400)
            return
        if not isinstance(data, dict):
            self._send_json({"error": "JSON body must be an object"}, status=400)
            return
        comp_id = str(data.get("id") or "").strip()
        if not comp_id:
            self._send_json({"error": "Provide id"}, status=400)
            return
        obj = CATALOG.get_full_component(comp_id)
        if obj is None:
            self._send_json({"error": "Component not found"}, status=404)
            return

        if parsed.path == "/api/vite-preview":
            with _VITE_LOCK:
                meta = _materialize_vite_preview(obj)
            self._send_json(
                {
                    "ok": True,
                    "id": comp_id,
                    "name": obj.get("name"),
                    "url": f"{VITE_PREVIEW_URL}/?id={comp_id}&t={int(time.time() * 1000)}",
                    "target_file": str(VITE_TARGET_FILE),
                    **meta,
                }
            )
            return

        target_dir_raw = str(data.get("target_dir") or "").strip()
        if not target_dir_raw:
            self._send_json({"error": "Provide id and target_dir"}, status=400)
            return
        target_dir = Path(target_dir_raw).expanduser().resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        dest = target_dir / _safe_filename(str(obj.get("name", "component")), str(obj.get("file_path", "")))
        dest.write_text(str(obj.get("code", "")), encoding="utf-8")
        self._send_json(
            {
                "ok": True,
                "saved_to": str(dest),
                "cli_install_cmd": obj.get("cli_install_cmd"),
                "npm_deps": obj.get("npm_deps", []),
                "registry_deps": obj.get("registry_deps", []),
            }
        )

    def log_message(self, fmt: str, *args: Any) -> None:
        return


def main() -> int:
    server = ThreadingHTTPServer((HOST, PORT), ViewerHandler)
    print(f"Asset Component Viewer running at http://{HOST}:{PORT}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
