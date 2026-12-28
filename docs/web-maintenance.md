# Compare movies and review maintenance changes

Sign in as an editor. Open **Tools → Selective Rollback** for the three
comparison sources. **Tools → Sync from Catalog** opens the upload form
directly. The Tools menu carries over checked movie numbers. Clear the
optional **Movie numbers** field to compare all matching records.

## Choose a source

- **Sync from Catalog** compares an uploaded AMC or JSON file against the
  open catalog. Only the open catalog can change. The uploaded file is a
  snapshot. Repeat the upload if the other copy changes.
- **Catalog history** uses the server's shared undo history. Choose 1
  for the most recent change, 2 for the previous change, and so on.
  A field is eligible only if it still has the value immediately after
  that step. This protects later edits to that field. Restarting the
  server or reloading an externally changed file clears the history.
- **Backups** compares a nearby saved copy. If the backup changes during
  review, start again.

The upload and backup comparisons use persistent movie IDs if both
catalogs have them. Otherwise the server matches by movie number. For
uncertain number matches, compare both titles and years. Tick **Same
movie** only if you recognize the match. Leave the proposed fields
unchecked if you are unsure.

These comparisons update existing movie fields. They skip additions,
removals, numbers, check marks, borrowers, pictures and Extras. For a
merge with a common ancestor, use [catalog sync](web.md#synchronize-two-copies)
instead.

## Review and apply

**Clean Selection**, **Rescan Media** and **Selective Rollback** show
100 proposed changes per page. Check the **Before** and **After**
columns. Cleanup starts with the first page checked. Subsequent pages
start unchecked. Missing and ambiguous scan results cannot be selected.

Use **Previous page**, **Next page** or **Go to page** to store your
choices and continue without writing the catalog. The count above the
table includes selections on other pages. Browser Back may show an
expired page. Use the buttons inside the review to change earlier choices.

Tick **Confirm changes** and choose **Apply changes** to save selected
rows from all pages together. Previews expire after ten minutes, when
the catalog changes or when the editor signs out. Start a new preview
if a review expires. See [shared history](web-history.md) for undo and
backup retention.
