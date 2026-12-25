# MCP server

From the repository root in an [activated virtual environment](getting-started.md#requirements-and-installation),
install the optional Model Context Protocol server. Start with a copy of
your catalog. Connected clients can change records and export private data.

```sh
python -m pip install -e ".[mcp]"
amc-mcp /path/to/catalog.json
```

For a local client, use its stdio configuration. Give the client an absolute
path to the `amc-mcp` executable if its environment cannot find the command.

```json
{
  "mcpServers": {
    "amc": {
      "command": "amc-mcp",
      "args": ["/path/to/catalog.json"]
    }
  }
}
```

- Search and inspect with `search_movies` (words, or an [expression](search.md) that `search_help` explains), `get_movie`, `get_stats`, and `list_borrowers`.
- Edit with `add_movie`, `edit_movie`, `remove_movie`, `loan_out`, and `loan_in`.
  Movie inputs use the catalog's field types. Loan changes can cover multiple movies.
- Set `OMDB_API_KEY` in the server environment to preview changes with `imdb_lookup`.
  Apply a current preview with `apply_imdb_update`, optionally specifying which
  fields to save.
- `export_catalog` returns JSON, XML, or CSV. Small text exports are inline.
  Larger exports return a resource URI. Decode and concatenate the base64 chunks
  in order, following the `next` URI until it is null. Cached exports expire
  after ten minutes and the server retains up to two at a time.
- Read `amc://catalog/metadata`, `amc://movies/{number}`, or
  `amc://catalog/all`. Follow `next` for more catalog pages.

Local stdio clients can edit by default. When `AMC_WEB_EDITOR_SECRET` is set,
every write and `imdb_lookup` require that secret in the `editor_token` argument.
Reads then hide [what web readers cannot see](web.md#what-each-person-can-see): folders of
pictures and media files, the email address of the owner, and archives. `get_movie` and
`export_catalog` give everything with the token. Reads over SSE hide the same values.
Movies, comments, borrowers and loan history are not hidden. To use
HTTP SSE, run `amc-mcp /path/to/catalog.json --transport sse`. The server binds to
`127.0.0.1` and uses `http://127.0.0.1:6911/sse` by default. SSE writes require
`AMC_WEB_EDITOR_SECRET`. For remote clients, put SSE behind a trusted,
access-controlled TLS proxy that forwards both `/sse` and `/messages/`, preserves
streaming, and passes a loopback Host header. Read calls expose catalog data
to anyone who can reach the endpoint. See the [deployment guide](deployment.md).
