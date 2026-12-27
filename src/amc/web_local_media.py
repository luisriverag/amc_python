"""Play a file chosen on the visitor's device without sending it to the server."""

from . import web_html as html
from .media import DEFAULT_MEDIA_EXTENSIONS
from .model import Movie


def local_media(movie: Movie) -> str:
    """Use only the path already visible in movie details, never a server file."""
    path = movie.file_path or movie.extras.get("native_file_path", "")
    if not isinstance(path, str):
        return ""
    path = path.strip().replace("\\", "/")
    if (
        "://" in path
        or path.startswith("//")
        or path.rpartition(".")[2].lower() not in DEFAULT_MEDIA_EXTENSIONS
    ):
        return ""
    return (
        f"<details hidden id='local-media' data-path='{html.escape(path, quote=True)}'>"
        "<summary>Play Media</summary>"
        "<p>Choose the movie or its folder on this device. Files stay in your browser.</p>"
        "<label for='local-file'>Choose a media file for this movie</label>"
        "<input id='local-file' type='file' accept='video/*'>"
        "<div hidden><label for='local-folder'>Choose a media folder</label>"
        "<input id='local-folder' type='file' webkitdirectory multiple></div>"
        "<p role='status'></p>"
        "<video controls playsinline preload='metadata' hidden></video>"
        "<button type='button' hidden>Close player</button></details>"
    )


MEDIA_TEXTS = (
    "No matching filename. Choose the file listed in the catalog.",
    "Several files match. Choose the movie file directly.",
    "This browser cannot play the selected media.",
)

MEDIA_CSS = """
#local-media {padding:.75rem;border:1px solid var(--line);border-radius:.5rem}
#local-media summary {color:var(--accent);cursor:pointer;font-weight:600}
#local-media label {display:block}
#local-media input {box-sizing:border-box;width:100%;margin-bottom:.5rem}
#local-media video {width:100%;max-height:65vh;background:#111}
#local-media [role=status] {overflow-wrap:anywhere}
"""

MEDIA_SCRIPT = """
(() => {
  const panel = document.getElementById("local-media");
  if (!panel) return;
  const player = panel.querySelector("video");
  const status = panel.querySelector("[role=status]");
  const close = panel.querySelector("button");
  const folder = panel.querySelector("#local-folder");
  const file = panel.querySelector("#local-file");
  const parts = panel.dataset.path.split("/").reverse();
  let url;
  function release() {
    if (url) {
      player.pause();
      player.removeAttribute("src");
      player.load();
      URL.revokeObjectURL(url);
      url = null;
    }
    player.hidden = close.hidden = true;
    status.textContent = "";
  }
  function choose(event) {
    release();
    // Prefer a unique longest path suffix, even if drive or root folders differ.
    let best = null, score = 0, tied = false;
    for (const candidate of event.target.files) {
      if (candidate.name !== parts[0]) continue;
      const actual = (candidate.webkitRelativePath || candidate.name).split("/").reverse();
      let count = 1;
      while (count < parts.length && parts[count] === actual[count]) count++;
      if (count > score) {
        best = candidate;
        score = count;
        tied = false;
      } else if (count === score) tied = true;
    }
    event.target.value = "";
    if (!best || tied) {
      status.textContent = say(tied ? "Several files match. Choose the movie file directly."
        : "No matching filename. Choose the file listed in the catalog.");
      return;
    }
    status.textContent = best.webkitRelativePath || best.name;
    url = URL.createObjectURL(best);
    player.src = url;
    player.hidden = close.hidden = false;
    player.focus();
  }
  player.addEventListener("error", () => {
    if (url && player.error) status.textContent = say("This browser cannot play the selected media.");
  });
  file.onchange = folder.onchange = choose;
  close.onclick = () => { release(); file.focus(); };
  panel.ontoggle = () => { if (!panel.open) release(); };
  window.addEventListener("pagehide", release);
  folder.parentElement.hidden = !("webkitdirectory" in folder);
  panel.hidden = false;
})();
"""
