from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath

from config import SKIP_PATTERNS, UI_PATH_HINTS
from retag_components import classify_component
from models import (
    ExtractedComponentDTO,
    MissingAssetReportDTO,
    RepoInputDTO,
    StackSignalsDTO,
)

_MIN_LINES = 18
_MAX_LINES = 2000
_LOCAL_ALIAS_NAMES = frozenset({
    "types", "lib", "utils", "components", "hooks", "config", "constants",
    "styles", "assets", "src", "app", "features", "modules", "helpers",
    "services", "store", "stores", "context", "contexts", "providers",
    "pages", "layouts", "data", "mocks", "api", "schema", "schemas",
    "shared", "common", "core", "ui", "test", "tests", "env", "i18n",
    "locales", "public", "server", "client", "actions", "routes",
})

_IMPORT_RE = re.compile(
    r"""(?:import\s+[\s\S]*?\s+from\s+|import\s+|require\s*\(\s*)["']([^"']+)["']""",
    re.M,
)
_SHADER_IMPORT_RE = re.compile(
    r"""import\s+(\w+)\s+from\s+["'](\.[^"']+\.(?:glsl|vert|frag))["']""",
    re.I,
)
_UI_SIGNAL_RE = re.compile(
    r"\b(className|cn\(|Canvas|useFrame|ShaderMaterial|glsl|Spline|gsap|motion\.)"
)
_EXPORT_RE = re.compile(r"\bexport\s+(?:default\s+)?(?:function|const|class)\b")
_RETURN_RE = re.compile(r"\breturn\s*(?:\(|<)")

_CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("shader", ("shader", ".glsl", ".vert", ".frag", "shadermaterial")),
    ("3d", ("three", "r3f", "canvas", "spline", "globe", "3d", "mesh")),
    ("hero", ("hero", "landing", "spotlight", "aurora")),
    ("pricing", ("pricing", "plan", "billing", "tier")),
    ("navbar", ("navbar", "nav-", "navigation", "header", "menubar", "sidebar")),
    ("bento", ("bento", "masonry", "grid-card")),
    ("dashboard", ("dashboard", "kpi", "metric", "analytics", "chart", "stat")),
    ("form", ("form", "input", "datepicker", "combobox", "select", "checkbox")),
    ("table", ("table", "datagrid", "data-table")),
    ("modal", ("modal", "dialog", "drawer", "sheet", "popover", "tooltip")),
    ("motion", ("motion", "animate", "marquee", "parallax", "reveal", "beam", "shimmer")),
    ("primitive", ("button", "badge", "card", "avatar", "tabs", "accordion", "toggle")),
)

def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")

def _load_pkg_versions(tarball_files: dict[str, bytes]) -> dict[str, str]:
    versions: dict[str, str] = {}
    for path, raw in tarball_files.items():
        if PurePosixPath(path).name.lower() != "package.json":
            continue
        try:
            data = json.loads(_decode(raw))
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        for sec in ("dependencies", "peerDependencies", "devDependencies"):
            block = data.get(sec)
            if isinstance(block, dict):
                for pkg, ver in block.items():
                    if isinstance(pkg, str) and isinstance(ver, str):
                        versions.setdefault(pkg, ver)
    return versions

def _matches_ui_path(rel_path: str) -> bool:
    lower = rel_path.lower()
    if any(skip.lower() in lower for skip in SKIP_PATTERNS):
        return False
    return any(hint.lower() in lower for hint in UI_PATH_HINTS)

def _inline_local_shaders(
    file_path: str, code: str, tarball_files: dict[str, bytes]
) -> tuple[str, bool]:
    base_dir = PurePosixPath(file_path).parent
    inlined = False

    def _replace(match: re.Match[str]) -> str:
        nonlocal inlined
        var_name, rel_ref = match.group(1), match.group(2)
        target = str(PurePosixPath(base_dir, rel_ref))
        # Normalize '..' segments
        parts: list[str] = []
        for part in PurePosixPath(target).parts:
            if part == "..":
                if parts:
                    parts.pop()
            elif part != ".":
                parts.append(part)
        resolved = "/".join(parts)
        raw_shader = tarball_files.get(resolved)
        if raw_shader is None:
            return match.group(0)
        inlined = True
        shader_src = _decode(raw_shader).replace("`", "\\`").replace("${", "\\${")
        return f"const {var_name} = /* inlined:{resolved} */ `{shader_src}`;"

    updated = _SHADER_IMPORT_RE.sub(_replace, code)
    return updated, inlined

