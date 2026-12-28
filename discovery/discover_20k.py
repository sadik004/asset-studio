"""Resumable 20k+ GitHub UI / Motion / 3D repository discovery engine.

- Checkpoints all crawl state in E:\\tmp\\github_discovery.db (SQLite WAL) OUTSIDE
  the Google Drive synced E:\\Asset folder so Drive Desktop never locks .db-wal/.db-shm.
- Automatically slices any GitHub Search query returning total_count > 950 by
  created:YYYY-MM-DD..YYYY-MM-DD date windows to bypass GitHub's 1,000-result cap.
- Uses authenticated `gh auth token` strictly in memory (never written to disk/stdout).
- Periodically exports clean CSV/JSON summaries into E:\\Asset\\discovery\\.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sqlite3
import subprocess
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx
from pydantic import BaseModel, Field

ALLOWED_LICENSES = frozenset(
    {"MIT", "Apache-2.0", "ISC", "BSD-2-Clause", "BSD-3-Clause"}
)

OUT_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = Path(r"E:\tmp\github_discovery.db")

BASE_TERMS: List[Tuple[str, str]] = [
    # Shadcn & Tailwind & Radix ecosystem
    ("shadcn", "topic:shadcn-ui"),
    ("shadcn", "topic:shadcn"),
    ("shadcn_blocks", "shadcn blocks"),
    ("shadcn_registry", "shadcn registry"),
    ("shadcn_components", "shadcn components"),
    ("radix_ui", "topic:radix-ui"),
    ("tailwind_ui", "topic:tailwindcss ui components"),
    ("tailwind_ui", "topic:tailwind-css components"),
    ("tailwind_blocks", "tailwind landing page react"),
    ("tailwind_dashboard", "topic:tailwindcss dashboard react"),
    ("magic_aceternity", "topic:aceternity-ui"),
    ("magic_aceternity", "topic:magicui"),
    ("magic_aceternity", "magicui OR aceternity components"),
    ("component_library", "topic:ui-components react"),
    ("component_library", "topic:component-library react"),
    ("component_library", "topic:design-system react"),
    ("component_library", "topic:react-components"),
    ("component_library", "topic:ui-library react"),
    ("ui_kit", "topic:ui-kit react"),
    ("bento_hero", "bento grid react tailwind"),
    ("saas_ui", "saas landing page nextjs tailwind"),
    # Motion / high-pro animation ecosystem
    ("framer_motion", "topic:framer-motion"),
    ("framer_motion", "framer-motion tailwind"),
    ("gsap", "topic:gsap react"),
    ("gsap", "gsap nextjs tailwind"),
    ("motion_ui", "topic:web-animation react"),
    ("motion_ui", "lenis framer-motion OR gsap"),
    # 3D Web UI / WebGL / Shader ecosystem
    ("3d_r3f", "topic:react-three-fiber"),
    ("3d_r3f", "topic:r3f"),
    ("3d_drei", "@react-three/drei"),
    ("3d_three", "topic:threejs react"),
    ("3d_three", "topic:three-js react"),
    ("3d_portfolio", "3d portfolio threejs react"),
    ("3d_website", "topic:3d-website"),
    ("3d_shader", "topic:glsl react OR threejs"),
    ("3d_shader", "topic:shader react OR threejs"),
    ("3d_shader", "topic:webgl react"),
    ("3d_spline", "spline react OR nextjs"),
    ("3d_canvas", "canvas background react tailwind"),
    ("3d_particles", "particles react threejs OR tsparticles"),
]

STAR_SLICES: List[str] = [
    "stars:>=500",
    "stars:200..499",
    "stars:100..199",
    "stars:50..99",
    "stars:25..49",
    "stars:10..24",
    "stars:5..9",
]

NOISE_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("awesome_list", re.compile(r"(?:^|/)(?:awesome[-_]|curated[-_])", re.I)),
    ("vue_nuxt", re.compile(r"\b(?:vue|nuxt|vuetify|shadcn-vue|quasar)\b", re.I)),
    ("svelte", re.compile(r"\b(?:svelte|sveltekit|shadcn-svelte)\b", re.I)),
    ("angular", re.compile(r"\b(?:angular|primeng)\b", re.I)),
    ("flutter_dart", re.compile(r"\b(?:flutter|dart)\b", re.I)),
    ("react_native", re.compile(r"\b(?:react-native|react native|expo|nativewind)\b", re.I)),
    ("mobile_native", re.compile(r"\b(?:swiftui|jetpack compose|kotlin)\b", re.I)),
    ("backend_template", re.compile(r"\b(?:fastapi|django|laravel|spring boot|nestjs)\b", re.I)),
]


class RepoRowDTO(BaseModel):
    full_name: str
    html_url: str
    description: str = ""
    default_branch: str = "main"
    stars: int = 0
    forks: int = 0
    language: str = ""
    license: Optional[str] = None
    license_allowed: bool = False
    buckets: List[str] = Field(default_factory=list)
    topics: List[str] = Field(default_factory=list)
    pushed_at: str = ""
    size_kb: int = 0
    is_react_candidate: bool = True
    noise_reason: str = ""


def _classify_noise(full_name: str, description: str, language: str, topics: List[str]) -> Tuple[bool, str]:
    lang = (language or "").lower()
    if lang in {"vue", "svelte", "dart", "swift", "kotlin", "java", "go", "rust", "php", "ruby", "python", "c#", "c++"}:
        # Allow JS/TS/CSS/HTML/GLSL/empty; flag clearly non-React languages
        return False, f"lang:{lang}"
    haystack = f"{full_name} {description} {' '.join(topics)}"
    for reason, pat in NOISE_PATTERNS:
        if pat.search(haystack):
            return False, reason
    return True, ""


def _get_gh_token() -> str:
    proc = subprocess.run(
        ["gh", "auth", "token"],
        capture_output=True,
        text=True,
        check=True,
    )
    token = proc.stdout.strip()
    if not token:
        raise RuntimeError("gh auth token returned empty output.")
    return token


def _init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS repos (
            full_name TEXT PRIMARY KEY,
            html_url TEXT,
            description TEXT,
            default_branch TEXT,
            stars INTEGER,
            forks INTEGER,
            language TEXT,
            license TEXT,
            license_allowed INTEGER,
            buckets_json TEXT,
            topics_json TEXT,
            pushed_at TEXT,
            size_kb INTEGER,
            is_react_candidate INTEGER,
            noise_reason TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS query_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bucket TEXT NOT NULL,
            query TEXT UNIQUE NOT NULL,
            date_start TEXT,
            date_end TEXT,
            status TEXT DEFAULT 'pending',
            api_total_count INTEGER DEFAULT 0,
            fetched_count INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    return conn


def _seed_queue(conn: sqlite3.Connection) -> None:
    existing = conn.execute("SELECT COUNT(*) FROM query_queue").fetchone()[0]
    if existing > 0:
        return
    rows = []
    for bucket, term in BASE_TERMS:
        for stars in STAR_SLICES:
            q = f"{term} {stars} fork:false archived:false"
            rows.append((bucket, q, None, None))
    conn.executemany(
        "INSERT OR IGNORE INTO query_queue (bucket, query, date_start, date_end) VALUES (?, ?, ?, ?)",
        rows,
    )
    conn.commit()


def _upsert_repo(conn: sqlite3.Connection, bucket: str, raw: dict) -> bool:
    full_name = raw["full_name"]
    existing = conn.execute(
        "SELECT buckets_json FROM repos WHERE full_name = ?",
        (full_name,),
    ).fetchone()
    if existing:
        buckets = json.loads(existing[0] or "[]")
        if bucket not in buckets:
            buckets.append(bucket)
            conn.execute(
                "UPDATE repos SET buckets_json = ? WHERE full_name = ?",
                (json.dumps(buckets), full_name),
            )
        return False

    lic_spdx = (raw.get("license") or {}).get("spdx_id")
    allowed = 1 if lic_spdx in ALLOWED_LICENSES else 0
    desc = (raw.get("description") or "").replace("\n", " ").strip()[:240]
    lang = raw.get("language") or ""
    topics = list(raw.get("topics") or [])
    is_react, noise_reason = _classify_noise(full_name, desc, lang, topics)

    dto = RepoRowDTO(
        full_name=full_name,
        html_url=raw["html_url"],
        description=desc,
        default_branch=raw.get("default_branch") or "main",
        stars=int(raw.get("stargazers_count") or 0),
        forks=int(raw.get("forks_count") or 0),
        language=lang,
        license=lic_spdx,
        license_allowed=bool(allowed),
        buckets=[bucket],
        topics=topics,
        pushed_at=raw.get("pushed_at") or "",
        size_kb=int(raw.get("size") or 0),
        is_react_candidate=is_react,
        noise_reason=noise_reason,
    )
    conn.execute(
        """INSERT OR IGNORE INTO repos (
            full_name, html_url, description, default_branch, stars, forks,
            language, license, license_allowed, buckets_json, topics_json,
            pushed_at, size_kb, is_react_candidate, noise_reason
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            dto.full_name,
            dto.html_url,
            dto.description,
            dto.default_branch,
            dto.stars,
            dto.forks,
            dto.language,
            dto.license,
            1 if dto.license_allowed else 0,
            json.dumps(dto.buckets),
            json.dumps(dto.topics),
            dto.pushed_at,
            dto.size_kb,
            1 if dto.is_react_candidate else 0,
            dto.noise_reason,
        ),
    )
    return True


