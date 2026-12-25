"""The page where an editor blocks one reader account of the web server."""

from __future__ import annotations

from collections.abc import Mapping

from . import web_html as html
from .web_edit import EditorAuth, post_form

PATH = "/manage/readers"


def readers_page(auth: EditorAuth, csrf: str, blocked: str = "") -> str:
    notice = f"<p role='status'>{html.escape(blocked)} is blocked now.</p>" if blocked else ""
    accounts = auth.reader_sessions()
    if not accounts:
        return notice + "<p>This server has no reader accounts that can sign in.</p>"
    rows = "".join(
        f"<h2>{html.escape(name)}</h2><p>Open sessions: {count}</p>"
        + post_form(
            PATH,
            csrf,
            f"<input type='hidden' name='reader' value='{html.escape(name, quote=True)}'>"
            "<label><input type='checkbox' name='confirm' value='yes' required> "
            f"Sign out {html.escape(name)} and refuse the secret</label>"
            "<button>Block reader</button>",
        )
        for name, count in accounts.items()
    )
    return (
        notice + "<p>A blocked reader cannot sign in again until the server restarts. To block a "
        "reader for good, remove the account from AMC_WEB_READERS or change its secret there. "
        "Then restart the server.</p>" + rows
    )


def block_reader(auth: EditorAuth, form: Mapping[str, str]) -> str:
    """Block the chosen reader. Return the name."""
    if form.get("confirm") != "yes":
        raise ValueError("Confirm that you want to block this reader.")
    name = form.get("reader", "")
    auth.block_reader(name)
    return name
