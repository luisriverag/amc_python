# Edit movie search links

You can reach this shared list from **Preferences → Shared settings → Search site links** or `/manage/search-sites`.

Sign in as an editor and choose **Search site links**. The links appear under
**Search on the web** on movie detail pages. Every viewer sees the same list.
Use public addresses and keep passwords, API keys and private data out of them.

1. Select a row to change its name or address. **Add site** inserts a new row
   after the selected one. **Add separator** inserts a line between groups.
   Any name beginning with a dash creates a separator.
2. Place the cursor in the address, then choose **Insert field**. It replaces
   any selected text. For example, `https://example.org/find?q=%s&year=[Year]`
   uses the original title when available and otherwise the displayed title.
   The picker includes catalog custom fields. Unavailable fields expand to
   empty text. Field values are URL encoded. The website name must stay fixed.
3. Use **Move up**, **Move down** or **Remove**. With focus in the list,
   use the arrow keys to select, Alt with an arrow to reorder, or Delete to
   remove the current row.
4. Choose **Preview links** to check the list using the fictional movie
   *Night & Day* (2001), directed by Léa Roy. The preview uses no movie
   data from your catalog. It generates text without contacting a website.
   Opening a link on an actual movie page sends the substituted values to
   that website.
5. Choose **Save** to publish your changes. **Use the standard list** replaces
   the draft only. **Cancel** leaves saved settings unchanged. Saving an empty
   list removes the links.

The list accepts up to 50 entries, including separators. Use distinct names
and HTTP or HTTPS addresses. **Edit as text** offers the original plain editor,
also available when JavaScript is disabled. Put one `Name | Address` per line
and use a dash for a separator. The first pipe separates the name and address,
so keep names containing pipes in row mode.

The editor saves `web-search-sites.json` beside the catalog. Catalogs in that
folder share the file. Saved links take precedence over `--search-sites` at
startup. If another editor saves changes first, copy your draft from the
conflict page, reopen the list and reconcile your changes before saving.
