"""Production Human-UX Auditor for Asset Studio & /reactbits (Windows local runner).

Drives real human-like desktop & mobile browser journeys via `behavioral_playwright.BP`
(with seamless fallback to `playwright.async_api`), collects DOM/perf telemetry and
compressed screenshots, and sends them to the Colab Pro NVIDIA L4 Qwen2.5-VL server
with AWS Full-Jitter Exponential Backoff and atomic JSON checkpointing (`--resume`).

Usage:
    python E:\\Asset\\scripts\\human_ux_auditor.py \\
        --vlm-url https://<your-tunnel>.trycloudflare.com \\
        --base-url http://127.0.0.1:3000 \\
        --mode all \\
        --resume
"""

from __future__ import annotations

import argparse
import asyncio
import base64
from datetime import datetime, timezone
import inspect
import io
import json
import logging
import math
import os
from pathlib import Path
import random
import sys
import tempfile
import time
from typing import Any, Callable, Coroutine, Dict, List, Literal, Optional, Sequence, Tuple, Union
import urllib.error
import urllib.request
import uuid

from pydantic import BaseModel, ConfigDict, Field

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("human_ux_auditor")

# ---------------------------------------------------------------------------
# Optional imports: behavioral_playwright.BP, Pillow, httpx
# ---------------------------------------------------------------------------
BP_SRC_PATH = Path(r"E:\behavioral-playwright-main\src")
if BP_SRC_PATH.exists():
    _bp_str = str(BP_SRC_PATH)
    if _bp_str not in sys.path:
        sys.path.insert(0, _bp_str)

try:
    from behavioral_playwright import AutomationConfig, BP  # type: ignore[import-not-found]
    HAS_BP = True
except Exception as _bp_err:
    AutomationConfig = None  # type: ignore[assignment,misc]
    BP = None  # type: ignore[assignment,misc]
    HAS_BP = False
    logger.info("behavioral_playwright not loaded (%s); Playwright fallback ready.", _bp_err)

try:
    from PIL import Image  # type: ignore[import-not-found]
    HAS_PIL = True
except Exception:
    Image = None  # type: ignore[assignment]
    HAS_PIL = False

try:
    import httpx  # type: ignore[import-not-found]
except ImportError:
    httpx = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Constants & Canonical Windows Paths
# ---------------------------------------------------------------------------
DEFAULT_BASE_URL = "http://127.0.0.1:3000"
DEFAULT_THUMBS_DIR = Path(r"E:\Asset\web\public\thumbs")
DEFAULT_CHECKPOINT_PATH = Path(r"G:\My Drive\Asset\qa_videos\human_ux_checkpoint.json")
DEFAULT_REPORT_JSON_PATH = Path(r"G:\My Drive\Asset\qa_videos\human_ux_audit_report.json")
DEFAULT_REPORT_MD_PATH = Path(r"G:\My Drive\Asset\qa_videos\human_ux_audit_report.md")

PREVIEW_IFRAME_SELECTOR = 'iframe[src*="/api/preview/"]'
RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 502, 503, 504})
THUMB_PASS_THRESHOLD: float = 5.0

