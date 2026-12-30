# Desktop movie details and artwork

## Edit a movie

In the Media section, choose a previous borrower or type a new one. Save to record the loan. Clear the name and save to record a return. Changing the borrower records the return before the next loan. Undo restores both the previous name and loan history. Cancel leaves both untouched.

Use the custom field layout controls to arrange fields without discarding unsaved values. The editor saves grid layouts and free positions in preferences, preserving the original catalog coordinates.

Open **Preferences → Movies and pictures** and choose **New movies** or
**New Extras**. A dedicated dialog opens for that record type. The catalog menu still offers both types in **Default Values**. Movie
and Extra comments accept multiple lines. **Clear movie defaults** clears
both movie tabs while preserving Extra defaults. **Clear Extra defaults**
leaves the movie tabs alone. Save inside this dialog updates the current
catalog independently of the Preferences window. Cancel leaves the stored
defaults alone. Existing records keep their values.

## Keep a separate loan log

Open **Preferences → Loans**, enable **Append new loans and returns to a
file** and choose a file in a writable folder. Use a new file to start
with the next loan, or export the existing loan history first and select
that file. The desktop app appends seven tab-separated columns in AMC
order after a successful save. Choose a private location because the log
includes borrower names. Undo leaves this external record intact.

An incompatible file or write error triggers a warning. The catalog
still contains the saved loan. To rebuild a missing log, export loan
history to a new file and select it in Preferences.

## Drop a video

Enable **Preferences → Drag and drop → Volume label** to review the
first dropped file’s volume name as the movie’s media label. Windows
uses the drive label, macOS uses the name under /Volumes and Linux
looks up the device under /dev/disk/by-label. If the name is unavailable
the existing label stays unchanged. This option is separate from using
the filename as a media label in Import Media.

Under **Preferences → Drag and drop**, select Languages, Subtitles and Audio channels independently. Review the proposed changes before applying them. Only values found by the media reader are offered. Turning off Audio channels keeps the codec alone in Audio format and omits the corresponding mapped channel field.

## Work with Extras and pictures

Edit one Extra and change its number to move it in the list. Position 1 is the first item. The number applies to the selected movie's Extras.

Select one Extra and open **More**. Use **Paste Picture** for an image copied inside AMC or **Paste System Image** for an image copied from another application. System paste depends on the platform clipboard reader.

Inside the Extra editor the same paste actions are beside the picture
field and on its right-click menu. Save commits the image with the other
edits. Clear removes the pending image. Cancel discards unsaved edits.
Choose separate deletion confirmations for movies and Extras under
**Preferences → General**.

**Show Extras Sorted By** changes the display only. In **Sort by Several
Fields**, select **Only change the order on the screen** to preserve the
catalog order. Changing the direction of the first sort field keeps the
secondary fields.

Under **Preferences → Movies and pictures**, set independent width, height and JPEG options for movie and Extra pictures. Leave dimensions blank for no limit. New stored images and managed copies fit inside these limits while keeping their proportions. Link-only originals remain untouched. Editable JSON copies of XML catalogs use a linked file for pasted bitmap data. Directly opened XML files remain read-only.

## Choose the background colors

In **Preferences → Movies and pictures**, choose a background for the picture
viewer and the docked or floating poster. Under **Preferences → Movie list**,
choose a separate background for the movie details, custom fields and Extra
text. Each selector has a color sample and a **Custom…** button that opens
the system color chooser. The app picks black or white text for contrast.
Choose **Standard** to follow the desktop theme again.

## Inspect a picture

**Fit to window** in **Movies and pictures** controls the initial zoom.
Clear it to open at actual size. In the viewer, press 0 to fit, 1 for
actual size, + or − to zoom and R to rotate. Drag to pan. Viewer actions
leave the file unchanged.

## Copy a chart

Choose **Copy Chart** in Statistics to paste a picture into another application. The clipboard carries a Windows bitmap or a PNG on macOS and X11. On X11 keep the main window open until the paste completes. On macOS copying uses the system osascript tool.

## Picture links and names

In **Preferences → Script pictures**, choose separate destinations for
movie and Extra pictures. Existing profiles keep **Same as movies**
for Extras and preserve the previous script setting. Changing the
movie setting in Script Manager leaves an explicit Extra choice alone.
Both destinations are applied in a single undoable save.

Each group offers the three original AMC choices for downloaded artwork.
Store it in the catalog or copy it to the catalog folder or its pictures
folder. **Show full-path options** adds a managed copy with an absolute
link. This option stays visible in profiles that already use it. Choose
a different destination before hiding it. A script supplies image bytes
so there is no separate source file to link directly.

For a picture supplied by a script, choose the pictures folder in the
Script Manager or movie lookup. **Relative link** switches between a path
relative to the catalog and a full path. The file stays in the pictures
folder. **Manage Pictures → Give copied pictures new names** limits
renaming to copies in the catalog or pictures folder. The original files
remain available to Undo. Choose **Review names** to inspect all proposed
old and new paths, including resolved name collisions, before applying.
The list is read-only and can be copied. Shared files appear once.
**Update every movie and Extra using these copies** extends the rename to
other records that reference the same managed paths, even outside the
selected movies. Links to the same copy can use different letter case and
Windows or POSIX separators. On a case-sensitive disk, two different files
such as `Cover.jpg` and `cover.jpg` remain separate. Unrelated pictures
on those records stay unchanged. Leave the box clear to update only the
requested scope.

**Preview** calculates the actual destinations. A name already matching
the pattern counts as unchanged. The extension keeps its original case,
so `scan.PNG` can become `23.PNG`. **Apply** shows the first three pairs
before you confirm. If another file takes a planned name before the catalog
is saved, the operation stops and removes the new copies it created. Use
**Review names** again to check the revised destinations. Changing the
scope or naming rules starts a new plan.