def _fetch_page(
    client: httpx.Client,
    query: str,
    page: int,
    max_retries: int = 5,
) -> Tuple[List[dict], int, int]:
    params = {
        "q": query,
        "sort": "stars",
        "order": "desc",
        "per_page": 100,
        "page": page,
    }
    for attempt in range(max_retries):
        try:
            resp = client.get("https://api.github.com/search/repositories", params=params)
        except httpx.HTTPError as exc:
            wait_s = random.uniform(0.5, min(30.0, 2.0 * (2 ** attempt)))
            print(f"  [net-retry] {exc.__class__.__name__} sleep {wait_s:.1f}s", flush=True)
            time.sleep(wait_s)
            continue

        rem_str = resp.headers.get("x-ratelimit-remaining")
        rem = int(rem_str) if rem_str and rem_str.isdigit() else 10
        reset_str = resp.headers.get("x-ratelimit-reset")
        if resp.status_code == 200:
            data = resp.json()
            return data.get("items", []), int(data.get("total_count", 0)), rem
        if resp.status_code in (403, 429, 502, 503):
            if resp.status_code in (403, 429) and rem == 0 and reset_str:
                wait_s = max(2.0, float(reset_str) - time.time() + 2.0)
            else:
                wait_s = random.uniform(1.0, min(60.0, 3.0 * (2 ** attempt)))
            print(f"  [backoff] HTTP {resp.status_code} rem={rem} sleep {wait_s:.1f}s", flush=True)
            time.sleep(wait_s)
            continue
        if resp.status_code == 422:
            # e.g., pagination beyond 1,000 results
            return [], 0, rem
        print(f"  [warn] HTTP {resp.status_code} q={query!r} p={page}: {resp.text[:160]}", flush=True)
        return [], 0, rem
    return [], 0, 0


