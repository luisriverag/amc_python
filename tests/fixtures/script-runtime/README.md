# Script runtime fixture

`SwapFields.ifs` is the unmodified Ant Movie Catalog maintenance script by
scorpion7552, version 2.0, distributed under GPL-2.0-or-later as stated in
its metadata. It tests original syntax, field-picker calls, and an actual
catalog change through the CLI.

- Source is the [Ant Movie Catalog script archive](https://update.antp.be/amc/scripts/archive/SwapFields.ifs).
- SHA-256 is `6f5b842f8a5f35e6f56a2eeeeb7e12ed6c44f2d1799a841d2ccb4f6d52b23131`.
- License text is in the repository [LICENSE](../../../LICENSE).

`omdb.ifs` is a compatibility revision of cage's OMDb script, version 0.1.1,
from the AMC 4.2.3.3 installer inventory. The original source SHA-256 is
`299484f442b4f076619738502ac1f3c2333c865204b517d204e81db7798741a3`.
The original header licenses the script under GPL-2.0-or-later.

The revision corrects its assignment and block syntax, accepts an API key
through the `ApiKey` parameter, uses HTTPS, and tolerates missing optional
XML attributes. The tests replay both the IMDb ID and title-search paths.
See the [CLI guide](../../../docs/cli.md#safety-sensitive-commands) for
script configuration and explicit HTTPS host access.
