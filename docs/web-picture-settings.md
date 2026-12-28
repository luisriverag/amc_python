# Picture settings in the web editor

Sign in and open **Preferences → Picture defaults**. Expand Manual upload,
Catalog import, Media folder or Scripts. Each source has separate Movie pictures
and Extra pictures controls. Enter limits, choose JPEG conversion if needed
and select **Save preferences**. The next upload or preview starts with those
choices. **Use the standard settings** also resets these defaults.

To keep full-size covers and make small JPEGs for actors, choose **Store in the catalog** or a copy destination for both picture types during catalog import. In the preview, open **Picture size and format**. Leave Movie pictures unchanged. Under Extra pictures, set maximum width to 240 and select **Convert to JPEG**. Review the rows and choose **Apply changes**.

| Source | Where to set limits | What changes |
| --- | --- | --- |
| Manual upload | Movie or Extra picture form | The uploaded image, after any crop. |
| Catalog import | Preview, after choosing storage for each picture type | Incoming pictures selected for embedding or copying. A copy policy that excludes already stored pictures preserves them. |
| Media folder | Preview, after choosing a copy or storage destination | Matching covers, or Extra pictures when importing matches as Extras. Link-only modes preserve the originals. |
| Script | Script preview, under New pictures | Only new or replaced images included in the changes you apply. A script that supplies image data for a full-path link creates a copy first. |
| HTML ZIP | Export → HTML, with **Movie and Extra pictures** | Copies in the archive retain their image format. Leave both Extra limits blank to inherit the movie limits. Enter either Extra limit to set independent bounds. |

Width and height are optional whole numbers from 1 to 20,000 pixels. A single dimension limits only that side. The editor preserves aspect ratio and never enlarges a picture. JPEG conversion flattens transparency onto white. Animated images that need conversion are skipped and reported during import. The source files stay intact. Use **Manage pictures** for existing catalog images.

With JavaScript and browser storage enabled, the browser remembers the last submitted dimensions and format separately for each import source and picture type. Saved choices expand automatically on the next preview. To reset them, clear both dimensions and select **Keep original format** before applying. Without browser storage, the controls still work for the current submission. HTML export uses the export form’s own remember option.

## View covers and use movie commands

Hide the Poster column if you want more room for other fields. Select a movie
and choose **View Picture** in the toolbar, or press **Shift+F10** and choose
**Copy picture** or **Download picture**. These commands use the movie’s cover
even when the table does not show thumbnails.

Right-click a row or poster card, or press **Shift+F10** on its title. **Search
on the web** jumps to the configured site links. For editors, **Toggle selection**
changes the batch. **Check** or **Uncheck** changes the movie’s saved Checked
field. **Check out**, **Check in** and **Remove movie** identify the active
movie before you confirm. **Add movie** opens a new record.

## Repair several picture links

1. Sign in as an editor and choose **Manage catalog → Catalog health check**.
2. Under **Repair picture links**, choose the catalog folder or an
   [approved picture folder](web.md#pictures-in-other-folders). To narrow
   the search, enter a relative subfolder such as `Collection.amc_pics`.
3. Choose **Preview repairs**. The search includes subfolders and ignores
   filename case. Duplicate filenames and unreadable images are skipped.
   A moved poster may already display through automatic lookup. Review the
   replacement link to save that location in the catalog.
4. Clear any unwanted rows and choose **Apply selected repairs**. The server
   rechecks the catalog and selected pictures and saves the links together.
   Image files stay in place. Pictures under the catalog folder get relative
   links. Other approved folders use the server’s absolute paths.

Review up to 250 repairs at a time. Repeat the preview for more. A search
stops after 100,000 directory entries. Narrow the subfolder if that happens.

### Check the replacement covers

Each proposed link includes a thumbnail and the old and new paths. Start
with **Clear visible** before filtering if you want to apply only a few
repairs. Type a title, number or path in **Filter repairs** and choose
**Select visible** or **Invert visible**. Rows hidden by the filter keep
their check marks. Check the selected total before applying. Thumbnails
are private to the editor session that prepared the preview. If a file
changes, run another preview.

## Choose a server path or a file on this device

**Browse server** opens a folder list for signed-in editors. Open a folder,
type to search its contents and select a file. **Use this folder** inserts
a directory for media links, media import, NFO import or rescanning. The
chooser fills a field. Check the path before saving the movie or Extra.

- The server lists common video types under `--media-root`, which defaults
  to the catalog directory. The chooser skips dot-prefixed names and
  symbolic links. Picture choices also need to be inside the catalog
  directory. Use [picture folders](web.md#pictures-in-other-folders) for
  links to external artwork.
- A movie or Extra link inside the catalog directory is relative to that
  directory. A link to an external media root uses the server’s absolute
  path. A folder for import or rescanning is relative to the media root.
- **Browse** on the device inserts just the file name. For an Extra with
  a video URL such as `Trailer.webm`, open it from **Extras** in the
  dock and choose **Play Media**. Select the matching local file or
  folder. Playback uses the browser’s local copy. Close the player or
  switch Extras to release the file.
- The docked movie editor also has **Get information from files**. Review
  the resulting fields before saving. Local video data stays on the device.
