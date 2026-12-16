# AMC Python Extras

The native AMC Python installer includes 112 original scripts and four
shared units from the Ant Movie Catalog 4.2.3.3 standard Windows installer,
plus a corrected OMDb script and the AMC Python actor-extra example. Open
**Movie → AMC Script Manager…** to select a bundled script.

The original files are unmodified. They come from the publisher's matching
`amc_full.rar` distribution (SHA-256
`936f4b7705217e652847a9c62e975c22e52195cbc6e9ea81d6f8c85d021853bb`).
The selection includes scripts with an explicit GPL version 2 or 3 grant that
load using the included shared units. `JsonUtils.pas` carries a GPL notice
without a version. Each original file retains its author and license header.
License texts are in `licenses/`.

Preview a field swap using the original Ant Movie Catalog maintenance script:

```console
amc -c movies.json run-script Scripts/SwapFields.ifs 1 --field director --field producer
```

Preview a supplementary actor record:

```console
amc -c movies.json run-script "Scripts/Add Actor Extra.ifs" 1 --parameter "Actor=Example Name" --parameter "Role=Lead"
```

Add `--apply` to save a reviewed preview. The actor-record example is
GPL-2.0-or-later.

The packaging smoke test loads all bundled scripts and runs the field-swap
and actor-extra examples. Provider calls and catalog updates still need
verification per stock script. The corrected OMDb script has offline replay
coverage and requires your API key for live use. See `IMDb-provenance.md`
for attribution of the separately retained script fixtures.
