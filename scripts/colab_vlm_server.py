"""Production Qwen2.5-VL UX & Thumbnail Auditor Server for Google Colab Pro (NVIDIA L4 24GB).

Runs FastAPI + Uvicorn on 127.0.0.1:8000 and exposes a public HTTPS endpoint via
`cloudflared tunnel --url http://127.0.0.1:8000` (zero `drive.mount()` required).

Endpoints:
  - GET  /healthz
  - POST /v1/ux-evaluate
  - POST /v1/batch-score-thumbs
"""

from __future__ import annotations

import asyncio
import atexit
import base64
from collections import deque
import gc
import importlib
import importlib.util
import io
import json
import logging
import math
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Literal, Optional, Protocol, Sequence, Tuple, Union
import urllib.error
import urllib.request

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("colab_vlm_server")


def _is_env_true(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


# ---------------------------------------------------------------------------
# 1. Dependency Auto-Installer (skips already-installed packages)
# ---------------------------------------------------------------------------
REQUIRED_PACKAGES: Tuple[Tuple[str, str], ...] = (
    ("transformers", "transformers"),
    ("qwen-vl-utils", "qwen_vl_utils"),
    ("accelerate", "accelerate"),
    ("bitsandbytes", "bitsandbytes"),
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("pillow", "PIL"),
    ("pydantic", "pydantic"),
)


def ensure_dependencies(packages: Sequence[Tuple[str, str]] = REQUIRED_PACKAGES) -> List[str]:
    """Install only missing packages via pip using the active Python interpreter."""
    if _is_env_true("VLM_SKIP_PIP"):
        return []
    missing_pip_names = [
        pip_name
        for pip_name, import_name in packages
        if importlib.util.find_spec(import_name) is None
    ]
    if missing_pip_names:
        logger.info("Installing missing packages: %s", ", ".join(missing_pip_names))
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "-q", *missing_pip_names]
        )
        importlib.invalidate_caches()
    return missing_pip_names


if __name__ == "__main__":
    ensure_dependencies()

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

SeverityLevel = Literal["P0", "P1", "P2"]

MODEL_7B = "Qwen/Qwen2.5-VL-7B-Instruct"
MODEL_3B = "Qwen/Qwen2.5-VL-3B-Instruct"
VRAM_7B_THRESHOLD_GB = 18.0
DEFAULT_MIN_PIXELS = 256 * 28 * 28  # 200,704 px
DEFAULT_MAX_PIXELS = 768 * 28 * 28  # 602,112 px

CLOUDFLARED_URL = (
    "https://github.com/cloudflare/cloudflared/releases/latest/download/"
    "cloudflared-linux-amd64"
)
DEFAULT_CLOUDFLARED_PATH = Path("/tmp/cloudflared")
TRYCLOUDFLARE_RE = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")
ELF_MAGIC = b"\x7fELF"


# ---------------------------------------------------------------------------
# 2. Pydantic v2 DTOs (Exact API Contract)
# ---------------------------------------------------------------------------
class HealthzResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: str = Field(..., description="Server status, e.g. 'ok' or 'degraded'")
    model: str = Field(..., description="Loaded model identifier")
    gpu: str = Field(..., description="GPU device name or 'cpu'")
    vram_used_gb: float = Field(..., ge=0.0)
    vram_total_gb: float = Field(..., ge=0.0)


class UxFriction(BaseModel):
    model_config = ConfigDict(extra="ignore")

    severity: SeverityLevel
    area: str
    issue: str
    suggested_fix: str


class UxEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    route: str = Field(..., min_length=1)
    step_name: str = Field(..., min_length=1)
    goal: str = Field(..., min_length=1)
    dom_summary: str = Field(default="")
    metrics: Dict[str, Any] = Field(default_factory=dict)
    screenshot_b64: str = Field(..., min_length=1)

    @field_validator("screenshot_b64", mode="before")
    @classmethod
    def _strip_screenshot_b64(cls, v: Any) -> str:
        if not isinstance(v, str) or not v.strip():
            raise ValueError("screenshot_b64 must be a non-empty base64 string")
        return v.strip()


class UxEvaluateResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ux_score_10: float = Field(..., ge=0.0, le=10.0)
    visual_clarity_10: float = Field(..., ge=0.0, le=10.0)
    interactivity_10: float = Field(..., ge=0.0, le=10.0)
    is_blank_or_broken: bool
    summary: str
    frictions: List[UxFriction] = Field(default_factory=list)


class ThumbItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    title: str = Field(default="")
    category: str = Field(default="")
    image_b64: str = Field(..., min_length=1)

    @field_validator("image_b64", mode="before")
    @classmethod
    def _strip_image_b64(cls, v: Any) -> str:
        if not isinstance(v, str) or not v.strip():
            raise ValueError("image_b64 must be a non-empty base64 string")
        return v.strip()


class BatchScoreThumbsRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    items: List[ThumbItem] = Field(..., min_length=1, max_length=6)


class ThumbScoreResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    visual_score_10: float = Field(..., ge=0.0, le=10.0)
    is_blank_or_dark: bool
    defect_note: str


class BatchScoreThumbsResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    results: List[ThumbScoreResult] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 3. Strict Deterministic Qwen2.5-VL Prompts
# ---------------------------------------------------------------------------
UX_EVAL_SYSTEM_PROMPT = (
    "You are a strict UX and visual QA evaluator for web applications. "
    "Analyze the provided screenshot alongside the route metadata, DOM summary, and runtime metrics. "
    "Output EXACTLY ONE valid JSON object and nothing else. "
    "Do NOT wrap output in markdown fences. Do NOT include prose, apologies, explanations, or trailing text. "
    "Use double quotes for all keys and string values. Do NOT use trailing commas. "
    "Output schema (all keys required):\n"
    "{\n"
    '  "ux_score_10": <float 0.0-10.0>,\n'
    '  "visual_clarity_10": <float 0.0-10.0>,\n'
    '  "interactivity_10": <float 0.0-10.0>,\n'
    '  "is_blank_or_broken": <boolean>,\n'
    '  "summary": "<single concise sentence>",\n'
    '  "frictions": [\n'
    "    {\n"
    '      "severity": "P0" | "P1" | "P2",\n'
    '      "area": "<UI area or component>",\n'
    '      "issue": "<concrete observed defect>",\n'
    '      "suggested_fix": "<actionable fix>"\n'
    "    }\n"
    "  ]\n"
    "}\n"
    "Severity rubric:\n"
    "- P0: Blank screen, crash, error boundary, blocked primary CTA, or unusable layout.\n"
    "- P1: Major visual overlap, unreadable contrast, clipped text, broken image, or confusing hierarchy.\n"
    "- P2: Minor spacing, alignment, polish, or copy refinement."
)


def build_ux_evaluate_user_prompt(req: UxEvaluateRequest) -> str:
    metrics_json = json.dumps(req.metrics, ensure_ascii=False, separators=(",", ":"))
    dom_clipped = (req.dom_summary or "").strip()[:3000]
    return (
        f"ROUTE: {req.route}\n"
        f"STEP: {req.step_name}\n"
        f"GOAL: {req.goal}\n"
        f"METRICS: {metrics_json}\n"
        f"DOM_SUMMARY:\n{dom_clipped}\n\n"
        "Evaluate the screenshot against GOAL. Return ONLY the single JSON object matching the schema."
    )


BATCH_THUMBS_SYSTEM_PROMPT = (
    "You are a strict visual QA scorer for UI component thumbnail images. "
    "You will receive 1 to 6 images in order, each paired with its id, title, and category. "
    "Score EVERY image strictly in the same order and preserve each exact id string. "
    "Output EXACTLY ONE valid JSON object and nothing else. "
    "Do NOT wrap output in markdown fences. Do NOT include prose, notes, or trailing text. "
    "Use double quotes for all keys and string values. Do NOT use trailing commas. "
    "Output schema (all keys required):\n"
    "{\n"
    '  "results": [\n'
    "    {\n"
    '      "id": "<exact input id>",\n'
    '      "visual_score_10": <float 0.0-10.0>,\n'
    '      "is_blank_or_dark": <boolean>,\n'
    '      "defect_note": "<concise defect note, or empty string if none>"\n'
    "    }\n"
    "  ]\n"
    "}\n"
    "Scoring rubric:\n"
    "- 0.0-2.0: Blank, solid color, near-black, broken placeholder, error text, or completely corrupted.\n"
    "- 2.1-5.0: Severely dark, blurry, cropped, overlapping, or unreadable.\n"
    "- 5.1-7.9: Usable with noticeable framing, contrast, or polish defects.\n"
    "- 8.0-10.0: Crisp, legible, well-composed, and free of visual defects.\n"
    "Set is_blank_or_dark=true if the image is mostly blank, solid-color, pitch-black, or underexposed."
)


def build_batch_thumbs_user_prompt(items: Sequence[ThumbItem]) -> str:
    manifest = [
        {
            "index": idx,
            "id": item.id,
            "title": item.title,
            "category": item.category,
        }
        for idx, item in enumerate(items)
    ]
    manifest_json = json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
    return (
        f"IMAGES_COUNT: {len(items)}\n"
        f"IMAGES_MANIFEST: {manifest_json}\n\n"
        "Inspect each attached image in order (matching index/id). "
        "Return ONLY the single JSON object with a 'results' array containing one entry per input id."
    )


