#!/usr/bin/env python3
"""Scrape the remaining 7 large React/TSX UI repos from the 120 5k+ star catalog into shard 124."""

from __future__ import annotations

import gzip
import json
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scrape_5k_missing_repos as base

BIG7_REPOS: list[str] = [
    "mantinedev/mantine",
    "pmndrs/react-three-fiber",
    "Semantic-Org/Semantic-UI-React",
    "segmentio/evergreen",
    "grommet/grommet",
    "primefaces/primereact",
    "chakra-ui/ark",
]

SHARD_NAME = "components_part_124.jsonl"
SHARD_PATH = base.COMPONENTS_DIR / SHARD_NAME
QUEUE_OUT = Path(r"E:\tmp\new_5k_big7_queue.json.gz")


def main() -> int:
    # Override shard name in base module so update_index_and_manifest uses shard 124
    base.NEW_SHARD_NAME = SHARD_NAME
    already = base.load_already_scraped_repos()
    meta = base.load_repo_meta()

    all_records = []
    repo_stats = []

    with httpx.Client(headers={"User-Agent": "asset-studio-scraper/1.0"}, timeout=120.0) as client:
        for repo_name in BIG7_REPOS:
            key = repo_name.lower()
            if key in already:
                print(f"[SKIP already scraped] {repo_name}", flush=True)
                continue
            info = meta.get(key)
            if not info:
                print(f"[SKIP not in CSV] {repo_name}", flush=True)
                continue
            t0 = time.time()
            print(f"[FETCH] {info['full_name']} (*{info['stars']}, branch={info['branch']})...", flush=True)
            tb = base.download_tarball(client, info["full_name"], info["branch"])
            if not tb:
                print(f"  [MISS] failed to download {info['full_name']}", flush=True)
                continue
            comps = base.extract_components(info, tb, max_per_repo=180)
            elapsed = round(time.time() - t0, 1)
            print(f"  [OK] {len(comps)} React components extracted ({len(tb)//1024}KB tarball, {elapsed}s)", flush=True)
            repo_stats.append((info["full_name"], info["stars"], len(comps)))
            all_records.extend(comps)

    dedup = {r["id"]: r for r in all_records}
    final_records = list(dedup.values())

    with SHARD_PATH.open("w", encoding="utf-8") as f:
        for rec in final_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    base.update_index_and_manifest(final_records)

    queue = [
        {"id": r["id"], "cat": r["category"], "name": r["name"], "repo": r["repo"], "stars": r["stars"]}
        for r in sorted(final_records, key=lambda x: -x["stars"])
    ]
    with gzip.open(QUEUE_OUT, "wt", encoding="utf-8") as gz:
        json.dump({"queue": queue}, gz)

    print(f"\n=== BIG 7 SCRAPE SUMMARY ===")
    print(f"Repos scraped: {len(repo_stats)}")
    print(f"New unique React components: {len(final_records)} -> {SHARD_PATH}")
    print(f"Render queue: {QUEUE_OUT} ({QUEUE_OUT.stat().st_size} bytes)")
    print("Top categories:", Counter(r["category"] for r in final_records).most_common(12))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
