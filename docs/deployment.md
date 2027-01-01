# Deploy the web catalog

The default Docker and Compose setup serves the [web catalog and API](web.md)
read-only. For authenticated editing use the [standalone editor](#docker-compose-editor)
or a [local Python installation](web.md#enable-browser-editing).

Both Compose files include [optional authenticated MCP](mcp.md#docker-compose).
It starts only with `AMC_MCP_KEY` set. Its port is published on all host
interfaces independently of the web address. Use a firewall and TLS when
traffic can leave a trusted network.

## Choose a service

| Goal | Start here | Data location |
| --- | --- | --- |
| Browse without editing | [Default Compose](#docker-compose) | Read-only mount |
| Try an editor on a copy | [Quick start on a trusted LAN](#quick-start-on-a-trusted-lan) | Catalog copied once into the checkout’s `data/` |
| Edit the original with normal Compose commands | [Configure once](#start-the-lan-editor-with-standard-compose-commands) | Existing parent folder mounted at `/data` |
| Upgrade an already configured editor | [Update and troubleshoot](#update-an-existing-lan-editor) | Existing mount and private `.env` |
| Allow access only from the host | [Loopback editor](#docker-compose-editor) | Dedicated writable directory |

## Docker Compose

From the repository root, create a `data` directory and copy your JSON catalog
there as `catalog.json`. Copy any linked images with the same relative paths.
An empty directory opens an empty catalog.

```console
docker compose up --build --wait
```

Open `http://127.0.0.1:6910/`. The Compose service publishes only to the
host's loopback interface and mounts the catalog directory read-only.
Container replacements leave the host files in place. The service runs as
UID and GID `10001`. On Linux, grant that identity read access to the catalog
and images and traverse access to their directories.

Copy `.env.example` to `.env` to override the defaults.

| Variable | Default | Purpose |
| --- | --- | --- |
| `AMC_DATA_DIR` | `./data` | Host directory mounted at `/data`. |
| `AMC_CATALOG` | `/data/catalog.json` | Catalog path inside the mount. |
| `AMC_HOST` | `0.0.0.0` | Container listen address. Leave this at the default for port forwarding. |
| `AMC_PORT` | `6910` | Internal listener and health check port. |
| `AMC_PUBLISHED_PORT` | `6910` | Port on the host's loopback interface. |
| `AMC_WEB_PICTURE_FOLDERS` | none | More folders inside the container with [linked pictures](web.md#pictures-in-other-folders), separated by `:`. |

`docker compose ps` shows health status. The probe checks whether
`GET /api/v1/catalog` responds successfully, including when the server is
serving the last valid snapshot. Use `amc validate` when you need to verify
the current catalog file.

## Quick start on a trusted LAN

From the repository on Linux, run the following command as the user who owns
your catalog. Substitute the server’s private IPv4 address and your filename.

```bash
bash tools/lan-editor.sh 192.168.1.50 movies.amc
```

To skip the prompt on rebuilds, set `AMC_WEB_EDITOR_SECRET='your-unique-password'`
in the checkout's `.env` beside `compose.editor.yaml`. Keep that file private
with `chmod 600 .env`. A nonempty exported value takes priority. The launcher
uses Docker Compose to read the file and never runs it as a shell script.
Otherwise choose a password when prompted. Open `http://192.168.1.50:6910` on your LAN.
Pass a filename in the repository root or a path such as `/home/b/movies.amc`.
The script copies the catalog into `data/` once and
reuses that working copy on later runs. Put linked picture folders in `data/`
with their relative paths intact. The original stays untouched. The script
sets `AMC_LAN_IP` for the editor and uses the catalog owner’s UID and GID.
HTTP sends passwords and catalog data unencrypted. Use a unique password,
restrict the port to your trusted LAN and do not forward it on your router.

### Edit an existing catalog in place

Back up the catalog first. Use this option only if you trust editors with
**write access to the entire parent folder**, including any scripts, source
code and hidden files. Prefer a dedicated catalog folder without credentials.
Run as the non-root catalog owner with read and write access to the file and
read, write and search access to its directory.

```bash
bash tools/lan-editor.sh --in-place 192.168.1.50 /home/b/docker/amc_python/RPlex_Mov.amc
```

This mounts `/home/b/docker/amc_python` at `/data`. The helper starts the
editor without copying the catalog, creating folders or changing permissions.
A save updates the original file. Existing copies under `data/` are ignored.
Use the actual catalog path, since the helper rejects symbolic links to the
file. Relative paths in this mode start in the directory you run the command from.

The container can read existing relative links such as
`RPlex_Mov.amc_pics/cover.jpg`. For HTML export use `/data/Template` for the
sibling template folder. Templates saved in the web editor live in
`web-preferences.json` beside the catalog. Only put trusted scripts in
`Scripts/`. Close desktop editors before making changes through the web.

### Start the LAN editor with standard Compose commands

For the same in-place setup, run this once from the checkout as the catalog
owner. The folder must be writable and the entire folder is shared with the
editor. Back up the catalog before editing.

```bash
bash tools/lan-editor.sh --configure 192.168.1.50 /home/b/docker/amc_python/RPlex_Mov.amc
docker compose up --build
```

The first command saves the LAN address, host folder, container catalog path,
UID, GID and `COMPOSE_FILE=compose.editor.yaml` in the checkout's private
`.env` (mode 600). It keeps an existing `AMC_WEB_EDITOR_SECRET` from that
file, otherwise saves the exported password or asks once. Keep the file
private. Shell variables override file values when Compose runs.

Use `docker compose up` for normal starts, `docker compose up -d` for background
operation and `docker compose down` to stop. After pulling code changes, use
`docker compose up --build` to refresh the image. Remove the `COMPOSE_FILE`
setting to restore the default read-only Compose file.

### Update an existing LAN editor

Run these commands in the **source checkout** containing the Dockerfile and
the private `.env` created by `--configure`. Keep your catalog in its existing
data directory. Back up that whole directory before upgrading. Close any
desktop program writing the same file.

```bash
git pull --ff-only origin main
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

Open the configured address, for example `http://192.168.1.16:6910/`.
Sign in and look for **Add movie**, **Manage catalog** and **Bugs**.
Check **Preferences → Screen profiles** to confirm the new browser controls
loaded. A normal restart can use `docker compose up -d`. Rebuilding after
a pull is necessary because the image contains the Python sources.

If you previously used a custom read-only Compose file, first switch to
the repository's [one-time configuration](#start-the-lan-editor-with-standard-compose-commands).
For an existing catalog, the expected arrangement is:

```text
source checkout/                         data directory mounted at /data/
  compose.editor.yaml                      RPlex_Mov.amc
  Dockerfile                               RPlex_Mov.amc_pics/
  .env                                     Template/
                                           Scripts/  (optional)
```

The service's `read_only: true` protects the container filesystem. The editor
uses a **writable bind mount** for `/data` and starts in private editor mode.
Changing a mount flag in the reader service alone does not enable editing.
Check the active service and mount without printing passwords:

```bash
docker compose exec amc id
docker compose exec amc sh -c 'printf "%s\n" "$AMC_CATALOG"; ls -ld /data "$AMC_CATALOG"; test -w /data && test -w "$AMC_CATALOG" && echo writable'
```

| Symptom | Check |
| --- | --- |
| Only browsing and filters appear | Check `COMPOSE_FILE=compose.editor.yaml` in the checkout's `.env`, shell overrides and the active port. Sign in as an editor. A reader has fewer commands. |
| Rebuilding still shows the old page | Verify the checkout with `git log -1 --oneline` and the running service with `docker compose ps`. Reload with cache bypass. Check that the open tab points to this server and port. |
| A password prompt returns | Use `--configure` once. The Compose editor reads `AMC_WEB_EDITOR_SECRET` from the checkout's `.env` at startup. Protect it with mode 600. Avoid sharing the output of a full Compose configuration dump. |
| Permission denied or saves fail | The catalog owner needs write access to the file **and** write and search access to its directory for temporary files and atomic replacement. Compare `id` on the host with the container user. Fix the specific ownership or group permissions. Avoid running the launcher as root. |
| Wrong catalog or missing pictures | Check the active catalog under `/data`. The copy-based launcher can be serving a different file under `data/`. Inspect **Bugs**, preserve sibling folder names and check file case and relative links. Additional [picture folders](web.md#pictures-in-other-folders) must be mounted and configured using container paths. |
| A custom HTML card is missing | Check `/data/Template`, the selected movie template and **Bugs**. Use **Full details** to inspect the record independently of the template. |
| Scripts are missing or edits disappear | Check whether a nonempty `/data/Scripts` takes precedence. For temporary bundled copies, use [Keep these scripts](#bundled-scripts-in-the-editor) before restarting. |
| A mobile layout or alert seems inactive | Open the bare catalog URL and check [screen profiles](web-preferences.md#set-up-a-phone-and-a-desktop). On an HTTP LAN choose **In this tab** and keep the progress page open. |

Use `docker compose logs --tail=80 amc` for startup failures. Review logs
before sharing. A healthy login endpoint confirms the server responds.
Verify the actual catalog, linked pictures and write access separately.

## Docker Compose editor

Use `compose.editor.yaml` **by itself**. It replaces the read-only service,
requires sign-in, and defaults to the Docker host’s loopback interface.
Do not publish the editor on all network interfaces. Use an SSH tunnel to reach
it from another machine. Only grant access to trusted editors. They can change
catalogs, manage files inside the mounted directory and run scripts.

Back up your catalog. Put a writable copy and linked pictures in a dedicated
folder, keeping their relative paths. Mount only that folder. Put trusted scripts
and their shared units in its `Scripts` subfolder. On Linux, run these commands
from the repository as the non-root owner of the data files. Adjust the paths
and the case-sensitive catalog name. Choose a long random secret and keep it in
a password manager.

```bash
export AMC_DATA_DIR="$HOME/amc-data"
export AMC_CATALOG=/data/movies.amc
export AMC_UID="$(id -u)" AMC_GID="$(id -g)"
mkdir -p "$AMC_DATA_DIR/Scripts"
read -rs -p "Editor secret: " AMC_WEB_EDITOR_SECRET
echo
export AMC_WEB_EDITOR_SECRET
docker compose -f compose.editor.yaml up -d --build --force-recreate --wait
```

Open `http://127.0.0.1:6910/`, sign in and choose **Manage catalog**. Use
**Catalog menu** on small screens. A read-only legacy AMC catalog must be
converted to a writable working copy before editing. The editor health check
checks the login page. Verify a save on a test copy before switching to live data.

For remote access, run `ssh -N -L 16910:127.0.0.1:6910 user@docker-host` on
your computer and open `http://127.0.0.1:16910/` there. Keep the tunnel open.
The editor accepts loopback names and the configured LAN IP only. Other containers on the same
Docker network may reach the listener, so keep that network private.
Environment variables must be supplied again for future Compose commands.
Use the same Compose project and file to recreate the editor after pulling updates.
Running the default Compose file again switches back to the read-only service.

### Bundled scripts in the editor

After updating the checkout, rebuild the editor with `docker compose up -d --build`
if your private `.env` selects `compose.editor.yaml`. Open **Script Manager**.
The image includes the desktop Extras package with 112 original AMC 4.2.3.3
scripts, four shared units, the corrected OMDb script and Add Actor Extra.
License texts and the source inventory are in `/app/extras` in the image.
Bundling does not run scripts or enable website access. Provider compatibility
varies. Review previews before applying changes.

If `/data/Scripts` is missing or empty, the editor works on private copies
in temporary memory. **Keep these scripts** saves the entire set, including
your edits, to `Scripts` in the mounted data folder. Save before stopping or
restarting the container to retain edits. This requires a writable data
folder and an empty writable Scripts folder if one already exists.

A nonempty Scripts folder takes precedence. The editor does not merge or
replace your files, including on an image upgrade. To inspect the packaged
versions separately, run `docker compose cp amc:/app/extras ./amc-extras`
with a new destination. Stop the editor before manually copying selected
scripts and their shared units into your existing folder.

### Optional HTTPS access for website scripts

Website previews use uploaded response recordings by default. To allow direct
requests, set `AMC_WEB_SCRIPT_HOSTS=movies.example,images.example` in the
editor's private `.env`, replacing the examples with trusted public DNS names.
Use exact hostnames without schemes, ports or wildcards. Recreate the editor
container after changing the list. Leave the variable empty to disable access.

Editors select permitted hosts for one manual, single-movie background preview.
A trusted script can place movie data or parameters in request URLs, so keep
credentials out of the inputs. Live previews accept no file uploads. Requests
use HTTPS GET on port 443, connect directly to a checked public address and
verify the site's certificate. They do not follow redirects, forward cookies
or custom headers, or use the proxy. Use recordings if your deployment requires
a proxy. Automatic previews stay offline.

## Optional SQLite sources for web editors

To offer a saved source in the editor, put a closed SQLite snapshot in
the mounted catalog folder and set this in the Compose editor’s `.env` file.

```dotenv
AMC_WEB_SQLITE_SOURCES='{"Library":"/data/library.sqlite"}'
```

Use absolute paths inside the container. Only configure databases that
all editors may read. Symlinks and snapshots with pending journal or WAL
files are rejected. Recreate the service with `docker compose up -d`.

## Optional PostgreSQL sources for web editors

The server operator can expose selected columns of ordinary PostgreSQL
tables to all signed-in editors. Configure a dedicated login with only
`CONNECT`, schema `USAGE` and `SELECT` on those columns. Use PostgreSQL 12
or newer with a certificate trusted by the server's system CA store.

For the Compose editor, add these settings to the checkout’s private
`.env` file. Keep its file permissions at 600. If the LAN setup tool has
already added `COMPOSE_FILE`, keep its existing line. Replace the sample
connection details and password with the values for your read-only login.

```dotenv
COMPOSE_FILE=compose.editor.yaml
AMC_WITH_POSTGRES=1
AMC_WEB_POSTGRES_SOURCES='{"Library":{"host":"films.example.org","port":5432,"database":"media","user":"catalog_reader","schema":"public","table":"movies","columns":["title","year","director"]}}'
AMC_WEB_POSTGRES_PASSWORD='replace-with-your-read-only-password'
```

Rebuild the editor from the checkout.

```bash
docker compose up -d --build
```

Each key names one source. The port defaults to 5432 and the schema
defaults to `public`. Use exact identifiers with letters, digits, spaces,
dots, hyphens or underscores. All configured sources share the password
from `AMC_WEB_POSTGRES_PASSWORD`.

For a Python installation, install the optional driver with
`python -m pip install '.[postgres]'`. Supply `AMC_WEB_POSTGRES_SOURCES`
and `AMC_WEB_POSTGRES_PASSWORD` through the server environment.

In **Import catalog**, select **Database source** and click **List tables**
to load the configured columns. Choose filters, sorting and a CSV column
map. **Run query** reads rows for review. **Apply** updates the local
catalog. **Reload** runs the read again. Leave the sources unset to
disable PostgreSQL import.

Connections verify the host and certificate. A read-only transaction uses
a 15-second statement timeout. Each server process accepts two concurrent
imports. Each import allows 200 columns, 50,000 rows, 32 MiB of CSV and
16,384 characters per cell. Text, numeric, boolean, date, timestamp and
UUID columns are supported. Views, generated fields, binary columns and
inherited rows are excluded. The browser receives the source alias and
column names. Connection settings and SQL stay on the server.

## Jellyfin import for web editors

The server operator can enable import from one Jellyfin library. Set
`AMC_JELLYFIN_URL` to its HTTPS base address, optionally including a path
prefix. The address must be reachable from the web server or container and
have a trusted TLS certificate. Use the final address without credentials,
a query or a fragment. The connector does not follow redirects.

Set `JELLYFIN_API_KEY` through the server's environment or secret manager.
For a Bash session, enter the key at the hidden prompt.

```bash
export AMC_JELLYFIN_URL=https://media.example.org/jellyfin
read -rs -p "Jellyfin API key: " JELLYFIN_API_KEY
echo
export JELLYFIN_API_KEY
```

Restart the web editor with these variables. For Docker, recreate it using
the same editor command and data directory as before. Only the editor
Compose file passes these optional variables. Keep the key out of the
catalog folder, repository and browser. Administrators who can inspect the
container environment can see the key.

All editors can preview the library, including the media file paths and
optional posters. Grant editing access accordingly. Remove the variables
and recreate the editor to disable new Jellyfin requests.

## Docker Engine without Compose

Create the data directory first. Replace `/absolute/path/to/data` with its
absolute path on the Docker host.

```console
docker build -t amc-python-web .
docker run --rm --name amc-web --read-only --cap-drop=ALL --security-opt=no-new-privileges -p 127.0.0.1:6910:6910 --mount type=bind,source=/absolute/path/to/data,target=/data,readonly amc-python-web
```

## Run without Docker

In an environment where AMC Python is installed, start the same read-only app:

```console
amc-web movies.json --host 127.0.0.1 --port 6910
```

For remote access, keep the host port on loopback and put a TLS reverse proxy
on the same host. Point the proxy at `http://127.0.0.1:6910`. For the read-only Compose service, restrict
access at the proxy or network. A Python server with an editor secret
can require [reader sign-in](web.md#private-catalogs-and-reader-accounts)
with `--private`. Keep that server on loopback and use `--secure-cookies`
behind the HTTPS proxy. Readers can see loan information.

### Behind a proxy

Caddy needs no settings. For other proxies:

- Pass on the `Host` header, or send `X-Forwarded-Host`. Otherwise the server refuses forms
  with "This form came from another address".
- Add the address of the visitor at the end of `X-Forwarded-For`. In nginx, use
  `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`. Without it, all visitors
  share one limit for wrong secrets.
- Send `X-Forwarded-Proto: https`, or start the server with `--secure-cookies`. Both limit the
  cookies to HTTPS.
- Let the proxy listen on another port than the server. On `127.0.0.1`, the server refuses a
  request that uses another name with its own port. This stops websites that point their
  own name at your computer.

## Backups and upgrades

Back up the host data directory, including linked images. To restore, validate
a copy with the [recovery workflow](getting-started.md#back-up-and-restore),
then replace the configured host catalog and restore its image layout.
To upgrade, update the checkout and run `docker compose up --build --wait`
again. Use `docker compose logs amc` if startup fails.

### SFTP backups

SFTP is optional. It uses the OpenSSH `sftp` client directly and needs
no SCP command or remote shell. Set up a dedicated account with permission
to upload and rename files in an existing directory. Check the server's
host key with its administrator and put the verified entry in `known_hosts`.
For a nonstandard port use the OpenSSH `[host]:port` format. A login password
in the URL is rejected. Interactive prompts are disabled.

**Docker editor on Linux.** Outside the catalog and checkout, create a
private directory containing only `id` (the private SSH key) and
`known_hosts`. The user identified by `AMC_UID` must be able to read both.
Give the key mode 600 and ensure the matching public key is authorized
on the backup server. Add these settings to the editor's existing `.env`,
replacing its previous `COMPOSE_FILE` line and substituting your own paths.

```dotenv
COMPOSE_FILE=compose.editor.yaml:compose.sftp.yaml
AMC_BACKUP_SFTP=sftp://backup@nas.local:22/catalogs
AMC_BACKUP_SFTP_DIR=/home/me/.config/amc-sftp
```

Run `docker compose up -d --build`. The overlay mounts only this directory
read-only and sets the client paths. Rebuild if you change the editor UID.
The LAN configuration helper resets COMPOSE_FILE when run again.
Open **Manage catalog → Backups**, check **Also upload via SFTP**, then
choose **Create backup**. Editors can request the upload. The browser
cannot supply a server address, key or remote path.

For the desktop app or CLI, install OpenSSH and set `AMC_BACKUP_SFTP`
in the process environment. The client can use the current SSH agent
and standard known hosts. For dedicated files also set
`AMC_BACKUP_SFTP_KEY` and `AMC_BACKUP_SFTP_KNOWN_HOSTS` to their paths.
In the desktop **Backups** window check **Also upload via SFTP** before
**Back Up Now**. For scheduled jobs, see [CLI examples](cli.md#sftp-uploads).

A normal backup copies only the catalog. Use a portable archive for
linked artwork. Each successful transfer gets a unique name. Uploads
use a temporary `.part` name and rename on completion. If a transfer
fails, the local copy stays available and a partial remote file can
remain. Local rotation never deletes remote files. Set retention on
the backup server. To restore, download the completed file and follow
the usual local restore instructions. Verify a test restore first.

## Tagged container images

Container images retain Cosign signing independently of the
[desktop signing policy](decisions.md#adr-0011-defer-desktop-publisher-signing).
To build locally instead, follow [Compose](#docker-compose).

### Verified 0.9.2 RC 1 image

The [v0.9.2-rc.1 prerelease](https://github.com/luisriverag/amc_python/releases/tag/v0.9.2-rc.1)
is available as `ghcr.io/luisriverag/amc_python:v0.9.2-rc.1`. The
[publishing workflow](https://github.com/luisriverag/amc_python/actions/runs/50601217300)
signed and verified the digest below with Cosign. The same job
pulled that digest, mounted a one-movie catalog read-only and ran with
a read-only root filesystem, no network access and all capabilities
dropped. The process ran as UID 10001, reported version 0.9.2rc1 and
returned a movie count of one from `/api/v1/catalog` over loopback.

Verify the image before deploying it by digest.

```sh
cosign verify \
  --certificate-identity https://github.com/luisriverag/amc_python/.github/workflows/publish-container.yml@refs/tags/v0.9.2-rc.1 \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  ghcr.io/luisriverag/amc_python@sha256:522fdf6afc01470b1ea9cc7e7b7a6e335cd23bca82f8a15795cef80e4f98195e
```

### Verified 0.8.2 image

The [v0.8.2 release](https://github.com/luisriverag/amc_python/releases/tag/v0.8.2)
is available as `ghcr.io/luisriverag/amc_python:v0.8.2`. The
[publishing workflow](https://github.com/luisriverag/amc_python/actions/runs/50085210224)
signed and verified the digest below with Cosign. A separate smoke test
pulled that digest, mounted a one-movie catalog read-only and ran with
a read-only root filesystem, no network access and all capabilities
dropped. The process ran as UID 10001, reported version 0.8.2 and
returned a movie count of one from `/api/v1/catalog` over loopback.

Verify the image before deploying it by digest.

```sh
cosign verify \
  --certificate-identity https://github.com/luisriverag/amc_python/.github/workflows/publish-container.yml@refs/tags/v0.8.2 \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  ghcr.io/luisriverag/amc_python@sha256:a6da7e5be508d232bd1d6152ccd6e049e8cd37299aaaaed4880957edc18e7045
```

### Historical verification of 0.7.1

The [v0.7.1 release](https://github.com/luisriverag/amc_python/releases/tag/v0.7.1)
is available as `ghcr.io/luisriverag/amc_python:v0.7.1`. The
[publishing workflow](https://github.com/luisriverag/amc_python/actions/runs/50004948779)
signed and verified the digest below with Cosign. A separate smoke test
pulled that digest, mounted a one-movie catalog read-only and ran with
a read-only root filesystem, no network access and all capabilities
dropped. The process ran as UID 10001, reported version 0.7.1 and
returned a movie count of one from `/api/v1/catalog` over loopback.

Verify the image before deploying it by digest.

```sh
cosign verify \
  --certificate-identity https://github.com/luisriverag/amc_python/.github/workflows/publish-container.yml@refs/tags/v0.7.1 \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  ghcr.io/luisriverag/amc_python@sha256:a0e3967571d56955b71cd0edbc7f9c24073020789571c7fde76019c10059943c
```

### Links to other catalog servers

Set `AMC_WEB_CATALOG_URLS` to a space-separated list of trusted server origins
in the editor's private `.env`, for example
`AMC_WEB_CATALOG_URLS="http://library:6910 http://archive:6910"`.
The editor header lists these under Recent Catalogs, most recently used first.
Each server keeps its own catalog. Use distinct hostnames because browsers
share cookies between ports of the same host. Leave this setting empty for a
single catalog.
