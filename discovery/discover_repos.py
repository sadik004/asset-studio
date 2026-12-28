"""GitHub open-source discovery for shadcn/ui, Motion, and 3D Web UI repositories.

Uses authenticated GitHub CLI token in memory (never written to disk or stdout),
deduplicates repositories in O(1) via dict[str, GitHubRepoDTO], enforces an explicit
permissive license gate, and writes real empirical counts to disk.
"""

from __future__ import annotations

import csv
import json
import random
import subprocess
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx
from pydantic import BaseModel, Field

ALLOWED_LICENSES = frozenset(
    {"MIT", "Apache-2.0", "ISC", "BSD-2-Clause", "BSD-3-Clause"}
)

OUT_DIR = Path(__file__).resolve().parent

SEARCH_BUCKETS: List[Tuple[str, str, int]] = [
    # (bucket_name, GitHub search query, max_pages of 100)
    ("shadcn", "topic:shadcn-ui stars:>200 fork:false archived:false", 2),
    ("shadcn", "topic:shadcn-ui stars:50..200 fork:false archived:false", 2),
    ("shadcn", "topic:shadcn-ui stars:15..49 fork:false archived:false", 2),
    ("shadcn_blocks", "shadcn blocks stars:>20 fork:false archived:false", 2),
    ("shadcn_registry", "shadcn registry components stars:>10 fork:false archived:false", 2),
    ("tailwind_ui", "topic:radix-ui tailwindcss stars:>50 fork:false archived:false", 1),
    ("motion_ui", "topic:framer-motion ui components stars:>30 fork:false archived:false", 2),
    ("motion_ui", "topic:aceternity-ui fork:false archived:false", 1),
    ("motion_ui", "gsap react tailwind components stars:>20 fork:false archived:false", 1),
    ("3d_r3f", "topic:react-three-fiber stars:>100 fork:false archived:false", 2),
    ("3d_r3f", "topic:react-three-fiber ui OR components stars:>15 fork:false archived:false", 2),
    ("3d_three", "topic:threejs react components stars:>30 fork:false archived:false", 2),
    ("3d_shader", "topic:glsl react OR threejs stars:>20 fork:false archived:false", 1),
    ("3d_shader", "topic:webgl react ui OR components stars:>20 fork:false archived:false", 1),
    ("3d_spline", "spline react nextjs tailwind stars:>15 fork:false archived:false", 1),
]


class GitHubRepoDTO(BaseModel):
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


def _fetch_search_page(
    client: httpx.Client,
    query: str,
    page: int,
    max_retries: int = 4,
) -> Tuple[List[dict], int, str]:
    params = {
        "q": query,
        "sort": "stars",
        "order": "desc",
        "per_page": 100,
        "page": page,
    }
    base_delay = 2.0
    for attempt in range(max_retries):
        resp = client.get("https://api.github.com/search/repositories", params=params)
        remaining = resp.headers.get("x-ratelimit-remaining", "?")
        if resp.status_code == 200:
            data = resp.json()
            return data.get("items", []), int(data.get("total_count", 0)), remaining
        if resp.status_code in (403, 429, 502, 503):
            reset_ts = resp.headers.get("x-ratelimit-reset")
            if resp.status_code in (403, 429) and remaining == "0" and reset_ts:
                wait_s = max(1.0, float(reset_ts) - time.time() + 1.5)
            else:
                cap = min(60.0, base_delay * (2 ** attempt))
                wait_s = random.uniform(0.0, cap)
            print(f"  [backoff] HTTP {resp.status_code} rem={remaining} sleeping {wait_s:.1f}s")
            time.sleep(wait_s)
            continue
        print(f"  [warn] HTTP {resp.status_code} for q={query!r} page={page}: {resp.text[:200]}")
        return [], 0, remaining
    print(f"  [warn] Exhausted retries for q={query!r} page={page}")
    return [], 0, "?"


