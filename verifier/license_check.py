from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from typing import Mapping

from config import ALLOWED_LICENSES
from models import LicenseVerdictDTO

_LICENSE_FILENAMES: frozenset[str] = frozenset(
    {
        "license",
        "license.md",
        "license.txt",
        "license.rst",
        "copying",
        "copying.md",
        "copying.txt",
        "unlicense",
        "unlicense.txt",
    }
)

_NON_PERMISSIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AGPL", re.compile(r"affero\s+general\s+public\s+license|\bagpl\b", re.I)),
    ("LGPL", re.compile(r"lesser\s+general\s+public\s+license|\blgpl\b", re.I)),
    ("GPL", re.compile(r"gnu\s+general\s+public\s+license|\bgplv?[23]\b", re.I)),
    ("SSPL", re.compile(r"server\s+side\s+public\s+license|\bsspl\b", re.I)),
    ("BSL", re.compile(r"business\s+source\s+license|\bbsl[-\s]?1\.1\b", re.I)),
    ("PolyForm", re.compile(r"polyform\s+(noncommercial|strict|small\s+business)", re.I)),
    ("CC-BY-NC", re.compile(r"creative\s+commons.*noncommercial|\bcc-by-nc\b", re.I)),
)

_PERMISSIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "MIT",
        re.compile(
            r"permission\s+is\s+hereby\s+granted,\s+free\s+of\s+charge|"
            r"\bmit\s+license\b",
            re.I,
        ),
    ),
    (
        "Apache-2.0",
        re.compile(r"apache\s+license[\s,]+version\s+2\.0", re.I),
    ),
    (
        "BSD-3-Clause",
        re.compile(
            r"neither\s+the\s+name\s+of\s+the\s+copyright\s+holder|"
            r"neither\s+the\s+name\s+of.*nor\s+the\s+names\s+of\s+its\s+contributors",
            re.I | re.S,
        ),
    ),
    (
        "BSD-2-Clause",
        re.compile(
            r"redistribution\s+and\s+use\s+in\s+source\s+and\s+binary\s+forms",
            re.I,
        ),
    ),
    (
        "ISC",
        re.compile(
            r"permission\s+to\s+use,\s+copy,\s+modify,\s+and(?:/or)?\s+distribute\s+this\s+software",
            re.I,
        ),
    ),
    (
        "Unlicense",
        re.compile(
            r"this\s+is\s+free\s+and\s+unencumbered\s+software\s+released\s+into\s+the\s+public\s+domain",
            re.I,
        ),
    ),
    (
        "CC0-1.0",
        re.compile(r"cc0\s+1\.0\s+universal|creative\s+commons\s+zero", re.I),
    ),
    (
        "0BSD",
        re.compile(r"bsd\s+zero\s+clause\s+license|\b0bsd\b", re.I),
    ),
)

_SPDX_NORMALIZE: dict[str, str] = {
    "mit": "MIT",
    "apache-2.0": "Apache-2.0",
    "apache 2.0": "Apache-2.0",
    "bsd-3-clause": "BSD-3-Clause",
    "bsd-2-clause": "BSD-2-Clause",
    "isc": "ISC",
    "unlicense": "Unlicense",
    "cc0-1.0": "CC0-1.0",
    "0bsd": "0BSD",
}

def _decode_text(raw: str | bytes) -> str:
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return raw

def _find_root_file(
    tarball_files: Mapping[str, str | bytes], target_names: frozenset[str]
) -> tuple[str | None, str | None]:
    candidates: list[tuple[int, str]] = []
    for path in tarball_files:
        norm = path.lstrip("./")
        parts = PurePosixPath(norm).parts
        if not parts:
            continue
        if parts[-1].lower() in target_names and len(parts) <= 2:
            candidates.append((len(parts), path))
    if not candidates:
        return None, None
    candidates.sort(key=lambda item: (item[0], item[1]))
    chosen = candidates[0][1]
    return chosen, _decode_text(tarball_files[chosen])

def _extract_pkg_license(tarball_files: Mapping[str, str | bytes]) -> str | None:
    _, raw_pkg = _find_root_file(tarball_files, frozenset({"package.json"}))
    if not raw_pkg:
        return None
    try:
        data = json.loads(raw_pkg)
    except json.JSONDecodeError:
        return None
    lic = data.get("license")
    if isinstance(lic, str):
        return lic.strip() or None
    if isinstance(lic, dict) and isinstance(lic.get("type"), str):
        return lic["type"].strip() or None
    return None

def _normalize_spdx(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().strip("()")
    return _SPDX_NORMALIZE.get(cleaned.lower(), cleaned)

def check_tarball_license(
    tarball_files: Mapping[str, str | bytes],
) -> LicenseVerdictDTO:
    lic_path, lic_text = _find_root_file(tarball_files, _LICENSE_FILENAMES)
    pkg_lic_raw = _extract_pkg_license(tarball_files)
    pkg_lic = _normalize_spdx(pkg_lic_raw)

    if not lic_path or not lic_text or not lic_text.strip():
        return LicenseVerdictDTO(
            passed=False,
            package_json_license=pkg_lic,
            rejection_reason="missing_license_file",
            details="No root LICENSE/COPYING file found in tarball.",
        )

    for family, pattern in _NON_PERMISSIVE_PATTERNS:
        if pattern.search(lic_text):
            return LicenseVerdictDTO(
                passed=False,
                detected_spdx=family,
                package_json_license=pkg_lic,
                license_file_path=lic_path,
                rejection_reason="non_permissive_license",
                details=f"Detected restricted license family: {family}.",
            )

    detected: str | None = None
    for spdx, pattern in _PERMISSIVE_PATTERNS:
        if pattern.search(lic_text):
            detected = spdx
            break

    if not detected or detected not in ALLOWED_LICENSES:
        return LicenseVerdictDTO(
            passed=False,
            detected_spdx=detected,
            package_json_license=pkg_lic,
            license_file_path=lic_path,
            rejection_reason="unrecognized_license",
            details="LICENSE file did not match any allowed permissive SPDX template.",
        )

    if pkg_lic:
        for family, pattern in _NON_PERMISSIVE_PATTERNS:
            if pattern.search(pkg_lic):
                return LicenseVerdictDTO(
                    passed=False,
                    detected_spdx=detected,
                    package_json_license=pkg_lic,
                    license_file_path=lic_path,
                    rejection_reason="license_conflict",
                    details=f"package.json declares non-permissive license ({family}) vs LICENSE ({detected}).",
                )
        if pkg_lic in ALLOWED_LICENSES and pkg_lic != detected:
            return LicenseVerdictDTO(
                passed=False,
                detected_spdx=detected,
                package_json_license=pkg_lic,
                license_file_path=lic_path,
                rejection_reason="license_conflict",
                details=f"package.json ({pkg_lic}) conflicts with LICENSE ({detected}).",
            )

    return LicenseVerdictDTO(
        passed=True,
        detected_spdx=detected,
        package_json_license=pkg_lic,
        license_file_path=lic_path,
        details=f"Verified permissive license {detected}.",
    )
