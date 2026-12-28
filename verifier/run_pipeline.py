"""Resumable async repo verification + UI/Motion/3D/CLI component extraction runner.

Stores SQLite WAL state strictly at E:\\tmp\\repo_verify.db (outside Drive sync)
and atomically exports verified manifests + sharded component JSONLs to
E:\\Asset\\verified\\ and E:\\Asset\\components\\.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import sys
from pathlib import Path
from typing import Iterable

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import httpx

from config import DB_PATH, INPUT_CSV
from db_store import VerifyDBStore
from exporter import export_all
from extractor import extract_components
from license_check import check_tarball_license
from models import RepoInputDTO, RepoVerifyResultDTO
from noise_filter import classify_phase, filter_repo_noise
from stack_detector import detect_stack_and_assets
from tarball_fetcher import fetch_repo_tarball


def _load_candidates(
    csv_path: Path,
    phase_filter: str,
    min_stars: int,
    max_size_mb: int,
    processed: set[str],
    max_repos: int,
) -> list[tuple[str, RepoInputDTO]]:
    candidates: list[tuple[str, RepoInputDTO]] = []
    skipped_giant = 0
    phase_order = {"A": 0, "B": 1, "C": 2}
    max_size_kb = max_size_mb * 1024
    with csv_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            full_name = (row.get("full_name") or "").strip()
            if not full_name or full_name in processed:
                continue
            stars = int(row.get("stars") or 0)
            if stars < min_stars:
                continue
            size_kb = int(row.get("size_kb") or 0)
            if max_size_kb > 0 and size_kb > max_size_kb:
                skipped_giant += 1
                continue
            topics_raw = row.get("topics") or ""
            topics = [t.strip() for t in topics_raw.split("|") if t.strip()]
            repo = RepoInputDTO(
                full_name=full_name,
                html_url=row.get("html_url") or f"https://github.com/{full_name}",
                default_branch=row.get("default_branch") or "main",
                license_spdx=row.get("license") or "",
                stars=stars,
                bucket=row.get("buckets") or row.get("bucket") or "",
                language=row.get("language") or "",
                description=row.get("description") or "",
                topics=topics,
            )
            phase = classify_phase(repo)
            if phase_filter != "ALL" and phase != phase_filter:
                continue
            candidates.append((phase, repo))

    if skipped_giant:
        print(f"[SKIP_GIANT] Skipped {skipped_giant} repos exceeding {max_size_mb} MB", flush=True)
    candidates.sort(key=lambda item: (phase_order[item[0]], -item[1].stars))
    if max_repos > 0:
        candidates = candidates[:max_repos]
    return candidates


async def _process_one(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    phase: str,
    repo: RepoInputDTO,
) -> tuple[RepoVerifyResultDTO, list]:
    ok, noise_reason = filter_repo_noise(repo)
    if not ok:
        return (
            RepoVerifyResultDTO(
                repo=repo.full_name,
                phase=phase,  # type: ignore[arg-type]
                bucket=repo.bucket,
                status="rejected",
                rejection_reason=noise_reason,
                acquisition_method="none",
                stars=repo.stars,
                default_branch=repo.default_branch,
            ),
            [],
        )

    files, all_paths, used_branch, http_status, err_msg = await asyncio.wait_for(
        fetch_repo_tarball(client, repo, sem),
        timeout=50.0,
    )
    if err_msg or not files:
        return (
            RepoVerifyResultDTO(
                repo=repo.full_name,
                phase=phase,  # type: ignore[arg-type]
                bucket=repo.bucket,
                status="error",
                rejection_reason=f"http_{http_status}" if http_status else "fetch_failed",
                acquisition_method="tarball",
                stars=repo.stars,
                default_branch=used_branch or repo.default_branch,
                error_message=(err_msg or f"HTTP {http_status}")[:300],
            ),
            [],
        )

    lic_verdict = check_tarball_license(files)
    if not lic_verdict.passed:
        return (
            RepoVerifyResultDTO(
                repo=repo.full_name,
                phase=phase,  # type: ignore[arg-type]
                bucket=repo.bucket,
                status="rejected",
                rejection_reason=lic_verdict.rejection_reason or "license_failed",
                acquisition_method="tarball",
                stars=repo.stars,
                default_branch=used_branch,
                license_verdict=lic_verdict,
            ),
            [],
        )

    stack, missing = detect_stack_and_assets(files, all_paths)
    if not stack.has_react and not stack.has_three_r3f and not stack.has_glsl:
        return (
            RepoVerifyResultDTO(
                repo=repo.full_name,
                phase=phase,  # type: ignore[arg-type]
                bucket=repo.bucket,
                status="rejected",
                rejection_reason="no_react_or_3d_signal",
                acquisition_method="tarball",
                stars=repo.stars,
                default_branch=used_branch,
                license_verdict=lic_verdict,
                stack_signals=stack,
            ),
            [],
        )

    extracted = extract_components(
        repo=repo,
        license_spdx=lic_verdict.detected_spdx or repo.license_spdx or "MIT",
        tarball_files=files,
        stack=stack,
        missing=missing,
    )
    return (
        RepoVerifyResultDTO(
            repo=repo.full_name,
            phase=phase,  # type: ignore[arg-type]
            bucket=repo.bucket,
            status="verified",
            rejection_reason=None,
            acquisition_method="tarball",
            stars=repo.stars,
            default_branch=used_branch,
            license_verdict=lic_verdict,
            stack_signals=stack,
            component_count=len(extracted),
        ),
        extracted,
    )


def _chunked(items: list, size: int) -> Iterable[list]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


async def run_async(args: argparse.Namespace) -> int:
    with VerifyDBStore(DB_PATH) as store:
        processed = store.get_processed_repos() if args.resume else set()
        candidates = _load_candidates(
            csv_path=args.input,
            phase_filter=args.phase,
            min_stars=args.min_stars,
            max_size_mb=args.max_size_mb,
            processed=processed,
            max_repos=args.max_repos,
        )
        print(
            f"[START] phase={args.phase} candidates={len(candidates)} "
            f"already_done={len(processed)} concurrency={args.concurrency} db={DB_PATH}",
            flush=True,
        )
        if not candidates:
            summary = export_all(DB_PATH)
            print(f"[NO_PENDING] Exported summary: {summary['total_unique_components']} components", flush=True)
            return 0

        sem = asyncio.Semaphore(args.concurrency)
        consecutive_systemic = 0
        done_since_export = 0
        limits = httpx.Limits(max_connections=args.concurrency * 2, max_keepalive_connections=args.concurrency)
        timeout = httpx.Timeout(45.0, connect=15.0)
        headers = {"User-Agent": "asset-component-pipeline/1.0"}

        async with httpx.AsyncClient(limits=limits, timeout=timeout, headers=headers, follow_redirects=True) as client:
            for batch_idx, batch in enumerate(_chunked(candidates, args.batch_size), 1):
                results = await asyncio.gather(
                    *(_process_one(client, sem, ph, rp) for ph, rp in batch),
                    return_exceptions=True,
                )
                b_ver = b_rej = b_err = b_comp = 0
                for (ph, rp), outcome in zip(batch, results):
                    if isinstance(outcome, BaseException):
                        b_err += 1
                        consecutive_systemic += 1
                        store.insert_repo_result(
                            RepoVerifyResultDTO(
                                repo=rp.full_name,
                                phase=ph,  # type: ignore[arg-type]
                                bucket=rp.bucket,
                                status="error",
                                rejection_reason="exception",
                                acquisition_method="tarball",
                                stars=rp.stars,
                                default_branch=rp.default_branch,
                                error_message=repr(outcome)[:300],
                            )
                        )
                    else:
                        res, comps = outcome
                        store.insert_repo_result(res)
                        if res.status == "verified":
                            b_ver += 1
                            consecutive_systemic = 0
                            inserted = store.insert_components(comps)
                            b_comp += inserted
                        elif res.status == "rejected":
                            b_rej += 1
                            consecutive_systemic = 0
                        else:
                            b_err += 1
                            if res.rejection_reason in ("http_429", "http_403", "fetch_failed"):
                                consecutive_systemic += 1
                            else:
                                consecutive_systemic = 0

                    if consecutive_systemic >= args.max_consecutive_errors:
                        print(
                            f"[2-STRIKE HALT] {consecutive_systemic} consecutive systemic errors at {rp.full_name}. Flushing checkpoint.",
                            flush=True,
                        )
                        export_all(DB_PATH)
                        return 2

                done_since_export += len(batch)
                totals = store.get_batch_counts()
                print(
                    f"[B{batch_idx}] +{b_ver} verified +{b_rej} rej +{b_err} err +{b_comp} new_comps | "
                    f"TOTAL repos={totals['total_repos']} ver={totals['verified']} "
                    f"comps={totals['total_components']}",
                    flush=True,
                )
                if done_since_export >= args.checkpoint_every:
                    export_all(DB_PATH)
                    done_since_export = 0

        summary = export_all(DB_PATH)
        print(
            f"[DONE] repos={summary['total_repos_processed']} "
            f"status={summary['status_counts']} "
            f"unique_components={summary['total_unique_components']} "
            f"cli_cmds={summary['components_with_cli_install_cmd']} "
            f"glsl_inlined={summary['components_with_glsl_inlined']}",
            flush=True,
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify GitHub repos and extract UI/Motion/3D/CLI components.")
    parser.add_argument("--input", type=Path, default=INPUT_CSV)
    parser.add_argument("--phase", choices=["A", "B", "C", "ALL"], default="A")
    parser.add_argument("--max-repos", type=int, default=0, help="0 means all matching repos.")
    parser.add_argument("--min-stars", type=int, default=0)
    parser.add_argument("--max-size-mb", type=int, default=80, help="Skip giant monorepos exceeding this MB (0=unlimited).")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=15)
    parser.add_argument("--checkpoint-every", type=int, default=60)
    parser.add_argument("--max-consecutive-errors", type=int, default=8, help="Systemic halt threshold.")
    parser.add_argument("--resume", action="store_true", default=True)
    args = parser.parse_args()
    return asyncio.run(run_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
