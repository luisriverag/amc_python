"""Per-source picture choices made when applying an import or script preview."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from . import web_html as html
from .import_pictures import ImportPictures
from .media_import import MediaChoices
from .picture_tools import PictureFit, PictureSettings

FIELDS = frozenset(
    f"{kind}_{name}" for kind in ("cover", "extra") for name in ("max_width", "max_height", "jpeg")
)
_COPY = {"catalog_folder", "pictures_folder", "store"}


def limits(form: Mapping[str, str], prefix: str = "") -> tuple[int | None, int | None]:
    """Read the maximum width and height. A blank field means no limit."""
    sides = [form.get(f"{prefix}{name}", "").strip() for name in ("max_width", "max_height")]
    if any(side and not (side.isdecimal() and len(side) < 9) for side in sides):
        raise ValueError("Enter picture sizes as whole numbers.")
    width, height = (int(side) if side else None for side in sides)
    return width, height


def read_settings(form: Mapping[str, str]) -> PictureSettings:
    def fit(prefix: str) -> PictureFit | None:
        width, height = limits(form, prefix)
        jpeg = form.get(prefix + "jpeg", "")
        if jpeg not in {"", "1"}:
            raise ValueError("Choose a picture format.")
        if width is None and height is None and not jpeg:
            return None
        return PictureFit(width, height, jpeg == "1")

    return PictureSettings(fit("cover_"), fit("extra_"))


def controls(source: str, movies: bool, extras: bool) -> str:
    """Only show settings for image types that can be copied or embedded."""
    if not (movies or extras):
        return ""

    def group(kind: str, title: str) -> str:
        fields = "".join(
            f"<label>{html.shown(label)} <input type='number' min='1' max='20000' "
            f"name='{kind}_max_{side}'></label>"
            for side, label in (
                ("width", "Maximum width in pixels"),
                ("height", "Maximum height in pixels"),
            )
        )
        return (
            f"<fieldset data-picture-fit='{source}-{kind}'><legend>{html.shown(title)}</legend>"
            f"{fields}<label>Picture format <select name='{kind}_jpeg'>"
            "<option value=''>Keep original format</option>"
            "<option value='1'>Convert to JPEG</option></select></label></fieldset>"
        )

    return (
        "<details data-picture-settings><summary>Picture size and format</summary>"
        "<p>Only new copies and stored pictures change. Leave sizes blank to keep the original dimensions.</p>"
        + (group("cover", "Movie pictures") if movies else "")
        + (group("extra", "Extra pictures") if extras else "")
        + "</details>"
    )


def import_controls(policy: Mapping[str, Any]) -> str:
    choices = policy.get("choices")
    if isinstance(choices, MediaChoices) and choices.pictures in _COPY:
        return controls("media", not choices.pictures_as_extras, choices.pictures_as_extras)
    pictures = policy.get("pictures")
    if isinstance(pictures, ImportPictures):
        return controls(
            "catalog",
            pictures.movies.removesuffix("_linked") in _COPY,
            pictures.extras.removesuffix("_linked") in _COPY,
        )
    return ""


def with_settings(policy: dict[str, Any], form: Mapping[str, str]) -> dict[str, Any]:
    """Leave the staged policy unchanged if applying the preview fails."""
    pictures = policy.get("pictures")
    if isinstance(pictures, ImportPictures):
        return {**policy, "pictures": replace(pictures, settings=read_settings(form))}
    return policy