# ---------------------------------------------------------------------------
# 4. Battle-Hardened JSON Extraction & Normalizers
# ---------------------------------------------------------------------------
_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*([\s\S]*?)```")
_SMART_QUOTES_TRANS = str.maketrans(
    {
        "\u201c": '"',
        "\u201d": '"',
        "\u2018": "'",
        "\u2019": "'",
    }
)
_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
_P0_TOKENS = {"p0", "blocker", "critical", "fatal", "severe", "crash", "sev0"}
_P1_TOKENS = {"p1", "high", "major", "serious", "important", "sev1"}
_P2_TOKENS = {"p2", "medium", "med", "low", "minor", "trivial", "nit", "info", "sev2", "p3"}


def _strip_trailing_commas_outside_strings(text: str) -> str:
    out: List[str] = []
    in_string = False
    escaped = False
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _escape_raw_newlines_in_strings(text: str) -> str:
    out: List[str] = []
    in_string = False
    escaped = False
    for ch in text:
        if in_string:
            if escaped:
                out.append(ch)
                escaped = False
            elif ch == "\\":
                out.append(ch)
                escaped = True
            elif ch == '"':
                out.append(ch)
                in_string = False
            elif ch == "\n":
                out.append("\\n")
            elif ch == "\r":
                out.append("\\r")
            elif ch == "\t":
                out.append("\\t")
            else:
                out.append(ch)
        else:
            if ch == '"':
                in_string = True
            out.append(ch)
    return "".join(out)


def _find_balanced_candidate(text: str, start: int) -> Tuple[str, bool]:
    stack: List[str] = []
    in_string = False
    escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            stack.append("}")
        elif ch == "[":
            stack.append("]")
        elif ch in "}]":
            if stack and stack[-1] == ch:
                stack.pop()
                if not stack:
                    return text[start : i + 1], True
            else:
                return text[start : i + 1], False
    return text[start:], False


def _repair_truncated_json(text: str) -> str:
    s = text.strip()
    if not s:
        return s
    stack: List[str] = []
    in_string = False
    escaped = False
    for ch in s:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            stack.append("}")
        elif ch == "[":
            stack.append("]")
        elif ch in "}]":
            if stack and stack[-1] == ch:
                stack.pop()
    if in_string:
        if escaped:
            s = s[:-1]
        s += '"'
    s = s.rstrip()
    s = re.sub(r",\s*$", "", s)
    if re.search(r":\s*$", s):
        s += "null"
    elif re.search(r'(?:^|[{,])\s*"[^"]*"\s*$', s):
        s = re.sub(r'([,{])\s*"[^"]*"\s*$', r"\1", s)
    s = _strip_trailing_commas_outside_strings(s)
    if stack:
        s += "".join(reversed(stack))
    return s


def _try_parse_json(candidate: str) -> Optional[Union[Dict[str, Any], List[Any]]]:
    variants = [candidate]
    cleaned = _strip_trailing_commas_outside_strings(
        _escape_raw_newlines_in_strings(candidate)
    )
    if cleaned != candidate:
        variants.append(cleaned)
    repaired = _repair_truncated_json(cleaned)
    if repaired not in variants:
        variants.append(repaired)
    for variant in variants:
        try:
            parsed = json.loads(variant)
            if isinstance(parsed, (dict, list)):
                return parsed
        except (ValueError, TypeError):
            continue
    return None


def extract_json_safely(raw_text: str) -> Optional[Union[Dict[str, Any], List[Any]]]:
    """Extract and repair the first valid JSON object/array from raw VLM output."""
    try:
        if not isinstance(raw_text, str):
            return None
        text = raw_text.strip().lstrip("\ufeff").translate(_SMART_QUOTES_TRANS)
        if not text:
            return None
        direct = _try_parse_json(text)
        if direct is not None:
            return direct
        sources: List[str] = [m.group(1).strip() for m in _FENCE_RE.finditer(text)]
        sources.append(text)
        if "```" in text:
            after_fence = re.sub(r"^[\s\S]*?```(?:json|JSON)?\s*", "", text, count=1)
            if after_fence and after_fence != text:
                sources.append(after_fence.strip())
        for src in sources:
            if not src:
                continue
            parsed = _try_parse_json(src)
            if parsed is not None:
                return parsed
            for idx, ch in enumerate(src):
                if ch not in "{[":
                    continue
                candidate, _ = _find_balanced_candidate(src, idx)
                parsed = _try_parse_json(candidate)
                if parsed is not None:
                    return parsed
        return None
    except Exception:
        return None


