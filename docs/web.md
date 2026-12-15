# Web interface

Launch the read-only web catalog on the requested default address:

```console
amc-web movies.json
```

Open `http://localhost:6910/` from the same machine. The server binds to
`0.0.0.0:6910`, as requested, so other machines that can reach the host may also
read the catalog. For local-only use, run:

```console
amc-web movies.json --host 127.0.0.1
```

For container hosting, follow the [Docker deployment guide](deployment.md).

The web interface is a new AMC Python feature rather than a ported upstream web
server. Its UX deliberately follows the original/desktop catalog manager: a movie
table, search, All/Loaned/Available/Checked/Unchecked views, movie details, linked
or embedded posters, poster thumbnails in the table, and safe HTTP(S) movie links.
The compact table omits checked and borrower columns; those values remain available
through filters and the individual movie page. Movie pages show the modeled catalog
and technical media fields, including a retained native file path when available.
Column headings toggle ascending/descending sorting and display the active direction.
The Layout selector switches between the information-dense original-style table and
a responsive poster-card gallery. Cards retain the current search/view/sort/page
controls and show availability or the current borrower without exposing mutations.
It is keyboard accessible, responsive for narrower screens, requires no JavaScript,
and does not import or require Tk.
Results are paginated with selectable, bounded page sizes of 25, 50, 100, or 250
rows. Search, view, sorting, direction, and page size are retained in navigation
links, preventing a large catalog from producing an unbounded HTML response.
The **Catalog** link on a movie page also restores the search, filter, sort,
layout and page from which the movie was opened.

Use **Search in** to restrict matching to a movie field, **Whole field only**
for an exact case-insensitive match, and **Exclude matches** to invert the
search. These options stay active in sort, page, and movie-detail links.
**Statistics** shows whole-catalog totals, ratings, and the most common
directors, categories, and countries. Its **Back to catalog** link restores
your browsing state.

**Loan history** shows the newest recorded checkouts and returns first,
with 100 events per page. **Download TSV** exports the entire history
using the same columns and chronological order as the desktop export.
Borrower names appear in both views. The browser sends no catalog changes
when viewing or downloading history.

The server notices when another AMC Python process replaces the catalog and reloads
it before the next request. If the changed file is incomplete or invalid, readers
continue seeing the last valid snapshot and receive a visible reload warning; a
failed reload never replaces the published web view with partial data.

## Read-only HTTP API

The `/api/v1` endpoints serve UTF-8 JSON with the same network access and
last-valid catalog behavior as the web page. Use `--host 127.0.0.1` for local
access.

| Endpoint | Response |
| --- | --- |
| `GET /api/v1/openapi.json` | OpenAPI 3.0.3 document for client generation and API explorers. It describes the read-only paths, query parameters, JSON response models and binary poster response. |
| `GET /api/v1/catalog` | Movie count, owner, description and custom-field definitions. Catalog-level values take precedence over XML and native metadata. Missing text and definitions use empty strings and an empty array. |
| `GET /api/v1/stats` | The CLI statistics fields plus up to ten directors, categories (`top_genres`) and countries, sorted by count with alphabetical ties. Grouping uses the stored field text. `rating_distribution` counts each stored movie rating in ascending order. |
| `GET /api/v1/movies` | `page`, `size`, total matching rows and a `movies` array containing scalar catalog fields. |
| `GET /api/v1/movies/{number}` | Movie fields, retained extras and `picture_info` containing an embedded flag and a poster URL when the catalog has a picture reference. Embedded image bytes are omitted from the JSON. |
| `GET /api/v1/movies/{number}/picture` | Original validated image bytes with a detected image MIME type. Missing movies or pictures return 404. Unreadable, invalid or oversized pictures return 422. |

Movie-list query parameters are `q` (up to 500 characters), `field` (a scalar
movie field name or blank for the default search fields), `whole_field` and
`reverse` (`0` or `1`), `view` (`All`,
`Loaned`, `Available`, `Checked`, or `Unchecked`), `sort` (`number`, `title`,
`year`, `director`, `checked`, or `borrower`), `desc` (`0` or `1`), `page`
(starting at 1), and `size` (25, 50, 100, or 250). Defaults match the web table.
Invalid list parameters return a JSON 400 error. A page beyond the result set
returns an empty array with the matching row count.

The interface is intentionally read-only. It has no authentication or TLS and must
not expose catalog mutations on an untrusted network. Use the service-backed desktop
or CLI for editing, loans, imports, backups, and exports. Linked poster files are
served only after the same catalog-relative resolution used by the desktop UI.
Responses include a restrictive content-security policy, referrer protection, and
content-sniffing protection. Posters are decoded before serving and receive their
detected image MIME type rather than trusting the catalog filename. Poster responses
are limited to 25 MiB and 40 million decoded pixels; missing, unreadable, malformed,
or oversized images produce an HTTP error instead of terminating a request handler
or consuming unbounded decode memory.
