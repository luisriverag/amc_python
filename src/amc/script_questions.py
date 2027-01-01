"""What a script offers in its choice windows, for the desktop and the web."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from urllib.parse import urlsplit


class ScriptMovieSkipped(Exception):
    """The person left out the current movie. The run goes on with the next one."""


class Offer(tuple[str, ...]):
    """The labels of a choice, with what else the script told about them.

    It equals a plain tuple of the labels, so code that needs only those can ignore the rest.
    """

    # "tree" is a list with headings, such as movies. "list" is a list of long texts.
    kind: str
    headings: tuple[str, ...]
    # The heading of each label, as a position in *headings*. -1 has no heading.
    places: tuple[int, ...]
    addresses: tuple[str, ...]
    # Whether the last label asks the script for more results.
    more: bool
    alphabetical: bool

    def __new__(
        cls,
        labels: Iterable[str],
        *,
        kind: str = "list",
        headings: Iterable[str] = (),
        places: Iterable[int] = (),
        addresses: Iterable[str] = (),
        more: bool = False,
        alphabetical: bool = False,
    ) -> Offer:
        self = super().__new__(cls, labels)
        self.alphabetical = alphabetical
        self.kind, self.more = kind, more
        self.headings, self.places = tuple(headings), tuple(places)
        self.addresses = tuple(addresses)
        return self

    def groups(self) -> Iterator[tuple[str, tuple[int, ...]]]:
        """Yield each heading with the positions of its labels, in the order to show them."""
        members: dict[int, list[int]] = {}
        for index in range(len(self) - self.more):
            place = self.places[index] if index < len(self.places) else -1
            members.setdefault(place, []).append(index)
        if self.alphabetical:
            # Empty headings and standalone choices take part in the same root sort.
            roots: list[tuple[str, str, tuple[int, ...]]] = [
                (self[i].casefold(), "", (i,)) for i in members.get(-1, ())
            ]
            roots.extend(
                (label.casefold(), label, tuple(members.get(i, ())))
                for i, label in enumerate(self.headings)
            )
            for _, heading, indices in sorted(roots, key=lambda root: root[0]):
                yield heading, indices
            return
        shown = [place for place in members if place >= 0]
        order: list[int] = list(range(len(self.headings)))
        if shown != sorted(shown):  # The script sorted the list.
            order.sort(key=lambda place: (self.headings[place].casefold(), place))
        if -1 in members:
            yield "", tuple(members[-1])
        for place in order:
            yield self.headings[place], tuple(members.get(place, ()))

    def address(self, index: int) -> str:
        return self.addresses[index] if 0 <= index < len(self.addresses) else ""

    def heading(self, index: int) -> str:
        place = self.places[index] if 0 <= index < len(self.places) else -1
        return self.headings[place] if place >= 0 else ""


def page_address(address: str) -> str:
    """Return the address when a browser may open it, or an empty text."""
    text = address.strip()
    if len(text) > 4096 or any(ord(char) < 33 or ord(char) == 127 for char in text):
        return ""
    try:
        parts = urlsplit(text)
        # A sign-in name before the host can hide the real host.
        safe = parts.scheme in {"http", "https"} and parts.hostname and "@" not in parts.netloc
    except ValueError:
        return ""
    return text if safe else ""
