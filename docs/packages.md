# Install AMC Python packages

## Which build includes the newer controls?

The published [0.9.3 packages](../README.md#download-packages) predate the
[unreleased preferences](../CHANGELOG.md#unreleased). For a specific feature,
choose a source checkout or a successful CI build containing that change.
Check **About** and the source revision when comparing installations. Multiple
development builds can share the same version string.

The desktop installer and the web server update independently. To update a
Docker service, [rebuild from its checkout](deployment.md#update-an-existing-lan-editor).
A browser display backup does not install a new version or change desktop
preferences.

## Native desktop packages

Download a published installer from the [latest release](https://github.com/luisriverag/amc_python/releases/latest).
For a newer CI build, sign in to GitHub, open a successful `main` run, and download the matching
`amc-python-desktop-*` artifact from **Artifacts**. Extract the ZIP before
opening the package. If its artifacts have expired, use another successful run.
[Actions → CI](https://github.com/luisriverag/amc_python/actions/workflows/ci.yml?query=branch%3Amain)

| Platform | File inside the artifact | Installation |
| --- | --- | --- |
| Windows x64 | `.exe` | Launch the portable executable. |
| macOS Apple Silicon or Intel | `.dmg` | Open the matching disk image and drag AMC Python into Applications. |
| Ubuntu 24.04 x64 | `.deb` | Run `sudo apt install ./amc-python_*_amd64.deb` in the extracted artifact directory. |

The desktop builds include Python and Tcl/Tk. Linux uses system libraries
such as glibc and X11. The signing policy below applies to published 0.9.3
downloads. CI artifacts from other builds have different checksums.

The native launcher stores its default `catalog.amc` beside the per-user
GUI preferences. Use **File → Open Catalog** to select an existing catalog.

## Verify a download

| Platform | What to expect |
| --- | --- |
| Windows x64 | The portable EXE is unsigned. Windows may show an unknown publisher or a [SmartScreen warning](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation). |
| macOS Intel and Apple Silicon | Both apps are ad hoc signed. Neither has a Developer ID signature or Apple notarization. Gatekeeper may block launch. |
| Ubuntu 24.04 | The standalone DEB has no separate publisher signature. Check its SHA-256 before installing. |
| Docker | The [container workflow signs and verifies the image digest with Cosign](deployment.md#tagged-container-images). |

Compare the entire SHA-256 value with the one for the same file on the
[0.9.3 release](https://github.com/luisriverag/amc_python/releases/tag/v0.9.3).
A match checks that the bytes agree with the release. It cannot establish
a trusted publisher identity. If the hash differs, discard the download.
If your system blocks the file, keep its protections enabled. Use the
[Python installation](getting-started.md#requirements-and-installation)
where permitted or contact your administrator.

Run the command for your platform in the download folder. For Apple
Silicon substitute `arm64` for `x64` in the Mac commands.

```powershell
Get-FileHash -Algorithm SHA256 .\amc-python-0.9.3-windows-x64.exe
```

```sh
# macOS
shasum -a 256 amc-python-0.9.3-macos-x64.dmg
# Ubuntu
sha256sum amc-python_0.9.3_amd64.deb
```

### Published checksums

Each release from 0.9.3 includes a `SHA256SUMS` file that covers every asset.
Compare your download with its line in that file.

#### Published 0.8.2 checksums

| File | SHA-256 |
| --- | --- |
| `amc-python-0.8.2-macos-arm64.dmg` | `ce2b3b65811d80db12d9fb742d9d91691dc5460cedf28587b668459dbc1540dd` |
| `amc-python-0.8.2-macos-x64.dmg` | `b90bc934feafff474cadb346d367fd30977590dbe13cbdec3f528189e109e464` |
| `amc-python-0.8.2-windows-x64.exe` | `c2169a5c04cfd91b472eb437ced138e820a583d3fd012b13cf7c8b10e3b90a53` |
| `amc-python-amc-extras.zip` | `f05b096b530f286a50991978ac8992b6a0b6045a96b706e3b0e15a598daad939` |
| `amc-python_0.8.2_amd64.deb` | `e8bd685b98168fe90432b0fbf34a2fcea91c63364cebdbabf04326e9a5a01f60` |

## macOS troubleshooting

The macOS builds use ad hoc signing and lack Apple notarization. On Monterey,
copying v0.6.5 could invalidate the signature when the accented filename
`Cinéstore.ifs` changed its Unicode representation. If the signature check
lists this script as both added and missing, replace the app with v0.6.6
or later. The macOS package now uses `Cinestore.ifs` for the same script.

If macOS reports damage, leave Gatekeeper enabled. For Intel 0.9.3,
run these commands in Terminal and compare the SHA-256 with the digest
shown on the [release page](https://github.com/luisriverag/amc_python/releases/tag/v0.9.3).

```sh
cd ~/Downloads
shasum -a 256 amc-python-0.9.3-macos-x64.dmg
hdiutil verify amc-python-0.9.3-macos-x64.dmg
```

If the hash differs or verification fails, discard the download.

If the image verifies and the warning appears when launching the copied app,
check the bundle signature and macOS policy separately:

```sh
codesign --verify --deep --strict --verbose=2 "/Applications/AMC Python.app"
spctl --assess --type execute --verbose=4 "/Applications/AMC Python.app"
```

Include the output, macOS version and exact alert in a bug report.
A valid bundle signature alone does not establish developer identity.
See [Apple’s guidance](https://support.apple.com/en-us/102445).
To run without the DMG, use the [offline Python bundle](#offline-python-bundles).

## Check for updates

In desktop builds that include the updater, choose **Help → Check for Updates**.
AMC Python checks the latest stable GitHub release. When a newer version is
available, a native build offers the matching installer in your browser.
Install the download using the platform instructions above. Python installs
open the release page so you can update through the same installation method
you used originally.

When publishing new builds, set `amc.__version__` to match the release tag
(for example, `0.6.0` for `v0.6.0`), then attach the native installers to a
published stable release and mark it as latest. The original v0.5 installers
predate this feature.

For new GitHub releases, omit `--prerelease` from `gh release create`. Use a
draft while attaching and checking assets, then publish it as a stable release.

## Offline Python bundles

Choose the `-py312` artifact for your platform from the same **Artifacts** list.

| Platform | Artifact |
| --- | --- |
| Windows x64 | `amc-python-windows-x64-py312` |
| macOS Apple Silicon | `amc-python-macos-arm64-py312` |
| macOS Intel | `amc-python-macos-x64-py312` |
| Linux x64 (glibc) | `amc-python-linux-x64-py312` |

These are offline Python packages. Each includes the AMC Python wheel, binary
dependency wheels for its platform and CPython 3.12, and the AMC Python source
distribution. Use CPython 3.12 of the matching architecture. The desktop app
also requires Tk in that Python installation. Run `python -c "import tkinter"`
to check. Windows and macOS users can use the python.org installer. On Linux,
install the Tk package matching your Python 3.12 interpreter.

From the unpacked directory, create a virtual environment:

```console
python -m venv .venv
```

In Windows PowerShell, install and launch with:

```powershell
& .\.venv\Scripts\python.exe -m pip install --no-index --find-links wheelhouse amc-python
& .\.venv\Scripts\amc-gui.exe movies.json
```

On macOS or Linux, install and launch with:

```sh
.venv/bin/python -m pip install --no-index --find-links wheelhouse amc-python
.venv/bin/amc-gui movies.json
```

The same environment includes `amc` for the CLI and `amc-web` for the
web interface and REST API. The offline wheelhouse covers the base installation.
MCP uses the separate [optional dependency](mcp.md). Store your catalog outside the unpacked
artifact directory so a later download can be unpacked separately.

## Optional AMC Extras bundle

The native packages include 112 unmodified scripts from the Ant Movie Catalog
4.2.3.3 Windows installer, four shared units, the corrected `omdb.ifs`, and the
AMC Python actor-extra example. Find them under **Movie → AMC Script Manager…**.
The Extras ZIP contains the same files and their license notices.

The packaging smoke test loads all 114 scripts and runs the field-swap and
actor-extra examples. Runtime and live provider compatibility vary by script.
Live OMDb requires an API key.

From the repository checkout, build the same archive with
`python tools/packaging/build_extras.py`.

## Release notices and recovery

The AMC Python wheel and source distribution carry the project license and
third-party notices. The source distribution excludes the historical Delphi
evidence trees. The offline bundles and native desktop downloads also provide
the project license and notices alongside their packages.

Use the [migration and recovery guide](getting-started.md#import-an-existing-collection)
to preserve your original catalog and pictures, make a validated backup,
and restore it if a migration needs to be reversed.

## Windows acceptance kit

To test a development build, download the
`windows-acceptance-<commit>` artifact from the successful Windows package
job. Extract both ZIP layers. The inner archive contains the exact unsigned
executable from that job, checksums, synthetic native and JSON catalogs,
artwork, a backup and the [manual checklist](../tools/packaging/windows/Checklist.md).
Use a writable directory and keep Windows protections enabled.

In PowerShell, run `./Check-AMC.ps1` from the extracted kit. It verifies
the executable and fixture files against the enclosed checksums, runs a
packaged smoke check, and opens two sessions with an isolated profile. Each invocation gets a new
folder. Use `-SmokeOnly` for the automated portion. CI exercises that portion.
Compare the downloaded artifact digest with GitHub independently. The
enclosed checksum alone cannot authenticate a download.
