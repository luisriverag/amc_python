# Native AMC catalog format

The native `.amc` format stores a fixed ASCII header followed by binary
catalog data. The version in the header describes the file format. For example,
Ant Movie Catalog 4.2.3.2 beta writes format 4.2.

## Header and records

AMC Python matches the entire 65-byte header, including the leading and
trailing spaces. It recognizes 1.0, 1.1, 2.1, 3.0, 3.1, 3.3, 3.5, 4.0, 4.1
and 4.2. See [the header table](../../src/amc/native.py) and upstream
[`TMovieList.LoadFromFile`](https://github.com/luisriverag/amc_python/blob/654199175f6f8e009037719f2f45e79277ac1be2/src/original/Movie%20Catalog/movieclass.pas).

| File versions | Catalog and movie framing |
| --- | --- |
| 1.0, 1.1 | Fixed-size movie records follow the header. Short strings have a one-byte length within fixed storage. |
| 2.1, 3.0 | A fixed-size catalog properties record precedes the fixed-size movie records. In 3.0, each movie record can be followed by embedded picture bytes. |
| 3.1, 3.3, 3.5 | Length-prefixed owner, mail, site and description precede movie records. Formats 3.1 and 3.3 have an additional ICQ string between mail and site. |
| 4.0, 4.1, 4.2 | Catalog properties also contain column settings, GUI properties and counted custom-field definitions. Each movie stores a value for each definition, in definition order. Format 4.2 also stores a counted list of supplementary records after the movie's custom values. |

Fixed records use Delphi field alignment as declared in
[`movieclass_old.pas`](https://github.com/luisriverag/amc_python/blob/654199175f6f8e009037719f2f45e79277ac1be2/src/original/Movie%20Catalog/movieclass_old.pas).
Variable-length records use little-endian 32-bit signed integers for counts and
lengths. A length-prefixed string contains exactly that many bytes and has no
terminator. Booleans occupy one byte. Movie records continue to end of file
without a catalog-wide movie count or per-movie length prefix. The upstream
record reader and writer have no catalog checksum or compression layer.
Structural checks detect invalid lengths and incomplete records, but a change
to a byte that still forms a valid field may go undetected.

The [upstream format guide](https://github.com/luisriverag/amc_python/blob/654199175f6f8e009037719f2f45e79277ac1be2/src/original/Movie%20Catalog/help/tech_format_en.html)
lists the field order for modern records. Use the Delphi stream methods for
implementation details, including the owner, mail, site and description order.

Format 2.1 and 3.0 dates are Delphi `TTimeStamp.Date` day numbers counted
from 0001-01-01 as day one. The upstream `TMovieList.ReadRecords` converts
them to the modern AMC date epoch. The 2.1 reader treats the historical
1901-01-01 placeholder as unset. JSON retains the raw legacy day number
alongside any modeled date.

## Text and pictures

Native strings contain bytes in the producer's code page. The headers carry no
encoding marker. AMC Python defaults to Windows-1252 and accepts an explicit
native codec for import and export. Windows-1252 is the code page verified
against the original application. Use JSON for editing text outside a given
native code page and choose the export encoding only when the receiving
application supports it.

Modern movie and supplementary pictures have a name string, a byte count and,
for positive counts, the original image payload. A positive count generally
uses an extension in the name field. With a zero count, the name can hold a
relative or absolute path, or be empty. Pre-3.0 external movie pictures can
instead be stored beside the catalog under a catalog-and-movie-number filename.
The Python reader preserves embedded bytes and applies configurable size limits.

## Compatibility evidence

Genuine files cover native 3.5, 4.1 and 4.2. Earlier layouts are source-derived
and exercised with synthetic fixtures. The first release targets format 4.2 on Windows-1252 for export. Older native
formats are import paths with the coverage documented below. AMC 4.2.3.2 beta on Windows-1252 opened, saved and reopened representative
Python-written catalogs. See the [fixture guide](../../tests/fixtures/README.md)
and [compatibility matrix](../compatibility.md) for the tested scope.