def main() -> int:
    token = _get_gh_token()
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "asset-discovery/1.0",
    }

    repos_by_name: Dict[str, GitHubRepoDTO] = {}
    bucket_sets: Dict[str, set[str]] = {}
    query_stats: List[Dict[str, object]] = []
    warnings: List[str] = []

    with httpx.Client(headers=headers, timeout=25.0) as client:
        for bucket, query, max_pages in SEARCH_BUCKETS:
            fetched_for_query = 0
            api_total = 0
            for page in range(1, max_pages + 1):
                items, total_count, remaining = _fetch_search_page(client, query, page)
                if page == 1:
                    api_total = total_count
                if not items:
                    break
                fetched_for_query += len(items)
                for raw in items:
                    full_name = raw["full_name"]
                    lic_spdx = (raw.get("license") or {}).get("spdx_id")
                    allowed = bool(lic_spdx in ALLOWED_LICENSES)
                    if full_name not in repos_by_name:
                        repos_by_name[full_name] = GitHubRepoDTO(
                            full_name=full_name,
                            html_url=raw["html_url"],
                            description=(raw.get("description") or "").replace("\n", " ").strip()[:240],
                            default_branch=raw.get("default_branch") or "main",
                            stars=int(raw.get("stargazers_count") or 0),
                            forks=int(raw.get("forks_count") or 0),
                            language=raw.get("language") or "",
                            license=lic_spdx,
                            license_allowed=allowed,
                            buckets=[bucket],
                            topics=list(raw.get("topics") or []),
                            pushed_at=raw.get("pushed_at") or "",
                            size_kb=int(raw.get("size") or 0),
                        )
                        bucket_sets[full_name] = {bucket}
                    elif bucket not in bucket_sets[full_name]:
                        bucket_sets[full_name].add(bucket)
                        repos_by_name[full_name].buckets.append(bucket)

                print(f"[{bucket}] p{page}: +{len(items)} (api_total={api_total}, rem={remaining})")
                if len(items) < 100:
                    break
                # Stay safely under 30 search req/min authenticated limit
                time.sleep(2.1)

            if fetched_for_query == 0:
                warnings.append(f"Zero results returned for query: {query}")
            query_stats.append(
                {
                    "bucket": bucket,
                    "query": query,
                    "api_total_count": api_total,
                    "fetched": fetched_for_query,
                }
            )
            time.sleep(2.1)

    all_repos = sorted(repos_by_name.values(), key=lambda r: r.stars, reverse=True)
    allowed_repos = [r for r in all_repos if r.license_allowed]
    license_counts = Counter(r.license or "NONE" for r in all_repos)
    allowed_bucket_counts = Counter(b for r in allowed_repos for b in r.buckets)
    total_bucket_counts = Counter(b for r in all_repos for b in r.buckets)
    lang_counts = Counter(r.language or "UNKNOWN" for r in allowed_repos)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "repos_allowed.json").write_text(
        json.dumps([r.model_dump() for r in allowed_repos], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "repos_all_meta.json").write_text(
        json.dumps(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "total_unique_repos": len(all_repos),
                "allowed_license_repos": len(allowed_repos),
                "rejected_license_repos": len(all_repos) - len(allowed_repos),
                "allowed_license_ratio": round(len(allowed_repos) / len(all_repos), 4) if all_repos else 0.0,
                "license_breakdown": dict(license_counts.most_common()),
                "total_by_bucket": dict(total_bucket_counts.most_common()),
                "allowed_by_bucket": dict(allowed_bucket_counts.most_common()),
                "allowed_languages": dict(lang_counts.most_common(12)),
                "query_stats": query_stats,
                "warnings": warnings,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    csv_path = OUT_DIR / "repos_allowed.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["full_name", "stars", "license", "buckets", "language", "default_branch", "size_kb", "pushed_at", "html_url", "description"]
        )
        for r in allowed_repos:
            writer.writerow(
                [r.full_name, r.stars, r.license, "|".join(r.buckets), r.language, r.default_branch, r.size_kb, r.pushed_at, r.html_url, r.description]
            )

    print("\n=== DISCOVERY SUMMARY ===")
    print(f"Total unique repos found:    {len(all_repos)}")
    print(f"Permissive-license allowed:  {len(allowed_repos)} ({(len(allowed_repos)/len(all_repos)*100) if all_repos else 0:.1f}%)")
    print(f"Rejected (None/GPL/other):   {len(all_repos) - len(allowed_repos)}")
    print(f"License breakdown (top 8):   {dict(license_counts.most_common(8))}")
    print(f"Allowed by bucket:           {dict(allowed_bucket_counts.most_common())}")
    print(f"Saved: {OUT_DIR / 'repos_allowed.json'}, {csv_path}, {OUT_DIR / 'repos_all_meta.json'}")
    if warnings:
        print(f"Warnings: {warnings}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
