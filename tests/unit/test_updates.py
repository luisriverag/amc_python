import io
import json
import ssl
from urllib.error import HTTPError, URLError

import pytest

from amc import updates

ROOT = "https://github.com/luisriverag/amc_python/releases"


@pytest.fixture
def release(monkeypatch):
    metadata = {
        "tag_name": "v0.6",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": name,
                "state": "uploaded",
                "browser_download_url": f"{ROOT}/download/v0.6/{name}",
            }
            for name in (
                "amc-python-0.6.0-windows-x64.exe",
                "amc-python-0.6.0-macos-x64.dmg",
                "amc-python-0.6.0-macos-arm64.dmg",
                "amc-python_0.6.0_amd64.deb",
            )
        ],
    }

    def fetch(request, *, timeout):
        assert request.full_url.endswith("/repos/luisriverag/amc_python/releases/latest")
        assert timeout > 0
        return io.BytesIO(json.dumps(metadata).encode())

    monkeypatch.setattr(updates, "urlopen", fetch)
    return metadata


@pytest.mark.parametrize(
    ("system", "machine", "ending"),
    [
        ("win32", "AMD64", "-windows-x64.exe"),
        ("darwin", "x86_64", "-macos-x64.dmg"),
        ("darwin", "arm64", "-macos-arm64.dmg"),
        ("linux", "x86_64", "_amd64.deb"),
    ],
)
def test_native_update_selects_platform_asset(release, system, machine, ending):
    update = updates.check_for_update("0.5.0", system=system, machine=machine, native_package=True)
    assert update is not None
    assert update.download_url is not None
    assert update.download_url.endswith(ending)
    assert update.release_url == f"{ROOT}/tag/v0.6"


def test_current_and_older_releases_do_not_prompt(release):
    assert updates.check_for_update("0.6.0") is None
    assert updates.check_for_update("0.7.0") is None
    release["prerelease"] = True
    assert updates.check_for_update("0.5.0") is None


def test_two_component_release_tag_matches_package_version(release):
    release["tag_name"] = "v0.51"
    assert updates.check_for_update("0.51.0") is None
    update = updates.check_for_update("0.5.0")
    assert update is not None and update.tag == "v0.51"


def test_source_and_untrusted_asset_use_release_page(release):
    source = updates.check_for_update("0.5.0")
    assert source is not None and source.download_url is None

    release["assets"][0]["browser_download_url"] = "https://example.com/amc-python.exe"
    native = updates.check_for_update("0.5.0", system="win32", machine="AMD64", native_package=True)
    assert native is not None and native.download_url is None
    assert native.release_url == f"{ROOT}/tag/v0.6"


def test_rate_limit_reports_failure(monkeypatch):
    def fetch(request, *, timeout):
        raise HTTPError(request.full_url, 403, "rate limited", {}, None)

    monkeypatch.setattr(updates, "urlopen", fetch)
    with pytest.raises(updates.UpdateCheckError, match="HTTP 403"):
        updates.check_for_update("0.5.0")


def test_certificate_failure_retries_with_verified_bundle(monkeypatch):
    contexts = []

    def fetch(request, *, timeout, context=None):
        contexts.append(context)
        if context is None:
            raise URLError(ssl.SSLCertVerificationError("no system CA certificates"))
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        assert context.get_ca_certs()
        return io.BytesIO(b'{"tag_name":"v0.6.2"}')

    monkeypatch.setattr(updates, "urlopen", fetch)
    update = updates.check_for_update("0.6.0")
    assert update is not None and update.tag == "v0.6.2"
    assert len(contexts) == 2


def test_connection_timeout_has_an_actionable_message(monkeypatch):
    def fetch(request, *, timeout):
        raise URLError(TimeoutError())

    monkeypatch.setattr(updates, "urlopen", fetch)
    with pytest.raises(updates.UpdateCheckError, match="timed out"):
        updates.check_for_update("0.6.0")


@pytest.mark.parametrize("version", ["0.9.2rc1", "v0.9.2-rc.1", "0.9.2b3"])
def test_candidate_waits_for_matching_stable_release(release, version):
    assert updates.check_for_update(version) is None
    release["tag_name"] = "v0.9.2"
    assert updates.check_for_update(version).tag == "v0.9.2"
    assert updates.check_for_update("0.9.3rc1") is None


def test_mismatched_asset_version_falls_back_to_release_page(release):
    name = "amc-python_0.5.0_amd64.deb"
    release["assets"] = [
        dict(name=name, state="uploaded", browser_download_url=f"{ROOT}/download/v0.6/{name}")
    ]
    result = updates.check_for_update(
        "0.5.0", system="linux", machine="x86_64", native_package=True
    )
    assert result is not None and result.download_url is None
    with pytest.raises(updates.UpdateCheckError):
        updates.check_for_update("malformed")