SelectorOrXY = Union[str, Tuple[float, float], List[float], Dict[str, float]]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# 1. Pydantic v2 DTOs (1:1 aligned with colab_vlm_server.py)
# ---------------------------------------------------------------------------
class UxFriction(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    severity: Literal["P0", "P1", "P2"]
    area: str = Field(default="general")
    issue: str = Field(..., min_length=1)
    suggested_fix: str = Field(default="Review and refine UI.")
    journey_id: Optional[str] = None


class JourneyTelemetry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ttfb_ms: float = Field(default=0.0, ge=0.0)
    console_errors: List[str] = Field(default_factory=list)
    page_errors: List[str] = Field(default_factory=list)
    horizontal_overflow_px: float = Field(default=0.0, ge=0.0)
    iframe_root_len: int = Field(default=0, ge=0)
    canvas_count: int = Field(default=0, ge=0)
    canvas_area: float = Field(default=0.0, ge=0.0)
    dom_summary: str = ""
    final_url: str = ""
    duration_ms: float = Field(default=0.0, ge=0.0)
    interaction_notes: List[str] = Field(default_factory=list)


class UxEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route: str = Field(..., min_length=1)
    step_name: str = Field(..., min_length=1)
    goal: str = Field(..., min_length=1)
    dom_summary: str = ""
    metrics: Dict[str, Any] = Field(default_factory=dict)
    screenshot_b64: str = Field(..., min_length=1)


class UxEvaluateResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ux_score_10: float = Field(..., ge=0.0, le=10.0)
    visual_clarity_10: float = Field(..., ge=0.0, le=10.0)
    interactivity_10: float = Field(..., ge=0.0, le=10.0)
    is_blank_or_broken: bool = False
    summary: str = ""
    frictions: List[UxFriction] = Field(default_factory=list)


class ThumbItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    title: str = ""
    category: str = ""
    image_b64: str = Field(..., min_length=1)


class BatchScoreThumbsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: List[ThumbItem] = Field(..., min_length=1, max_length=6)


class ThumbScoreResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    visual_score_10: float = Field(..., ge=0.0, le=10.0)
    is_blank_or_dark: bool = False
    defect_note: str = ""
    category: str = ""
    title: str = ""


class BatchScoreThumbsResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    results: List[ThumbScoreResult] = Field(default_factory=list)


class JourneyRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    journey_id: str = Field(..., min_length=1)
    route: str
    step_name: str
    viewport: str
    goal: str
    status: Literal["passed", "warning", "failed", "error"] = "passed"
    telemetry: JourneyTelemetry = Field(default_factory=JourneyTelemetry)
    evaluation: Optional[UxEvaluateResponse] = None
    error: Optional[str] = None
    completed_at: str = Field(default_factory=_utc_now_iso)


class ScoreBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mean_ux_score_100: float = Field(..., ge=0.0, le=100.0)
    mean_visual_clarity_100: float = Field(..., ge=0.0, le=100.0)
    mean_interactivity_100: float = Field(..., ge=0.0, le=100.0)
    thumb_pass_rate_100: float = Field(..., ge=0.0, le=100.0)
    weighted_base_score: float = Field(..., ge=0.0, le=100.0)
    zero_blank_adjustment: float
    p0_deduction: float
    p1_deduction: float
    p0_count: int = Field(..., ge=0)
    p1_count: int = Field(..., ge=0)
    p2_count: int = Field(..., ge=0)
    blank_journey_count: int = Field(..., ge=0)
    blank_thumb_count: int = Field(..., ge=0)
    overall_score: float = Field(..., ge=0.0, le=100.0)
    grade: Literal["A", "B", "C", "D", "F"]


class StepCheckpoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: str = "1.0.0"
    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    updated_at: str = Field(default_factory=_utc_now_iso)
    completed_journeys: Dict[str, JourneyRecord] = Field(default_factory=dict)
    completed_thumb_batches: Dict[str, List[ThumbScoreResult]] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def has_journey(self, journey_id: str) -> bool:
        return journey_id in self.completed_journeys

    def has_thumb_batch(self, batch_id: str) -> bool:
        return batch_id in self.completed_thumb_batches

    def record_journey(self, rec: JourneyRecord) -> None:
        self.completed_journeys[rec.journey_id] = rec
        self.updated_at = _utc_now_iso()

    def record_thumb_batch(self, batch_id: str, results: List[ThumbScoreResult]) -> None:
        self.completed_thumb_batches[batch_id] = results
        self.updated_at = _utc_now_iso()

    def all_thumb_scores(self) -> List[ThumbScoreResult]:
        out: List[ThumbScoreResult] = []
        for batch_id in sorted(self.completed_thumb_batches.keys()):
            out.extend(self.completed_thumb_batches[batch_id])
        return out


class AuditReport(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: str = "1.0.0"
    run_id: str
    generated_at: str = Field(default_factory=_utc_now_iso)
    base_url: str
    vlm_url: str
    overall_score: float = Field(..., ge=0.0, le=100.0)
    score_breakdown: ScoreBreakdown
    executive_summary: str
    journeys: List[JourneyRecord] = Field(default_factory=list)
    frictions: List[UxFriction] = Field(default_factory=list)
    thumbnail_scores: List[ThumbScoreResult] = Field(default_factory=list)
    flagged_thumbnails: List[ThumbScoreResult] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# 2. Image Compression Helpers (Pillow 1024px JPEG q75 + PNG Fallback)
# ---------------------------------------------------------------------------
def encode_image_bytes_b64(
    raw_bytes: bytes,
    *,
    max_width: int = 1024,
    jpeg_quality: int = 75,
) -> Tuple[str, str]:
    """Resize image bytes to <= max_width JPEG (quality=75) via Pillow, or raw PNG."""
    if HAS_PIL and Image is not None:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                rgb = img.convert("RGB")
                w, h = rgb.size
                if w > max_width and w > 0:
                    new_h = max(1, int(round(h * (max_width / float(w)))))
                    resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
                    rgb = rgb.resize((max_width, new_h), resample)
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
                return base64.b64encode(buf.getvalue()).decode("ascii"), "image/jpeg"
        except Exception as exc:
            logger.debug("Pillow encode failed; falling back to raw PNG: %s", exc)
    return base64.b64encode(raw_bytes).decode("ascii"), "image/png"


# ---------------------------------------------------------------------------
# 3. AWS Full-Jitter Exponential Backoff VLM Client
# ---------------------------------------------------------------------------
class AuditHTTPError(RuntimeError):
    def __init__(self, message: str, status_code: Optional[int] = None, body: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class RetryConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_retries: int = Field(default=4, ge=0, le=10)
    base_delay_sec: float = Field(default=0.75, gt=0.0)
    cap_delay_sec: float = Field(default=20.0, gt=0.0)
    timeout_sec: float = Field(default=120.0, gt=0.0)

    def full_jitter_delay(self, attempt: int) -> float:
        """AWS Full-Jitter: random.uniform(0, min(cap, base * 2**attempt))."""
        ceiling = min(self.cap_delay_sec, self.base_delay_sec * (2 ** attempt))
        return random.uniform(0.0, ceiling)


class ResilientVLMClient:
    """Async VLM HTTP client (httpx.AsyncClient if available, else urllib.request)."""

    def __init__(
        self,
        vlm_url: str,
        *,
        retry_config: Optional[RetryConfig] = None,
        force_urllib: bool = False,
    ) -> None:
        self.vlm_url = vlm_url.rstrip("/")
        self.retry_config = retry_config or RetryConfig()
        self.use_httpx = (httpx is not None) and (not force_urllib)
        self._client: Any = None

    async def __aenter__(self) -> "ResilientVLMClient":
        if self.use_httpx and httpx is not None:
            self._client = httpx.AsyncClient(
                base_url=self.vlm_url,
                timeout=self.retry_config.timeout_sec,
            )
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _urllib_sync(
        self,
        method: str,
        url: str,
        body_bytes: Optional[bytes],
        headers: Dict[str, str],
    ) -> Tuple[int, str]:
        req = urllib.request.Request(url=url, data=body_bytes, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=self.retry_config.timeout_sec) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return int(resp.getcode()), raw
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
            return int(exc.code), err_body

    async def _send_once(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]],
    ) -> Tuple[int, str]:
        rel = path if path.startswith("/") else f"/{path}"
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.use_httpx and httpx is not None:
            if self._client is None:
                self._client = httpx.AsyncClient(
                    base_url=self.vlm_url,
                    timeout=self.retry_config.timeout_sec,
                )
            resp = await self._client.request(method=method.upper(), url=rel, json=payload, headers=headers)
            return int(resp.status_code), resp.text

        full_url = f"{self.vlm_url}{rel}"
        body_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
        return await asyncio.to_thread(self._urllib_sync, method, full_url, body_bytes, headers)

    def _is_retryable_exc(self, exc: BaseException) -> bool:
        if isinstance(exc, (TimeoutError, ConnectionError, urllib.error.URLError, OSError)):
            return True
        if httpx is not None and isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
            return True
        return False

    async def request_json(
        self,
        method: str,
        path: str,
        *,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        last_err: Optional[Exception] = None
        for attempt in range(self.retry_config.max_retries + 1):
            try:
                status, body = await self._send_once(method, path, payload)
                if 200 <= status < 300:
                    return json.loads(body) if body.strip() else {}
                if status in RETRYABLE_STATUS_CODES and attempt < self.retry_config.max_retries:
                    delay = self.retry_config.full_jitter_delay(attempt)
                    logger.warning(
                        "HTTP %d on %s %s (attempt %d/%d); full-jitter sleep %.2fs",
                        status, method, path, attempt + 1, self.retry_config.max_retries, delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise AuditHTTPError(
                    f"{method} {path} failed with HTTP {status}: {body[:300]}",
                    status_code=status,
                    body=body,
                )
            except AuditHTTPError:
                raise
            except json.JSONDecodeError as exc:
                raise AuditHTTPError(f"{method} {path} returned invalid JSON: {exc}") from exc
            except Exception as exc:
                if self._is_retryable_exc(exc) and attempt < self.retry_config.max_retries:
                    last_err = exc
                    delay = self.retry_config.full_jitter_delay(attempt)
                    logger.warning(
                        "Network error on %s %s (%s); retry %d/%d in %.2fs",
                        method, path, exc, attempt + 1, self.retry_config.max_retries, delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise AuditHTTPError(f"{method} {path} network error: {exc}") from exc
        raise AuditHTTPError(f"{method} {path} exhausted retries: {last_err}")

    async def healthz(self) -> Dict[str, Any]:
        return await self.request_json("GET", "/healthz")

    async def evaluate_ux(self, req: UxEvaluateRequest) -> UxEvaluateResponse:
        data = await self.request_json("POST", "/v1/ux-evaluate", payload=req.model_dump())
        return UxEvaluateResponse.model_validate(data)

    async def batch_score_thumbs(self, req: BatchScoreThumbsRequest) -> BatchScoreThumbsResponse:
        data = await self.request_json("POST", "/v1/batch-score-thumbs", payload=req.model_dump())
        return BatchScoreThumbsResponse.model_validate(data)


# ---------------------------------------------------------------------------
# 4. Atomic Checkpoint & Scoring Engine
# ---------------------------------------------------------------------------
def _atomic_write_text(content: str, target_path: Union[Path, str]) -> Path:
    dest = Path(target_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=dest.parent,
            prefix=f".{dest.name}.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            tmp_path = fh.name
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, dest)
        tmp_path = None
        return dest
    finally:
        if tmp_path is not None and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def save_checkpoint_atomic(
    checkpoint: StepCheckpoint,
    path: Union[Path, str] = DEFAULT_CHECKPOINT_PATH,
) -> Path:
    checkpoint.updated_at = _utc_now_iso()
    return _atomic_write_text(checkpoint.model_dump_json(indent=2), path)


def load_checkpoint(
    path: Union[Path, str] = DEFAULT_CHECKPOINT_PATH,
    *,
    resume: bool = False,
) -> StepCheckpoint:
    dest = Path(path)
    if not resume or not dest.exists():
        return StepCheckpoint()
    try:
        return StepCheckpoint.model_validate_json(dest.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Failed to parse checkpoint %s (%s); starting fresh.", dest, exc)
        return StepCheckpoint()


def _score_to_grade(score: float) -> Literal["A", "B", "C", "D", "F"]:
    if score >= 90.0:
        return "A"
    if score >= 80.0:
        return "B"
    if score >= 70.0:
        return "C"
    if score >= 60.0:
        return "D"
    return "F"


def compute_overall_score(
    journeys: Sequence[JourneyRecord],
    thumbnail_scores: Sequence[ThumbScoreResult],
) -> Tuple[ScoreBreakdown, List[UxFriction], List[ThumbScoreResult]]:
    evaluated = [j for j in journeys if j.evaluation is not None]

    seen_keys: set[Tuple[str, str, str, Optional[str]]] = set()
    all_frictions: List[UxFriction] = []
    for j in evaluated:
        assert j.evaluation is not None
        for f in j.evaluation.frictions:
            item = f if f.journey_id else f.model_copy(update={"journey_id": j.journey_id})
            key = (item.severity, item.area.lower(), item.issue.lower(), item.journey_id)
            if key not in seen_keys:
                seen_keys.add(key)
                all_frictions.append(item)

    sev_rank = {"P0": 0, "P1": 1, "P2": 2}
    all_frictions.sort(key=lambda x: (sev_rank[x.severity], x.journey_id or "", x.area))

    if evaluated:
        mean_ux_100 = sum(j.evaluation.ux_score_10 * 10.0 for j in evaluated if j.evaluation) / len(evaluated)
        mean_clarity_100 = sum(j.evaluation.visual_clarity_10 * 10.0 for j in evaluated if j.evaluation) / len(evaluated)
        mean_interactivity_100 = sum(j.evaluation.interactivity_10 * 10.0 for j in evaluated if j.evaluation) / len(evaluated)
    else:
        mean_ux_100 = mean_clarity_100 = mean_interactivity_100 = 0.0

    flagged_thumbs = [
        t for t in thumbnail_scores
        if t.visual_score_10 < THUMB_PASS_THRESHOLD or t.is_blank_or_dark
    ]
    if thumbnail_scores:
        passed_thumbs = len(thumbnail_scores) - len(flagged_thumbs)
        thumb_pass_100 = (passed_thumbs / len(thumbnail_scores)) * 100.0
        if evaluated:
            weighted_base = (
                0.40 * mean_ux_100
                + 0.20 * mean_clarity_100
                + 0.20 * mean_interactivity_100
                + 0.20 * thumb_pass_100
            )
        else:
            weighted_base = thumb_pass_100
    else:
        thumb_pass_100 = 100.0 if evaluated else 0.0
        weighted_base = (
            0.50 * mean_ux_100
            + 0.25 * mean_clarity_100
            + 0.25 * mean_interactivity_100
        )

    blank_journey_count = sum(
        1 for j in journeys if j.evaluation is not None and j.evaluation.is_blank_or_broken
    )
    blank_thumb_count = sum(1 for t in thumbnail_scores if t.is_blank_or_dark)

    if (evaluated or thumbnail_scores) and blank_journey_count == 0 and blank_thumb_count == 0:
        zero_blank_adjustment = 5.0
    else:
        zero_blank_adjustment = -(
            min(30.0, blank_journey_count * 10.0) + min(15.0, blank_thumb_count * 1.5)
        )

    p0_count = sum(1 for f in all_frictions if f.severity == "P0")
    p1_count = sum(1 for f in all_frictions if f.severity == "P1")
    p2_count = sum(1 for f in all_frictions if f.severity == "P2")

    p0_deduction = -min(48.0, p0_count * 12.0)
    p1_deduction = -min(24.0, p1_count * 4.0)

    raw_score = weighted_base + zero_blank_adjustment + p0_deduction + p1_deduction
    overall_score = round(max(0.0, min(100.0, raw_score)), 2)

    breakdown = ScoreBreakdown(
        mean_ux_score_100=round(mean_ux_100, 2),
        mean_visual_clarity_100=round(mean_clarity_100, 2),
        mean_interactivity_100=round(mean_interactivity_100, 2),
        thumb_pass_rate_100=round(thumb_pass_100, 2),
        weighted_base_score=round(weighted_base, 2),
        zero_blank_adjustment=round(zero_blank_adjustment, 2),
        p0_deduction=round(p0_deduction, 2),
        p1_deduction=round(p1_deduction, 2),
        p0_count=p0_count,
        p1_count=p1_count,
        p2_count=p2_count,
        blank_journey_count=blank_journey_count,
        blank_thumb_count=blank_thumb_count,
        overall_score=overall_score,
        grade=_score_to_grade(overall_score),
    )
    return breakdown, all_frictions, flagged_thumbs


def _md_cell(value: Any) -> str:
    text = str(value) if value is not None else ""
    return text.replace("\r", " ").replace("\n", " ").replace("|", r"\|").strip()


def render_markdown_report(report: AuditReport) -> str:
    b = report.score_breakdown
    lines: List[str] = [
        "# Asset Studio & /reactbits Human UX Audit Report",
        "",
        f"- **Run ID:** `{report.run_id}`",
        f"- **Generated At (UTC):** `{report.generated_at}`",
        f"- **Target Base URL:** `{report.base_url}`",
        f"- **VLM Endpoint:** `{report.vlm_url}`",
        f"- **Overall Production Score:** **{report.overall_score:.2f} / 100** (Grade **{b.grade}**)",
        "",
        "## Executive Summary",
        "",
        report.executive_summary,
        "",
        "## Score Breakdown",
        "",
        "| Metric | Value | Notes |",
        "| --- | ---: | --- |",
        f"| Mean Journey UX Score | {b.mean_ux_score_100:.2f} / 100 | 40% weight (50% journeys-only) |",
        f"| Mean Visual Clarity | {b.mean_visual_clarity_100:.2f} / 100 | 20% weight (25% journeys-only) |",
        f"| Mean Interactivity | {b.mean_interactivity_100:.2f} / 100 | 20% weight (25% journeys-only) |",
        f"| Thumbnail Pass Rate (`>= 5.0/10`) | {b.thumb_pass_rate_100:.2f}% | 20% weight when thumbs audited |",
        f"| Zero-Blank Adjustment | {b.zero_blank_adjustment:+.2f} | {b.blank_journey_count} blank journeys, {b.blank_thumb_count} blank/dark thumbs |",
        f"| P0 Friction Deduction | {b.p0_deduction:+.2f} | {b.p0_count} P0 item(s) |",
        f"| P1 Friction Deduction | {b.p1_deduction:+.2f} | {b.p1_count} P1 item(s) |",
        f"| P2 Friction Count | {b.p2_count} | Informational polish items |",
        f"| **Final Overall Score** | **{b.overall_score:.2f} / 100** | Clamped `[0, 100]` |",
        "",
        "## P0 / P1 / P2 Frictions",
        "",
    ]

    if report.frictions:
        lines.extend([
            "| Severity | Journey | Area | Issue | Suggested Fix |",
            "| --- | --- | --- | --- | --- |",
        ])
        for f in report.frictions:
            lines.append(
                f"| `{f.severity}` | `{_md_cell(f.journey_id or '-')}` | {_md_cell(f.area)} "
                f"| {_md_cell(f.issue)} | {_md_cell(f.suggested_fix)} |"
            )
    else:
        lines.append("No P0/P1/P2 frictions reported.")

    lines.extend(["", "## Per-Journey Scores", ""])
    if report.journeys:
        lines.extend([
            "| Journey | Route | Viewport | UX | Clarity | Interactivity | Blank? | TTFB (ms) | Overflow (px) | Summary |",
            "| --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- |",
        ])
        for j in report.journeys:
            ev = j.evaluation
            ux = f"{ev.ux_score_10:.1f}" if ev else "ERR"
            cl = f"{ev.visual_clarity_10:.1f}" if ev else "-"
            it = f"{ev.interactivity_10:.1f}" if ev else "-"
            bl = "YES" if (ev and ev.is_blank_or_broken) else "no"
            summ = ev.summary if ev else (j.error or "Execution error")
            lines.append(
                f"| `{_md_cell(j.journey_id)}` | `{_md_cell(j.route)}` | `{_md_cell(j.viewport)}` "
                f"| {ux} | {cl} | {it} | {bl} | {j.telemetry.ttfb_ms:.0f} "
                f"| {j.telemetry.horizontal_overflow_px:.0f} | {_md_cell(summ[:140])} |"
            )
    else:
        lines.append("No journeys executed in this run.")

    lines.extend(["", "## Flagged Thumbnails (`< 5.0/10` or Blank/Dark)", ""])
    if report.flagged_thumbnails:
        lines.extend([
            "| ID | Category | Score | Blank/Dark | Defect Note |",
            "| --- | --- | ---: | --- | --- |",
        ])
        for t in sorted(report.flagged_thumbnails, key=lambda x: x.visual_score_10):
            lines.append(
                f"| `{_md_cell(t.id)}` | `{_md_cell(t.category or '-')}` | {t.visual_score_10:.1f}/10 "
                f"| {'YES' if t.is_blank_or_dark else 'no'} | {_md_cell(t.defect_note)} |"
            )
    else:
        lines.append("All audited thumbnails scored `>= 5.0/10` with zero blank/dark detections.")

    lines.append("")
    return "\n".join(lines)


def write_dual_reports(
    checkpoint: StepCheckpoint,
    *,
    base_url: str,
    vlm_url: str,
    report_json_path: Union[Path, str] = DEFAULT_REPORT_JSON_PATH,
    report_md_path: Union[Path, str] = DEFAULT_REPORT_MD_PATH,
) -> AuditReport:
    journeys = [checkpoint.completed_journeys[k] for k in sorted(checkpoint.completed_journeys.keys())]
    thumbs = checkpoint.all_thumb_scores()
    breakdown, all_frictions, flagged_thumbs = compute_overall_score(journeys, thumbs)

    summary = (
        f"Audited {len(journeys)} human UX journey(s) and {len(thumbs)} React Bits thumbnail(s). "
        f"Overall score: {breakdown.overall_score:.2f}/100 (Grade {breakdown.grade}). "
        f"Found {breakdown.p0_count} P0, {breakdown.p1_count} P1, and {breakdown.p2_count} P2 friction(s); "
        f"{len(flagged_thumbs)} thumbnail(s) flagged below {THUMB_PASS_THRESHOLD:.1f}/10 or blank/dark."
    )
    report = AuditReport(
        run_id=checkpoint.run_id,
        base_url=base_url,
        vlm_url=vlm_url,
        overall_score=breakdown.overall_score,
        score_breakdown=breakdown,
        executive_summary=summary,
        journeys=journeys,
        frictions=all_frictions,
        thumbnail_scores=thumbs,
        flagged_thumbnails=flagged_thumbs,
        metadata=checkpoint.metadata,
    )
    _atomic_write_text(report.model_dump_json(indent=2), report_json_path)
    _atomic_write_text(render_markdown_report(report), report_md_path)
    return report


# ---------------------------------------------------------------------------
# 5. Resilient behavioral_playwright.BP Wrapper & Telemetry Collector
# ---------------------------------------------------------------------------
def _human_bezier_points(
    start: Tuple[float, float],
    end: Tuple[float, float],
    steps: int = 10,
    jitter: float = 1.8,
) -> List[Tuple[float, float]]:
    sx, sy = start
    ex, ey = end
    dx, dy = ex - sx, ey - sy
    dist = math.hypot(dx, dy)
    if dist < 1.0 or steps <= 1:
        return [(ex, ey)]
    nx, ny = -dy / dist, dx / dist
    arc = min(36.0, dist * 0.16) * random.choice((-1.0, 1.0))
    c1 = (sx + dx * 0.30 + nx * arc * 0.6, sy + dy * 0.30 + ny * arc * 0.6)
    c2 = (sx + dx * 0.72 + nx * arc * 0.4, sy + dy * 0.72 + ny * arc * 0.4)
    pts: List[Tuple[float, float]] = []
    for i in range(1, steps + 1):
        t = i / float(steps)
        mt = 1.0 - t
        x = (mt**3) * sx + 3 * (mt**2) * t * c1[0] + 3 * mt * (t**2) * c2[0] + (t**3) * ex
        y = (mt**3) * sy + 3 * (mt**2) * t * c1[1] + 3 * mt * (t**2) * c2[1] + (t**3) * ey
        if i < steps:
            x += random.uniform(-jitter, jitter)
            y += random.uniform(-jitter, jitter)
        pts.append((round(x, 1), round(y, 1)))
    return pts


def _accepts_args(fn: Any, n_positional: int) -> bool:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return True
    positional = 0
    for p in sig.parameters.values():
        if p.kind == inspect.Parameter.VAR_POSITIONAL:
            return True
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD):
            positional += 1
    return positional >= n_positional


def _build_bp_config(viewport_w: int, viewport_h: int, is_mobile: bool, headless: bool) -> Any:
    if AutomationConfig is None:
        return None
    try:
        from behavioral_playwright.config.settings import BrowserConfig  # type: ignore[import-not-found]
        bcfg = BrowserConfig(
            headless=headless,
            width=viewport_w,
            height=viewport_h,
            extra_options={"is_mobile": is_mobile, "has_touch": is_mobile},
        )
        return AutomationConfig(browser=bcfg, humanize=True)
    except Exception:
        try:
            return AutomationConfig()
        except Exception:
            return None


_MAIN_TELEMETRY_JS = """
() => {
  const docEl = document.documentElement;
  const body = document.body;
  const overflow = Math.max(0, (docEl ? docEl.scrollWidth : 0) - window.innerWidth);
  const canvases = Array.from(document.querySelectorAll('canvas'));
  let canvasArea = 0;
  for (const c of canvases) {
    const r = c.getBoundingClientRect();
    canvasArea += Math.max(0, r.width) * Math.max(0, r.height);
  }
  let ttfb = 0;
  try {
    const nav = performance.getEntriesByType('navigation')[0];
    if (nav && nav.responseStart > nav.requestStart) {
      ttfb = nav.responseStart - nav.requestStart;
    }
  } catch (_) {}
  const h1 = document.querySelector('h1');
  const title = (document.title || '').trim().slice(0, 80);
  const h1Text = h1 ? (h1.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 80) : '';
  const bodyTextLen = body ? (body.innerText || '').trim().length : 0;
  return {
    ttfb_ms: Math.round(ttfb * 100) / 100,
    horizontal_overflow_px: Math.round(overflow * 100) / 100,
    canvas_count: canvases.length,
    canvas_area: Math.round(canvasArea),
    title,
    h1: h1Text,
    body_text_len: bodyTextLen,
    btn_count: document.querySelectorAll('button, [role="button"]').length,
    link_count: document.querySelectorAll('a[href]').length,
    url: location.href,
  };
}
"""

_FRAME_TELEMETRY_JS = """
() => {
  const root = document.getElementById('root') || document.getElementById('app') || document.body;
  const rootLen = root ? (root.innerHTML || '').length : 0;
  const canvases = Array.from(document.querySelectorAll('canvas'));
  let canvasArea = 0;
  for (const c of canvases) {
    const r = c.getBoundingClientRect();
    canvasArea += Math.max(0, r.width) * Math.max(0, r.height);
  }
  return {
    iframe_root_len: rootLen,
    canvas_count: canvases.length,
    canvas_area: Math.round(canvasArea),
  };
}
"""


class HumanBrowserSession:
    """Async browser wrapper using behavioral_playwright.BP with Playwright fallback."""

    def __init__(self, *, headless: bool = True, default_timeout_ms: int = 12000) -> None:
        self.headless = headless
        self.default_timeout_ms = default_timeout_ms
        self._bp: Any = None
        self._pw: Any = None
        self._browser: Any = None
        self._context: Any = None
        self.page: Any = None
        self.using_bp: bool = False
        self._cursor: Tuple[float, float] = (0.0, 0.0)
        self._last_ttfb_ms: float = 0.0
        self._console_errors: List[str] = []
        self._page_errors: List[str] = []

    async def start(
        self,
        viewport_w: int = 1440,
        viewport_h: int = 900,
        is_mobile: bool = False,
    ) -> None:
        if HAS_BP and BP is not None:
            try:
                cfg = _build_bp_config(viewport_w, viewport_h, is_mobile, self.headless)
                self._bp = BP(config=cfg) if cfg is not None else BP()
                await self._bp.boot()
                bp_page = getattr(self._bp, "page", None)
                if bp_page is None and hasattr(self._bp, "new_page"):
                    bp_page = await self._bp.new_page()
                raw = getattr(bp_page, "raw_page", None) or bp_page
                if raw is None or not hasattr(raw, "goto"):
                    raise RuntimeError("BP did not expose underlying Playwright page")
                self.page = raw
                self.using_bp = True
                await self._apply_viewport(viewport_w, viewport_h, is_mobile)
                self._attach_listeners(self.page)
                return
            except Exception as exc:
                logger.warning("BP boot failed (%s); falling back to raw Playwright.", exc)
                await self._safe_close_bp()

        from playwright.async_api import async_playwright

        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=self.headless,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        ctx_kwargs: Dict[str, Any] = {
            "viewport": {"width": viewport_w, "height": viewport_h},
            "is_mobile": is_mobile,
            "has_touch": is_mobile,
            "ignore_https_errors": True,
        }
        if is_mobile:
            ctx_kwargs["device_scale_factor"] = 2
        self._context = await self._browser.new_context(**ctx_kwargs)
        self.page = await self._context.new_page()
        self.page.set_default_timeout(self.default_timeout_ms)
        self.using_bp = False
        self._attach_listeners(self.page)

    async def _apply_viewport(self, w: int, h: int, is_mobile: bool) -> None:
        try:
            await self.page.set_viewport_size({"width": w, "height": h})
        except Exception:
            pass
        if is_mobile:
            try:
                cdp = await self.page.context.new_cdp_session(self.page)
                await cdp.send("Emulation.setDeviceMetricsOverride", {
                    "width": w, "height": h, "deviceScaleFactor": 2, "mobile": True,
                })
                await cdp.send("Emulation.setTouchEmulationEnabled", {"enabled": True})
            except Exception:
                pass

    def _attach_listeners(self, page: Any) -> None:
        def _on_console(msg: Any) -> None:
            try:
                mtype = msg.type() if callable(getattr(msg, "type", None)) else getattr(msg, "type", "")
                if str(mtype).lower() == "error":
                    txt = msg.text() if callable(getattr(msg, "text", None)) else str(getattr(msg, "text", ""))
                    if txt:
                        self._console_errors.append(txt[:300])
            except Exception:
                pass

        def _on_pageerror(err: Any) -> None:
            try:
                self._page_errors.append(str(err)[:300])
            except Exception:
                pass

        page.on("console", _on_console)
        page.on("pageerror", _on_pageerror)

    def reset_errors(self) -> None:
        self._console_errors.clear()
        self._page_errors.clear()

    async def goto(self, url: str) -> float:
        self.reset_errors()
        t0 = time.perf_counter()
        if self.using_bp and self._bp is not None:
            try:
                await self._bp.goto(url)
            except Exception:
                await self.page.goto(url, wait_until="domcontentloaded", timeout=self.default_timeout_ms)
        else:
            await self.page.goto(url, wait_until="domcontentloaded", timeout=self.default_timeout_ms)
        try:
            await self.page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        await asyncio.sleep(0.45)

        wall_ms = (time.perf_counter() - t0) * 1000.0
        ttfb = 0.0
        try:
            val = await self.page.evaluate(
                "() => { const n = performance.getEntriesByType('navigation')[0]; "
                "return (n && n.responseStart > n.requestStart) ? (n.responseStart - n.requestStart) : 0; }"
            )
            if isinstance(val, (int, float)) and val > 0:
                ttfb = float(val)
        except Exception:
            pass
        if ttfb <= 0 and self.using_bp and hasattr(self._bp, "measure_response_time_async"):
            try:
                probe = await self._bp.measure_response_time_async(url)
                if isinstance(probe, (int, float)) and probe > 0:
                    ttfb = float(probe)
            except Exception:
                pass
        self._last_ttfb_ms = round(ttfb if ttfb > 0 else wall_ms, 2)
        return self._last_ttfb_ms

    async def _move_mouse_human(self, target: Tuple[float, float], steps: int = 10) -> None:
        pts: Optional[List[Tuple[float, float]]] = None
        if self.using_bp and self._bp is not None:
            bio = getattr(self._bp, "biomechanics", None)
            gen = getattr(bio, "generate_trajectory", None) if bio is not None else None
            if callable(gen):
                try:
                    raw_pts = gen(start=self._cursor, end=target, steps=steps)
                    pts = [(float(p[0]), float(p[1])) for p in raw_pts]
                except Exception:
                    pts = None
        if not pts:
            pts = _human_bezier_points(self._cursor, target, steps=steps)
        for x, y in pts:
            await self.page.mouse.move(x, y)
            await asyncio.sleep(random.uniform(0.008, 0.02))
        self._cursor = pts[-1]

    async def human_hover(self, target: SelectorOrXY) -> bool:
        if isinstance(target, (tuple, list)) and len(target) >= 2:
            await self._move_mouse_human((float(target[0]), float(target[1])))
            return True
        if isinstance(target, dict) and "x" in target and "y" in target:
            await self._move_mouse_human((float(target["x"]), float(target["y"])))
            return True
        if isinstance(target, str):
            if self.using_bp and hasattr(self._bp, "hover"):
                try:
                    await self._bp.hover(target)
                    return True
                except Exception:
                    pass
            loc = self.page.locator(target).first
            box = await loc.bounding_box(timeout=4000)
            if box:
                await self._move_mouse_human((box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5))
                return True
            await loc.hover(timeout=4000)
            return True
        return False

    async def human_sweep_box(self, box: Dict[str, float], steps: int = 10) -> None:
        x0 = box["x"] + box["width"] * 0.15
        x1 = box["x"] + box["width"] * 0.85
        ymid = box["y"] + box["height"] * 0.50
        await self._move_mouse_human((x0, ymid), steps=6)
        await self._move_mouse_human((x1, ymid), steps=steps)
        await self._move_mouse_human((box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.35), steps=6)

    async def human_press(self, key: str, selector: Optional[str] = None) -> None:
        if self.using_bp and hasattr(self._bp, "keyboard_press"):
            kp = self._bp.keyboard_press
            try:
                if selector is not None and _accepts_args(kp, 2):
                    await kp(selector, key)
                    return
                if selector is None and _accepts_args(kp, 1) and not _accepts_args(kp, 2):
                    await kp(key)
                    return
            except Exception:
                pass
        if selector is not None:
            await self.page.locator(selector).first.press(key)
        else:
            await self.page.keyboard.press(key)

    async def human_scroll(self, delta_y: int) -> None:
        chunks = max(3, min(10, abs(delta_y) // 180))
        step = delta_y / float(chunks)
        for _ in range(chunks):
            await self.page.mouse.wheel(0, step)
            await asyncio.sleep(random.uniform(0.04, 0.09))

    async def resolve_preview_iframe(self) -> Tuple[Any, Optional[Dict[str, float]]]:
        """Return (frame, iframe_bounding_box) if a preview iframe is mounted."""
        for sel in (PREVIEW_IFRAME_SELECTOR, 'iframe[title*="preview" i]', "main iframe", "iframe"):
            try:
                loc = self.page.locator(sel).first
                if await loc.count() == 0 or not await loc.is_visible():
                    continue
                box = await loc.bounding_box()
                handle = await loc.element_handle()
                frame = await handle.content_frame() if handle else None
                if frame is not None:
                    return frame, box
            except Exception:
                continue
        return None, None

    async def collect_telemetry(self, notes: List[str], duration_ms: float) -> JourneyTelemetry:
        main_data: Dict[str, Any] = {}
        try:
            main_data = await self.page.evaluate(_MAIN_TELEMETRY_JS)
        except Exception as exc:
            notes.append(f"main_telemetry_err:{exc}")

        iframe_root_len = 0
        iframe_canvases = 0
        iframe_canvas_area = 0.0
        frame, _ = await self.resolve_preview_iframe()
        if frame is not None:
            try:
                fdata = await frame.evaluate(_FRAME_TELEMETRY_JS)
                iframe_root_len = int(fdata.get("iframe_root_len", 0))
                iframe_canvases = int(fdata.get("canvas_count", 0))
                iframe_canvas_area = float(fdata.get("canvas_area", 0.0))
            except Exception:
                pass

        dom_summary = (
            f"title={main_data.get('title', '')!r}; h1={main_data.get('h1', '')!r}; "
            f"body_chars={main_data.get('body_text_len', 0)}; btns={main_data.get('btn_count', 0)}; "
            f"links={main_data.get('link_count', 0)}; iframe_root_len={iframe_root_len}; "
            f"notes={'; '.join(notes[:8])}"
        )
        return JourneyTelemetry(
            ttfb_ms=float(main_data.get("ttfb_ms") or self._last_ttfb_ms or 0.0),
            console_errors=list(self._console_errors[:15]),
            page_errors=list(self._page_errors[:15]),
            horizontal_overflow_px=float(main_data.get("horizontal_overflow_px", 0.0)),
            iframe_root_len=iframe_root_len,
            canvas_count=int(main_data.get("canvas_count", 0)) + iframe_canvases,
            canvas_area=float(main_data.get("canvas_area", 0.0)) + iframe_canvas_area,
            dom_summary=dom_summary,
            final_url=str(main_data.get("url") or self.page.url),
            duration_ms=round(duration_ms, 1),
            interaction_notes=list(notes),
        )

    async def capture_screenshot_b64(self, max_width: int = 1024, jpeg_quality: int = 75) -> str:
        raw_png = await self.page.screenshot(type="png", full_page=False, timeout=12000)
        b64, _ = encode_image_bytes_b64(raw_png, max_width=max_width, jpeg_quality=jpeg_quality)
        return b64

    async def _safe_close_bp(self) -> None:
        if self._bp is not None:
            try:
                await self._bp.close()
            except Exception:
                pass
            self._bp = None

    async def close(self) -> None:
        await self._safe_close_bp()
        if self._context is not None:
            try:
                await self._context.close()
            except Exception:
                pass
            self._context = None
        if self._browser is not None:
            try:
                await self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._pw is not None:
            try:
                await self._pw.stop()
            except Exception:
                pass
            self._pw = None
        self.page = None


# ---------------------------------------------------------------------------
# 6. Resilient Locator Helper & 12 Real Human UX Journeys
# ---------------------------------------------------------------------------
async def _first_visible(scope: Any, factories: Sequence[Tuple[str, Callable[[Any], Any]]], timeout_ms: int = 1800) -> Tuple[Any, Optional[str]]:
    for label, fn in factories:
        try:
            loc = fn(scope).first
            if await loc.count() == 0:
                continue
            await loc.wait_for(state="visible", timeout=timeout_ms)
            return loc, label
        except Exception:
            continue
    return None, None


async def _j01_home(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/")
    await sess.human_scroll(600)
    await asyncio.sleep(0.3)
    await sess.human_scroll(-600)
    await asyncio.sleep(0.25)
    notes.append("scrolled_home_and_returned_to_hero")


async def _j02_explore(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/explore")
    p = sess.page
    pill, lbl = await _first_visible(p, [
        ("pill:Text", lambda s: s.locator("button, [role='tab']").filter(has_text="Text")),
        ("pill:any", lambda s: s.locator("main button").nth(1)),
    ])
    if pill:
        await pill.click()
        await asyncio.sleep(0.3)
        notes.append(f"clicked_pill:{lbl}")
    inp, lbl = await _first_visible(p, [
        ("searchbox", lambda s: s.get_by_role("searchbox")),
        ("search_input", lambda s: s.locator('input[placeholder*="search" i], input[type="search"], main input')),
    ])
    if inp:
        await inp.click()
        await inp.type("button", delay=45)
        await asyncio.sleep(0.35)
        notes.append(f"typed_search:{lbl}")
    card, _ = await _first_visible(p, [
        ("card", lambda s: s.locator("main a[href], main article").first),
    ])
    if card:
        box = await card.bounding_box()
        if box:
            await sess.human_hover((box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5))
            notes.append("hovered_explore_card")


async def _j03_reactbits_hub(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits")
    p = sess.page
    switched: List[str] = []
    for bg_name in ("Aurora", "Iridescence", "Silk"):
        btn, _ = await _first_visible(p, [
            (f"btn:{bg_name}", lambda s, n=bg_name: s.get_by_role("button", name=n)),
            (f"txt:{bg_name}", lambda s, n=bg_name: s.locator("button, [role='tab']").filter(has_text=n)),
        ], timeout_ms=1400)
        if btn:
            await btn.click()
            await asyncio.sleep(0.45)
            switched.append(bg_name)
    notes.append(f"bg_switched:{'->'.join(switched) or 'none'}")
    await sess.human_scroll(500)
    bento, _ = await _first_visible(p, [
        ("bento_card", lambda s: s.locator('main a[href*="/reactbits/"]').first),
    ])
    if bento:
        box = await bento.bounding_box()
        if box:
            await sess.human_sweep_box(box, steps=8)
            notes.append("hovered_bento")
    flt, _ = await _first_visible(p, [
        ("filter:Backgrounds", lambda s: s.locator("button, [role='tab']").filter(has_text="Backgrounds")),
        ("filter:Components", lambda s: s.locator("button, [role='tab']").filter(has_text="Components")),
    ])
    if flt:
        await flt.click()
        await asyncio.sleep(0.3)
        notes.append("clicked_directory_filter")


async def _j04_cmd_k_modal(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits")
    p = sess.page
    await p.locator("body").click(position={"x": 24, "y": 24})
    await sess.human_press("Control+k")
    await asyncio.sleep(0.35)
    modal_inp, _ = await _first_visible(p, [
        ("dialog_input", lambda s: s.locator('[role="dialog"] input, [cmdk-input], input[placeholder*="search" i]')),
    ], timeout_ms=2000)
    if not modal_inp:
        await sess.human_press("Meta+k")
        await asyncio.sleep(0.35)
        modal_inp, _ = await _first_visible(p, [
            ("dialog_input", lambda s: s.locator('[role="dialog"] input, [cmdk-input], input[placeholder*="search" i]')),
        ], timeout_ms=1500)
    if modal_inp:
        await modal_inp.fill("split")
        await asyncio.sleep(0.4)
        notes.append("typed_split_in_cmdk")
        res_item, _ = await _first_visible(p, [
            ("split_link", lambda s: s.locator('[role="dialog"] a[href*="split-text"], a[href*="split-text"]')),
            ("split_text", lambda s: s.locator('[role="dialog"] button:has-text("Split Text"), [cmdk-item]:has-text("Split Text")')),
        ], timeout_ms=2500)
        if res_item:
            await res_item.click()
            try:
                await p.wait_for_url("**/reactbits/text-animations/split-text*", timeout=6000)
            except Exception:
                pass
            await asyncio.sleep(0.4)
            notes.append(f"landed:{p.url}")
    else:
        notes.append("cmdk_modal_not_opened")


async def _j05_split_text(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits/text-animations/split-text")
    p = sess.page
    replay, _ = await _first_visible(p, [
        ("btn:Replay", lambda s: s.get_by_role("button", name="Replay")),
        ("aria:replay", lambda s: s.locator('button[aria-label*="replay" i], button[title*="replay" i]')),
    ])
    if replay:
        await replay.click()
        await asyncio.sleep(0.45)
        notes.append("clicked_replay")
    for tab_name in ("Code", "CLI", "Usage", "Preview"):
        tab, _ = await _first_visible(p, [
            (f"tab:{tab_name}", lambda s, t=tab_name: s.get_by_role("tab", name=t)),
            (f"btn:{tab_name}", lambda s, t=tab_name: s.locator("button").filter(has_text=t)),
        ], timeout_ms=1400)
        if tab:
            await tab.click()
            await asyncio.sleep(0.3)
            notes.append(f"tab:{tab_name}")
            if tab_name == "Code":
                js_btn, _ = await _first_visible(p, [
                    ("btn:JS", lambda s: s.get_by_role("button", name="JS", exact=True)),
                    ("txt:JS", lambda s: s.locator("button").filter(has_text="JS")),
                ], timeout_ms=1200)
                if js_btn:
                    await js_btn.click()
                    await asyncio.sleep(0.25)
                    notes.append("toggled_TS_to_JS")
    await sess.human_scroll(450)
    rows = await p.locator("table tbody tr").count()
    notes.append(f"props_table_rows:{rows}")
    await sess.human_scroll(-450)


async def _j06_dock(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits/components/dock")
    _, box = await sess.resolve_preview_iframe()
    if box:
        await sess.human_sweep_box(box, steps=14)
        notes.append("swept_dock_iframe")
    else:
        await sess.human_sweep_box({"x": 360, "y": 240, "width": 720, "height": 340}, steps=12)
        notes.append("swept_dock_main")


async def _j07_aurora(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits/backgrounds/aurora")
    p = sess.page
    slider, _ = await _first_visible(p, [
        ("range_input", lambda s: s.locator('input[type="range"]')),
        ("role_slider", lambda s: s.get_by_role("slider")),
    ], timeout_ms=2000)
    if slider:
        box = await slider.bounding_box()
        if box:
            await sess.human_hover((box["x"] + box["width"] * 0.7, box["y"] + box["height"] * 0.5))
            await p.mouse.click(box["x"] + box["width"] * 0.7, box["y"] + box["height"] * 0.5)
            await asyncio.sleep(0.35)
            notes.append("adjusted_customize_slider")
    else:
        notes.append("slider_not_found")


async def _j08_splash_cursor(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits/animations/splash-cursor")
    _, box = await sess.resolve_preview_iframe()
    target = box or {"x": 360, "y": 180, "width": 720, "height": 420}
    await sess.human_sweep_box(target, steps=16)
    await asyncio.sleep(0.3)
    notes.append("swept_splash_cursor_canvas")


async def _j09_spotlight_card(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits/components/spotlight-card")
    _, box = await sess.resolve_preview_iframe()
    target = box or {"x": 420, "y": 200, "width": 600, "height": 360}
    await sess.human_sweep_box(target, steps=12)
    await asyncio.sleep(0.25)
    notes.append("swept_spotlight_card")


async def _j10_warm_tooltip(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits/micro/warm-tooltip")
    frame, box = await sess.resolve_preview_iframe()
    if frame is not None:
        trig, _ = await _first_visible(frame, [
            ("trigger_btn", lambda s: s.locator("button, [role='button'], a")),
        ], timeout_ms=1800)
        if trig:
            await trig.hover()
            await asyncio.sleep(0.35)
            notes.append("hovered_tooltip_trigger_in_iframe")
            return
    if box:
        await sess.human_hover((box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5))
        await asyncio.sleep(0.35)
        notes.append("hovered_tooltip_iframe_center")


async def _j11_reactbits_mobile(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits")
    await sess.human_scroll(400)
    await asyncio.sleep(0.25)
    await sess.human_scroll(-400)
    notes.append("mobile_390x844_hub_scroll_checked")


async def _j12_blur_text_mobile(sess: HumanBrowserSession, base_url: str, notes: List[str]) -> None:
    await sess.goto(f"{base_url}/reactbits/text-animations/blur-text")
    p = sess.page
    drawer_btn, lbl = await _first_visible(p, [
        ("aria:menu|sidebar|components", lambda s: s.locator('button[aria-label*="menu" i], button[aria-label*="sidebar" i], button[aria-label*="nav" i]')),
        ("txt:Components|Menu", lambda s: s.locator("button").filter(has_text="Components")),
    ], timeout_ms=1800)
    if drawer_btn:
        await drawer_btn.click()
        await asyncio.sleep(0.35)
        notes.append(f"opened_mobile_drawer:{lbl}")
    else:
        notes.append("mobile_drawer_trigger_not_matched")


JourneySpec = Tuple[str, str, str, int, int, bool, str, Callable[[HumanBrowserSession, str, List[str]], Coroutine[Any, Any, None]]]

JOURNEY_SPECS: List[JourneySpec] = [
    ("J01_home_desktop", "/", "Home Desktop Hero & Scroll", 1440, 900, False, "Verify crisp hero, nav hierarchy, scroll polish, and zero layout defects.", _j01_home),
    ("J02_explore_desktop", "/explore", "Explore Pills, Search & Card Hover", 1440, 900, False, "Verify category pills, search filtering, and card hover polish.", _j02_explore),
    ("J03_reactbits_hub", "/reactbits", "React Bits Hub WebGL BG & Bento", 1440, 900, False, "Verify obsidian hero, WebGL bg switches (Aurora/Iridescence/Silk), stats strip, bento hover, and directory filter.", _j03_reactbits_hub),
    ("J04_cmd_k_modal", "/reactbits", "Cmd+K / Ctrl+K Search Navigation", 1440, 900, False, "Verify Ctrl+K search modal opens, filters 'split', and navigates to /reactbits/text-animations/split-text.", _j04_cmd_k_modal),
    ("J05_split_text_detail", "/reactbits/text-animations/split-text", "Split Text Tabs, Replay & Props", 1440, 900, False, "Verify Preview+Replay, Code (TS->JS), CLI, Usage tabs, and Props table.", _j05_split_text),
    ("J06_dock_hover", "/reactbits/components/dock", "Dock Icon Human Hover Sweep", 1440, 900, False, "Verify Dock renders cleanly and responds smoothly to human hover sweep.", _j06_dock),
    ("J07_aurora_customize", "/reactbits/backgrounds/aurora", "Aurora WebGL & Customize Slider", 1440, 900, False, "Verify full-bleed WebGL Aurora canvas renders brightly and Customize sliders respond.", _j07_aurora),
    ("J08_splash_cursor", "/reactbits/animations/splash-cursor", "Splash Cursor Mouse Sweep", 1440, 900, False, "Verify Splash Cursor fluid stage responds to human mouse sweep with zero errors.", _j08_splash_cursor),
    ("J09_spotlight_card", "/reactbits/components/spotlight-card", "Spotlight Card Hover Response", 1440, 900, False, "Verify Spotlight Card renders and shows smooth spotlight hover response.", _j09_spotlight_card),
    ("J10_warm_tooltip", "/reactbits/micro/warm-tooltip", "Warm Tooltip Hover Visibility", 1440, 900, False, "Verify Warm Tooltip trigger hover reveals crisp, unclipped tooltip.", _j10_warm_tooltip),
    ("J11_reactbits_mobile", "/reactbits", "React Bits Hub Mobile (390x844)", 390, 844, True, "Verify mobile hero layout, zero horizontal overflow, and readable typography.", _j11_reactbits_mobile),
    ("J12_blur_text_mobile", "/reactbits/text-animations/blur-text", "Blur Text Mobile Drawer & Fit", 390, 844, True, "Verify mobile sidebar drawer opens cleanly and tabs/preview fit 390x844 viewport.", _j12_blur_text_mobile),
]


async def run_journeys(
    *,
    vlm_client: ResilientVLMClient,
    base_url: str,
    checkpoint: StepCheckpoint,
    checkpoint_path: Path,
    headless: bool = True,
) -> None:
    desktop_specs = [s for s in JOURNEY_SPECS if not s[5]]
    mobile_specs = [s for s in JOURNEY_SPECS if s[5]]

    for group_name, specs, vw, vh, is_mobile in (
        ("desktop_1440x900", desktop_specs, 1440, 900, False),
        ("mobile_390x844", mobile_specs, 390, 844, True),
    ):
        pending = [s for s in specs if not checkpoint.has_journey(s[0])]
        if not pending:
            logger.info("[%s] All %d journeys already checkpointed; skipping.", group_name, len(specs))
            continue

        sess = HumanBrowserSession(headless=headless)
        await sess.start(viewport_w=vw, viewport_h=vh, is_mobile=is_mobile)
        try:
            for jid, route, step_name, w, h, _mob, goal, fn in pending:
                logger.info("Running journey %s (%s %dx%d)...", jid, route, w, h)
                notes: List[str] = []
                t0 = time.perf_counter()
                try:
                    await fn(sess, base_url.rstrip("/"), notes)
                    dur_ms = (time.perf_counter() - t0) * 1000.0
                    telemetry = await sess.collect_telemetry(notes, dur_ms)
                    shot_b64 = await sess.capture_screenshot_b64(max_width=1024, jpeg_quality=75)
                    req = UxEvaluateRequest(
                        route=route,
                        step_name=step_name,
                        goal=goal,
                        dom_summary=telemetry.dom_summary,
                        metrics={
                            "ttfb_ms": telemetry.ttfb_ms,
                            "console_errors": len(telemetry.console_errors),
                            "page_errors": len(telemetry.page_errors),
                            "horizontal_overflow_px": telemetry.horizontal_overflow_px,
                            "iframe_root_len": telemetry.iframe_root_len,
                            "canvas_count": telemetry.canvas_count,
                            "canvas_area": telemetry.canvas_area,
                        },
                        screenshot_b64=shot_b64,
                    )
                    evaluation = await vlm_client.evaluate_ux(req)
                    status: Literal["passed", "warning", "failed", "error"] = "passed"
                    if evaluation.is_blank_or_broken or evaluation.ux_score_10 < 5.0:
                        status = "failed"
                    elif evaluation.ux_score_10 < 8.0 or telemetry.horizontal_overflow_px > 2:
                        status = "warning"
                    rec = JourneyRecord(
                        journey_id=jid,
                        route=route,
                        step_name=step_name,
                        viewport=f"{w}x{h}",
                        goal=goal,
                        status=status,
                        telemetry=telemetry,
                        evaluation=evaluation,
                    )
                except Exception as exc:
                    logger.error("Journey %s failed: %s", jid, exc)
                    rec = JourneyRecord(
                        journey_id=jid,
                        route=route,
                        step_name=step_name,
                        viewport=f"{w}x{h}",
                        goal=goal,
                        status="error",
                        error=f"{type(exc).__name__}: {exc}",
                    )
                checkpoint.record_journey(rec)
                save_checkpoint_atomic(checkpoint, checkpoint_path)
        finally:
            await sess.close()


# ---------------------------------------------------------------------------
# 7. Mode 2: 237 React Bits Thumbnails Batch Scorer
# ---------------------------------------------------------------------------
def _parse_thumb_meta(path: Path) -> Tuple[str, str, str]:
    stem = path.stem
    parts = stem.split("__")
    if len(parts) >= 3:
        category = parts[1]
        title = parts[2].replace("-", " ").title()
    elif len(parts) == 2:
        category = parts[0]
        title = parts[1].replace("-", " ").title()
    else:
        category = "reactbits"
        title = stem.replace("-", " ").title()
    return stem, title, category


async def run_thumbs_audit(
    *,
    vlm_client: ResilientVLMClient,
    thumbs_dir: Path,
    checkpoint: StepCheckpoint,
    checkpoint_path: Path,
    batch_size: int = 6,
) -> None:
    eff_batch = max(1, min(6, batch_size))
    if not thumbs_dir.exists():
        logger.warning("Thumbs directory not found: %s", thumbs_dir)
        return

    rb_pngs = sorted(thumbs_dir.glob("reactbits__*.png"))
    if not rb_pngs:
        rb_pngs = sorted(thumbs_dir.glob("*.png"))
    logger.info("Found %d thumbnails in %s (batch_size=%d)", len(rb_pngs), thumbs_dir, eff_batch)

    total_batches = math.ceil(len(rb_pngs) / eff_batch) if rb_pngs else 0
    for b_idx in range(total_batches):
        batch_id = f"thumb_batch_{b_idx:04d}"
        if checkpoint.has_thumb_batch(batch_id):
            continue
        chunk = rb_pngs[b_idx * eff_batch : (b_idx + 1) * eff_batch]
        items: List[ThumbItem] = []
        meta_by_id: Dict[str, Tuple[str, str]] = {}
        for p in chunk:
            tid, title, cat = _parse_thumb_meta(p)
            b64, _ = encode_image_bytes_b64(p.read_bytes(), max_width=1024, jpeg_quality=75)
            items.append(ThumbItem(id=tid, title=title, category=cat, image_b64=b64))
            meta_by_id[tid] = (title, cat)

        req = BatchScoreThumbsRequest(items=items)
        resp = await vlm_client.batch_score_thumbs(req)
        enriched: List[ThumbScoreResult] = []
        for r in resp.results:
            title, cat = meta_by_id.get(r.id, ("", ""))
            enriched.append(r.model_copy(update={"title": title, "category": cat}))

        checkpoint.record_thumb_batch(batch_id, enriched)
        save_checkpoint_atomic(checkpoint, checkpoint_path)
        logger.info("Scored %s (%d/%d batches)", batch_id, b_idx + 1, total_batches)


# ---------------------------------------------------------------------------
# 8. CLI Entrypoint
# ---------------------------------------------------------------------------
def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Asset Studio & /reactbits Human-UX Auditor (BP + Colab L4 Qwen2.5-VL)"
    )
    parser.add_argument("--vlm-url", required=True, help="Colab cloudflared tunnel URL (https://*.trycloudflare.com)")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Local Asset Studio URL (default: http://127.0.0.1:3000)")
    parser.add_argument("--mode", choices=["all", "journeys", "thumbs"], default="all", help="Audit mode")
    parser.add_argument("--resume", action="store_true", help="Resume from existing checkpoint JSON")
    parser.add_argument("--thumbs-dir", type=Path, default=DEFAULT_THUMBS_DIR, help="Path to React Bits thumbnails directory")
    parser.add_argument("--batch-size", type=int, default=6, help="Thumbnails per VLM batch request (1..6)")
    parser.add_argument("--checkpoint-path", type=Path, default=DEFAULT_CHECKPOINT_PATH, help="Atomic checkpoint JSON path")
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON_PATH, help="Final JSON report path")
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD_PATH, help="Final Markdown report path")
    parser.add_argument("--headed", action="store_true", help="Run browser in headed mode instead of headless")
    return parser


async def async_main(args: argparse.Namespace) -> int:
    checkpoint = load_checkpoint(args.checkpoint_path, resume=args.resume)
    async with ResilientVLMClient(args.vlm_url) as vlm_client:
        health = await vlm_client.healthz()
        logger.info("VLM /healthz OK: %s", json.dumps(health))
        checkpoint.metadata["vlm_health"] = health

        if args.mode in ("all", "journeys"):
            await run_journeys(
                vlm_client=vlm_client,
                base_url=args.base_url,
                checkpoint=checkpoint,
                checkpoint_path=args.checkpoint_path,
                headless=not args.headed,
            )
        if args.mode in ("all", "thumbs"):
            await run_thumbs_audit(
                vlm_client=vlm_client,
                thumbs_dir=args.thumbs_dir,
                checkpoint=checkpoint,
                checkpoint_path=args.checkpoint_path,
                batch_size=args.batch_size,
            )

    report = write_dual_reports(
        checkpoint,
        base_url=args.base_url,
        vlm_url=args.vlm_url,
        report_json_path=args.report_json,
        report_md_path=args.report_md,
    )
    print(f"\n[AUDIT COMPLETE] Overall Score: {report.overall_score:.2f}/100 (Grade {report.score_breakdown.grade})")
    print(f"  JSON Report: {args.report_json}")
    print(f"  MD   Report: {args.report_md}")
    return 0


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()
    raise SystemExit(asyncio.run(async_main(args)))


if __name__ == "__main__":
    main()
