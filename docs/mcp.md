# MCP server

## Docker Compose

Both the default and editor configurations use the same mounted catalog for
web and MCP. Generate a separate key with `openssl rand -hex 32`. Put the
result in the checkout's private `.env` as `AMC_MCP_KEY`. Keep your other
settings, including `COMPOSE_FILE`, unchanged.

```dotenv
AMC_MCP_KEY=
AMC_MCP_PORT=6911
```

With a nonempty key, `docker compose up -d --build --wait` starts both
services and publishes the MCP port on **all host interfaces**, independent
of `AMC_LAN_IP`. Later starts can use `docker compose up`. Removing the key
and recreating the container disables MCP. Compose can still show an
automatically assigned port for an unused container socket. The internal
port 6911 is reserved for MCP. Use `AMC_PUBLISHED_PORT` to change the web
port on the host.

For a server at `192.168.1.16`, configure a client with these settings.

| Setting | Value |
| --- | --- |
| Streamable HTTP | `http://192.168.1.16:6911/mcp` |
| Legacy SSE | `http://192.168.1.16:6911/sse` |
| Authorization header | `Bearer <value of AMC_MCP_KEY>` |

Send the header on every request, including SSE message posts. Keys in the
URL are ignored. Anyone with the key can read movie and borrower data.
Default Compose mounts the catalog read-only. In editor mode, pass
`AMC_WEB_EDITOR_SECRET` as the tool's `editor_token` for writes, private
fields and OMDb lookup. Only give that secret to trusted clients.
Use a trusted LAN or a TLS reverse proxy and firewall the direct port.
Plain HTTP sends both credentials and data in clear text.

For `docker run`, pass `-e AMC_MCP_KEY -p 6911:6911` with the key exported
in the host environment. For a Python installation, the equivalent server
command is `amc-mcp /path/to/catalog.amc --network`.

## Local Python installation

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
`export_catalog` give everything with the token. Unauthenticated local SSE reads hide the same values.
Movies, comments, borrowers and loan history are not hidden. To use
HTTP SSE, run `amc-mcp /path/to/catalog.json --transport sse`. The server binds to
`127.0.0.1` and uses `http://127.0.0.1:6911/sse` by default. SSE writes require
`AMC_WEB_EDITOR_SECRET`. For remote clients, put SSE behind a trusted,
access-controlled TLS proxy that forwards both `/sse` and `/messages/`, preserves
streaming, and passes a loopback Host header. The standalone `--transport sse` mode allows reads by anyone who can reach the endpoint. See the [deployment guide](deployment.md).
