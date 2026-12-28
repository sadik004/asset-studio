"""Zero-token Web Gemini -> Disk code bridge.

Invokes gemini_cdp.py, writes Web Gemini's raw reply straight to a file
(never printing source code to stdout), extracts `# === FILE: <name> ===`
fenced code blocks verbatim into the target directory, runs py_compile on
saved .py files, and prints only a compact 1-line status per file.
"""

from __future__ import annotations

import argparse
import json
import py_compile
import re
import subprocess
import sys
from pathlib import Path

BRIDGE_SCRIPT = Path(__file__).resolve().parent / "gemini_cdp.py"
DEFAULT_OUT_DIR = Path(r"G:\My Drive\VFX-Studio\colab_workers")
DEFAULT_REPLY_DIR = Path(__file__).resolve().parent / ".gemini_replies"

FILE_MARKER_RE = re.compile(
    r"(?:^|\n)[ \t]*(?:#|//|<!--)[ \t]*===[ \t]*FILE:[ \t]*([^\r\n=]+?)[ \t]*===[ \t]*(?:-->)?[ \t]*\r?\n",
    re.MULTILINE,
)
FENCE_RE = re.compile(
    r"```(?:[a-z0-9_+-]+)?[ \t]*\r?\n(.*?)```",
    re.DOTALL | re.IGNORECASE,
)


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def _extract_marked_files(text: str, fallback_name: str | None) -> list[tuple[str, str]]:
    """Extract (filename, code) pairs without printing any source code."""
    extracted: list[tuple[str, str]] = []

    # 1. Try fenced blocks first (most reliable when markdown fences are present).
    for match in FENCE_RE.finditer(text):
        block = match.group(1)
        marker = FILE_MARKER_RE.search(block)
        if marker:
            name = Path(marker.group(1).strip()).name
            code = block[marker.end() :].lstrip("\r\n").rstrip() + "\n"
            extracted.append((name, code))

    if extracted:
        return extracted

    # 2. Fallback: gemini_cdp.py strips markdown fences via DOM innerText, so scan markers directly.
    markers = list(FILE_MARKER_RE.finditer(text))
    for idx, marker in enumerate(markers):
        name = Path(marker.group(1).strip()).name
        start = marker.end()
        end = markers[idx + 1].start() if idx + 1 < len(markers) else len(text)
        chunk = text[start:end]

        # Trim trailing Gemini prose/command footer after common entrypoints.
        footer_match = re.search(
            r"\n(?:1-Line Colab|Bash\s*\n|PowerShell\s*\n|!python3|```)",
            chunk,
        )
        if footer_match:
            chunk = chunk[: footer_match.start()]

        code = chunk.lstrip("\r\n").rstrip() + "\n"
        extracted.append((name, code))

    if extracted:
        return extracted

    # 3. Last resort: explicit --filename with the largest fenced block.
    if fallback_name:
        blocks = [m.group(1) for m in FENCE_RE.finditer(text)]
        if blocks:
            best = max(blocks, key=len).rstrip() + "\n"
            return [(Path(fallback_name).name, best)]

    return []


def _compile_if_python(path: Path) -> str:
    if path.suffix.lower() != ".py":
        return "SKIP"
    try:
        py_compile.compile(str(path), doraise=True)
        return "OK"
    except py_compile.PyCompileError as exc:
        return f"FAIL:{exc.msg}"


def _extract_run_hint(text: str) -> str | None:
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("!python3 ") or s.startswith("python3 "):
            return s[:260]
    return None


def main() -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Send a prompt to Web Gemini and save generated code directly to disk (0-token stdout)."
    )
    parser.add_argument("--prompt", type=str, default="", help="Prompt text for Web Gemini.")
    parser.add_argument("--prompt-file", type=Path, default=None, help="UTF-8 prompt file.")
    parser.add_argument("--from-reply", type=Path, default=None, help="Parse an existing reply file instead of calling CDP.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Directory to write extracted code files.")
    parser.add_argument("--mirror-dir", type=Path, default=None, help="Optional secondary directory (e.g. Google Drive) to mirror saved files.")
    parser.add_argument("--filename", type=str, default=None, help="Fallback filename if no FILE marker is present.")
    parser.add_argument("--cdp-url", type=str, default="http://127.0.0.1:9224", help="Chrome CDP URL.")
    parser.add_argument("--timeout-ms", type=int, default=180_000, help="Response timeout in ms.")
    parser.add_argument("--reply-file", type=Path, default=None, help="Where to save raw Web Gemini reply.")
    parser.add_argument("--json", action="store_true", help="Emit compact JSON summary.")
    args = parser.parse_args()

    if args.from_reply is not None:
        reply_path = args.from_reply
        if not reply_path.is_file():
            print(f"ERROR: reply file not found: {reply_path}")
            return 1
        raw_text = reply_path.read_text(encoding="utf-8", errors="replace")
    else:
        if not args.prompt and args.prompt_file is None:
            print("ERROR: provide --prompt, --prompt-file, or --from-reply.")
            return 2
        DEFAULT_REPLY_DIR.mkdir(parents=True, exist_ok=True)
        reply_path = args.reply_file or (DEFAULT_REPLY_DIR / "last_reply.txt")
        reply_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            sys.executable,
            str(BRIDGE_SCRIPT),
            "--cdp-url",
            args.cdp_url,
            "--timeout-ms",
            str(args.timeout_ms),
        ]
        if args.prompt_file is not None:
            cmd.extend(["--prompt-file", str(args.prompt_file)])
        else:
            cmd.extend(["--prompt", args.prompt])

        with reply_path.open("w", encoding="utf-8") as fh:
            proc = subprocess.run(cmd, stdout=fh, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")

        if proc.returncode != 0:
            err = (proc.stderr or "").strip().splitlines()
            short_err = err[-1][:240] if err else f"exit={proc.returncode}"
            print(f"ERROR: gemini_cdp failed ({short_err}) | reply={reply_path}")
            return proc.returncode

        raw_text = reply_path.read_text(encoding="utf-8", errors="replace")

    files = _extract_marked_files(raw_text, args.filename)
    if not files:
        print(f"NO_CODE_BLOCK_FOUND | reply_bytes={len(raw_text)} | reply={reply_path}")
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.mirror_dir is not None:
        args.mirror_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, object]] = []
    any_fail = False
    for name, code in files:
        dest = args.out_dir / name
        dest.write_text(code, encoding="utf-8")
        mirrored = None
        if args.mirror_dir is not None:
            mirror_dest = args.mirror_dir / name
            mirror_dest.write_text(code, encoding="utf-8")
            mirrored = str(mirror_dest)
        compile_status = _compile_if_python(dest)
        if compile_status.startswith("FAIL"):
            any_fail = True
        results.append(
            {
                "file": str(dest),
                "mirror": mirrored,
                "lines": len(code.splitlines()),
                "bytes": len(code.encode("utf-8")),
                "py_compile": compile_status,
            }
        )

    run_hint = _extract_run_hint(raw_text)
    if args.json:
        print(json.dumps({"status": "ERROR" if any_fail else "OK", "files": results, "run_hint": run_hint}, ensure_ascii=False))
    else:
        for item in results:
            mirror_tag = f" | mirror={item['mirror']}" if item.get("mirror") else ""
            print(
                f"SAVED: {item['file']}{mirror_tag} | lines={item['lines']} | bytes={item['bytes']} | py_compile={item['py_compile']}"
            )
        if run_hint:
            print(f"RUN_HINT: {run_hint}")

    return 1 if any_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