def _extract_deps(
    code: str, pkg_versions: dict[str, str]
) -> tuple[list[str], list[str]]:
    npm_deps: set[str] = set()
    registry_deps: set[str] = set()

    for match in _IMPORT_RE.finditer(code):
        spec = match.group(1).strip()
        if not spec or spec.startswith("."):
            continue
        if spec.startswith("@/components/ui/"):
            registry_deps.add(spec.split("@/components/ui/", 1)[1].split("/")[0])
            continue
        if spec.startswith(("@/", "~/", "#/")):
            continue
        if spec.startswith("@"):
            parts = spec.split("/")
            pkg = "/".join(parts[:2]) if len(parts) >= 2 else spec
        else:
            pkg = spec.split("/")[0]
        if pkg in ("react", "react-dom", "next"):
            continue
        ver = pkg_versions.get(pkg)
        if ver is None and pkg in _LOCAL_ALIAS_NAMES:
            continue
        npm_deps.add(f"{pkg}@{ver}" if ver else pkg)

    return sorted(npm_deps), sorted(registry_deps)

def _infer_category(file_path: str, code: str) -> str:
    haystack = f"{file_path} {code[:1200]}".lower()
    for category, keywords in _CATEGORY_RULES:
        if any(kw in haystack for kw in keywords):
            return category
    return "block"

def _build_cli_cmd(
    name: str,
    stack: StackSignalsDTO,
    npm_deps: list[str],
) -> str | None:
    if stack.cli_install_cmd and "{name}" in stack.cli_install_cmd:
        return stack.cli_install_cmd.format(name=name.lower())
    if stack.has_shadcn_registry and stack.cli_install_cmd:
        return stack.cli_install_cmd
    if npm_deps:
        pkgs = " ".join(d.split("@")[0] if not d.startswith("@") else d for d in npm_deps)
        return f"npm install {pkgs}"
    return None

def _normalized_hash(code: str) -> str:
    normalized = "\n".join(line.strip() for line in code.splitlines() if line.strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

def extract_components(
    repo: RepoInputDTO,
    license_spdx: str,
    tarball_files: dict[str, bytes],
    stack: StackSignalsDTO,
    missing: MissingAssetReportDTO,
) -> list[ExtractedComponentDTO]:
    pkg_versions = _load_pkg_versions(tarball_files)
    results: list[ExtractedComponentDTO] = []
    missing_all = missing.all_missing

    for file_path, raw in sorted(tarball_files.items()):
        if not file_path.lower().endswith((".tsx", ".jsx")):
            continue
        if not _matches_ui_path(file_path):
            continue

        code = _decode(raw)
        line_count = code.count("\n") + 1
        if line_count < _MIN_LINES or line_count > _MAX_LINES:
            continue
        if not (_EXPORT_RE.search(code) and _RETURN_RE.search(code)):
            continue
        if not _UI_SIGNAL_RE.search(code):
            continue

        code, has_glsl_inlined = _inline_local_shaders(file_path, code, tarball_files)
        npm_deps, registry_deps = _extract_deps(code, pkg_versions)
        name = PurePosixPath(file_path).stem
        category, comp_tags = classify_component(name, file_path, code)
        content_hash = _normalized_hash(code)
        comp_id = f"{repo.full_name.replace('/', '__')}__{name}__{content_hash[:10]}"
        cli_cmd = _build_cli_cmd(name, stack, npm_deps)

        file_missing = [m for m in missing_all if m in code or m.endswith(file_path)]

        results.append(
            ExtractedComponentDTO(
                id=comp_id,
                name=name,
                category=category,
                repo=repo.full_name,
                file_path=file_path,
                license=license_spdx,
                stars=repo.stars,
                cli_install_cmd=cli_cmd,
                npm_deps=npm_deps,
                registry_deps=registry_deps,
                has_glsl_inlined=has_glsl_inlined,
                missing_assets=file_missing,
                stack_tags=comp_tags,
                line_count=line_count,
                content_hash=content_hash,
                code=code,
            )
        )

    return results