def clamp_score_10(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return float(default)
    num: Optional[float] = None
    if isinstance(value, (int, float)):
        num = float(value)
    elif isinstance(value, str):
        match = _NUM_RE.search(value.strip())
        if match:
            try:
                num = float(match.group(0))
            except ValueError:
                num = None
    if num is None or math.isnan(num) or math.isinf(num):
        num = float(default)
    return round(max(0.0, min(10.0, num)), 2)


def coerce_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if math.isnan(value):
            return default
        return bool(value)
    if isinstance(value, str):
        norm = value.strip().lower()
        if norm in {"true", "1", "yes", "y"}:
            return True
        if norm in {"false", "0", "no", "n"}:
            return False
    return default


def coerce_severity(value: Any, default: SeverityLevel = "P2") -> SeverityLevel:
    if not isinstance(value, str):
        return default
    norm = re.sub(r"[^a-z0-9]", "", value.strip().lower())
    if norm in _P0_TOKENS or norm.startswith("p0"):
        return "P0"
    if norm in _P1_TOKENS or norm.startswith("p1"):
        return "P1"
    if norm in _P2_TOKENS or norm.startswith("p2"):
        return "P2"
    return default


def _clean_str(value: Any, default: str = "", max_len: int = 1000) -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text[:max_len] if text else default


def normalize_ux_evaluate(
    raw_text: str,
    *,
    default_summary: str = "Fallback: VLM returned unparseable output.",
) -> UxEvaluateResponse:
    parsed = extract_json_safely(raw_text)
    if not isinstance(parsed, dict):
        return UxEvaluateResponse(
            ux_score_10=0.0,
            visual_clarity_10=0.0,
            interactivity_10=0.0,
            is_blank_or_broken=False,
            summary=default_summary,
            frictions=[
                UxFriction(
                    severity="P1",
                    area="vlm_parser",
                    issue="VLM output could not be parsed as a JSON object.",
                    suggested_fix="Retry inference or inspect raw VLM response.",
                )
            ],
        )

    raw_frictions = parsed.get("frictions")
    frictions: List[UxFriction] = []
    if isinstance(raw_frictions, list):
        for entry in raw_frictions[:20]:
            if not isinstance(entry, dict):
                continue
            issue = _clean_str(entry.get("issue"))
            if not issue:
                continue
            frictions.append(
                UxFriction(
                    severity=coerce_severity(entry.get("severity")),
                    area=_clean_str(entry.get("area"), default="general", max_len=120),
                    issue=issue,
                    suggested_fix=_clean_str(
                        entry.get("suggested_fix"),
                        default="Review and refine UI.",
                        max_len=500,
                    ),
                )
            )

    return UxEvaluateResponse(
        ux_score_10=clamp_score_10(parsed.get("ux_score_10"), default=0.0),
        visual_clarity_10=clamp_score_10(parsed.get("visual_clarity_10"), default=0.0),
        interactivity_10=clamp_score_10(parsed.get("interactivity_10"), default=0.0),
        is_blank_or_broken=coerce_bool(parsed.get("is_blank_or_broken"), default=False),
        summary=_clean_str(parsed.get("summary"), default="No summary provided.", max_len=600),
        frictions=frictions,
    )


def normalize_batch_score_thumbs(
    raw_text: str,
    items: Sequence[ThumbItem],
) -> BatchScoreThumbsResponse:
    parsed = extract_json_safely(raw_text)
    raw_list: List[Any] = []
    if isinstance(parsed, dict) and isinstance(parsed.get("results"), list):
        raw_list = parsed["results"]
    elif isinstance(parsed, list):
        raw_list = parsed

    by_id: Dict[str, Dict[str, Any]] = {}
    for entry in raw_list:
        if isinstance(entry, dict) and entry.get("id") is not None:
            by_id[str(entry["id"]).strip()] = entry

    results: List[ThumbScoreResult] = []
    for idx, item in enumerate(items):
        entry = by_id.get(item.id)
        if entry is None and idx < len(raw_list) and isinstance(raw_list[idx], dict):
            entry = raw_list[idx]
        if entry is None:
            results.append(
                ThumbScoreResult(
                    id=item.id,
                    visual_score_10=0.0,
                    is_blank_or_dark=False,
                    defect_note="Fallback: missing or unparseable VLM score.",
                )
            )
            continue
        results.append(
            ThumbScoreResult(
                id=item.id,
                visual_score_10=clamp_score_10(entry.get("visual_score_10"), default=0.0),
                is_blank_or_dark=coerce_bool(entry.get("is_blank_or_dark"), default=False),
                defect_note=_clean_str(entry.get("defect_note"), default="", max_len=400),
            )
        )
    return BatchScoreThumbsResponse(results=results)


# ---------------------------------------------------------------------------
# 5. GPU / VRAM-Hardened Qwen2.5-VL Manager
# ---------------------------------------------------------------------------
class VLMRunner(Protocol):
    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        images_b64: List[str],
        max_new_tokens: int = 512,
    ) -> str: ...


HealthProvider = Callable[[], HealthzResponse]


def _decode_b64_to_pil(image_b64: str) -> Any:
    from PIL import Image

    raw = image_b64.strip()
    if raw.startswith("data:image/") and "," in raw:
        raw = raw.split(",", 1)[1]
    data = base64.b64decode(raw)
    with Image.open(io.BytesIO(data)) as pil_img:
        return pil_img.convert("RGB")


