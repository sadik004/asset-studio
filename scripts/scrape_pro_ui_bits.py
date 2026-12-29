from __future__ import annotations

import asyncio
import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx
from pydantic import BaseModel, Field

OUT_DIR = Path(r"E:\Asset\picked_components")
BY_SITE_DIR = OUT_DIR / "by_site"
CONCURRENCY = 16
TIMEOUT_SEC = 20.0
MAX_RETRIES = 4


class ScrapedFileDTO(BaseModel):
    path: str
    content: str
    type: str = "registry:ui"
    target: Optional[str] = None


class ScrapedComponentDTO(BaseModel):
    id: str
    site: str
    name: str
    title: str
    category: str
    description: str = ""
    source_url: str
    docs_url: Optional[str] = None
    dependencies: List[str] = Field(default_factory=list)
    dev_dependencies: List[str] = Field(default_factory=list)
    registry_dependencies: List[str] = Field(default_factory=list)
    files: List[ScrapedFileDTO] = Field(default_factory=list)
    line_count: int = 0
    scraped_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class SiteSummaryDTO(BaseModel):
    site: str
    discovered: int
    scraped: int
    failed: int
    categories: Dict[str, int] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)


def _to_pascal(slug: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in slug.split("-") if part)


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


async def _fetch_json_with_backoff(
    client: httpx.AsyncClient,
    url: str,
    semaphore: asyncio.Semaphore,
    warnings: List[str],
) -> Optional[dict]:
    async with semaphore:
        base_delay = 0.4
        cap_delay = 8.0
        for attempt in range(MAX_RETRIES):
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    if isinstance(data, dict):
                        return data
                    warnings.append(f"non-dict json: {url}")
                    return None
                if resp.status_code == 404:
                    return None
                if resp.status_code in (429, 500, 502, 503, 504):
                    sleep_s = random.uniform(0, min(cap_delay, base_delay * (2**attempt)))
                    await asyncio.sleep(sleep_s)
                    continue
                warnings.append(f"http {resp.status_code}: {url}")
                return None
            except Exception as exc:
                if attempt == MAX_RETRIES - 1:
                    warnings.append(f"error {type(exc).__name__} on {url}: {exc}")
                    return None
                sleep_s = random.uniform(0, min(cap_delay, base_delay * (2**attempt)))
                await asyncio.sleep(sleep_s)
        return None


def _parse_registry_item(
    site: str,
    slug: str,
    category: str,
    source_url: str,
    docs_url: Optional[str],
    payload: dict,
) -> Optional[ScrapedComponentDTO]:
    raw_files = payload.get("files") or []
    files: List[ScrapedFileDTO] = []
    line_count = 0
    for f in raw_files:
        if not isinstance(f, dict):
            continue
        content = f.get("content") or ""
        if not content.strip():
            continue
        fpath = f.get("path") or f.get("name") or f"{slug}.tsx"
        files.append(
            ScrapedFileDTO(
                path=str(fpath),
                content=str(content),
                type=str(f.get("type") or "registry:ui"),
                target=str(f["target"]) if f.get("target") else None,
            )
        )
        line_count += content.count("\n") + 1
    if not files:
        return None

    name = str(payload.get("name") or slug)
    title = str(payload.get("title") or name)
    desc = str(payload.get("description") or "")
    deps = [str(d) for d in (payload.get("dependencies") or []) if d]
    dev_deps = [str(d) for d in (payload.get("devDependencies") or []) if d]
    reg_deps = [str(d) for d in (payload.get("registryDependencies") or []) if d]

    return ScrapedComponentDTO(
        id=f"{site}__{_slugify(category)}__{_slugify(name)}",
        site=site,
        name=name,
        title=title,
        category=category,
        description=desc,
        source_url=source_url,
        docs_url=docs_url,
        dependencies=deps,
        dev_dependencies=dev_deps,
        registry_dependencies=reg_deps,
        files=files,
        line_count=line_count,
    )


