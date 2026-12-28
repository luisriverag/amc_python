# Review sync changes and large imports

## Compare working copies

Open **Catalog sync**. Choose uploads for a ZIP download or use the paths
of two server files to update the working copies in place. See the
[web guide](web.md) for preparation and backup details.

- **Show** filters differences by status. Use **Find** for a movie number,
  title or field name, then **Filter**. Each page shows up to 100 differences.
- Expand **Common copy** in a row to compare the original value with the
  two current values. **Not compared** lists comparison notes when present.
- Choose which values to keep. **Skip** leaves a difference unresolved.
  Filters and page buttons keep decisions from other pages. The **Selected**
  count includes hidden choices. Clear a filter to check the entire review.
- In reviews of more than 100 differences, all choices start at **Skip**.
  **Use suggestions on all pages** fills skipped rows that have a suggested
  resolution, even outside the filter. Conflicts still need a decision.
- For different IDs, open **Pairs**. Enter the local and other movie numbers.
  If you know the original number, enter it under **Common copy** too.
  Choose **Pair Movies** to compare the records. **Separate Pair** reverses
  the match during review. Pairing recalculates the affected rows and keeps
  choices on unchanged rows. Choose **Both** on the movie ID row to retain
  a single ID when applying the sync.
- All copies still require persistent IDs. When no movie ID is shared by
  all three, check the files carefully and make a manual pair before
  proceeding. A review supports up to 1,000 manual pairs.

Only **Apply sync** or **Download synchronized copies** commits the chosen
values to the corresponding files or ZIP. The server validates choices
against the current comparison on each page. Uploaded previews expire
after ten minutes. Catalog changes require a fresh review.

## Choose import rows

For a merge of more than 500 movies, enable JavaScript and open **Preview
import**. The browser pages through 100 rows at a time. Search and sort
apply to the whole preview. **Check matches** and **Uncheck matches** cover
all filtered pages. **Check all** and **Check none** affect the entire input.
Shift-click selects a range in the displayed order.

Use **Preview selected rows** after changing the selection. Check the
updated totals before choosing **Apply changes**. The server recalculates
the merge using original source positions and retires the previous
preview. Replacement imports and strict duplicate rejection retain their
existing whole-file behavior.