class QwenVLMManager:
    """Thread-safe, VRAM-hardened Qwen2.5-VL engine for Colab Pro NVIDIA L4 (24GB)."""

    def __init__(
        self,
        model_id: Optional[str] = None,
        min_pixels: int = DEFAULT_MIN_PIXELS,
        max_pixels: int = DEFAULT_MAX_PIXELS,
        force_4bit: Optional[bool] = None,
        attn_implementation: str = "sdpa",
        cache_clear_every: int = 12,
        vram_clear_threshold: float = 0.88,
    ) -> None:
        import torch
        from qwen_vl_utils import process_vision_info
        from transformers import (
            AutoProcessor,
            BitsAndBytesConfig,
            Qwen2_5_VLForConditionalGeneration,
        )

        self._torch = torch
        self._process_vision_info = process_vision_info
        self._AutoProcessor = AutoProcessor
        self._BitsAndBytesConfig = BitsAndBytesConfig
        self._ModelCls = Qwen2_5_VLForConditionalGeneration

        self._lock = threading.Lock()
        self.min_pixels = min_pixels
        self.max_pixels = max_pixels
        self.force_4bit = _is_env_true("VLM_FORCE_4BIT") if force_4bit is None else force_4bit
        self.attn_implementation = attn_implementation
        self.cache_clear_every = max(1, cache_clear_every)
        self.vram_clear_threshold = vram_clear_threshold

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.gpu_name = "cpu"
        self.total_vram_gb = 0.0
        if self.device == "cuda":
            props = torch.cuda.get_device_properties(0)
            self.gpu_name = props.name
            self.total_vram_gb = props.total_memory / (1024 ** 3)
            torch.backends.cuda.matmul.allow_tf32 = True
            torch.backends.cudnn.allow_tf32 = True
            torch.backends.cudnn.benchmark = True

        self.model_id = self._select_model_id(model_id)
        self.quantization = "unloaded"
        self.inference_calls = 0
        self.model: Any = None
        self.processor: Any = None
        self._load_model_and_processor()

    def _select_model_id(self, explicit_model_id: Optional[str]) -> str:
        if explicit_model_id:
            return explicit_model_id
        env_override = os.getenv("VLM_MODEL_ID", "").strip()
        if env_override:
            return env_override
        if self.device == "cuda" and self.total_vram_gb >= VRAM_7B_THRESHOLD_GB:
            return MODEL_7B
        return MODEL_3B

    def _preferred_dtype(self) -> Any:
        torch = self._torch
        if self.device != "cuda":
            return torch.float32
        return torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16

    def _is_oom(self, exc: BaseException) -> bool:
        torch = self._torch
        if hasattr(torch.cuda, "OutOfMemoryError") and isinstance(exc, torch.cuda.OutOfMemoryError):
            return True
        msg = str(exc).lower()
        return "out of memory" in msg or "cudaerrormemoryallocation" in msg

    def _clear_cuda(self) -> None:
        gc.collect()
        if self._torch.cuda.is_available():
            self._torch.cuda.empty_cache()
            self._torch.cuda.ipc_collect()

    def _build_4bit_config(self) -> Any:
        return self._BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=self._preferred_dtype(),
            bnb_4bit_use_double_quant=True,
        )

    def _load_variant(self, use_4bit: bool) -> Any:
        kwargs: Dict[str, Any] = {"low_cpu_mem_usage": True}
        if self.device == "cuda":
            kwargs["device_map"] = {"": 0}
            kwargs["attn_implementation"] = self.attn_implementation
            if use_4bit:
                kwargs["quantization_config"] = self._build_4bit_config()
            else:
                kwargs["torch_dtype"] = self._preferred_dtype()
        else:
            kwargs["torch_dtype"] = self._torch.float32
        model = self._ModelCls.from_pretrained(self.model_id, **kwargs)
        if self.device == "cpu":
            model.to("cpu")
        model.eval()
        return model

    def _load_model_and_processor(self) -> None:
        if self.device != "cuda" and not _is_env_true("VLM_ALLOW_CPU"):
            raise RuntimeError(
                "CUDA GPU is not available. Enable NVIDIA L4/T4 GPU runtime in Colab "
                "(or set VLM_ALLOW_CPU=1 to force CPU fallback)."
            )
        logger.info(
            "Loading %s on %s (VRAM=%.2f GB, force_4bit=%s, attn=%s)",
            self.model_id,
            self.gpu_name,
            self.total_vram_gb,
            self.force_4bit,
            self.attn_implementation if self.device == "cuda" else "eager",
        )
        self.processor = self._AutoProcessor.from_pretrained(
            self.model_id,
            min_pixels=self.min_pixels,
            max_pixels=self.max_pixels,
        )
        self.processor.tokenizer.padding_side = "left"
        if self.processor.tokenizer.pad_token_id is None:
            self.processor.tokenizer.pad_token_id = self.processor.tokenizer.eos_token_id

        if self.device == "cpu":
            self.model = self._load_variant(use_4bit=False)
            self.quantization = "cpu_fp32"
            return

        if self.force_4bit:
            self.model = self._load_variant(use_4bit=True)
            self.quantization = "4bit_nf4"
            return

        try:
            self.model = self._load_variant(use_4bit=False)
            self.quantization = "bf16" if self._preferred_dtype() == self._torch.bfloat16 else "fp16"
        except RuntimeError as exc:
            if not self._is_oom(exc):
                raise
            logger.warning("OOM loading %s in bf16/fp16; retrying 4-bit NF4.", self.model_id)
            self._clear_cuda()
            self.model = self._load_variant(use_4bit=True)
            self.quantization = "4bit_nf4"

    def _maybe_clear_cache(self, force: bool = False) -> None:
        if self.device != "cuda":
            return
        should_clear = force or (self.inference_calls % self.cache_clear_every == 0)
        if not should_clear and self.total_vram_gb > 0:
            reserved_gb = self._torch.cuda.memory_reserved(0) / (1024 ** 3)
            if (reserved_gb / self.total_vram_gb) >= self.vram_clear_threshold:
                should_clear = True
        if should_clear:
            self._clear_cuda()

    def get_health(self) -> HealthzResponse:
        used_gb = 0.0
        if self.device == "cuda":
            used_gb = self._torch.cuda.memory_allocated(0) / (1024 ** 3)
        return HealthzResponse(
            status="ok" if self.model is not None else "unloaded",
            model=self.model_id,
            gpu=self.gpu_name,
            vram_used_gb=round(used_gb, 2),
            vram_total_gb=round(self.total_vram_gb, 2),
        )

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        images_b64: List[str],
        max_new_tokens: int = 512,
    ) -> str:
        pil_images = [_decode_b64_to_pil(b64) for b64 in images_b64]
        content: List[Dict[str, Any]] = [
            {
                "type": "image",
                "image": img,
                "min_pixels": self.min_pixels,
                "max_pixels": self.max_pixels,
            }
            for img in pil_images
        ]
        content.append({"type": "text", "text": user_prompt})
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": content},
        ]

        with self._lock, self._torch.inference_mode():
            text = self.processor.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            image_inputs, video_inputs = self._process_vision_info(messages)
            inputs = self.processor(
                text=[text],
                images=image_inputs,
                videos=video_inputs,
                padding=True,
                return_tensors="pt",
            ).to(self.device, non_blocking=True)
            input_len = inputs["input_ids"].shape[1]
            try:
                generated_ids = self.model.generate(
                    **inputs,
                    max_new_tokens=max_new_tokens,
                    do_sample=False,
                    use_cache=True,
                    pad_token_id=self.processor.tokenizer.pad_token_id,
                )
            except RuntimeError as exc:
                if self._is_oom(exc):
                    self._maybe_clear_cache(force=True)
                raise
            trimmed = generated_ids[:, input_len:]
            decoded = self.processor.batch_decode(
                trimmed,
                skip_special_tokens=True,
                clean_up_tokenization_spaces=False,
            )[0]
            del inputs, generated_ids, trimmed
            self.inference_calls += 1
            self._maybe_clear_cache()
            return decoded