async def scrape_reactbits(
    client: httpx.AsyncClient, semaphore: asyncio.Semaphore
) -> Tuple[List[ScrapedComponentDTO], SiteSummaryDTO]:
    site = "reactbits"
    warnings: List[str] = []
    r = await client.get("https://reactbits.dev/llms.txt")
    r.raise_for_status()
    pattern = re.compile(
        r"\[([^\]]+)\]\(https://(?:www\.)?reactbits\.dev/([a-z0-9-]+)/([a-z0-9-]+)\)"
    )
    seen: set[str] = set()
    targets: List[Tuple[str, str, str, str]] = []
    for title, category, slug in pattern.findall(r.text):
        if category in ("get-started", "skills", "r"):
            continue
        key = f"{category}/{slug}"
        if key in seen:
            continue
        seen.add(key)
        pascal = _to_pascal(slug)
        url = f"https://reactbits.dev/r/{pascal}-TS-TW"
        docs = f"https://reactbits.dev/{category}/{slug}"
        targets.append((slug, category, url, docs))

    async def _one(item: Tuple[str, str, str, str]) -> Optional[ScrapedComponentDTO]:
        slug, category, url, docs = item
        data = await _fetch_json_with_backoff(client, url, semaphore, warnings)
        if not data:
            return None
        return _parse_registry_item(site, slug, category, url, docs, data)

    results = await asyncio.gather(*(_one(t) for t in targets))
    comps = [c for c in results if c is not None]
    cats: Dict[str, int] = {}
    for c in comps:
        cats[c.category] = cats.get(c.category, 0) + 1
    summary = SiteSummaryDTO(
        site=site,
        discovered=len(targets),
        scraped=len(comps),
        failed=len(targets) - len(comps),
        categories=dict(sorted(cats.items())),
        warnings=warnings[:20],
    )
    return comps, summary


async def scrape_aceternity(
    client: httpx.AsyncClient, semaphore: asyncio.Semaphore
) -> Tuple[List[ScrapedComponentDTO], SiteSummaryDTO]:
    site = "aceternity"
    warnings: List[str] = []
    r = await client.get("https://ui.aceternity.com/registry/index.json")
    r.raise_for_status()
    index = r.json()
    items = index.get("items") or []
    seen: set[str] = set()
    targets: List[Tuple[str, str, str, str]] = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        etype = str(entry.get("type") or "registry:ui").replace("registry:", "")
        url = f"https://ui.aceternity.com/registry/{name}.json"
        docs = f"https://ui.aceternity.com/components/{name}"
        targets.append((name, etype, url, docs))

    async def _one(item: Tuple[str, str, str, str]) -> Optional[ScrapedComponentDTO]:
        slug, category, url, docs = item
        data = await _fetch_json_with_backoff(client, url, semaphore, warnings)
        if not data:
            return None
        return _parse_registry_item(site, slug, category, url, docs, data)

    results = await asyncio.gather(*(_one(t) for t in targets))
    comps = [c for c in results if c is not None]
    cats: Dict[str, int] = {}
    for c in comps:
        cats[c.category] = cats.get(c.category, 0) + 1
    summary = SiteSummaryDTO(
        site=site,
        discovered=len(targets),
        scraped=len(comps),
        failed=len(targets) - len(comps),
        categories=dict(sorted(cats.items())),
        warnings=warnings[:20],
    )
    return comps, summary


async def scrape_animata(
    client: httpx.AsyncClient, semaphore: asyncio.Semaphore
) -> Tuple[List[ScrapedComponentDTO], SiteSummaryDTO]:
    site = "animata"
    warnings: List[str] = []
    r = await client.get("https://animata.design/llms.txt")
    r.raise_for_status()
    matches = re.findall(r"/docs/([a-z0-9-]+)/([a-z0-9-]+)", r.text)
    seen: set[str] = set()
    targets: List[Tuple[str, str, str, str]] = []
    for category, slug in matches:
        key = f"{category}/{slug}"
        if key in seen:
            continue
        seen.add(key)
        url = f"https://animata.design/r/{category}/{slug}.json"
        docs = f"https://animata.design/docs/{category}/{slug}"
        targets.append((slug, category, url, docs))

    async def _one(item: Tuple[str, str, str, str]) -> Optional[ScrapedComponentDTO]:
        slug, category, url, docs = item
        data = await _fetch_json_with_backoff(client, url, semaphore, warnings)
        if not data:
            return None
        return _parse_registry_item(site, slug, category, url, docs, data)

    results = await asyncio.gather(*(_one(t) for t in targets))
    comps = [c for c in results if c is not None]
    cats: Dict[str, int] = {}
    for c in comps:
        cats[c.category] = cats.get(c.category, 0) + 1
    summary = SiteSummaryDTO(
        site=site,
        discovered=len(targets),
        scraped=len(comps),
        failed=len(targets) - len(comps),
        categories=dict(sorted(cats.items())),
        warnings=warnings[:20],
    )
    return comps, summary


