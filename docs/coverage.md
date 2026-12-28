# Coverage and reliability checks

The reference run uses Ubuntu, Python 3.12 and a virtual display. Run
`python tools/check.py` from a development install with Xvfb available,
then run `python -m coverage json` and `python tools/coverage_report.py`.
Use a fresh coverage file for each build. The report reads `coverage.json`
from the repository root.

## Release checks

CI runs a separate Chromium job with Python Playwright, Chromium and ffmpeg.
To reproduce it with those dependencies installed, run
`python -m pytest -q -rs tests/integration`. Check the skip summary and the
folder selection and phone-width custom field tests.

The Windows matrix must complete pytest on Python 3.10 through 3.13.
A successful installer build alone cannot verify the embedded HTML windows.
For a focused check, open HTML Template Editor and Print Preview repeatedly
and run the tests below on Windows before tagging a release.

```bash
python -m pytest -q tests/gui/test_dialog_keys_gui.py tests/gui/test_gui_amc_reports.py tests/gui/test_gui_amc_output.py tests/gui/test_gui_template_tabs.py
```

## Check the preference guides against the app

From a development install, add the Python Playwright package and make
`chromium` available on PATH for the browser checks. Run the following from
the repository root. Read the skip summary before reporting browser coverage.

```bash
python -m pytest -q -rs tests/tooling/test_documentation.py tests/tooling/test_interface_checklist.py
python -m pytest -q -rs tests/integration/test_web_devices.py tests/integration/test_web_live_progress.py
python -m pytest -q -rs tests/integration/test_web_natural_order.py tests/integration/test_web_picture_settings.py tests/integration/test_web_search_sites.py
python -m pytest -q -rs tests/integration/test_web_languages.py tests/unit/test_translation_tables.py
```

With a display or Xvfb, run
`python -m pytest -q -rs tests/gui/test_preferences_pages.py::test_natural_sort_preference_refreshes_open_list`.
See [manual accessibility checks](ui-ux-audit.md#preferences-on-the-development-branch)
for the remaining device and permission tests.

## Reading the results

The reference job publishes the percentages in the GitHub Actions summary
and saves a JSON report named for the commit. Compare reports from the
same job across builds. Combined coverage divides executed statements and
taken branches by all statements and branches. The calculation uses the
counts before rounding. Each file belongs to one area. Individual module
rows are included in their area totals.

| Scope | Minimum combined | Minimum branches |
| --- | ---: | ---: |
| Entire reference run | 90% | 85% |
| Desktop controls and dialogs | 87% | 78% |
| Browser and web API | 87% | 81% |
| Other package modules, including CLI and scripts | 92% | 87% |
| Repository tools | 88% | 80% |
| Migration | 95% | 85% |
| Portable backup and restore | 88% | 78% |
| Review dialogs | 83% | 70% |
| Get started | 85% | 70% |

The reference job also requires 93% statement coverage overall. On pull
requests it checks that tests execute at least 90% of added or modified
executable lines in measured Python files. To reproduce this locally,
set `COVERAGE_BASE` to the base commit and run the report against a
clean, committed checkout. The cross-platform test matrix retains the
existing 80% combined floor. A headless run without a display skips real
Tk tests and cannot substitute for the reference run.

## What to verify

- **Recovery.** Reject missing linked artwork on posters and Extras,
  detect changes after migration preview, simulate interrupted writes
  and check the original bytes. Compare restored field values and pictures.
- **Editing.** Check selective rollback, three-way conflicts and cancellation,
  invalid field conversions, stale browser selections and saved results.
  Try the [sample catalog](getting-started.md#try-the-desktop-changes-after-rc-1).
- **Desktop.** Test keyboard and mouse selection, focus return, scaling,
  action placement, poster pixels and dimensions, preview cancellation and
  disk state after Undo. The image checks inspect the displayed Tk photo.
  Installed appearance, native dialogs, assistive technology and translated
  text still need [collector checks](familiarity.md#release-regression-checklist).
- **Scripts and imports.** Use offline responses for failed requests and
  provider results. Confirm rejected input leaves the working copy intact.
  Live services and original AMC interoperability need separate evidence.
- **Performance.** The Catalog benchmark workflow compares three runs per
  size on one runner. It flags median time or peak memory increases above
  10% against 0.8.1. Repeat a warning before deciding whether it represents
  a regression. The small test fixture checks the measurement code only.

Use the [interface checklist](upstream/interface-checklist.tsv) to track
original AMC behavior independently of Python test coverage. Each of the
70 priority entries links to workflow evidence. The 54 forms have
[follow-up assignments](upstream/interface-triage.tsv) keyed to the
[work register](V1_PLAN.md#work-register). Test the individual routes and
record observed differences before closing a review.
