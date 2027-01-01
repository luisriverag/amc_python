"""Editor-only server file picker and catalog video playback."""

from __future__ import annotations

import os
import re
from http.server import BaseHTTPRequestHandler
from pathlib import Path, PureWindowsPath
from urllib.parse import parse_qs

from .media import DEFAULT_MEDIA_EXTENSIONS, MAX_MEDIA_FILES, MEDIA_PICTURE_EXTENSIONS
from .model import Movie

PAGE = 100
_ERROR = "Choose a folder inside the configured media root."


def _visible(name: str) -> bool:
    # Components must survive a round trip through both Windows and POSIX catalog paths.
    return (
        bool(name)
        and not name.startswith(".")
        and not any(c in name for c in ("\\", ":", "\n", "\r", "\0"))
        and name.isprintable()
    )


def listing(root: Path, catalog: Path, query: str) -> dict[str, object]:
    """List one approved directory. Return only file types offered by the editor."""
    values = parse_qs(query, max_num_fields=8)
    kind = values.get("kind", ["media"])[0]
    folder = values.get("folder", [""])[0]
    search = values.get("q", [""])[0].casefold()
    page = int(values.get("page", ["1"])[0])
    if (
        kind not in {"media", "picture", "folder"}
        or page < 1
        or len(search) > 200
        or len(folder) > 4096
        or PureWindowsPath(folder).anchor
    ):
        raise ValueError(_ERROR)
    base = root.resolve(strict=True)
    home = catalog.resolve().parent
    target = base
    if folder:
        for part in folder.split("/"):
            if not _visible(part):
                raise ValueError(_ERROR)
            target /= part
            if target.is_symlink() or not target.resolve(strict=True).is_relative_to(base):
                raise ValueError(_ERROR)
    if not target.is_dir():
        raise ValueError(_ERROR)

    def link(path: Path) -> str:
        # Rescan resolves movie links against the catalog directory. Folder workflows
        # (import, NFO and rescan) instead accept names relative to the media root.
        if kind == "folder":
            return path.relative_to(base).as_posix()
        return str(path.relative_to(home) if path.is_relative_to(home) else path)

    entries: list[tuple[bool, str]] = []
    with os.scandir(target) as children:
        for count, item in enumerate(children, 1):
            if count > MAX_MEDIA_FILES:
                raise ValueError(_ERROR)
            name = item.name
            if not _visible(name) or search not in name.casefold() or item.is_symlink():
                continue
            path = Path(item.path)
            directory = item.is_dir(follow_symlinks=False)
            if directory:
                if not path.resolve().is_relative_to(base):
                    continue
            else:
                if not item.is_file(follow_symlinks=False) or kind == "folder":
                    continue
                ext = path.suffix.casefold()
                if kind == "picture":
                    if not path.is_relative_to(home) or ext not in MEDIA_PICTURE_EXTENSIONS:
                        continue
                elif ext[1:] not in DEFAULT_MEDIA_EXTENSIONS:
                    continue
            entries.append((not directory, name))
    entries.sort(key=lambda pair: (pair[0], pair[1].casefold(), pair[1]))
    pages = max(1, (len(entries) + PAGE - 1) // PAGE)
    page = min(page, pages)
    return {
        "folder": folder,
        "value": link(target) if kind != "picture" else "",
        "page": page,
        "pages": pages,
        "entries": [
            {"name": name, "directory": not file, "value": link(target / name) if file else ""}
            for file, name in entries[(page - 1) * PAGE : page * PAGE]
        ],
    }


TEXTS = (
    "Browse server",
    "Media folder",
    "Use this folder",
    "Parent folder",
    "No matches",
    "Choose a folder inside the configured media root.",
    "Search this folder",
    "Previous page",
    "Next page",
    "Close",
)

CSS = """
.media-browser {color:var(--ink);background:var(--paper);width:min(36rem,96vw);border:1px solid var(--line);border-radius:.65rem}
.media-browser::backdrop {background:#10233470}
.media-browser nav {display:flex;flex-wrap:wrap;gap:.45rem;align-items:center;margin-block:.6rem}
.media-browser nav[hidden] {display:none}
.media-browser input {box-sizing:border-box;width:100%;margin-bottom:.45rem}
.media-browser strong,.media-browser output {overflow-wrap:anywhere}
.media-browser section {max-height:46vh;overflow:auto;display:grid;grid-template-columns:1fr}
.media-browser section button {text-align:left;color:var(--accent);background:var(--paper);overflow-wrap:anywhere;border:0;border-bottom:1px solid var(--line);border-radius:0}
.media-browser section button:is(:hover,:focus-visible) {background:var(--tint)}
.media-browser section button[data-folder] {font-weight:bold}
.media-file-tools {display:flex;gap:.4rem;flex-wrap:wrap;grid-column:1/-1;min-width:0;margin-block:.35rem}
.media-file-tools label,.media-file-tools input {max-width:100%;min-width:0;overflow-wrap:anywhere}
"""

SCRIPT = r"""
function browseServer(field,kind) {
  const panel=document.createElement("dialog"), heading=document.createElement("strong");
  panel.className="media-browser";
  panel.setAttribute("aria-label",say("Browse server"));
  const search=document.createElement("input"), list=document.createElement("section");
  const bar=document.createElement("nav"), pages=document.createElement("nav");
  const status=document.createElement("output"), count=document.createElement("output");
  search.type="search";
  search.maxLength=200;
  search.placeholder=say("Search this folder");
  search.setAttribute("aria-label",search.placeholder);
  const close=desktopButton(say("Close"),()=>panel.close());
  let folder="",page=1,timer,request;
  const up=desktopButton(say("Parent folder"),()=>go(folder.split("/").slice(0,-1).join("/")));
  const choose=desktopButton(say("Use this folder"),()=>insert(choose.value));
  const before=desktopButton(say("Previous page"),()=>load(page-1));
  const next=desktopButton(say("Next page"),()=>load(page+1));
  function insert(value) {
    panel.close();
    field.value=value;
    field.dispatchEvent(new Event("input",{bubbles:true}));
    field.dispatchEvent(new Event("change",{bubbles:true}));
    field.focus();
    field.select();
  }
  function go(path) {
    folder=path;
    search.value="";
    load(1);
  }
  async function load(index) {
    clearTimeout(timer);
    request?.abort();
    request=new AbortController();
    const {signal}=request;
    list.replaceChildren();
    pages.hidden=true;
    choose.disabled=true;
    up.disabled=!folder;
    status.textContent=say("Loading…");
    heading.textContent=say("Media folder")+(folder ? " / "+folder : "");
    try {
      const params=new URLSearchParams({kind,folder,page:index,q:search.value});
      const response=await fetch("/manage/media-files?"+params,{signal,redirect:"error",cache:"no-store"});
      if(!response.ok) throw Error();
      const result=await response.json();
      if(signal.aborted) return;
      page=result.page;
      choose.value=result.value;
      choose.disabled=!result.value;
      for(const entry of result.entries) {
        const item=desktopButton(entry.name,()=>entry.directory ?
          go([folder,entry.name].filter(Boolean).join("/")) : insert(entry.value));
        if(entry.directory) {
          item.dataset.folder="";
          item.textContent+=" /";
        }
        list.append(item);
      }
      list.scrollTop=0;
      status.textContent=result.entries.length ? "" : say("No matches");
      pages.hidden=result.pages<=1;
      before.disabled=page<=1;
      next.disabled=page>=result.pages;
      count.textContent=page+" / "+result.pages;
    } catch {
      if(!signal.aborted) status.textContent=say("Choose a folder inside the configured media root.");
    }
  }
  search.oninput=()=>{clearTimeout(timer); timer=setTimeout(()=>load(1),200);};
  search.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();load(1);}};
  bar.append(up);
  if(kind!=="picture") bar.append(choose);
  bar.append(close);
  pages.append(before,count,next);
  panel.append(heading,bar,search,status,list,pages);
  document.body.append(panel);
  panel.onclose=()=>{clearTimeout(timer);request?.abort();panel.remove();};
  panel.showModal();
  search.focus();
  go("");
}
"""

_VIDEO_TYPES = {
    "mp4": "video/mp4",
    "m4v": "video/mp4",
    "webm": "video/webm",
    "mkv": "video/x-matroska",
    "mov": "video/quicktime",
    "avi": "video/x-msvideo",
    "mpeg": "video/mpeg",
    "mpg": "video/mpeg",
    "ogm": "video/ogg",
    "ts": "video/mp2t",
    "m2ts": "video/mp2t",
    "vob": "video/mpeg",
    "wmv": "video/x-ms-wmv",
}


def _video_path(root: Path, catalog: Path, saved: str) -> Path:
    base = root.resolve(strict=True)
    name = saved.strip().replace("\\", "/")
    if name.startswith("//") or (PureWindowsPath(name).anchor and not Path(name).is_absolute()):
        raise ValueError
    relative = (catalog.resolve().parent / name).relative_to(base)
    target = base
    for part in relative.parts:
        if not _visible(part):
            raise ValueError
        target /= part
        if target.is_symlink() or target.resolve(strict=True) != target:
            raise ValueError
    if not target.is_file() or target.suffix[1:].lower() not in DEFAULT_MEDIA_EXTENSIONS:
        raise ValueError
    return target


def _byte_range(header: str, size: int) -> tuple[int, int]:
    match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", header.strip())
    if not match:
        raise ValueError
    first, last = match.groups()
    if not first:
        start, end = max(0, size - int(last)), size - 1
    else:
        start, end = int(first), min(size - 1, int(last)) if last else size - 1
    if start > end:
        raise ValueError
    return start, end


def play_video(handler: BaseHTTPRequestHandler, root: Path, catalog: Path, movie: Movie) -> None:
    """Serve a single catalog video to an editor, including browser seek requests."""
    saved = movie.file_path or movie.extras.get("native_file_path", "")
    if not isinstance(saved, str) or not saved:
        handler.send_error(404)
        return
    try:
        path = _video_path(root, catalog, saved)
        stream = path.open("rb")
    except (ValueError, OSError, RuntimeError):
        handler.send_error(404)
        return
    with stream:
        size = os.fstat(stream.fileno()).st_size
        header = handler.headers.get("Range")
        start, end = 0, size - 1
        if header is not None:
            try:
                start, end = _byte_range(header, size)
            except ValueError:
                handler.send_response(416)
                handler.send_header("Content-Range", f"bytes */{size}")
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return
        stream.seek(start)
        count = end - start + 1
        handler.send_response(206 if header is not None else 200)
        if header is not None:
            handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        handler.send_header("Accept-Ranges", "bytes")
        handler.send_header("Content-Type", _VIDEO_TYPES[path.suffix[1:].lower()])
        handler.send_header("Content-Length", str(count))
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Cross-Origin-Resource-Policy", "same-origin")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.end_headers()
        try:
            while count and (chunk := stream.read(min(count, 256 * 1024))):
                handler.wfile.write(chunk)
                count -= len(chunk)
        except ConnectionError:
            # Seeking and closing the player cancel the current response.
            return
