from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

class RepoInputDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    full_name: str
    html_url: str = ""
    default_branch: str = "main"
    license_spdx: str = ""
    stars: int = 0
    bucket: str = ""
    language: str = ""
    description: str = ""
    topics: list[str] = Field(default_factory=list)

class LicenseVerdictDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    detected_spdx: str | None = None
    package_json_license: str | None = None
    license_file_path: str | None = None
    rejection_reason: Literal[
        "missing_license_file",
        "non_permissive_license",
        "license_conflict",
        "unrecognized_license",
    ] | None = None
    details: str = ""

class StackSignalsDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    has_react: bool = False
    has_typescript: bool = False
    has_tailwind: bool = False
    has_shadcn_registry: bool = False
    has_framer_motion: bool = False
    has_gsap: bool = False
    has_three_r3f: bool = False
    has_glsl: bool = False
    cli_install_cmd: str | None = None
    stack_tags: list[str] = Field(default_factory=list)

class MissingAssetReportDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    missing_images: list[str] = Field(default_factory=list)
    missing_shaders: list[str] = Field(default_factory=list)
    missing_models: list[str] = Field(default_factory=list)
    missing_local_imports: list[str] = Field(default_factory=list)

    @property
    def all_missing(self) -> list[str]:
        return (
            self.missing_images
            + self.missing_shaders
            + self.missing_models
            + self.missing_local_imports
        )

class RepoVerifyResultDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repo: str
    phase: Literal["A", "B", "C"]
    bucket: str
    status: Literal["verified", "rejected", "error"]
    rejection_reason: str | None = None
    acquisition_method: Literal["tarball", "git_shallow", "api_fallback", "none"] = "none"
    stars: int = 0
    default_branch: str = "main"
    license_verdict: LicenseVerdictDTO | None = None
    stack_signals: StackSignalsDTO | None = None
    component_count: int = 0
    error_message: str | None = None
    verified_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

class ExtractedComponentDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    category: str
    repo: str
    file_path: str
    license: str
    stars: int
    cli_install_cmd: str | None = None
    npm_deps: list[str] = Field(default_factory=list)
    registry_deps: list[str] = Field(default_factory=list)
    has_glsl_inlined: bool = False
    missing_assets: list[str] = Field(default_factory=list)
    stack_tags: list[str] = Field(default_factory=list)
    line_count: int
    content_hash: str
    code: str
