# AMC Python Extras

The native AMC Python installer includes two maintenance scripts and two provider scripts. Open
**Movie → AMC Script Manager…** to select a script from the installed folder.

Preview a field swap using the original Ant Movie Catalog maintenance script:

```console
amc -c movies.json run-script Scripts/SwapFields.ifs 1 --field director --field producer
```

Preview a supplementary actor record:

```console
amc -c movies.json run-script "Scripts/Add Actor Extra.ifs" 1 --parameter "Actor=Example Name" --parameter "Role=Lead"
```

Add `--apply` to save a reviewed preview. The bundled original swap script
is unmodified. See `SwapFields-provenance.md` and `licenses/GPL-2.0.txt` for
authorship and license terms. The actor-record example is GPL-2.0-or-later.

The bundle also includes the revised `omdb.ifs` and the retained
`IMDB (Actor images).ifs` with its `JsonUtils.pas` unit. Both provider scripts
have offline replay tests. Live OMDb requires your API key. Live IMDb Actor
Images verification remains open. See `IMDb-provenance.md` for attribution.
