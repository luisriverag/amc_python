"""Export the open, restricted HTML layout as a portable site download."""

from __future__ import annotations

import io
import re
from collections.abc import Callable
from zipfile import ZIP_DEFLATED, ZipFile

from .catalog import Catalog
from .html_template import layout_fragment, layout_general_text
from .model import Movie
from .web_template import _markup

_LIMIT = 64 * 1024 * 1024
_HEADER = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
_SUFFIX = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
    "image/bmp": "bmp",
}


def template_archive(
    catalog: Catalog,
    source: str,
    mode: str,
    name: str,
    picture: Callable[[Movie, int], tuple[bytes, str]],
) -> bytes:
    """Use only the editor's formatting subset, escaped values and verified local pictures."""
    if mode not in {"both", "catalog", "individual"}:
        raise ValueError("Choose at least one of Full catalog page or Individual movie pages.")
    if not source or len(source) > 16384 or source.count("$$") > 64:
        raise ValueError("Use 1–16384 characters and up to 64 placeholders.")
    markup = _markup(source)
    before, begin, rest = markup.partition("$$ITEM_BEGIN")
    if begin:
        body, _, after = rest.partition("$$ITEM_END")
        before = layout_general_text(before, catalog, name)
        after = layout_general_text(after, catalog, name)
    else:
        body, before, after = markup, "", ""
    stream = io.BytesIO()
    remaining = _LIMIT

    def charge(data: bytes) -> None:
        nonlocal remaining
        remaining -= len(data)
        if remaining < 0:
            raise ValueError("HTML export exceeds 64 MiB.")

    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:

        def image(movie: Movie, extra: int) -> str:
            try:
                data, mime = picture(movie, extra)
            except (OSError, ValueError, IndexError):
                return ""
            if mime not in _SUFFIX:
                return ""
            charge(data)
            filename = f"{movie.number}-{extra}.{_SUFFIX[mime]}"
            archive.writestr(filename, data)
            return filename

        def tag(path: str) -> str:
            return f'<img src="{path}" alt="">' if path else ""

        index = [_HEADER, before]
        links = []
        for position, movie in enumerate(catalog, 1):
            filename = f"{movie.number}.html"
            poster = image(movie, 0) if "$$ITEM_PICTURE" in body else ""
            extras: dict[int, str] = {}
            template = re.sub(r"\$\$ITEM_PICTUREFILENAME(?:_NP)?\b", poster, body)
            template = template.replace("$$ITEM_FILEINDIV", filename if mode != "catalog" else "")

            # Load only pictures included by the template's Extra filter.
            def extra_file(i: int, holder: Movie = movie, files: dict[int, str] = extras) -> str:
                if i not in files:
                    files[i] = image(holder, i + 1)
                return files[i]

            def extra_tag(i: int, load: Callable[[int], str] = extra_file) -> str:
                return tag(load(i))

            block = layout_fragment(
                template,
                catalog,
                movie,
                record_number=position,
                source_name=name,
                poster=tag(poster),
                extra_image=extra_tag,
                extra_filename=extra_file,
            )
            if mode != "individual":
                link = f'<a href="{filename}">#{movie.number}</a>' if mode == "both" else ""
                charge((block + link).encode())
                index.append(block)
                if link:
                    links.append(link)
            if mode != "catalog":
                document = (_HEADER + before + block + after).encode()
                charge(document)
                archive.writestr(filename, document)
        if mode != "individual":
            index.append(after)
            if links:
                index.append("<nav>" + " · ".join(links) + "</nav>")
            charge((_HEADER + before + after).encode())
            archive.writestr("index.html", "".join(index))
    return stream.getvalue()
