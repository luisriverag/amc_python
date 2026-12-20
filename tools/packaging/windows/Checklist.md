# Windows acceptance check

Extract the entire ZIP into a writable folder. Compare the ZIP digest with
the CI artifact digest from the same commit. The executable is unsigned.
Keep Windows protections enabled. Record any block or publisher prompt.

Open PowerShell in the extracted folder. Read the steps below before running
`./Check-AMC.ps1`. If local policy prevents running the script, record the
message. Do not change execution policy to run this test.

Each run uses its own folder, preferences and fixture copies. The script
first runs the packaged smoke check, then opens the app twice. Work only
in the new Run folder printed by the script. Record outcomes in its copy
of this file. No Python installation or personal catalog is required.

## First launch

- [ ] Get started appears. Open Fixtures/Sample/Sample.json and count five movies.
- [ ] Search for glass. Edit Glass Archipelago, save, undo and verify the title.
- [ ] Under Preferences enable Remember searches, selection and layout per catalog.
  Select Glass Archipelago and the Extras tab. Open Fixtures/Legacy.amc.
  Check Café, year 2004 and the linked picture. Return to Sample.json
  and check the search, selection and tab. Try View > Reset catalog layout.
  It should keep the search. Close the app with Sample.json active.

## Second launch

- [ ] Get started stays closed. Open Sample.json and verify the search and selection.
- [ ] Clear filters. Restore Fixtures/Sample/Reset.zip into a new folder.
  Verify three embedded pictures, one linked picture and movie 3 on loan to Sam Example.
- [ ] From File > Get started, preview migration of Legacy.amc and cancel.
  Repeat into a fresh folder and inspect the report and linked picture.
- [ ] Compare the original AMC application if available. Use a copy of
  Legacy.amc alongside its PNG, edit a comment in the original app, reopen
  in AMC Python and export to a new AMC file. Verify the title, comment,
  year and picture in both applications. Keep the starting file unchanged.
- [ ] Select two sample titles, edit a shared field and verify the saved
  count. Undo and compare both titles. Start a group loan and verify
  the preview count, then cancel. Confirm no borrower changed.
- [ ] With two disposable catalogs, close one with a selection. Replace
  that file with an unrelated copy using the same movie numbers.
  Reopen it and confirm no row is selected.
- [ ] In Loan History and the original-command guide, check that Close
  stays reachable. Use Page Down in the guide. Check all Script Manager
  actions in English, Spanish and French without contacting a provider.
- [ ] Repeat at 100%, 150% and 200% Windows scale. Check that Preview,
  Create working copy and Cancel are visible. With Narrator, record the
  control names, focus after saving, and any inaccessible actions.
- [ ] Close normally and review Result.txt. Exit status alone cannot confirm
  the manual steps. To reset, run the script again with a fresh folder.

## Notes

Record the build commit, Windows version, language, display dimensions,
scale, input method, expected and actual behavior, elapsed time, stalls,
focus and workarounds. Mark untested items explicitly. Share only redacted
notes. Keep any real collection and preferences out of the report.
