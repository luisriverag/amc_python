# Command-line contract

The `amc` console script and `python -m amc.cli` expose the same interface.
Commands write ordinary results to standard output and operational diagnostics to
standard error. `inspect --json`, `validate --json`, `list --json`, `search
--json`, `stats --json`, and `duplicates --json` each emit one complete JSON value
followed by a newline.

Run `amc -c movies.json export-amc preview.amc --preflight` to report conversion and metadata changes without touching the destination. The same option works for XML and CSV. See [the test conditions](verification-0.9.2.md#reading-the-results).

## Exit statuses

| Status | Meaning |
|---:|---|
| `0` | The command completed. Validation warnings, including unverified native structure, do not make validation fail. |
| `1` | `validate` recognized an invalid catalog and emitted one or more error diagnostics. `sync` found or left differences. |
| `2` | Command-line usage was invalid, or an operational/catalog error prevented the requested command. |

Import policy failures use status 2 and do not save the destination. Output files
are atomically replaced only after successful serialization.
For native input, `import SOURCE --native-encoding CODEC` selects the Python codec
used for AMC strings (default `cp1252`) without modifying the source. The option has
no effect on JSON, XML, or CSV input.
`import SOURCE --max-input-bytes N` rejects any source file larger than N bytes
before parsing starts; this applies to all formats — native, XML, and CSV.
`import-xml SOURCE --max-input-bytes N` applies the same size gate to the
convert-to-JSON workflow.
Native import additionally accepts `--max-movies`, `--max-picture-bytes`,
`--max-total-picture-bytes`, `--max-string-bytes`, `--max-custom-fields`,
`--max-list-values`, `--max-extras-per-movie`, and `--max-total-extras`. These
options can lower the default native parser budgets; an exceeded or invalid budget
returns status 2 before the destination is changed.
XML exports use UTF-8 by default. For legacy AMC on a Windows machine with
ANSI code page 1252, use `amc -c movies.json export-xml movies.xml --encoding windows-1252`.
If a character cannot be represented in Windows-1252, the export fails and
preserves any existing destination file.
Embedded BMP, GIF, JPEG and PNG pictures are written beside the XML. Keep
the referenced `amc-image-*` files with the catalog when moving it. XML
export reuses sidecars with identical bytes. A failed export can leave
completed sidecars in place for reuse on retry.

### Import CSV files and place pictures

To import a CSV file, run `amc -c movies.json import catalog.csv`. The encoding and separator are
recognized. To set them, add `--csv-encoding windows-1252 --csv-delimiter semicolon`.
`--csv-dates day` or `month` reads dates such as 03/04/2020. The import
turns the Extra columns, such as `ETitle`, into Extras, and keeps other
unknown columns as extra values. A column named like a custom field's
tag or name fills that field. Use `--column "Place=custom:Shelf"` for another heading.
CSV does not reconstruct custom-field definitions, or picture links from picture-status labels.
`--csv-delimiter` and `--csv-quote` take any single character. `--csv-extra-separator`
sets the text between Extras (`<+>`). `--csv-line-break` names text to turn into line breaks.

To move or resize pictures, run `amc -c movies.json convert-pictures store --preview`, then repeat it
without `--preview`. Other actions are `catalog-folder`, `pictures-folder`, `resize`, `relative`,
`absolute`, `rename` and `remove`. Existing picture files are never changed or deleted.

For a CSV file without headings, add `--csv-no-headings` and name the columns by number, such as
`--column 1=title --column 2=year`.

`import` can also place pictures. `--pictures store` keeps them in the catalog. Other choices are
`catalog-folder`, `pictures-folder`, `absolute`, `relative` and `remove`. `--extra-pictures` does the same for
Extras. `--no-extras` leaves out the Extras of new movies. With `--collision update`,
`--existing-extras add` or `replace` changes those of existing movies. No picture file is replaced.

`import` also reads files of [DVD Profiler, GCstar and Kodi](workflows.md#import-from-another-application).
Notes about values that were kept, left out or changed appear on standard error. Add `--preview` to see
the movies and notes without saving. `--rows 1-20,25` takes some movies. `--match` takes any field, such
as `media_label` or `custom:Shelf`. `--xml-encoding cp1252` reads an XML file with another encoding.
New custom fields of the file are added and the other settings of your catalog stay. For the
former behaviour, which stops when they differ, add `--metadata error`.

To see the movies of a Jellyfin server, run
`amc -c movies.json import-jellyfin https://media.example.org`. Add `--apply` to save them and
`--posters` to get the posters. The key comes from `JELLYFIN_API_KEY`, or `amc` asks for it. Never put it
in the command.

### Titles, exports and sorting

To show another title, put `--show-title translated` before the command. `--show-title template`
takes `--show-title-template "[OriginalTitle] - [Year]"`. `--articles sort` ignores articles such as The
when sorting, and `--articles end` shows them at the end. `--article-words` sets the articles.
Run `amc --help` for all choices. The catalog does not change.

To copy pictures to a folder, run `amc -c movies.json export-pictures FOLDER --movie-name title`.
`--movie-name` takes `number`, `original`, `title`, `original_title`, `translated_title`,
`media_label`, `custom:TAG` or `none`. `--extra-name`, `--name-prefix`, `--prefix-separator`,
`--extra-separator` and `--leading-zeros` complete the name. `convert-pictures rename` and its copy
actions take the same options.

To fill a database, run `amc -c movies.json export-sql movies.sql`. Add `--database standard` for
SQLite or PostgreSQL. `--fields`, `--table`, `--extras-table`, `--no-extras`, `--drop`,
`--no-create` and `--update` choose the commands. `--date-format dd/mm/yyyy` changes the dates. `--drop` deletes those tables when the file runs.

To update movies you already have, run
`amc -c movies.json import films.csv --collision update --match title-year --fields director,country`.
`--column "Film name=title"` sets the movie field for a CSV column. To choose export columns, run
`amc -c movies.json export-csv movies.csv --fields number,title,custom:Shelf`.
`--separator`, `--quote`, `--no-titles`, `--quote-all` and `--line-break` set the layout. Separators and
quotes can be any single character. `--extras` adds a column for each field of the Extras, and
`--extra-separator` sets the text between them. An export stops when its values could not be read back.
`--protect-formulas` puts an apostrophe before text that starts with `=`, `+`, `-` or `@`, so that a
spreadsheet does not run it as a formula. Plain numbers do not change. If you import the file again,
the apostrophes stay in the text, so leave the option out of files that you want to import.
Without these options, a CSV export writes common movie fields as comma-separated UTF-8.

To sort the Extras inside each movie, run
`amc -c movies.json sort-extras --by category --by title:desc --preview`, then repeat it without
`--preview`. Give as many fields as you need. `--number 4` limits it to one movie and can be repeated.
`--scope checked` uses the checked movies.

To take pictures along, run `amc -c movies.json export-amc out/movies.amc --pictures pictures-folder`.
Use `catalog-folder` to copy them beside the export, `store` to put them in an AMC catalog, or `remove`
to leave them out. `--picture-source {stored,copied,linked}` and `--picture-include {all,movies,extras}`
limit the choice. This works for XML, CSV, SQL and AMC. Pictures that cannot be read keep their link and
are listed. HTML template exports copy Extra pictures with `--copy-pictures --extra-pictures`.
Add `--max-width` or `--max-height`, in pixels, to make the copies smaller.

To import a Python export into AMC 4.2.3.2 on Windows ANSI code page 1252,
run `amc -c movies.json export-csv movies.csv --amc-compatible`. In AMC,
choose **File → Import → CSV Text / Excel**, set the field delimiter to
semicolon and the text block delimiter to double quote, and enable the
header row and automatic column assignment. This mode exports flat movie
fields with AMC headers. AMC computes the formatted title. Picture paths,
custom fields and supplementary records require native or XML interchange.

### Groups, custom fields and statistics

To list movies in groups, run `amc -c movies.json groups year --by 10 --round down`.
`--by` accepts `letters1` to `letters5`, `year`, `month`, or a number step from
0.001 to 1000. `--separator`, `--remove-notes`, `--sort-by-count` and `--join-single`
set the [group options](gui.md).

`amc -c movies.json search-links 5` prints web search addresses for movie 5. It opens
no website. Use `--sites FILE` for your own list, as in [the web catalog](web.md).

To list custom fields, run `amc -c movies.json custom-fields list`. `custom-fields export FILE.xml`
writes the definitions for this program or the original. `custom-fields import FILE` and
`custom-fields clear` show what would change. Add `--apply` to save, and `--delete-values`
if the change deletes values.

`custom-fields extra-values` lists the values that an import kept without a field.
`custom-fields adopt Price --type Integer` moves one to a new custom field in every movie that
has it. `--tag` and `--label` choose other names.

Use `amc -c movies.json stats --by star_vintage --every-value --output stars.svg`
for exact scores by release year. Omit `--every-value` to group by whole
stars. CSV, PNG, checked movies and filtered selections use the same counts.

To count movies by a field, run `amc -c movies.json stats --by country`.
Use names such as `media_type`, `decade`, `custom:Shelf` or `extra:category`.
Add `--output chart.svg` to save a chart. Use `.png` for a picture or `.csv` for the numbers.
`--chart {bars,columns,share}` sets the kind of chart. `--scope checked` counts checked movies only.
`--every-value` does not merge rare values or use ranges. `--hide-empty-months` leaves out months without movies.

### Working catalogs and JSON output

New working catalogs default to native AMC 4.2 at `catalog.amc`. If only
`catalog.json` already exists at the default location, it stays active.
Native saves retain a `.bak` copy and reject unrepresentable edits before
replacing the file. Use JSON for arbitrary movie extras and text outside
Windows-1252. Older native versions, XML, and CSV remain read-only inputs.

The JSON shapes are part of the CLI contract:

- `list` and `search` return arrays of JSON-v1 movie objects.
- `stats` returns an object with `movies`, `checked`, `total_length`,
  `average_rating`, `earliest_year`, and `latest_year`.
- `stats --by FIELD` returns an object with `field`, `movies` and `rows`. Each row has
  a `value`, a number of `movies`, and a `kind`: `value`, `others` or `empty`.
- `groups FIELD --json` returns an object with `field` and `groups`. Each group has a
  `value`, a list of `movies` numbers, and a `kind`: `value`, `singles` or `empty`.
- `search-links NUMBER --json` returns an object with an address for each website name.
- `duplicates` returns an array of movie-object arrays grouped by normalized display
  title and year.
- `inspect` returns a catalog-information object.
- `validate` returns an array of diagnostic objects.

`search QUERY` matches upstream's own field-scoped search
(`ActionFindFindnextExecute` in `main.pas`) rather than only a fixed default
field set: `--field NAME` restricts matching to one `Movie` field,
`--whole-field` requires an exact (case-insensitive) match instead of a
substring, and `--reverse` returns movies that do *not* match instead of ones
that do. An unknown `--field` returns status 2. Without `--field`, matching
checks the same broad default set as before (`amc.catalog.
DEFAULT_SEARCH_FIELDS`). `--expression` adds a condition such as
`'[Year] >= 2000 and [Director] <-- "Scott"'`, with or without `QUERY`. Without
`QUERY`, `--reverse` returns the movies that do not match the condition.
`list`, `groups`, `stats`, the `export-` commands, `sort-extras` and `run-script`
have the same option. `search-help` lists the fields, operators and functions,
also as `--json`. See the [search guide](search.md). Upstream's distinct "Find Next" (jump-to-match) vs. live-filter modes are not
implemented — this command always filters, matching the desktop's own search
bar.

Notable typed `Movie` fields accepted by `--field`, `edit`, and `add`
(all standard `Movie` field names are accepted; this is a non-exhaustive
selection of commonly searched or edited fields):

- `date_watched` — ISO date string (`"YYYY-MM-DD"`) for when the movie was
  watched. A first-class typed field; older catalogs that stored it as
  `extras["DateWatched"]` have it automatically promoted on load.
- `resolution` — video track resolution string, e.g. `"1920x1080"`. Populated
  automatically for MKV/WebM/MP4/MOV/M4V media imports via `import-media`.
- `framerate` — video track frame rate as a floating-point number or null.
  Populated automatically for MKV/WebM/MP4/MOV/M4V media imports.
- `languages`, `subtitles` — languages of the sound and subtitle tracks. Populated
  automatically for the same files.

`inspect` and `validate` also accept `--max-input-bytes` to reject a file larger
than the given size before any format-specific parsing starts (default 1 TiB).
JSON and native inspection load the full file to identify it, so this bounds the
work an untrusted-sized file can force; XML and CSV already inspect via streaming
readers. An exceeded budget is reported as a `validate` diagnostic and as an
`inspect` error, both without partially parsing the file.

## Safety-sensitive commands

- `export-amc` was verified with AMC 4.2.3.2 beta on Windows-1252. The CLI
  warns when an export uses a different codec. See the [compatibility matrix](compatibility.md)
  for field coverage. The command atomically writes AMC 4.2 bytes and preserves
  an existing destination under the sibling `.bak` name. Keep the JSON source.
- `backup` and `restore` copy to a same-directory temporary file, fsync it,
  validate the copied bytes, and replace the destination only after validation.
  `backup` refuses an existing file unless you add `--replace`. See
  [Backups](#backups).
- `import-media` fully discovers and inspects its bounded input set before saving;
  directory recursion is opt-in and extension filters are explicit. Use
  `--max-depth N` to include at most N subfolder levels (`0` scans only each
  supplied directory); unlike `--recursive`, a maximum depth implies recursion.
  `--merge-parts` combines adjacent, same-directory `CD1`/`CD2`-style names;
  `--disk-tag-regex` can replace that bounded default matching expression.
  `--import-pictures link|embed|relative|catalog-folder|pictures-folder` attaches a same-stem poster (preferred) or a
  `folder` image beside each media file; `--folder-picture-name` changes that
  fallback base name. Embedded images retain the same byte and pixel limits as
  the catalog picture workflow. Add `--pictures-as-extras` to make the matched
  picture an Extra instead of the movie cover. For XML catalogs choose a link or copy mode.
  `--extract full|defer|skip` controls metadata work: `full` performs normal
  codec inspection, `defer` records portable file facts and a pending-analysis
  marker, and `skip` records only naming/path facts and a skipped marker.
  Use `--extensions default` for the built-in common-video extension set, or
  `--clean-names` to turn file names into titles with the standard replacements.
  `--name-rules FILE` takes your own list. `--fill` names the fields to fill, `--size-unit` sets the
  unit of the file size, `--numbers gaps` uses free numbers first, and `--duplicates file` or
  `title` skips what the catalog has. Use
  `--title-filter-regex PATTERN` to remove release tags and separators from
  filename-derived titles. Cleanup expressions are bounded to 256 characters.
  `--progress`
  prints `Inspected N/TOTAL file(s)` to stderr as each file is inspected, useful
  for a large tree where inspection itself takes noticeable time. Because the
  catalog is only written once, after every file has been inspected, interrupting
  the command at any point during discovery or inspection — Ctrl+C or any other
  exception — leaves the destination catalog completely untouched; there is
  nothing to explicitly cancel or roll back.
- `loan-out` rejects an empty borrower or a movie loaned to a different borrower;
  `loan-in` rejects a movie that is not currently loaned. Both changes are saved
  atomically. Successful state transitions append an immutable timestamped event
  to JSON catalog metadata; repeating `loan-out` for the same borrower does not
  duplicate the event.
- `loan-out NUMBER BORROWER --include-media-label` and
  `loan-in NUMBER --include-media-label` apply the transition to every movie whose
  non-empty media label matches the selected movie case-insensitively. The complete
  group is validated before one atomic save; empty labels never form a group.
- `--include-native-number` expands a loan transition to movies that retained the
  same original native AMC number during import. This covers source catalogs with
  duplicate movie numbers even though AMC Python assigns unique working numbers.
  Both grouping flags may be combined; their union is saved atomically.
- `loan-history [--json]` lists the retained check-out/check-in events. History
  includes the movie number, media label, title, and borrower captured at the time
  of the transition. Interchange exports do not currently carry this Python-owned
  history metadata.
- `loan-history-export DESTINATION [--catalog-name NAME]` atomically writes the
  seven-column, tab-separated history layout used by upstream `loanhistory.pas`,
  including its `MovieLabel` header spelling and `yyyy/mm/dd hh:mm:ss` timestamps.
  Output is UTF-8 with CRLF lines; tabs and line breaks in values are rejected
  because the upstream layout defines no escaping convention.
- `borrower-add NAME` and `borrower-remove NAME` manage the persistent borrower
  list; `borrowers [--json]` combines that list with names on active loans without
  case-insensitive duplicates. A borrower who still has movies cannot be removed.
  Add `--return-movies` to check those movies in first, as the original does.
- `run-script SCRIPT NUMBER [NUMBER ...]` runs the supported Pascal Script
  subset and prints a JSON change preview. Use repeated `--field NAME` options
  for picker selections and repeated `--input TEXT` options for text prompts.
  Use `--pick-index INDEX` for a zero-based result from an AMC list or tree
  picker. Tree heading rows are excluded from the index.
  For one movie, use `--list-extras` to print its numbered Extras and revision.
  Repeat `--extra 2` with each desired one-based row number for scripts using
  `IsExtraSelected`. Include `--extra-revision REV` from the listing when applying
  or exporting a selection.
  Supply `--pick-index=-2` to choose **More results** when the script offers
  that action.
  Supply `--decision yes` or `--decision no` for each license, confirmation,
  or warning prompt. License acceptance lasts for the current run.
  Supply each kind of answer in the order the script requests it. With several
  numbers, script variables and unused answers carry over to the next movie, and
  the output lists the changes per movie. If any movie fails, nothing is saved.
  Pass
  `--apply` to save a successful preview
  to a writable AMC or JSON catalog.
  Use `--all` or `--checked` in place of the numbers to run on every movie or on the
  checked movies. `--pictures` chooses how to keep new pictures: `store` (in the catalog,
  the default), `catalog_folder`, `pictures_folder` or `link`. For example, with the original `SwapFields.ifs`:

  ```console
  amc -c movies.json run-script SwapFields.ifs 1 --field director --field producer
  ```

  The runtime supports constants, routines with `var` parameters, conditions,
  loops, one-dimensional arrays, indexed strings, and in-memory `TStringList`
  operations. Scripts can preview typed fields, custom fields, and Extras.
  To override script metadata
  settings, use `--option NAME=INTEGER`, `--parameter NAME=VALUE`, or
  `--load SETTINGS` for saved settings. Extras changes respect the script's
  add, modify, delete, and excluded-field settings.

  `uses` finds simple AMC-style `.pas` units next to the script or in
  `--units-dir DIRECTORY`. The loader resolves nested units before execution.
  Legacy XML scripts can read elements and attributes from bounded response
  strings using the `TJvSimpleXml` API subset.

  A script file is read with the Windows code page of its language, for example
  1251 for Russian. Names in another alphabet do not fit into an `.amc` file.
  Use a JSON catalog for them.

  Use [script file inputs and exports](#script-file-inputs-and-exports)
  when the script reads or produces local files.
  For live `GetPage` and supported `PostPage` calls, pass one
  `--allow-host HOST` per HTTPS host you intend to contact. Requests have size
  and count limits and redirects are blocked. Only use live web access for
  scripts you trust with the data they send.

  Alternatively, `--responses RECORDING.json` replays requests offline. The
  recording is a JSON array with `method`, `url`, optional request `body`,
  and response text in `response`. A GET entry can instead provide a base64
  image in `picture_base64` for a script that downloads a movie or Extra
  picture. Script images are capped at 2 MiB and 8 megapixels. Extended
  `GetPage2` through `GetPage5` calls replay by URL. In a live run, a referer,
  cookies and headers go only to the host you allowed. Headers that control the
  connection or a proxy are refused. Use the original AMC workflow below for
  website scripts that need unsupported syntax or host operations.

- `update-script SCRIPT` compares a script with the publisher's copy. It prints the
  differences, the checksum, the origin of each file and the other scripts that use a
  shared unit. Nothing changes until you add `--install`, which installs the script and
  its units as one step. `--sha256 SUM` installs only the copy that you reviewed.
  `--unit NAME=CHOICE` says what to do with a new shared unit: `private` (only for this
  script, the default), `shared` (for all scripts) or `keep`. Files that you added or
  changed are replaced only with `--replace-changed`. This command contacts the publisher's
  website.
- `script-versions SCRIPT` lists the older versions of a script. Add `--compare ID` to see
  what going back changes, or `--restore ID` to go back.
- For a legacy website script, use the original Ant Movie Catalog runtime
  with a working copy. These commands create an isolated workspace for the
  chosen movie numbers and show the result before updating your JSON:

  ```console
  amc -c movies.json prepare-script-run amc-job 1 2
  # In Ant Movie Catalog, run the script on amc-job/working.amc and save it.
  amc -c movies.json import-script-results amc-job
  amc -c movies.json import-script-results amc-job --apply
  ```

  Keep the other workspace files intact. In original AMC, set picture imports
  to store images inside the catalog. Changes to existing movies can carry
  metadata, embedded posters, and supplementary records back. The importer
  rejects changed movie numbers, changed custom-field definitions, newly linked
  pictures, and conflicting edits to the same field in AMC Python.
  Use `--native-encoding` when preparing the workspace if your AMC build uses
  a code page other than Windows-1252. Keep the script's original shared units
  installed in Ant Movie Catalog for the site you use.

- `inspect-script` and `list-scripts` emit metadata as JSON but never execute the
  inspected Pascal scripts. Static variable values are not returned.
- `configure-script SCRIPT --option NAME=INTEGER --parameter NAME=VALUE` applies
  case-insensitive, source-shaped option and parameter choices and emits the
  resulting metadata as JSON. Named option values are validated against the choices
  declared by the script. `--load SETTINGS` restores a matching JSON settings file,
  command-line overrides take precedence, and `--save SETTINGS` atomically persists
  the resulting public option/parameter values. This command never executes Pascal and
  static/session values are never written to the settings file.
- `export-html` escapes modeled movie values. Document and row templates are
  bounded and unknown row markers are rejected before destination replacement.
  This is AMC Python's own `{{MOVIES}}`-marker template syntax, distinct from
  `export-html-template` below.
- `export-html-template FULL_CATALOG_PAGE_PATH --full-template FILE
  --individual-template FILE` renders Ant Movie Catalog's own `$$TAG_NAME`
  HTML export templates — the same syntax and placeholders real AMC's HTML
  export uses — so a template a user already has keeps working without the
  original Windows application. At least one of `--full-template`/
  `--individual-template` is required; `--individual-dir` sets where
  per-movie pages go (default: the full page's own directory) and
  `--individual-filename` sets their naming pattern (default
  `{number}.html`). See `amc.html_template`'s module docstring for the exact
  tag coverage and documented scope boundaries (no upstream-verified parity
  claim). `--copy-pictures` copies resolvable linked or embedded posters;
  `--picture-directory` selects their relative output subdirectory (default
  `pictures`), and `--pictures-only-if-missing` preserves existing files.
  `--max-width` and `--max-height` limit the size of the copies. The export
  stops if a copy would replace one of the catalog's own picture files.
  It also stops, and names the files, if it would replace existing files with
  other content. Add `--replace` to allow that.
  Rating-icon images remain template-owned assets and are not copied. [Extra
  text loops](verification-0.9.2.md#printable-catalog-templates) take optional
  category, checked-state and range filters.
- `export-amc` atomically writes the source-derived AMC 4.2 layout. It preserves
  supported native metadata retained during import. The [compatibility matrix](compatibility.md)
  lists what was checked with the original program. The command does not modify the JSON catalog unless explicitly requested.
  `--encoding` selects the native string codec (default `cp1252`).
  `--max-output-bytes`, `--max-string-bytes`, `--max-picture-bytes`, and
  `--max-total-picture-bytes` lower the writer's byte budgets. `--max-movies`,
  `--max-custom-fields`, `--max-list-values`, `--max-extras-per-movie`, and
  `--max-total-extras` expose the remaining structural budgets. Invalid or exceeded
  budgets return status 2 without replacing an existing destination.
- Every `export-*` command accepts `--scope {all,checked}` (default `all`) and
  `--sort-by FIELDS [--sort-reverse]`, matching upstream's Export dialog's
  "Movies to include" and sort-order controls without changing the catalog
  itself — `checked` scopes to checked movies the same way the desktop's
  Checked view filter does; `--sort-by` accepts up to 64
  `Movie` fields or custom fields, such as `year:desc,title` or `custom:Shelf`
  (movies missing a value for a field sort last). `--sort-reverse` turns the
  whole order around. `selected`/`visible` scopes have
  no CLI equivalent since there is no interactive selection or search here;
  the desktop's own Export dialog offers those two in addition.
- `imdb-lookup NUMBER [--api-key KEY] [--imdb-id ID] [--timeout SECONDS]
  [--apply] [--download-poster] [--max-poster-bytes N]` fetches one movie's
  metadata from the OMDb API (https://www.omdbapi.com/, a REST API that
  legally re-serves a curated subset of IMDb's own data) and prints the
  field-level differences it would make — the catalog is left untouched
  unless `--apply` is also given. `--download-poster` additionally downloads
  the OMDb poster URL (bounded by `--max-poster-bytes`, default 10 MB) and
  embeds it atomically via `picture-set` — this implies `--apply`. This is a
  hand-written, first-party Python provider, not IFPS script execution; see
  `amc.omdb`'s module docstring and `docs/PORT_AUDIT.md` findings 29-31 for
  why. Requires an OMDb API key, obtained separately at
  https://www.omdbapi.com/apikey.aspx and never stored by this project: pass
  `--api-key` or set the `OMDB_API_KEY` environment variable. Without
  `--imdb-id`, the lookup uses the movie's own `url` field when it is already
  an `imdb.com` link, otherwise falls back to a title/year search. Only
  fields with a non-"N/A" OMDb value and a matching `Movie` field are
  proposed. Network access always uses an explicit, caller-supplied timeout
  (default 10 seconds) and never runs during the automated test suite.
- `picture-set NUMBER SOURCE` stores a linked picture path;
  `picture-set NUMBER SOURCE --embed [--max-bytes N] [--max-pixels N]` verifies a
  Pillow-supported image, bounds encoded bytes and decoded pixels, then base64-retains
  the bytes for native/JSON round trips. `--crop X,Y,WIDTH,HEIGHT` optionally stores a
  validated in-bounds crop using the source image format. Cropping requires `--embed` or a copy.
  `--storage catalog-folder` or `pictures-folder` copies the file beside the catalog, and `relative`
  makes a relative link.
  `picture-set-many --assign NUMBER=PATH [--assign NUMBER=PATH ...] [--embed] [--crop
  X,Y,WIDTH,HEIGHT] [--crop-for NUMBER=X,Y,WIDTH,HEIGHT ...]` applies the same
  embed/size settings to a distinct picture source per movie number in one atomic
  write; each movie may reference its own file, or the same file may be repeated
  across assignments to share one picture. `--crop` applies one shared rectangle to
  every embedded picture; `--crop-for` overrides it with a movie-specific rectangle,
  and may be repeated once per movie number that needs its own crop.
  `picture-export NUMBER DESTINATION` atomically
  writes embedded bytes or copies a linked picture, resolving relative links beside
  the catalog. `picture-clear NUMBER [NUMBER ...]` removes both linked and embedded
  state for one or more distinct movie numbers in a single atomic write.

## Synchronize two copies

Read [how a sync works](workflows.md#synchronize-two-copies) first. Prepare the
files once, then compare and synchronize as often as you like:

```bash
amc -c desktop.json sync-start common.json laptop.json
amc -c desktop.json sync laptop.json common.json
amc -c desktop.json sync laptop.json common.json --one-sided \
    --choose conflict=local --movie 12=keep --apply --update-common
```

`sync-start` gives every movie a persistent ID and makes the common copy. The
second working copy is optional. Existing files are never replaced.

`sync` writes nothing without `--apply`. The catalog of `--catalog` is the
local copy, and the first argument is the incoming one.

| Option | Meaning |
| --- | --- |
| `--one-sided` | Choose every change, new movie and deletion that only one copy has |
| `--choose STATUS=CHOICE` | One choice for all rows with a status |
| `--movie NUMBER[.FIELD]=CHOICE` | A choice for one movie. `--other-movie` uses the number in the other copy |
| `--row KEY=CHOICE` | A choice for one row, with its key from `--json` |
| `--choices FILE` | A JSON object with row keys and choices |
| `--pair COMMON:LOCAL:INCOMING` | Compare these movie numbers as one movie. `COMMON` can be empty |
| `--status STATUS` | Show only these rows |
| `--skip-problems` | Leave out choices that one of the files cannot hold |
| `--update-common` | Save the new common copy after the sync |
| `--json` | Write the report as JSON |

Statuses are `conflict`, `deletion-conflict`, `local`, `incoming`, `combine`,
`new-local`, `new-incoming`, `deleted-local` and `deleted-incoming`. Choices are
`local`, `incoming`, `both`, `keep`, `delete` and `copy`. A closer choice wins:
a movie before a status, and a row before a movie. `delete` for a whole status
leaves out movies on loan. Name each of them with `--movie`.

The exit code is 0 when no differences are left, 1 when some are left, and 2
after an error. After `--apply`, the command prints both restore commands. The
`undo` list of the JSON report has them too. If one file cannot be written, both
stay as they were.

## Writing and testing scripts

AMC's original authoring guide covers the `.ifs` metadata header, Pascal
syntax, shared `.pas` units referenced by `uses`, field constants, host
functions, classes, and debugging in the original editor. The repository
also preserves the English help page in its upstream source snapshot.
[AMC script-authoring reference](https://www.antp.be/doc/moviecatalog/tech_script_en.html) ·
[Checked-in English help](../src/original/Movie%20Catalog/help/tech_script_en.html)

Put the script and its shared units in the same directory, or point the
runner at a separate unit directory with `--units-dir`. From an installed
development checkout, use the parse-only audit to check scripts and their
unit dependencies. Then preview a script on a test catalog to inspect the
changes it proposes. For a provider script, add `--responses RECORDING.json`
to verify its requests and response handling offline.

```console
python tools/audit_scripts.py path/to/Scripts --parse-only --json
amc -c test-catalog.json run-script path/to/Scripts/Example.ifs 1
```

The original help documents AMC's API. AMC Python implements a subset of
that API. Its [compatibility matrix](compatibility.md) records the current
support and verification status.

## Backups

```console
amc -c movies.json backup
amc -c movies.json backups
amc -c movies.json restore --latest --preview
amc -c movies.json restore --latest --as recovered.json
amc -c movies.json restore --latest
```

`backup` without a name saves a dated copy beside the catalog. `backups` lists the copies with
their date, size, number of movies and whether they can be read. Add `--folder DIR` to look in
another folder, `--no-check` to skip reading them, or `--json`. `restore` takes a file, or
`--latest` for the newest copy that can be read. `--preview` shows the changes and writes
nothing. `--as NEW` saves a new file and never replaces one. A restore in place first keeps the
current file under `.amc-backups/<catalog filename>/before-restore-<date>`. These copies, and
the `sync-<date>` copies made before a sync, are never deleted automatically.

Every save also keeps the previous version beside the catalog, as `movies.json.bak` or
`movies.bak`.

## Recovering an automatic snapshot

If the catalog cannot be read, recover the newest good copy into a new file
with the same extension. The source catalog may be unreadable or missing.

```console
amc -c movies.amc recover-latest recovered.amc
amc validate recovered.amc
```

The command searches the dated copies, the copies made before batches and the
previous version, newest first. It skips
unreadable copies and prints the source it copied. It refuses to
overwrite an existing destination. Check the movie count, Extras and
linked pictures before using the recovered copy. Snapshots contain
catalog bytes and exclude externally linked media.

Desktop, CLI and browser edits check file revisions on load and before
replacement. Cooperating writers lock a sibling file named
`.movies.amc.amc-lock` while saving. The empty file remains after release.
Keep it in place. If another save wins, reload and review the changes.
Other programs may ignore the lock. Avoid concurrent edits on shares
that do not implement local file locking semantics.

## Portable collections

```console
amc -c movies.amc portable report
amc -c movies.amc portable pack collection.zip --template report.html --script mine.ifs
amc -c collection.zip portable restore NewCollection
# Only for trusted 0.8.1 backups with missing Extra artwork
amc -c legacy.zip portable restore Recovered --recover-legacy-extras
amc -c movies.amc portable rotate Backups --keep 7
amc -c movies.amc diagnostics
```

Use absolute paths and run the rotate command daily in Task Scheduler or
cron. It keeps seven verified copies per source path by default. Templates
are optional for pack. Rotation includes the catalog and movie pictures.
Restoration creates a new folder with catalog.json and numbered relative
picture and template files. Copy videos, template dependencies,
and preferences separately. `portable report` lists the files that an archive
does not hold. Add your own scripts with `--script`. Reconnect videos using Rescan Media. Supported linked picture
extensions are jpg, jpeg, png, gif, bmp and webp. Templates use html, htm
or tpl. Missing artwork stops the backup. `--leave-out-missing` makes the archive
anyway and lists those pictures. After a restore the list is in `not-in-archive.txt`.
Archives with scripts or left out pictures need this version or later to restore.
The uncompressed limit is 4 GiB.

`rotate` stops if the backup drive is not connected, or if the folder has lost its earlier
backups. Use `--new-folder` to start again in an empty folder. Older archives are deleted
only after the new one was read back.

Use trusted archives only. Checksums detect corruption. ZIP contents are
unencrypted. Diagnostics prints version, platform, aggregate counts and
an identity flag, excluding names, paths, settings and field contents.

### Portable archive changes in 0.8.2

Starting in 0.8.2, pack and rotate also copy linked
Extra pictures from native records and XML Extras. Embedded artwork stays
in the JSON copy. Missing linked artwork stops the backup. If the catalog
changes during packing, retry after the edit finishes. Rotation keeps
previous backups when packing fails.

**For 0.8.1 and older archives**, keep the original linked Extra pictures
separately. Restoring an old ZIP cannot recover files it never included.
See the [restore checks](data-formats/round-trip-checks.md#extra-artwork-and-backup-failures).

## Script file inputs and exports

Use `--input-file NAME=FILE` for each file a script may read. Pass the
same virtual name to its filename prompt with `--input`. For example:

```console
amc -c movies.amc run-script XMLImport.ifs 1 --input source.xml --input Example --input-file source.xml=other-catalog.xml --pick-index 0
```

Approve each expected output with `--output-file NAME`. A run lists the
staged filenames and byte counts in JSON. Add `--export-zip NEW_ZIP` to
publish them in a new ZIP using their basenames. For example, for a movie
whose expected export name is `[0001] Example 2001.txt`:

```console
amc -c movies.amc run-script ExportToTxt.ifs 1 --input C:/Reports --output-file 'C:/Reports/[0001] Example 2001.txt' --export-zip report.zip
```

File names are case-insensitive virtual aliases. A path in a script never
grants access to a folder. Text exports use UTF-8 and CRLF line endings.
XML documents and movie or Extra images can also be exported. For linked
artwork, select the image explicitly using its link as the virtual name.
`ImportPicture` embeds bytes from a selected input or an export staged during
the same run. `DeleteFile` can discard staged output from that run.
Scripts see fixed folders such as `C:\AMC\Catalogs\`, which stand in for your
real folders and reveal nothing about them. Relative names start there.
`CopyFile` and `MoveFile` work on staged files. Moving a selected input is refused.
Run catalog `--apply` separately from file export. The [desktop](gui.md#amc-script-manager)
and [web](web.md#browser-script-manager) script managers accept the same file choices.

## Proxy

`amc --proxy CHOICE ...` sets the proxy for `run-script`, OMDb, picture downloads and
update checks. Put it before the command. The choices are:

- `standard`: the system proxy, but scripts connect directly. This is the default.
- `system`: the system proxy for everything.
- `none`: no proxy.
- `http://USER@SERVER:PORT`: this server. The user name is optional.

The `AMC_PYTHON_PROXY` environment variable takes the same values. `amc-web` and
`amc-mcp` have the same option. Do not put a password in the address: it is refused.
Set `AMC_PYTHON_PROXY_PASSWORD`, or run `keyring set amc-python proxy`. In a terminal,
`amc` asks for a missing password. Jellyfin connections never use a proxy.

## Script credentials

For trusted scripts, install the optional credentials extra and use the
system keyring. For example, run `keyring set amc-python omdb` and supply
`--keyring ApiKey=omdb` to run-script. The optional keyring integration
requires a supported native backend. It fails if no supported store or
entry is available. The script receives the value and can disclose it.
Review scripts and explicitly allow only trusted live hosts. Avoid secrets
in command arguments and settings. Common credential parameter names are
omitted on settings save. Review and rotate any credentials in old files.

## SFTP uploads

After [configuring the SFTP destination](deployment.md#sftp-backups),
add `--sftp` to one of these commands. Without the flag they stay local.

```sh
amc -c movies.json backup --sftp
amc -c movies.json portable pack movies.zip --sftp
amc -c movies.json portable rotate /backups --keep 7 --sftp
```

The client prints the remote name on stderr after a successful rename.
Transfer errors return a nonzero exit status. The rotation count applies
to the local archive folder only.
