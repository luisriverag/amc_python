# Install AMC Python packages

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
such as glibc and X11. These CI previews have no Windows publisher signature
or Apple notarization. Windows or macOS may display a trust warning or block
the app under local policy. Use the Python bundle below if that happens.

The native launcher stores its default `catalog.amc` beside the per-user
GUI preferences. Use **File → Open Catalog** to select an existing catalog.

## macOS troubleshooting

The macOS builds use ad hoc signing and lack Apple notarization. On Monterey,
copying v0.6.5 could invalidate the signature when the accented filename
`Cinéstore.ifs` changed its Unicode representation. If the signature check
lists this script as both added and missing, replace the app with v0.6.6
or later. The macOS package now uses `Cinestore.ifs` for the same script.

If macOS reports damage, leave Gatekeeper enabled. For Intel 0.8.2,
run these commands in Terminal and compare the SHA-256 with the digest
shown on the [release page](https://github.com/luisriverag/amc_python/releases/tag/v0.8.2).

```sh
cd ~/Downloads
shasum -a 256 amc-python-0.8.2-macos-x64.dmg
hdiutil verify amc-python-0.8.2-macos-x64.dmg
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
