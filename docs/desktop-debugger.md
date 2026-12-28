# Desktop Script Manager and debugger

Open **Movie → AMC Script Manager…**. Choose **List…** to search the current
language selection by file name, author, description, version or folder.
Turn off **Detailed list** to show file names only. Press Down to move to
the list and Enter to choose a script. Opening a script checks its syntax.
At large system font sizes, the **Scripts** menu groups editing, field locks,
defaults and update commands to keep preview actions in reach.

In **Edit Script…**, **Copy script** copies the entire source, including its
properties, to the system clipboard. Check the source for private values
before sharing it. **Paste script** asks before replacing the editor contents.
Undo or cancel to keep your old source. Save explicitly before debugging.

## Follow an execution

Start with one movie. Turn on **Protect non-empty fields from clearing**
to exclude proposed changes from a populated value to empty text. Changing
this setting clears an existing preview. Choose **Debugger** and answer
the same option and permission prompts as for **Preview**. The first
executable statement pauses before running. The heading identifies the
movie number, script or shared unit, source line and statement.

| Command | Shortcut | What happens |
| --- | --- | --- |
| Step | Button | Stop at the next statement, including inside a routine. |
| Step over | F8 | Stop at the next statement at this call depth or above, unless a breakpoint fires first. |
| Breakpoint | F5 | Toggle a stop on the cursor line. You can also double-click the line number. |
| Run to cursor | F4 | Click an executable line in the main script first. Resume until that line or a breakpoint. |
| Run | F9 | Continue until the next stop or the end of the preview. |
| Evaluate | Ctrl+F7 | Read a scalar variable at this stop. |
| Add watch | Ctrl+F5 | Watch a variable at subsequent stops. |
| Stop | Ctrl+F2 or Esc | Discard the batch preview. |

The source pane shows the saved main script. Stepping into a shared unit
shows its location in the heading. Breakpoints and cursor targets apply to
the main script only. Blank lines and comments have no statement to stop on.
Use **Clear breakpoints** to remove all stops set with F5.

Select an identifier in the source or type it in **Variable**. **Evaluate**
and **Add watch** only read simple scalar names. They never run expressions,
functions or property access. A dash means no readable value is available.
Names suggesting credentials are rejected. Keep the display private because
regular variables can also contain sensitive values. Use **Remove** or Delete
on selected watches, or **Clear list** to remove them all. The debugger holds
up to 24 watches and 24 breakpoints for this preview.

At completion, review the proposed changes in the manager. **Apply** saves
the checked changes. Network requests already approved and sent cannot be
undone by stopping the preview. For repeatable offline runs, use **Open
Recording…**. See the [desktop guide](gui.md#amc-script-manager) for permissions,
script settings and file handling.