# ---------------------------------------------------------------------------
# 6. FastAPI App Factory
# ---------------------------------------------------------------------------
def create_app(
    *,
    vlm_runner: Optional[VLMRunner] = None,
    health_provider: Optional[HealthProvider] = None,
) -> FastAPI:
    app = FastAPI(title="Colab Qwen2.5-VL UX & Thumbnail Auditor", version="1.0.0")
    app.state.vlm_runner = vlm_runner
    app.state.health_provider = health_provider

    @app.get("/healthz", response_model=HealthzResponse)
    def healthz(request: Request) -> HealthzResponse:
        provider: Optional[HealthProvider] = request.app.state.health_provider
        if provider is not None:
            return provider()
        return HealthzResponse(
            status="ok",
            model=MODEL_7B,
            gpu="unknown",
            vram_used_gb=0.0,
            vram_total_gb=0.0,
        )

    @app.post("/v1/ux-evaluate", response_model=UxEvaluateResponse)
    def ux_evaluate(payload: UxEvaluateRequest, request: Request) -> UxEvaluateResponse:
        runner: Optional[VLMRunner] = request.app.state.vlm_runner
        if runner is None:
            raise HTTPException(status_code=503, detail="VLM backend is not initialized")
        user_prompt = build_ux_evaluate_user_prompt(payload)
        raw_output = runner.generate(
            system_prompt=UX_EVAL_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            images_b64=[payload.screenshot_b64],
            max_new_tokens=512,
        )
        return normalize_ux_evaluate(raw_output)

    @app.post("/v1/batch-score-thumbs", response_model=BatchScoreThumbsResponse)
    def batch_score_thumbs(
        payload: BatchScoreThumbsRequest, request: Request
    ) -> BatchScoreThumbsResponse:
        runner: Optional[VLMRunner] = request.app.state.vlm_runner
        if runner is None:
            raise HTTPException(status_code=503, detail="VLM backend is not initialized")

        def _score_subset(subset: List[ThumbItem]) -> List[ThumbScoreResult]:
            user_prompt = build_batch_thumbs_user_prompt(subset)
            try:
                raw_output = runner.generate(
                    system_prompt=BATCH_THUMBS_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    images_b64=[item.image_b64 for item in subset],
                    max_new_tokens=max(256, 96 * len(subset)),
                )
                return normalize_batch_score_thumbs(raw_output, subset).results
            except RuntimeError as exc:
                if "out of memory" in str(exc).lower() and len(subset) > 1:
                    mid = len(subset) // 2
                    return _score_subset(subset[:mid]) + _score_subset(subset[mid:])
                raise

        return BatchScoreThumbsResponse(results=_score_subset(payload.items))

    return app


# ---------------------------------------------------------------------------
# 7. Zero-drive.mount() Cloudflared Tunnel & Uvicorn Thread Lifecycle
# ---------------------------------------------------------------------------
def _is_usable_binary(path: Path) -> bool:
    if not path.is_file() or not os.access(path, os.X_OK):
        return False
    try:
        with path.open("rb") as fh:
            return fh.read(4) == ELF_MAGIC
    except OSError:
        return False


