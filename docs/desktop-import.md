# Desktop imports and XML copies

## Import a database

1. Open **File → Import Database**. Use **Browse** to choose a closed SQLite or Access file, or select a configured source. **File → Import Catalog** also recognizes `.sqlite`, `.sqlite3`, `.db`, `.db3`, `.mdb` and `.accdb`.
2. Pick the table and toggle the columns to include. Set up to three comparisons. Choose **All** to require every condition or **Any condition** to accept one. Leave the value empty for **Is null** and **Is not null**.
3. Choose an optional sort column, direction and row limit. In **Edit inline** or **Edit query**, use **Preview SQL** to check all of these choices together before applying them. Press **Ctrl+Enter** or **Run query** to open the review. Cancel during the query to discard its result.
4. Choose **Columns** to map source fields to movie fields. Remapping uses the same query result. **Back to query** returns to the conditions without writing any records. Use **Reload** or **F5** to reread the source and reset the column selection and filters.
5. Check the planned additions, replacements and skipped rows. Only **Import** changes the catalog.

The query builder uses listed columns and parameter values. It supports SQLite, local Access files and configured PostgreSQL sources. See the [query editor shortcuts](desktop-wizards.md#inspect-a-database-query). SQLite uses an isolated, read-only snapshot of a closed database up to 32 MiB. Close the other app first so there are no live journal or WAL files. SQLite 3.37 or later is required. Only ordinary tables and readable data columns are offered. The result is limited to 50,000 rows and 32 MiB. A smaller row limit is useful for a first review.

Configured SQLite sources use the same `AMC_WEB_SQLITE_SOURCES` aliases as the web service. Optional PostgreSQL sources use the [approved source configuration](deployment.md#optional-postgresql-sources-for-web-editors) in the environment of the desktop process. Install the `postgres` extra in that Python environment. The desktop can query only the configured table and columns with a read-only connection. No web service needs to be running.

## Bring in Microsoft Access tables

Install **MDB Tools** with `mdb-tables` and `mdb-export` on your system
`PATH` before starting AMC Python. On Debian or Ubuntu the package is
`mdbtools`. This optional desktop feature works without Microsoft Office.
If those programs are unavailable, export a table to CSV and use the
[CSV import wizard](desktop-wizards.md#assign-csv-columns).

1. Close the database in Access. Choose **File → Import Database → Browse**
   and select a trusted `.mdb` or `.accdb` file.
2. Wait for **Access snapshot · text columns**. Choose a table and the fields
   to import. **Cancel** during conversion leaves your catalog unchanged.
3. Use **Edit inline** to enter a listed table such as `[Movie List]` in
   **FROM**. A condition such as `[Movie Title] LIKE '*Alien*'` in **WHERE**
   becomes a case-sensitive substring check. **Preview SQL** shows the
   parameterized query on the snapshot. **Run query** opens row review.

The desktop reads a private copy and converts local table data to SQLite.
Values are text, so leading zeros stay intact and sorting is lexical by default.
Choose **Numeric column** for decimal comparisons and ordering on one field
without changing the original values. See the [query editor](desktop-wizards.md#inspect-a-database-query)
for supported numbers, dates and Access conditions. Dates
use year-month-day order. Database nulls remain distinct from empty strings
when filtering. Binary fields, linked tables, saved queries and macros do
not transfer. No Access SQL is run.

Keep the source, combined table exports and converted database within 32 MiB
each. Conversion allows up to 100 tables, 200 columns per table and 50,000
rows per table. MDB Tools has a 30-second budget. Applying a query row limit
does not reduce conversion work. For a larger source, export just the
relevant rows and columns as CSV. Use **Reload** to read an updated copy.

## Review duplicates and rows

**Match by** determines the existing movie number shown for each incoming row. Use **Existing only** or **New only** to select a group. **Keep both** assigns new numbers when necessary. **Skip incoming duplicates** leaves matching movies alone. Check the field list and blank-value policy before choosing an update.

Type part of a title, number, year or matching number in **Filter rows** and press Enter or **Check matches**. This replaces the checks, keeping every row visible for comparison. An empty filter checks all rows. Sort by clicking a heading. **Auto size columns** measures the headings and current values. Scroll horizontally for long titles. Sorting leaves the original import order intact.

## Import artwork as Extras

In **File → Import Media**, choose a picture storage method, then enable **Use matching pictures as Extras instead of covers**. The media settings remember the destination. An image matching the movie file or named `folder` becomes an Extra. XML Extras need linked or copied artwork.

## Export a separate XML catalog

**Save** in **Catalog Properties** stores a changed XML encoding in the
working AMC or JSON catalog alongside owner edits. Undo or redo restores
both together. The encoding applies to separate XML exports. The XML tab
in the desktop export workspace starts with that choice, or UTF-8 for
catalogs without a saved setting. Pick another encoding on the tab to
override it for the current export.

In **File → Catalog Properties**, choose **XML encoding** and either **Export saved XML** or **Export draft XML**. The draft includes pending owner, email, website and description edits without applying them to the open catalog. The picker includes the original AMC encodings alongside UTF-8 and UTF-16. Type an encoding name or alias such as `UTF8` or `latin1` to select its equivalent from the list. Unsupported names are rejected before saving. Prefer UTF-8 for multilingual catalogs. The open catalog retains its format. Check the [compatibility matrix](compatibility.md) before relying on an XML export for interchange.
