from __future__ import annotations

import re
from typing import Literal

from config import HIGH_PRECISION_BUCKETS
from models import RepoInputDTO

_NON_REACT_LANGUAGES: frozenset[str] = frozenset(
    {
        "python",
        "go",
        "rust",
        "java",
        "c",
        "c++",
        "c#",
        "php",
        "ruby",
        "swift",
        "kotlin",
        "dart",
        "vue",
        "svelte",
        "angular",
        "shell",
    }
)

_AWESOME_RE = re.compile(r"(^|[-_/])awesome([-_/]|$)|\bcurated\s+list\b", re.I)
_DOCS_ONLY_RE = re.compile(
    r"\b(cheatsheet|cheat-sheet|roadmap|interview|notes|ebook|books|tutorials?|docs-only)\b",
    re.I,
)
_BOILERPLATE_RE = re.compile(
    r"\b(boilerplate|starter-kit|starter-template|create-react-app|cra-template|"
    r"hello-world|my-app|portfolio-template|nextjs-starter|vite-starter)\b",
    re.I,
)

_MAGIC_ACETERNITY_STRONG_SIGNALS: tuple[str, ...] = (
    "aceternity",
    "magicui",
    "magic-ui",
    "shadcn",
    "framer-motion",
    "motion/react",
    "bento",
    "spotlight",
    "marquee",
    "shimmer",
    "aurora",
    "meteors",
    "beam",
    "sparkles",
    "animated-card",
    "ui-components",
)

def _repo_buckets(repo: RepoInputDTO) -> set[str]:
    return {b.strip() for b in (repo.bucket or "").split("|") if b.strip()}


def classify_phase(repo: RepoInputDTO) -> Literal["A", "B", "C"]:
    buckets = _repo_buckets(repo)
    in_high_precision = bool(buckets & HIGH_PRECISION_BUCKETS)
    if in_high_precision:
        return "A"
    if buckets and buckets != {"magic_aceternity"}:
        return "B"
    return "C"

def _combined_text(repo: RepoInputDTO) -> str:
    topics = " ".join(repo.topics)
    return f"{repo.full_name} {repo.description} {topics}".lower()

def check_magic_aceternity_relevance(repo: RepoInputDTO) -> tuple[bool, str | None]:
    text = _combined_text(repo)
    hits = sum(1 for kw in _MAGIC_ACETERNITY_STRONG_SIGNALS if kw in text)
    if hits < 2:
        return False, "magic_aceternity_low_relevance"
    if repo.stars < 10 and "registry" not in text and "component" not in text:
        return False, "magic_aceternity_low_signal"
    return True, None

def filter_repo_noise(repo: RepoInputDTO) -> tuple[bool, str | None]:
    lang = repo.language.strip().lower()
    text = _combined_text(repo)

    if lang in _NON_REACT_LANGUAGES and "react" not in text:
        return False, f"non_react_language:{lang}"

    if _AWESOME_RE.search(repo.full_name) or _AWESOME_RE.search(repo.description):
        return False, "awesome_list_repo"

    if _DOCS_ONLY_RE.search(text) and "component" not in text and "ui" not in text:
        return False, "docs_only_repo"

    if _BOILERPLATE_RE.search(text) and "component" not in text and "registry" not in text:
        return False, "boilerplate_repo"

    buckets = _repo_buckets(repo)
    if buckets == {"magic_aceternity"}:
        ok, reason = check_magic_aceternity_relevance(repo)
        if not ok:
            return False, reason

    return True, None