def ensure_cloudflared(
    dest_path: Union[str, Path] = DEFAULT_CLOUDFLARED_PATH,
    download_url: str = CLOUDFLARED_URL,
    timeout_s: float = 60.0,
    max_retries: int = 3,
) -> Path:
    dest = Path(dest_path)
    if _is_usable_binary(dest):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_name(f".{dest.name}.tmp.{os.getpid()}")
    last_err: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            print(
                f"[cloudflared] Downloading ({attempt}/{max_retries}) {download_url} -> {dest}",
                flush=True,
            )
            req = urllib.request.Request(
                download_url, headers={"User-Agent": "colab-vlm-server/1.0"}
            )
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                with tmp_path.open("wb") as out:
                    while True:
                        chunk = resp.read(1024 * 256)
                        if not chunk:
                            break
                        out.write(chunk)
            if tmp_path.stat().st_size < 1_000_000:
                raise RuntimeError(f"Downloaded file too small ({tmp_path.stat().st_size} bytes)")
            with tmp_path.open("rb") as fh:
                if fh.read(4) != ELF_MAGIC:
                    raise RuntimeError("Downloaded file is not a valid Linux ELF binary")
            os.chmod(
                tmp_path,
                stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH,
            )
            os.replace(tmp_path, dest)
            return dest
        except Exception as exc:
            last_err = exc
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            if attempt < max_retries:
                time.sleep(2.0 * attempt)
    raise RuntimeError(f"Failed to download cloudflared after {max_retries} attempts: {last_err}")


class UvicornThreadServer:
    """Runs uvicorn.Server inside a daemon thread with its own event loop."""

    def __init__(
        self,
        app: Any,
        host: str = "127.0.0.1",
        port: int = 8000,
        log_level: str = "warning",
    ) -> None:
        self.app = app
        self.host = host
        self.port = port
        self.log_level = log_level
        self._server: Any = None
        self._thread: Optional[threading.Thread] = None
        self._error: Optional[BaseException] = None
        self._started_event = threading.Event()

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_alive():
            return
        self._error = None
        self._started_event.clear()

        def _run() -> None:
            import uvicorn

            class _NoSignalServer(uvicorn.Server):
                def install_signal_handlers(self) -> None:
                    return

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                config = uvicorn.Config(
                    app=self.app,
                    host=self.host,
                    port=self.port,
                    log_level=self.log_level,
                    loop="asyncio",
                )
                server = _NoSignalServer(config)
                self._server = server
                self._started_event.set()
                loop.run_until_complete(server.serve())
            except BaseException as exc:
                self._error = exc
                self._started_event.set()
            finally:
                try:
                    pending = asyncio.all_tasks(loop)
                    for task in pending:
                        task.cancel()
                    if pending:
                        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                    loop.run_until_complete(loop.shutdown_asyncgens())
                except Exception:
                    pass
                finally:
                    loop.close()

        self._thread = threading.Thread(
            target=_run, name=f"uvicorn-{self.host}:{self.port}", daemon=True
        )
        self._thread.start()
        self._started_event.wait(timeout=10.0)

    def wait_until_healthy(
        self,
        health_path: str = "/healthz",
        timeout_s: float = 180.0,
        poll_interval_s: float = 1.0,
        stop_event: Optional[threading.Event] = None,
    ) -> None:
        url = f"{self.base_url}{health_path}"
        deadline = time.monotonic() + timeout_s
        last_err: Optional[str] = None
        while time.monotonic() < deadline:
            if stop_event is not None and stop_event.is_set():
                raise InterruptedError("Shutdown requested while waiting for /healthz")
            if self._error is not None:
                raise RuntimeError(f"Uvicorn failed to start: {self._error}") from self._error
            if self._thread is not None and not self._thread.is_alive():
                raise RuntimeError("Uvicorn thread exited before /healthz became ready")
            try:
                with urllib.request.urlopen(url, timeout=3.0) as resp:
                    if 200 <= resp.status < 300:
                        print(f"[uvicorn] Ready ({resp.status}) at {url}", flush=True)
                        return
                    last_err = f"HTTP {resp.status}"
            except Exception as exc:
                last_err = str(exc)
            time.sleep(poll_interval_s)
        raise TimeoutError(f"Timed out waiting for {url} (last_err={last_err})")

    def stop(self, timeout_s: float = 10.0) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)
            if self._thread.is_alive() and self._server is not None:
                self._server.force_exit = True
                self._thread.join(timeout=2.0)


