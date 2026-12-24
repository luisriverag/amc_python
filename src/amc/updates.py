"""Check GitHub Releases for a newer stable desktop build."""

from __future__ import annotations

import json
import platform
import re
import ssl
import sys
from dataclasses import dataclass
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import Request

import certifi

from .proxy import open_url as urlopen
from .proxy import refused_sign_in

RELEASES_URL = "https://github.com/luisriverag/amc_python/releases"
GUIDE_URL = "https://github.com/luisriverag/amc_python/blob/main/docs/gui.md"
_LATEST = "https://api.github.com/repos/luisriverag/amc_python/releases/latest"
_VERSION = r"[0-9]{1,6}\.[0-9]{1,6}(?:\.[0-9]{1,6})?"
_MAX_RESPONSE = 1024 * 1024


class UpdateCheckError(ValueError):
    """The release metadata could not be checked."""


@dataclass(frozen=True)
class AvailableUpdate:
    tag: str
    release_url: str
    download_url: str | None


def _version_key(version: str) -> tuple[int, ...]:
    match = re.fullmatch(rf"v?({_VERSION})(?:-?(a|b|rc)\.?([0-9]{{1,6}}))?", version)
    if not match:
        raise UpdateCheckError("Unsupported installed version.")
    parts = tuple(map(int, match[1].split(".")))
    stage = {"a": 0, "b": 1, "rc": 2, None: 3}[match[2]]
    return parts + (0,) * (3 - len(parts)) + (stage, int(match[3] or 0))


def _installer_suffix(system: str, machine: str) -> str | None:
    architecture = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(
        machine.lower()
    )
    if architecture is None:
        return None
    return {
        ("win32", "x64"): "-windows-x64.exe",
        ("darwin", "x64"): "-macos-x64.dmg",
        ("darwin", "arm64"): "-macos-arm64.dmg",
        ("linux", "x64"): "_amd64.deb",
    }.get((system, architecture))


def _read_release(request: Request) -> bytes:
    try:
        with urlopen(request, timeout=8) as response:
            return response.read(_MAX_RESPONSE + 1)
    except URLError as error:
        if not isinstance(error.reason, ssl.SSLCertVerificationError):
            raise
    # Some bundled Python installations lack a usable system CA store.
    # Retry a certificate failure using Mozilla's roots with verification enabled.
    context = ssl.create_default_context(cafile=certifi.where())
    with urlopen(request, timeout=8, context=context) as response:
        return response.read(_MAX_RESPONSE + 1)


def check_for_update(
    current_version: str,
    *,
    system: str = sys.platform,
    machine: str | None = None,
    native_package: bool = False,
) -> AvailableUpdate | None:
    """Find a newer release and select an installer only for native installs."""
    request = Request(
        _LATEST, headers={"Accept": "application/vnd.github+json", "User-Agent": "AMC Python"}
    )
    try:
        data = _read_release(request)
    except HTTPError as error:
        if error.code == 404:
            return None  # The repository has no published stable release.
        message = refused_sign_in(error)
        raise UpdateCheckError(
            message or f"GitHub returned HTTP {error.code}. Try again later."
        ) from error
    except (OSError, HTTPException) as error:
        reason = error.reason if isinstance(error, URLError) else error
        if isinstance(reason, ssl.SSLCertVerificationError):
            message = "Could not verify GitHub's HTTPS certificate."
        elif isinstance(reason, TimeoutError):
            message = "The connection to GitHub timed out."
        else:
            message = refused_sign_in(error) or "Could not connect to GitHub to check for updates."
        raise UpdateCheckError(message) from error
    except ValueError as error:  # AMC_PYTHON_PROXY is not usable.
        raise UpdateCheckError(str(error)) from error
    if len(data) > _MAX_RESPONSE:
        raise UpdateCheckError("GitHub returned an unusually large release response.")
    try:
        release = json.loads(data)
    except ValueError as error:
        raise UpdateCheckError("GitHub returned invalid release information.") from error

    if not isinstance(release, dict):
        raise UpdateCheckError("GitHub returned invalid release information.")
    if release.get("draft") is True or release.get("prerelease") is True:
        return None
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not re.fullmatch(rf"v?{_VERSION}", tag):
        raise UpdateCheckError("GitHub returned an unsupported release tag.")
    if _version_key(tag) <= _version_key(current_version):
        return None

    suffix = _installer_suffix(system, machine or platform.machine()) if native_package else None
    assets = release.get("assets")
    download = None
    if suffix and isinstance(assets, list):
        prefix = "amc-python_" if suffix.endswith(".deb") else "amc-python-"
        pattern = rf"{re.escape(prefix)}({_VERSION}){re.escape(suffix)}"
        for asset in assets:
            if not isinstance(asset, dict) or asset.get("state") != "uploaded":
                continue
            name = asset.get("name")
            if (
                isinstance(name, str)
                and (match := re.fullmatch(pattern, name))
                and _version_key(match[1]) == _version_key(tag)
            ):
                url = f"{RELEASES_URL}/download/{tag}/{name}"
                if asset.get("browser_download_url") == url:
                    download = url
                    break
    return AvailableUpdate(tag, f"{RELEASES_URL}/tag/{tag}", download)
