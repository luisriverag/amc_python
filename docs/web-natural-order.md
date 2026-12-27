# Natural sorting

In the web catalog, open **Preferences → Catalog page**, select **Natural sorting (Episode 2 before Episode 10)** and choose **Save preferences**. For a title list on the home page, also set **Sort by** to **Title**. The browser remembers the setting in its preferences cookie. Other visitors keep their own settings.

On the desktop, open **Preferences → Displayed title** and select the same option. The open list refreshes when you save. Both interfaces start with natural sorting off. Clear the checkbox and save to restore alphabetical comparisons.

## How it works

The option changes how text fields compare when you choose a sort. It leaves the active sort fields and directions in place. Each run of decimal digits is compared by value, even in a label with several runs.

| Ascending alphabetical order | Ascending natural order |
| --- | --- |
| Season 10 Episode 1 | Season 2 Episode 2 |
| Season 2 Episode 10 | Season 2 Episode 10 |
| Season 2 Episode 2 | Season 10 Episode 1 |

- Comparison ignores case. **Episode 02** and **episode 2** tie. Another sort field can break the tie. Otherwise the incoming order is preserved.
- Title comparisons use the displayed title and your article settings. With **Ignore them when sorting**, **The Episode 2** sorts before **Episode 10**.
- Descending order reverses the comparison. Missing field values stay last in either direction. A missing title can still use the translated or original title.
- Text fields such as media labels and custom text fields follow this choice. Numeric fields still compare by numeric value. In text, signs and decimal points separate digit runs.
- The same rule applies to movie group names, Extra text fields and sorted reports and exports. Extra group names always use natural order. Choose the same fields and directions in the export or report form to reproduce a catalog sort.

Saving the preference leaves catalog data unchanged. **Catalog order** keeps the existing order. If you explicitly renumber movies by a text field or apply an Extra sort, the chosen order determines the saved result.
