from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from config import DB_PATH
from models import ExtractedComponentDTO, RepoVerifyResultDTO

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS repos_verified (
    repo TEXT PRIMARY KEY,
    phase TEXT NOT NULL,
    bucket TEXT NOT NULL,
    status TEXT NOT NULL,
    rejection_reason TEXT,
    acquisition_method TEXT NOT NULL,
    stars INTEGER NOT NULL,
    default_branch TEXT NOT NULL,
    license_verdict_json TEXT,
    stack_signals_json TEXT,
    component_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    verified_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_repos_status ON repos_verified(status);
CREATE INDEX IF NOT EXISTS idx_repos_phase ON repos_verified(phase);

CREATE TABLE IF NOT EXISTS components (
    content_hash TEXT PRIMARY KEY,
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    repo TEXT NOT NULL,
    file_path TEXT NOT NULL,
    license TEXT NOT NULL,
    stars INTEGER NOT NULL,
    cli_install_cmd TEXT,
    npm_deps_json TEXT NOT NULL,
    registry_deps_json TEXT NOT NULL,
    has_glsl_inlined INTEGER NOT NULL,
    missing_assets_json TEXT NOT NULL,
    stack_tags_json TEXT NOT NULL,
    line_count INTEGER NOT NULL,
    code TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_components_repo ON components(repo);
CREATE INDEX IF NOT EXISTS idx_components_category ON components(category);
"""

class VerifyDBStore:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        resolved = Path(db_path).resolve()
        if resolved != DB_PATH.resolve():
            raise ValueError(
                f"SQLite store must reside strictly at {DB_PATH}, got {resolved}"
            )
        resolved.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(resolved), timeout=30.0)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    def __enter__(self) -> VerifyDBStore:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    def insert_repo_result(self, result: RepoVerifyResultDTO) -> bool:
        cur = self._conn.execute(
            """
            INSERT OR IGNORE INTO repos_verified (
                repo, phase, bucket, status, rejection_reason,
                acquisition_method, stars, default_branch,
                license_verdict_json, stack_signals_json,
                component_count, error_message, verified_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result.repo,
                result.phase,
                result.bucket,
                result.status,
                result.rejection_reason,
                result.acquisition_method,
                result.stars,
                result.default_branch,
                result.license_verdict.model_dump_json()
                if result.license_verdict
                else None,
                result.stack_signals.model_dump_json()
                if result.stack_signals
                else None,
                result.component_count,
                result.error_message,
                result.verified_at,
            ),
        )
        self._conn.commit()
        return cur.rowcount > 0

    def insert_components(self, components: Iterable[ExtractedComponentDTO]) -> int:
        rows = [
            (
                c.content_hash,
                c.id,
                c.name,
                c.category,
                c.repo,
                c.file_path,
                c.license,
                c.stars,
                c.cli_install_cmd,
                json.dumps(c.npm_deps),
                json.dumps(c.registry_deps),
                1 if c.has_glsl_inlined else 0,
                json.dumps(c.missing_assets),
                json.dumps(c.stack_tags),
                c.line_count,
                c.code,
            )
            for c in components
        ]
        if not rows:
            return 0
        with self._conn:
            cur = self._conn.executemany(
                """
                INSERT OR IGNORE INTO components (
                    content_hash, id, name, category, repo, file_path,
                    license, stars, cli_install_cmd, npm_deps_json,
                    registry_deps_json, has_glsl_inlined, missing_assets_json,
                    stack_tags_json, line_count, code
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            return cur.rowcount

    def is_repo_processed(self, repo: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM repos_verified WHERE repo = ? LIMIT 1", (repo,)
        ).fetchone()
        return row is not None

    def get_processed_repos(self) -> set[str]:
        rows = self._conn.execute("SELECT repo FROM repos_verified").fetchall()
        return {str(r["repo"]) for r in rows}

    def get_batch_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {
            "total_repos": 0,
            "verified": 0,
            "rejected": 0,
            "error": 0,
            "total_components": 0,
        }
        for row in self._conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM repos_verified GROUP BY status"
        ):
            status = str(row["status"])
            cnt = int(row["cnt"])
            counts[status] = cnt
            counts["total_repos"] += cnt

        comp_row = self._conn.execute(
            "SELECT COUNT(*) AS cnt FROM components"
        ).fetchone()
        counts["total_components"] = int(comp_row["cnt"]) if comp_row else 0
        return counts