async def scrape_animate_ui(
    client: httpx.AsyncClient, semaphore: asyncio.Semaphore
) -> Tuple[List[ScrapedComponentDTO], SiteSummaryDTO]:
    site = "animate-ui"
    warnings: List[str] = []
    r = await client.get("https://animate-ui.com/llms.txt")
    r.raise_for_status()
    paths = sorted(set(re.findall(r"\(/docs/([a-z0-9/-]+)\)", r.text)))
    targets: List[Tuple[str, str, str, str]] = []
    for p in paths:
        parts = [x for x in p.split("/") if x]
        if len(parts) < 2:
            continue
        reg_name = "-".join(parts)
        category = parts[0]
        url = f"https://animate-ui.com/r/{reg_name}.json"
        docs = f"https://animate-ui.com/docs/{p}"
        targets.append((reg_name, category, url, docs))

    async def _one(item: Tuple[str, str, str, str]) -> Optional[ScrapedComponentDTO]:
        slug, category, url, docs = item
        data = await _fetch_json_with_backoff(client, url, semaphore, warnings)
        if not data:
            return None
        return _parse_registry_item(site, slug, category, url, docs, data)

    results = await asyncio.gather(*(_one(t) for t in targets))
    comps = [c for c in results if c is not None]
    cats: Dict[str, int] = {}
    for c in comps:
        cats[c.category] = cats.get(c.category, 0) + 1
    summary = SiteSummaryDTO(
        site=site,
        discovered=len(targets),
        scraped=len(comps),
        failed=len(targets) - len(comps),
        categories=dict(sorted(cats.items())),
        warnings=warnings[:20],
    )
    return comps, summary


async def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    BY_SITE_DIR.mkdir(parents=True, exist_ok=True)

    semaphore = asyncio.Semaphore(CONCURRENCY)
    headers = {
        "User-Agent": "AssetStudio-PersonalVault/1.0 (+public-registry-sync)",
        "Accept": "application/json, text/plain, */*",
    }
    all_comps: List[ScrapedComponentDTO] = []
    summaries: List[SiteSummaryDTO] = []

    async with httpx.AsyncClient(
        follow_redirects=True, timeout=TIMEOUT_SEC, headers=headers
    ) as client:
        for fn in (scrape_reactbits, scrape_aceternity, scrape_animata, scrape_animate_ui):
            comps, summary = await fn(client, semaphore)
            all_comps.extend(comps)
            summaries.append(summary)
            site_path = BY_SITE_DIR / f"{summary.site}.jsonl"
            with site_path.open("w", encoding="utf-8") as fh:
                for comp in comps:
                    fh.write(comp.model_dump_json() + "\n")
            print(
                f"[{summary.site}] discovered={summary.discovered} "
                f"scraped={summary.scraped} failed={summary.failed}"
            )

    catalog_path = OUT_DIR / "pro_bits_catalog.jsonl"
    with catalog_path.open("w", encoding="utf-8") as fh:
        for comp in all_comps:
            fh.write(comp.model_dump_json() + "\n")

    summary_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_components": len(all_comps),
        "total_lines_of_code": sum(c.line_count for c in all_comps),
        "sites": [s.model_dump() for s in summaries],
    }
    (OUT_DIR / "pro_bits_summary.json").write_text(
        json.dumps(summary_payload, indent=2), encoding="utf-8"
    )
    print(
        f"DONE: total_components={len(all_comps)} "
        f"total_loc={summary_payload['total_lines_of_code']} -> {catalog_path}"
    )


if __name__ == "__main__":
    asyncio.run(main())
