"""Opt-in script settings for a signed-in editor. No parameter is written to disk."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from . import web_html as html
from .script_properties import read_script
from .script_web import ScriptWeb
from .scripts import ScriptInfo, configure_script, sensitive_parameter
from .web_scripts import script_revision


def server_hosts() -> tuple[str, ...]:
    hosts = tuple(
        dict.fromkeys(os.getenv("AMC_WEB_SCRIPT_HOSTS", "").lower().replace(",", " ").split())
    )
    if hosts:
        ScriptWeb(hosts, public_only=True)  # Reject bad DNS hostnames at startup.
    return hosts


def protected(info: ScriptInfo) -> bool:
    return any(
        sensitive_parameter(p.name) or sensitive_parameter(p.description) for p in info.parameters
    )


@dataclass(frozen=True)
class AfterAdd:
    name: str
    revision: str
    options: dict[str, int]
    parameters: dict[str, str]

    @classmethod
    def from_form(cls, path: Path, info: ScriptInfo, form: Mapping[str, str]) -> AfterAdd:
        revision = script_revision(read_script(path))
        if form.get("script_revision") != revision:
            raise ValueError("The script changed on disk. Reopen it before saving.")
        if protected(info):
            raise ValueError("This script requires manual parameter entry.")
        configured = configure_script(
            info,
            options={p.name: int(form["option_" + p.name]) for p in info.options},
            parameters={p.name: form["parameter_" + p.name] for p in info.parameters},
        )
        values = {p.name: p.value for p in configured.parameters}
        if sum(map(len, values.values())) > 8192:
            raise ValueError("Script parameters exceed 8192 characters.")
        return cls(path.name, revision, {p.name: p.value for p in configured.options}, values)


def controls(
    info: ScriptInfo, hosts: tuple[str, ...], revision: str, configured: bool, auto: bool
) -> str:
    fields = f"<input type='hidden' name='script_revision' value='{revision}'>"
    if auto:
        return fields + "<input type='hidden' name='automatic' value='1'>"
    if not protected(info):
        fields += (
            "<details><summary>After adding a movie</summary>"
            "<p>Use this script, its numeric options and public parameters for this session. Keep secrets out of these fields.</p>"
            "<button name='after_script' value='set' formaction='/manage/scripts/defaults' formnovalidate>Configure automatic preview</button> "
            "<a href='/preferences'>Preferences</a></details>"
        )
        if hosts:
            fields += (
                "<fieldset><legend>Live website preview</legend>"
                "<p>Allow one background preview to send data from this movie to the selected websites. Only HTTPS GET requests are allowed.</p>"
                + "".join(
                    f"<label><input type='checkbox' name='live_{i}' value='1' autocomplete='off'> {html.escape(host)}</label>"
                    for i, host in enumerate(hosts)
                )
                + "</fieldset>"
            )
    if configured:
        fields += (
            "<p>Configured for automatic preview. Select Preview configured script in Preferences.</p>"
            "<button name='after_script' value='clear' formaction='/manage/scripts/defaults' formnovalidate>Forget automatic preview settings</button>"
        )
    return fields


def live_hosts(
    hosts: tuple[str, ...],
    path: Path,
    info: ScriptInfo,
    form: Mapping[str, str],
    *,
    has_uploads: bool,
    count: int,
) -> tuple[str, ...]:
    selected = {key for key in form if key.startswith("live_")}
    if not selected:
        return ()
    allowed = {f"live_{i}": host for i, host in enumerate(hosts)}
    if (
        not selected <= allowed.keys()
        or protected(info)
        or has_uploads
        or count != 1
        or form.get("background") != "1"
        or "automatic" in form
        or form.get("script_revision") != script_revision(read_script(path))
    ):
        raise ValueError(
            "Choose one movie and approved websites for a manual background preview without uploaded files."
        )
    return tuple(host for key, host in allowed.items() if key in selected and form[key] == "1")
