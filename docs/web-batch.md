# Edit or remove a selection

Sign in as an editor and narrow the catalog with Search or the filters. Check individual rows, use Shift while clicking to select a range, or use **Select page**. With session storage enabled, choose up to **25,000 individual movies** across pages in the same tab and filter. You can skip any row or uncheck movies after selecting a page.

Sorting, resizing columns, switching layouts and closing groups keep the same selection. A different search, filter or specific group has its own selection. Saving an inline cell edit keeps that movie selected while it still matches. If another session changes a movie, the old selection cannot authorize edits to the new version.

For 251 to 25,000 results, **Select all … matches** opens a dedicated bulk editor. It captures the current filtered movie numbers once, even when a movie appears under multiple group headings. Above 25,000 results, narrow the search first. Manual selections over 250 support batch editing, checking and unchecking, removal review, statistics, export, print and loans. Scripts, picture actions, clipboard operations, duplication, cleaning and NFO export keep their 250-movie limit. Checked, unchecked and whole-group shortcuts also use the smaller limit. Use individual rows or **Select page** to build larger sets.

For larger selections the server checks the entire catalog revision before accepting the list of numbers. A changed catalog can invalidate off-page selections. Check the count before submitting.

1. For a manual selection, open **Batch actions → Edit selection fields**. The all-matches button takes you straight to this page.
2. Enter new values for category, director, producer, country, languages, media type, source, certification, date watched, comments, color tag or checked state. Empty inputs preserve the current values. Use **Clear** to erase a field, or choose **Unchecked** to remove a check mark.
3. Choose **Preview changes**. Review the counts per field and expand the list to see the titles that will change. Apply the changes to save them in one operation.

**Remove selection** opens a separate confirmation page. Review the titles, tick **Confirm removal** and submit. Check in any movies still on loan first. Removing records leaves external media files in place.

If the catalog changes while you are reviewing, reload the catalog and start again. The server verifies the catalog revision, reviewed scope and edits before saving. Reviews also expire when the server restarts or your login session changes.

## Choose the scope

**Select page** and **Invert page** affect visible movies only. Collapsed groups keep their selections. The out-of-view count includes hidden selections and other pages. A movie in two visible groups counts once.

Focus a movie title and press Shift+Up or Shift+Down to extend the selection. At the page boundary, press again to continue on the next or previous page. Reverse direction to shrink the range while preserving earlier manual selections. In Posters, Shift+Left and Shift+Right also work. Crossing pages requires session storage. **Select none** resets the starting point.

**Invert matches** flips the entire filtered result across pages. For more than 250 matches this opens a review containing all matches except your individually selected movies. **Select none** clears the manual selection.

The review also offers **Selection statistics**, **Export selection** and **Print selection**. These buttons use the reviewed movie list and ignore unsaved field edits. Leave **Movies** set to **Selected** to keep that scope. The server keeps up to 32 temporary selections per catalog. Each is tied to your login and the catalog revision and expires after an hour. Reopen the review if a selection expires or the catalog changes.

Statistics remembers the field, chart style, **Show every value** and **Hide empty months** in this browser. The saved chart preferences omit the selected movie numbers.

## Loans

In **Loans**, sort borrowers by name or number of loans. Choose a borrower to show their movies and fill in the checkout name. Choose **Everyone** to review all loans. In either movie table, click a column heading to sort, then click again to reverse the order.

- **Check out**. Expand **Find movies** to search by title, media label or exact number. Tick available movies, then choose a borrower or type their name. You can also enter comma-separated movie numbers. With JavaScript, the browser keeps typed names and numbers in memory while you search, sort or turn pages. Choosing another borrower replaces the name and keeps the numbers. Reloading or leaving Loans discards unsaved text. The browser does not save typed borrower names in its preferences or session storage.
- **Check in**. Tick movies in **On loan** and review the selection before returning them. Changing the borrower filter starts a separate return selection.

The movie picker shows 100 results per page and the loans list shows 500. With JavaScript and session storage, up to 25,000 checked movies in each table stay selected across pages and sorting in this tab. Use **Select page** to add available rows. The count, out-of-view total and movie numbers appear alongside **Select none**. Each selection is tied to the catalog revision. After a catalog change, select again. Without session storage submit choices on the current page before moving on.

The two grouping options apply to both check-out and check-in. The browser remembers these switches without storing borrower names or loan selections as preferences.
