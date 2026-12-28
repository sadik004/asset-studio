from __future__ import annotations

from pathlib import Path

INPUT_CSV: Path = Path(r"E:\Asset\discovery\repos_allowed_20k.csv")
DB_PATH: Path = Path(r"E:\tmp\repo_verify.db")
STAGING_DIR: Path = Path(r"E:\tmp\export_staging")
VERIFIED_DIR: Path = Path(r"E:\Asset\verified")
COMPONENTS_DIR: Path = Path(r"E:\Asset\components")

SHARD_SIZE: int = 1000
MAX_COMPONENT_BYTES: int = 300_000

ALLOWED_LICENSES: frozenset[str] = frozenset(
    {
        "MIT",
        "Apache-2.0",
        "BSD-3-Clause",
        "BSD-2-Clause",
        "ISC",
        "Unlicense",
        "CC0-1.0",
        "0BSD",
    }
)

HIGH_PRECISION_BUCKETS: frozenset[str] = frozenset(
    {
        "shadcn",
        "shadcn_components",
        "shadcn_registry",
        "shadcn_blocks",
        "component_library",
        "tailwind_ui",
        "radix_ui",
        "tailwind_dashboard",
        "framer_motion",
        "gsap",
        "motion_ui",
        "3d_three",
        "3d_shader",
        "3d_r3f",
        "3d_spline",
        "3d_portfolio",
        "3d_particles",
    }
)

UI_PATH_HINTS: tuple[str, ...] = (
    "components/",
    "src/components/",
    "registry/",
    "ui/",
    "src/ui/",
    "blocks/",
    "src/blocks/",
    "widgets/",
    "primitives/",
    "effects/",
    "shaders/",
    "animations/",
    "sections/",
)

SKIP_PATTERNS: tuple[str, ...] = (
    "node_modules/",
    ".git/",
    "dist/",
    "build/",
    ".next/",
    "out/",
    "coverage/",
    "__tests__/",
    "__mocks__/",
    "__snapshots__/",
    ".storybook/",
    "stories/",
    ".stories.",
    ".test.",
    ".spec.",
    ".d.ts",
    "cypress/",
    "playwright/",
    "e2e/",
    "fixtures/",
    "examples/legacy/",
    "vendor/",
    "public/fonts/",
)
