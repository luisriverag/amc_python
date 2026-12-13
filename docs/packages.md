# Install an AMC Python CI package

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
