# Desktop Script Manager and debugger

Open **Movie → AMC Script Manager…**. In wide windows, the **Scripts**
list beside the results follows the language filter and the script picker.
Choose a name in either place to inspect its options. The list folds away
in narrow windows. During a run, the progress bar tracks the current movie
and **Cancel Preview** stops the batch.

Choose **List…** to search the current
language selection by file name, author, description, version or folder.
Turn off **Detailed list** to show file names only. Press Down to move to
the list and Enter to choose a script. Click a column heading to sort, then click again to reverse the order. The
manager remembers the list mode until it closes. **Edit Script** opens the
selected file directly. Use Ctrl+Tab to switch between **Scripts** and
**Edit Script** without losing the cursor, undo history, search or draft.
Enter opens the highlighted script. F9 starts its preview. Opening a
different file asks before discarding edits. Opening a script checks its syntax.
At large system font sizes, the **Scripts** menu groups editing, field locks,
defaults and update commands to keep preview actions in reach.

In **Edit Script…**, **Copy script** copies the entire source, including its
properties, to the system clipboard. Check the source for private values
before sharing it. **Paste script** asks before replacing the editor contents.
Undo or cancel to keep your old source. F4, F8 and F9 can run an unsaved
draft. When there are changes, open **Unsaved preview** to choose fields
and apply the checked changes directly to the catalog. This keeps the
script file untouched and the editor open, even with **Close after Apply**
enabled. Undo reverses the batch. Editing the source, saving it, cancelling
the preview or starting another run discards the old results.
Drafts do not save script options or export files. Save and run again to
use those features.

When you start a saved script from the editor with **Show results** on,
**Preview** opens next to the source and debugger tabs. Switch back to
**Edit Script** to inspect the code without losing the proposed changes.
A saved run that stages file exports or has **Show results** off returns
to the manager so you can use its file and summary controls.

**File → Save** or Ctrl+S writes the current file and keeps the editor open.
**Save As…** switches to the new copy with the same undo history and
separate watches and breakpoints. Subsequent Ctrl+S writes the new file.
Save retains an existing UTF-8 byte order mark and Windows CRLF line endings.
A Windows-1252 script stays in that encoding when the edited text can be
read back exactly. Otherwise AMC Python writes UTF-8. Saving again without
editing leaves the last distinct `.ifs.bak` intact. The first save of a
bundled file switches to an editable copy in your Scripts folder.

**Movie → Get Information from Script** opens lookup mode with selected
movies. Scripts marked `GetInfo=0` only appear in the regular manager.
Press F5 in the manager to refresh the list after changing script files.
Each mode remembers its last selection from the bundled and user folders,
plus its **Close after Apply** setting. The regular manager also remembers
the movie scope. While a script runs the title shows the current movie and total
in parentheses, for example `(2/5)`. Applying a batch that renumbers movies
keeps the original selection and focused movie where the filter permits.
Running on **All movies** leaves unrelated rows unselected. F1 explains the active mode or script properties tab.
Shift+F1 opens this online guide. In the editor it jumps to execution
instructions, and in Properties it opens the option instructions. F1 also
works inside the option and parameter editors and the separate script list.

On Windows, Ctrl+F1 opens original AMC Help. Select a local language file
such as `Languages/English.chm` from your AMC installation. Only approve
files you trust because compiled help can run code. The manager and list
request AMC topic 1080. The source and Properties editors request topic
1073. AMC Python includes its own F1 help on every platform and does not
distribute the compiled files.

**Preferences → Network and scripts** can automatically preview the last
installed script for the selected movies on lookup. It runs the same
preview as F9 and leaves the changes for review. Opening the regular manager
always waits for a manual preview. Each mode remembers its own **Show
results** and **Allow clearing fields** settings.

A script with **Needs movies in the catalog** cleared (`RequiresMovies=0`)
runs once, even when the scope is empty or contains several movies. It
gets a blank temporary record with one iteration. Messages and staged file
exports still work. Changes to the temporary record are discarded.

## Edit option values

In **Properties → Options**, edit an option. Click the line to change.
**Add** inserts an unused number below that line. Type its description after
the equals sign. **Move Up**, **Move Down** and **Remove** act on the cursor
line. Choose a number in **Default value**. Removing that number selects the
first remaining value. Choose **OK**, then save the script properties.

## Follow an execution

Start with one movie. Clear **Allow clearing fields**
to exclude proposed changes from a populated value to empty text. Changing
this setting clears an existing preview. Clear **Show results** to see a
summary instead of full change text. With full results enabled, a saved
script's preview focuses the changes table. Ctrl+Up and Ctrl+Down move
between movies. Select multiple rows and right-click or press Shift+F10
to check or uncheck the selection. The checkboxes and Apply remain available
in both modes.
Failures and file exports always show the complete results.

With **Show results** off, choose **Run and Apply…** or press Shift+F9 in
the manager or lookup window to run the saved script once. If a preview is
already open, the button reads **Confirm preview…**. Shift+F9 uses those
same results, including automatic lookup results, without repeating script
questions or web requests. F9 starts a fresh preview.
For ordinary field updates, confirm the movie count, scope and fields in
one prompt. Choose No to inspect the proposed values or modify the
selection. A single Undo reverses the batch. Partial selections, one-at-a-time
review, deletions, number changes, artwork, Extras, large field lists, exports,
skipped movies and failures still require full review. Automatic lookup
never saves changes on its own.