def _split_date_range(bucket: str, query: str, start_s: Optional[str], end_s: Optional[str]) -> List[Tuple[str, str, str, str]]:
    start_d = date.fromisoformat(start_s) if start_s else date(2019, 1, 1)
    end_d = date.fromisoformat(end_s) if end_s else date.today()
    span_days = (end_d - start_d).days
    if span_days <= 30:
        return []
    mid_d = start_d + timedelta(days=span_days // 2)
    base_q = re.sub(r"\s*created:\S+", "", query).strip()
    q1 = f"{base_q} created:{start_d.isoformat()}..{mid_d.isoformat()}"
    q2 = f"{base_q} created:{(mid_d + timedelta(days=1)).isoformat()}..{end_d.isoformat()}"
    return [
        (bucket, q1, start_d.isoformat(), mid_d.isoformat()),
        (bucket, q2, (mid_d + timedelta(days=1)).isoformat(), end_d.isoformat()),
    ]


def _export_snapshot(conn: sqlite3.Connection, db_path: Path) -> Dict[str, object]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    total = conn.execute("SELECT COUNT(*) FROM repos").fetchone()[0]
    allowed = conn.execute("SELECT COUNT(*) FROM repos WHERE license_allowed = 1").fetchone()[0]
    react_allowed = conn.execute(
        "SELECT COUNT(*) FROM repos WHERE license_allowed = 1 AND is_react_candidate = 1"
    ).fetchone()[0]
    done_q = conn.execute("SELECT COUNT(*) FROM query_queue WHERE status = 'done'").fetchone()[0]
    pend_q = conn.execute("SELECT COUNT(*) FROM query_queue WHERE status = 'pending'").fetchone()[0]
    split_q = conn.execute("SELECT COUNT(*) FROM query_queue WHERE status = 'split'").fetchone()[0]

    lic_rows = conn.execute("SELECT COALESCE(license, 'NONE'), COUNT(*) FROM repos GROUP BY COALESCE(license, 'NONE') ORDER BY COUNT(*) DESC LIMIT 12").fetchall()
    noise_rows = conn.execute("SELECT noise_reason, COUNT(*) FROM repos WHERE license_allowed = 1 AND is_react_candidate = 0 GROUP BY noise_reason ORDER BY COUNT(*) DESC").fetchall()

    bucket_counter: Counter[str] = Counter()
    react_bucket_counter: Counter[str] = Counter()
    for bjson, is_react in conn.execute("SELECT buckets_json, is_react_candidate FROM repos WHERE license_allowed = 1"):
        for b in json.loads(bjson or "[]"):
            bucket_counter[b] += 1
            if is_react:
                react_bucket_counter[b] += 1

    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "db_path": str(db_path),
        "total_unique_repos": total,
        "allowed_license_repos": allowed,
        "allowed_react_candidates": react_allowed,
        "allowed_non_react_flagged": allowed - react_allowed,
        "rejected_license_repos": total - allowed,
        "allowed_license_ratio": round(allowed / total, 4) if total else 0.0,
        "queries_done": done_q,
        "queries_pending": pend_q,
        "queries_split": split_q,
        "license_breakdown": {k: v for k, v in lic_rows},
        "allowed_by_bucket": dict(bucket_counter.most_common()),
        "react_candidates_by_bucket": dict(react_bucket_counter.most_common()),
        "non_react_noise_breakdown": {k: v for k, v in noise_rows},
    }
    (OUT_DIR / "discovery_20k_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    csv_path = OUT_DIR / "repos_allowed_20k.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow([
            "full_name", "stars", "license", "is_react_candidate", "noise_reason",
            "buckets", "language", "default_branch", "size_kb", "pushed_at", "html_url", "description",
        ])
        for row in conn.execute(
            """SELECT full_name, stars, license, is_react_candidate, noise_reason,
                      buckets_json, language, default_branch, size_kb, pushed_at, html_url, description
               FROM repos WHERE license_allowed = 1 ORDER BY is_react_candidate DESC, stars DESC"""
        ):
            w.writerow([
                row[0], row[1], row[2], row[3], row[4],
                "|".join(json.loads(row[5] or "[]")), row[6], row[7], row[8], row[9], row[10], row[11],
            ])
    return meta


def main() -> int:
    parser = argparse.ArgumentParser(description="Resumable 20k+ GitHub UI/Motion/3D repo discovery.")
    parser.add_argument("--target-allowed", type=int, default=20000, help="Stop once allowed permissive-license repos reach this count.")
    parser.add_argument("--target-total", type=int, default=35000, help="Hard stop on total unique repos discovered.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH, help="Local non-synced SQLite WAL DB path.")
    parser.add_argument("--export-every", type=int, default=15, help="Export CSV/JSON snapshot every N completed queries.")
    args = parser.parse_args()

    token = _get_gh_token()
    conn = _init_db(args.db_path)
    _seed_queue(conn)

    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "asset-discovery-20k/1.0",
    }

    processed = 0
    with httpx.Client(headers=headers, timeout=25.0) as client:
        while True:
            total = conn.execute("SELECT COUNT(*) FROM repos").fetchone()[0]
            allowed = conn.execute("SELECT COUNT(*) FROM repos WHERE license_allowed = 1").fetchone()[0]
            if allowed >= args.target_allowed or total >= args.target_total:
                print(f"[TARGET REACHED] total={total} allowed={allowed}", flush=True)
                break

            qrow = conn.execute(
                "SELECT id, bucket, query, date_start, date_end FROM query_queue WHERE status = 'pending' ORDER BY id ASC LIMIT 1"
            ).fetchone()
            if not qrow:
                print("[QUEUE EXHAUSTED]", flush=True)
                break

            qid, bucket, query, dstart, dend = qrow
            items, api_total, rem = _fetch_page(client, query, 1)
            if api_total > 950:
                children = _split_date_range(bucket, query, dstart, dend)
                if children:
                    conn.executemany(
                        "INSERT OR IGNORE INTO query_queue (bucket, query, date_start, date_end) VALUES (?, ?, ?, ?)",
                        children,
                    )
                    conn.execute(
                        "UPDATE query_queue SET status = 'split', api_total_count = ? WHERE id = ?",
                        (api_total, qid),
                    )
                    conn.commit()
                    print(f"[SPLIT] {bucket} total={api_total} -> {len(children)} date shards (rem={rem})", flush=True)
                    time.sleep(2.1 if rem > 2 else 6.0)
                    continue

            added = 0
            fetched = len(items)
            for raw in items:
                if _upsert_repo(conn, bucket, raw):
                    added += 1
            conn.commit()

            max_pages = min(10, (api_total + 99) // 100) if api_total > 0 else 1
            for page in range(2, max_pages + 1):
                if rem <= 2:
                    time.sleep(5.0)
                else:
                    time.sleep(2.1)
                p_items, _, rem = _fetch_page(client, query, page)
                if not p_items:
                    break
                fetched += len(p_items)
                for raw in p_items:
                    if _upsert_repo(conn, bucket, raw):
                        added += 1
                conn.commit()
                if len(p_items) < 100:
                    break

            conn.execute(
                "UPDATE query_queue SET status = 'done', api_total_count = ?, fetched_count = ? WHERE id = ?",
                (api_total, fetched, qid),
            )
            conn.commit()
            processed += 1

            total_now = conn.execute("SELECT COUNT(*) FROM repos").fetchone()[0]
            allowed_now = conn.execute("SELECT COUNT(*) FROM repos WHERE license_allowed = 1").fetchone()[0]
            react_now = conn.execute(
                "SELECT COUNT(*) FROM repos WHERE license_allowed = 1 AND is_react_candidate = 1"
            ).fetchone()[0]
            print(
                f"[{processed}] {bucket} | api={api_total} +{added} new | total={total_now} allowed={allowed_now} react={react_now} | rem={rem}",
                flush=True,
            )

            if processed % args.export_every == 0:
                _export_snapshot(conn, args.db_path)

            time.sleep(2.1 if rem > 2 else 6.0)

    meta = _export_snapshot(conn, args.db_path)
    print("\n=== FINAL 20K DISCOVERY SUMMARY ===")
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
