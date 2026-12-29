"""Export all 237 local React Bits components from reactbits.jsonl into a clean,
permanent, 100% offline directory tree + standalone shadcn registry JSONs at:
    E:\\Asset\\reactbits_offline_vault\\
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

SRC_JSONL = Path(r"E:\Asset\picked_components\by_site\reactbits.jsonl")
OUT_ROOT = Path(r"E:\Asset\reactbits_offline_vault")


def to_kebab(text: str) -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", text)
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s or "component"


def extract_slug(docs_url: str, title: str, comp_id: str) -> str:
    if docs_url:
        try:
            parts = [p for p in urlparse(docs_url).path.split("/") if p]
            if parts:
                return to_kebab(parts[-1])
        except Exception:
            pass
    return to_kebab(title or comp_id)


def safe_rel_path(rel: str) -> Path:
    parts = [p for p in Path(rel.replace("\\", "/")).parts if p not in ("", ".", "..")]
    return Path(*parts) if parts else Path("index.tsx")


def main() -> int:
    if not SRC_JSONL.is_file():
        print(f"ERROR: Source JSONL not found: {SRC_JSONL}")
        return 1

    registry_dir = OUT_ROOT / "registry"
    registry_dir.mkdir(parents=True, exist_ok=True)

    manifest_entries: list[dict] = []
    by_category: dict[str, int] = {}
    written_files = 0
    seen_slugs: set[str] = set()

    for line in SRC_JSONL.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        comp_id = str(item.get("id", "")).strip()
        category = str(item.get("category", "components")).strip().lower()
        title = str(item.get("title") or item.get("name") or comp_id)
        slug = extract_slug(str(item.get("docs_url", "")), title, comp_id)
        if slug in seen_slugs:
            slug = f"{category}-{slug}"
        seen_slugs.add(slug)

        files = item.get("files") or []
        saved_paths: list[str] = []
        reg_files: list[dict] = []

        for f in files:
            rel = safe_rel_path(str(f.get("path") or f"{title}.tsx"))
            content = str(f.get("content") or "")
            dest = OUT_ROOT / category / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
            written_files += 1
            saved_paths.append(str(dest.relative_to(OUT_ROOT)).replace("\\", "/"))
            reg_files.append(
                {
                    "path": f"components/reactbits/{rel.as_posix()}",
                    "content": content,
                    "type": str(f.get("type") or "registry:component"),
                }
            )

        # Write standalone shadcn-compatible registry JSON
        reg_payload = {
            "$schema": "https://ui.shadcn.com/schema/registry-item.json",
            "name": slug,
            "type": "registry:component",
            "title": title,
            "description": str(item.get("description") or ""),
            "dependencies": list(item.get("dependencies") or []),
            "devDependencies": list(item.get("dev_dependencies") or []),
            "registryDependencies": list(item.get("registry_dependencies") or []),
            "files": reg_files,
        }
        (registry_dir / f"{slug}.json").write_text(
            json.dumps(reg_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        by_category[category] = by_category.get(category, 0) + 1
        manifest_entries.append(
            {
                "id": comp_id,
                "slug": slug,
                "title": title,
                "category": category,
                "description": str(item.get("description") or ""),
                "dependencies": list(item.get("dependencies") or []),
                "line_count": int(item.get("line_count") or 0),
                "files": saved_paths,
                "registry_json": f"registry/{slug}.json",
            }
        )

    manifest_entries.sort(key=lambda x: (x["category"], x["title"].lower()))
    manifest = {
        "total_components": len(manifest_entries),
        "total_source_files": written_files,
        "categories": by_category,
        "components": manifest_entries,
    }
    (OUT_ROOT / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    readme = [
        "# React Bits — 100% Offline Permanent Vault",
        "",
        f"- **Total Components:** {len(manifest_entries)}",
        f"- **Total Source Files:** {written_files}",
        "- **Offline shadcn Registry JSONs:** `registry/<slug>.json`",
        "",
        "## Categories",
        *[f"- `{cat}`: {cnt} components" for cat, cnt in sorted(by_category.items())],
        "",
        "## Local Install (Zero Internet Dependency on reactbits.dev)",
        "```bash",
        "npx shadcn@latest add http://127.0.0.1:3000/api/reactbits/registry/<slug>",
        "```",
        "",
        "Or copy any `.tsx` file directly from `<category>/<ComponentName>/`.",
    ]
    (OUT_ROOT / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")

    print(f"Exported {len(manifest_entries)} components ({written_files} files) -> {OUT_ROOT}")
    print(f"Categories: {by_category}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
