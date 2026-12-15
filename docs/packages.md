# Install an AMC Python CI package

## Native desktop packages

Download the matching `amc-python-desktop-*` artifact from the
[native desktop build](https://github.com/luisriverag/amc_python/actions/runs/49163233388#artifacts).
Extract its ZIP before opening the desktop package. For newer builds or when
an artifact expires, see [Actions → CI](https://github.com/luisriverag/amc_python/actions/workflows/ci.yml?query=branch%3Amain).

| Platform | File inside the artifact | Installation |
| --- | --- | --- |
| Windows x64 | `.exe` | Launch the portable executable. |
| macOS Apple Silicon or Intel | `.dmg` | Open the matching disk image and drag AMC Python into Applications. |
| Ubuntu 24.04 x64 | `.deb` | Run `sudo apt install ./amc-python_*_amd64.deb` in the extracted artifact directory. |

The desktop builds include Python and Tcl/Tk. Linux uses system libraries
such as glibc and X11. These CI previews have no Windows publisher signature
or Apple notarization. Windows or macOS may display a trust warning or block
the app under local policy. Use the Python bundle below if that happens.

The native launcher stores its default `catalog.json` beside the per-user
GUI preferences. Use **File → Open** to select an existing catalog.

## Offline Python bundles

Sign in to GitHub, choose your platform below, and unpack the bundle into an
empty directory. Downloads are stored in the **Artifacts** section of the
[verified CI run](https://github.com/luisriverag/amc_python/actions/runs/49135104947#artifacts).
If the links expire, open the most recent successful `main` run in
[Actions → CI](https://github.com/luisriverag/amc_python/actions/workflows/ci.yml?query=branch%3Amain)
and scroll to **Artifacts**.

| Platform | Artifact |
| --- | --- |
| Windows x64 | [amc-python-windows-x64-py312](https://github.com/luisriverag/amc_python/actions/runs/49135104947/artifacts/16684513286) |
| macOS Apple Silicon | [amc-python-macos-arm64-py312](https://github.com/luisriverag/amc_python/actions/runs/49135104947/artifacts/16684683405) |
| macOS Intel | [amc-python-macos-x64-py312](https://github.com/luisriverag/amc_python/actions/runs/49135104947/artifacts/16685117118) |
| Linux x64 (glibc) | [amc-python-linux-x64-py312](https://github.com/luisriverag/amc_python/actions/runs/49135104947/artifacts/16685226482) |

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
read-only browser interface. Store your catalog outside the unpacked
artifact directory so a later download can be unpacked separately.

## Release notices and recovery

The AMC Python wheel and source distribution carry the project license and
third-party notices. The source distribution excludes the historical Delphi
evidence trees. The offline bundles and native desktop downloads also provide
the project license and notices alongside their packages.

Use the [migration and recovery guide](getting-started.md#import-an-existing-collection)
to preserve your original catalog and pictures, make a validated backup,
and restore it if a migration needs to be reversed.
