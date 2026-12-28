from __future__ import annotations

import json
import re
from pathlib import PurePosixPath

from models import MissingAssetReportDTO, StackSignalsDTO

_MODEL_EXTS = (".glb", ".gltf", ".hdr", ".exr", ".ktx2", ".splinecode")
_SHADER_EXTS = (".glsl", ".vert", ".frag")
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".avif", ".svg")

_ASSET_REF_RE = re.compile(
    r"""["'`]([^"'`\s]+?\.(?:glb|gltf|hdr|exr|ktx2|splinecode|glsl|vert|frag))["'`]""",
    re.I,
)
_LFS_MARKER = b"version https://git-lfs.github.com"

def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")

def _parse_package_deps(tarball_files: dict[str, bytes]) -> dict[str, str]:
    deps: dict[str, str] = {}
    for path, raw in tarball_files.items():
        if PurePosixPath(path).name.lower() != "package.json":
            continue
        try:
            data = json.loads(_decode(raw))
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        for section in ("dependencies", "devDependencies", "peerDependencies"):
            block = data.get(section)
            if isinstance(block, dict):
                for pkg, ver in block.items():
                    if isinstance(pkg, str) and isinstance(ver, str):
                        deps.setdefault(pkg.lower(), ver)
    return deps

def _detect_shadcn_cli(tarball_files: dict[str, bytes]) -> tuple[bool, str | None]:
    has_registry = False
    cli_cmd: str | None = None
    for path, raw in tarball_files.items():
        name = PurePosixPath(path).name.lower()
        if name not in ("registry.json", "components.json"):
            continue
        has_registry = True
        if name == "registry.json":
            try:
                data = json.loads(_decode(raw))
            except json.JSONDecodeError:
                continue
            homepage = data.get("homepage") if isinstance(data, dict) else None
            if isinstance(homepage, str) and homepage.startswith("http"):
                cli_cmd = f"npx shadcn@latest add {homepage.rstrip('/')}/r/{{name}}.json"
    return has_registry, cli_cmd

def _path_exists(ref: str, all_paths_lower: set[str], basenames_lower: set[str]) -> bool:
    if ref.startswith(("http://", "https://", "data:")):
        return True
    cleaned = ref.lstrip("./").lstrip("/").lower()
    if cleaned in all_paths_lower:
        return True
    if any(p.endswith("/" + cleaned) for p in all_paths_lower):
        return True
    base = PurePosixPath(cleaned).name
    return base in basenames_lower

def detect_stack_and_assets(
    tarball_files: dict[str, bytes],
    all_paths: set[str],
) -> tuple[StackSignalsDTO, MissingAssetReportDTO]:
    deps = _parse_package_deps(tarball_files)
    all_paths_lower = {p.lower() for p in all_paths}
    basenames_lower = {PurePosixPath(p).name.lower() for p in all_paths}

    has_react = "react" in deps or "react-dom" in deps or any(
        p.endswith((".tsx", ".jsx")) for p in all_paths_lower
    )
    has_typescript = "typescript" in deps or any(
        p.endswith((".ts", ".tsx")) for p in all_paths_lower
    )
    has_tailwind = (
        "tailwindcss" in deps
        or any("tailwind.config" in p for p in all_paths_lower)
        or any(PurePosixPath(p).name == "components.json" for p in all_paths_lower)
    )
    has_shadcn_registry, cli_install_cmd = _detect_shadcn_cli(tarball_files)
    has_framer_motion = "framer-motion" in deps or "motion" in deps
    has_gsap = "gsap" in deps or "@gsap/react" in deps
    has_three_r3f = any(
        k in deps for k in ("three", "@react-three/fiber", "@react-three/drei")
    )
    has_glsl = any(p.endswith(_SHADER_EXTS) for p in all_paths_lower)
    has_spline = any(
        k in deps for k in ("@splinetool/react-spline", "@splinetool/runtime")
    ) or any(p.endswith(".splinecode") for p in all_paths_lower)

    missing_models: set[str] = set()
    missing_shaders: set[str] = set()

    for path, raw in tarball_files.items():
        if raw.startswith(_LFS_MARKER):
            missing_models.add(f"lfs_pointer:{path}")
            continue

        lower_path = path.lower()
        if not lower_path.endswith((".tsx", ".jsx", ".ts", ".js")):
            continue

        text = _decode(raw)
        if not has_framer_motion and ("framer-motion" in text or "motion/react" in text):
            has_framer_motion = True
        if not has_gsap and "from 'gsap'" in text or 'from "gsap"' in text:
            has_gsap = True
        if not has_three_r3f and ("@react-three/fiber" in text or "from 'three'" in text or 'from "three"' in text):
            has_three_r3f = True
        if not has_glsl and ("ShaderMaterial" in text or "glsl`" in text):
            has_glsl = True
        if not has_spline and ("@splinetool/" in text or ".splinecode" in text):
            has_spline = True

        for match in _ASSET_REF_RE.finditer(text):
            ref = match.group(1)
            if _path_exists(ref, all_paths_lower, basenames_lower):
                continue
            ref_lower = ref.lower()
            if ref_lower.endswith(_MODEL_EXTS):
                missing_models.add(ref)
            elif ref_lower.endswith(_SHADER_EXTS):
                missing_shaders.add(ref)

    stack_tags: list[str] = []
    tag_map = (
        ("react", has_react),
        ("typescript", has_typescript),
        ("tailwind", has_tailwind),
        ("shadcn", has_shadcn_registry),
        ("framer-motion", has_framer_motion),
        ("gsap", has_gsap),
        ("three-r3f", has_three_r3f),
        ("glsl", has_glsl),
        ("spline", has_spline),
    )
    for tag, present in tag_map:
        if present:
            stack_tags.append(tag)

    stack = StackSignalsDTO(
        has_react=has_react,
        has_typescript=has_typescript,
        has_tailwind=has_tailwind,
        has_shadcn_registry=has_shadcn_registry,
        has_framer_motion=has_framer_motion,
        has_gsap=has_gsap,
        has_three_r3f=has_three_r3f,
        has_glsl=has_glsl,
        cli_install_cmd=cli_install_cmd,
        stack_tags=stack_tags,
    )
    missing = MissingAssetReportDTO(
        missing_images=[],
        missing_shaders=sorted(missing_shaders),
        missing_models=sorted(missing_models),
        missing_local_imports=[],
    )
    return stack, missing
