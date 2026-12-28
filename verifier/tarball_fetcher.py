from __future__ import annotations

import asyncio
import io
import random
import tarfile
from pathlib import PurePosixPath

import httpx

from config import MAX_COMPONENT_BYTES
from models import RepoInputDTO

_RETRY_STATUSES: frozenset[int] = frozenset({403, 429, 503})
_MAX_ATTEMPTS: int = 4
_BASE_BACKOFF_S: float = 1.0
_MAX_BACKOFF_S: float = 30.0

_KEEP_CODE_EXTS: tuple[str, ...] = (".tsx", ".jsx", ".glsl", ".vert", ".frag")
_KEEP_CONFIG_NAMES: frozenset[str] = frozenset(
    {"package.json", "components.json", "registry.json"}
)
_KEEP_LICENSE_PREFIXES: tuple[str, ...] = ("license", "copying", "unlicense")

def _should_keep_file(rel_path: str, size: int) -> bool:
    if size <= 0 or size > MAX_COMPONENT_BYTES:
        return False
    parts = PurePosixPath(rel_path).parts
    if not parts:
        return False
    name = parts[-1].lower()
    depth = len(parts)

    if depth <= 2 and name.startswith(_KEEP_LICENSE_PREFIXES):
        return True
    if depth <= 3 and name in _KEEP_CONFIG_NAMES:
        return True
    if name.endswith(_KEEP_CODE_EXTS):
        return True
    return False

def _strip_tar_root(member_name: str) -> str:
    cleaned = member_name.lstrip("./")
    if "/" not in cleaned:
        return ""
    return cleaned.split("/", 1)[1]

def _extract_tarball_memory(raw_bytes: bytes) -> tuple[dict[str, bytes], set[str]]:
    files: dict[str, bytes] = {}
    all_paths: set[str] = set()

    with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode="r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            rel_path = _strip_tar_root(member.name)
            if not rel_path:
                continue
            all_paths.add(rel_path)
            if not _should_keep_file(rel_path, member.size):
                continue
            extracted = tf.extractfile(member)
            if extracted is not None:
                files[rel_path] = extracted.read()

    return files, all_paths

def _compute_backoff(attempt: int, retry_after: str | None) -> float:
    if retry_after:
        try:
            val = float(retry_after.strip())
            if val > 0:
                return min(val, _MAX_BACKOFF_S)
        except ValueError:
            pass
    ceiling = min(_MAX_BACKOFF_S, _BASE_BACKOFF_S * (2**attempt))
    return random.uniform(0.1, ceiling)

def _branch_candidates(default_branch: str) -> list[str]:
    ordered: list[str] = []
    for branch in (default_branch.strip(), "main", "master"):
        if branch and branch not in ordered:
            ordered.append(branch)
    return ordered

async def fetch_repo_tarball(
    client: httpx.AsyncClient,
    repo: RepoInputDTO,
    sem: asyncio.Semaphore,
) -> tuple[dict[str, bytes], set[str], str, int, str | None]:
    last_status = 0
    last_branch = repo.default_branch or "main"
    last_error: str | None = None

    for branch in _branch_candidates(repo.default_branch):
        last_branch = branch
        url = f"https://codeload.github.com/{repo.full_name}/tar.gz/refs/heads/{branch}"

        for attempt in range(_MAX_ATTEMPTS):
            try:
                async with sem:
                    async with client.stream("GET", url, follow_redirects=True) as resp:
                        last_status = resp.status_code
                        if resp.status_code == 200:
                            chunks: list[bytes] = []
                            async for chunk in resp.aiter_bytes():
                                chunks.append(chunk)
                            raw_bytes = b"".join(chunks)
                            files, all_paths = await asyncio.to_thread(
                                _extract_tarball_memory, raw_bytes
                            )
                            return files, all_paths, branch, 200, None

                        if resp.status_code == 404:
                            last_error = f"Branch '{branch}' not found (HTTP 404)."
                            break

                        if resp.status_code in _RETRY_STATUSES:
                            retry_after = resp.headers.get("Retry-After")
                            last_error = f"HTTP {resp.status_code} on branch '{branch}'."
                            if attempt < _MAX_ATTEMPTS - 1:
                                await asyncio.sleep(_compute_backoff(attempt, retry_after))
                                continue
                            return {}, set(), branch, resp.status_code, last_error

                        return (
                            {},
                            set(),
                            branch,
                            resp.status_code,
                            f"Unexpected HTTP {resp.status_code} on branch '{branch}'.",
                        )
            except (httpx.HTTPError, tarfile.TarError, OSError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < _MAX_ATTEMPTS - 1:
                    await asyncio.sleep(_compute_backoff(attempt, None))
                    continue
                return {}, set(), branch, last_status, last_error

    return {}, set(), last_branch, last_status, last_error or "Tarball fetch failed."