For several movies, choose **Review movies → One movie at a time**.
Lookup starts this way automatically when **Show results** is enabled.
**Check all** and **Check none** now affect the displayed movie only.
**Next** keeps its current checks. **Finish review** returns to the full
batch, including any movies you have yet to review. Inspect the complete
selection before choosing **Apply**. **Cancel Preview** discards the batch.

The **Review movies** menu also works in the full batch view.
**Keep and continue** checks all changes on the current movie and **Skip
and continue** clears them. **Keep remaining movies** checks the current
movie and every movie below it. To keep a partial selection, change the
individual checkboxes and use **Next**. Only **Apply** writes the batch.

To reuse just the checked fields, select the current movie and choose
**Review movies → Repeat checked fields**. This replaces the checks on
later movies with the same fields wherever the script proposed a nonempty
value. Each movie keeps its own proposed values. Inspect pictures, Extras,
movie numbers and removals separately. These are unchecked on later movies.
The current and earlier movies keep their checks. Press F1 in the review
for a reminder.

In the script editor, F5 marks a line with a red dot. F9 starts a preview,
F4 runs to the cursor and F8 starts at the first statement. Ctrl+S saves a user
script in place. When saving a bundled file, the editor switches to a user
copy with independent watches and breakpoints, including shared unit
breakpoints. Ctrl+F5 adds the name at the cursor to your watches.
**Debugger → Watches** opens the list before execution. Type a name and
press Enter to add it. Delete removes the selected names. F1 lists the keys.
Right-click a paused
statement to evaluate a name, add a watch, step or change breakpoints.
Right-click the watch list to remove or clear entries.

Choose **Debugger** and answer
the same option and permission prompts as for **Preview**. The first
executable statement pauses before running. The heading identifies the
movie number, script or shared unit, source line and statement. A stop
during an editor preview opens the read-only **Debugger** tab in the same
window. The source and script list are locked until execution ends. The editor keeps the draft and its undo history during review.
Launching **Debugger** directly in the manager opens a separate window.

| Command | Shortcut | What happens |
| --- | --- | --- |
| Step | F7 | Stop at the next statement, including inside a routine. |
| Step over | F8 | Stop at the next statement at this call depth or above, unless a breakpoint fires first. |
| Breakpoint | F5 | Toggle a stop on the cursor line. Click a debugger line number or the left edge of the editor gutter. |
| Run to cursor | F4 | Click an executable line in the displayed source first. Resume until that line or a breakpoint. |
| Run | F9 | Continue until the next stop or the end of the preview. |
| Evaluate | Ctrl+F7 | Read a scalar variable at this stop. |
| Add watch | Ctrl+F5 | Watch a variable at subsequent stops. |
| Stop | Ctrl+F2 or Esc | Discard the batch preview. |

Stepping into a shared unit displays its source as loaded for this preview,
including any pinned copy. Returning to the main script restores its source.
Breakpoints and cursor targets follow the file where you set them.
Blank lines and comments have no statement to stop on.
Use **Clear breakpoints** to remove all stops set with F5.

Select an identifier in the source or type it in **Variable**. **Evaluate**
and **Add watch** only read simple scalar names. They never run expressions,
functions or property access. The watch table quotes strings, doubles
embedded apostrophes and shows a question mark for unavailable values.
It opens on the first watch and hides when you remove the last watch.
Names suggesting credentials are rejected. Keep the display private because
regular variables can also contain sensitive values. Use **Remove** or Delete
on selected watches, or **Clear list** to remove them all. The debugger holds
up to 24 watch names per script until the manager closes and reads fresh
values at every stop. Press Ctrl+F7 over a name or double-click a watch to
inspect up to 65,536 characters in a scrollable window. The inspector
quotes strings in Pascal notation and shows a question mark for an
unavailable value. Check breakpoint
positions after inserting or removing lines.

At completion, review the proposed changes in the editor or manager. **Apply** saves
the checked changes. Network requests already approved and sent cannot be
undone by stopping the preview. For repeatable offline runs, use **Open
Recording…**. See the [desktop guide](gui.md#amc-script-manager) for permissions,
script settings and file handling.


## Virtual working directory

A script starts in `C:\AMC\Catalogs` in its virtual Windows file tree.
`SetCurrentDir('Sub')` returns true for an existing virtual folder. After a
successful change, `GetCurrentDir`, `ExpandFileName` and relative file
commands use that folder. Approved file aliases and relative catalog picture
links keep their original locations. A skipped or failed movie rolls back
its working directory change along with its staged exports. The next
independent run starts in the catalog folder again.

The script can only read approved inputs and its own staged files. It can
only write approved output names. Changing directories never changes the
desktop application's working directory or grants access to the host disk.

`CopyFolder('Source', 'Target')` copies into `Target\Source` if `Target`
exists. Otherwise it creates `Target` under an existing parent. Approve
every destination file name before running. A refused file cancels the
whole folder copy. `DeleteFolder('Folder', True)` removes an empty virtual
folder. Passing `False` also discards its staged exports and subfolders.
Input files, built-in folders, the working directory and their parents
are protected. Neither command changes files on disk.
