# Install an AMC Python CI package

The [GitHub Actions CI page](https://github.com/luisriverag/amc_python/actions/workflows/ci.yml)
publishes downloadable artifacts in the **Artifacts** section of each run.
Choose the bundle for your platform and unpack it into an empty directory.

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
read-only browser interface. Store your catalog outside the unpacked
artifact directory so a later download can be unpacked separately.