class CloudflaredTunnel:
    """Manages `cloudflared tunnel --url http://127.0.0.1:8000 --no-autoupdate`."""

    def __init__(
        self,
        local_url: str = "http://127.0.0.1:8000",
        binary_path: Union[str, Path] = DEFAULT_CLOUDFLARED_PATH,
        verbose: bool = False,
    ) -> None:
        self.local_url = local_url
        self.binary_path = Path(binary_path)
        self.verbose = verbose
        self._proc: Optional[subprocess.Popen[str]] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._url: Optional[str] = None
        self._url_event = threading.Event()
        self._recent_logs: deque[str] = deque(maxlen=40)

    @property
    def url(self) -> Optional[str]:
        return self._url

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(
        self,
        url_timeout_s: float = 45.0,
        max_retries: int = 3,
        retry_backoff_s: float = 2.0,
        stop_event: Optional[threading.Event] = None,
    ) -> str:
        binary = ensure_cloudflared(self.binary_path)
        cmd = [str(binary), "tunnel", "--url", self.local_url, "--no-autoupdate"]
        last_err: Optional[str] = None

        for attempt in range(1, max_retries + 1):
            if stop_event is not None and stop_event.is_set():
                raise InterruptedError("Shutdown requested before tunnel start")
            self.stop()
            self._url = None
            self._url_event.clear()
            self._recent_logs.clear()

            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                start_new_session=True,
            )

            def _reader(proc: subprocess.Popen[str]) -> None:
                assert proc.stdout is not None
                try:
                    for raw_line in proc.stdout:
                        line = raw_line.rstrip("\n")
                        if not line:
                            continue
                        self._recent_logs.append(line)
                        if self.verbose:
                            print(f"[cloudflared] {line}", flush=True)
                        if self._url is None:
                            m = TRYCLOUDFLARE_RE.search(line)
                            if m:
                                self._url = m.group(0)
                                self._url_event.set()
                except Exception:
                    pass

            self._reader_thread = threading.Thread(
                target=_reader, args=(self._proc,), name="cloudflared-reader", daemon=True
            )
            self._reader_thread.start()

            deadline = time.monotonic() + url_timeout_s
            while time.monotonic() < deadline:
                if stop_event is not None and stop_event.is_set():
                    self.stop()
                    raise InterruptedError("Shutdown requested while waiting for tunnel URL")
                if self._url_event.wait(timeout=0.25) and self._url is not None:
                    print("\n" + "=" * 64, flush=True)
                    print(f"VLM_TUNNEL_URL={self._url}", flush=True)
                    print("=" * 64 + "\n", flush=True)
                    return self._url
                if self._proc.poll() is not None:
                    tail = "\n".join(self._recent_logs)
                    last_err = f"cloudflared exited with code {self._proc.returncode}\n{tail}"
                    break
            else:
                tail = "\n".join(self._recent_logs)
                last_err = f"Timed out after {url_timeout_s:.0f}s waiting for tunnel URL\n{tail}"

            self.stop()
            if attempt < max_retries:
                time.sleep(retry_backoff_s * attempt)

        raise RuntimeError(f"Failed to start cloudflared tunnel: {last_err}")

    def stop(self, timeout_s: float = 5.0) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        if proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except OSError:
                proc.terminate()
            try:
                proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except OSError:
                    proc.kill()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    pass
        if self._reader_thread is not None and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=1.0)
        self._reader_thread = None


def serve_with_tunnel(
    app: FastAPI,
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    health_timeout_s: float = 180.0,
    tunnel_timeout_s: float = 45.0,
    tunnel_retries: int = 3,
    cloudflared_path: Union[str, Path] = DEFAULT_CLOUDFLARED_PATH,
    block: bool = True,
) -> Tuple[UvicornThreadServer, CloudflaredTunnel, threading.Event]:
    stop_event = threading.Event()
    server = UvicornThreadServer(app=app, host=host, port=port)
    tunnel = CloudflaredTunnel(local_url=server.base_url, binary_path=cloudflared_path)

    def _cleanup() -> None:
        tunnel.stop()
        server.stop()

    atexit.register(_cleanup)
    prev_handlers: Dict[int, Any] = {}
    is_main = threading.current_thread() is threading.main_thread()

    def _handle_sig(signum: int, _frame: Any) -> None:
        print(f"\n[lifecycle] Signal {signum} received; shutting down...", flush=True)
        stop_event.set()

    if is_main:
        for sig in (signal.SIGINT, signal.SIGTERM):
            prev_handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, _handle_sig)

    def _restore() -> None:
        if is_main:
            for sig, h in prev_handlers.items():
                try:
                    signal.signal(sig, h)
                except Exception:
                    pass

    try:
        server.start()
        server.wait_until_healthy(health_path="/healthz", timeout_s=health_timeout_s, stop_event=stop_event)
        tunnel.start(url_timeout_s=tunnel_timeout_s, max_retries=tunnel_retries, stop_event=stop_event)
    except BaseException:
        _cleanup()
        _restore()
        atexit.unregister(_cleanup)
        raise

    if not block:
        _restore()
        return server, tunnel, stop_event

    try:
        while not stop_event.is_set():
            if not server.is_alive():
                print("[lifecycle] Uvicorn exited unexpectedly.", flush=True)
                break
            if not tunnel.is_running():
                print("[lifecycle] cloudflared exited; restarting tunnel...", flush=True)
                try:
                    tunnel.start(
                        url_timeout_s=tunnel_timeout_s,
                        max_retries=tunnel_retries,
                        stop_event=stop_event,
                    )
                except Exception as exc:
                    print(f"[lifecycle] Tunnel restart failed: {exc}", flush=True)
                    break
            stop_event.wait(timeout=1.0)
    except KeyboardInterrupt:
        print("\n[lifecycle] KeyboardInterrupt; shutting down...", flush=True)
    finally:
        _cleanup()
        _restore()
        atexit.unregister(_cleanup)
        print("[lifecycle] Shutdown complete.", flush=True)

    return server, tunnel, stop_event


def main() -> None:
    vlm = QwenVLMManager()
    app = create_app(vlm_runner=vlm, health_provider=vlm.get_health)
    health = vlm.get_health()
    print(
        f"[vlm] Loaded {health.model} on {health.gpu} "
        f"(VRAM {health.vram_used_gb:.2f}/{health.vram_total_gb:.2f} GB)",
        flush=True,
    )
    serve_with_tunnel(
        app,
        host="127.0.0.1",
        port=int(os.getenv("VLM_PORT", "8000")),
        block=not _is_env_true("VLM_NON_BLOCKING"),
    )


if __name__ == "__main__":
    main()
