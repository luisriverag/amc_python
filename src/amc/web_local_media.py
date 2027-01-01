"""Play a file chosen on the visitor's device without sending it to the server."""

import re
from urllib.parse import unquote

from . import web_html as html
from .media import DEFAULT_MEDIA_EXTENSIONS
from .model import Movie
from .web_media_tracks import TRACK_SCRIPT


def _local_path(movie: Movie) -> str:
    """Use only the path already visible in movie details, never a server file."""
    path = movie.file_path or movie.extras.get("native_file_path", "")
    if not path:
        # Imported catalogs may store a local filename in URL. Never disclose
        # its directories or turn an arbitrary URI into an executable link.
        value = movie.url.strip().replace("\\", "/")
        if value.lower().startswith("file:///"):
            value = unquote(value[8:])
        elif ":" in value and not re.match(r"^[A-Za-z]:/", value):
            return ""
        if value.startswith("//") or "?" in value or "#" in value:
            return ""
        path = value.rsplit("/", 1)[-1]
    if not isinstance(path, str):
        return ""
    path = path.strip().replace("\\", "/")
    if (
        "://" in path
        or path.startswith("//")
        or path.rpartition(".")[2].lower() not in DEFAULT_MEDIA_EXTENSIONS
    ):
        return ""
    return path


def local_media(movie: Movie, *, detail: bool = False, edit_url: str = "") -> str:
    path = _local_path(movie)
    if not path and not edit_url:
        return ""
    data = f"data-path='{html.escape(path, quote=True)}'"
    if detail:
        stream = f" data-stream='/edit/{movie.number}/play'" if edit_url and path else ""
        opening = f"<dialog id='local-media' {data}{stream} aria-labelledby='play-movie'>"
        correction = f"<p><a href='{edit_url}#file-path'>Edit file path</a></p>" if edit_url else ""
        closing = "</dialog>"
    else:
        opening = f"<details hidden id='local-media' {data}><summary>Play Media</summary>"
        correction = ""
        closing = "</details>"
    choices = (
        "<p>Choose the movie or its folder on this device. Files stay in your browser.</p>"
        f"<p><strong>{html.escape(path.rsplit('/', 1)[-1])}</strong></p>"
        "<label for='local-file'>Choose a media file for this movie</label>"
        "<input id='local-file' type='file' accept='video/*'>"
        "<div hidden><label for='local-folder'>Choose a media folder</label>"
        "<input id='local-folder' type='file' webkitdirectory multiple></div>"
        if path
        else "<p>No URL or media file is available for this movie.</p>"
    )
    return (
        opening + "<video controls playsinline preload='metadata' hidden></video>"
        "<p role='status'></p>"
        f"<div data-fallback>{correction}{choices}</div>"
        "<button type='button' hidden>Close player</button>" + closing
    )


MEDIA_TEXTS = (
    "Apply changes",
    "Movie URL and files",
    "Copy File Path",
    "No URL or media file is available for this movie.",
    "Clear missing track and video details",
    "Select matching subtitles with the video, for example Film.es.srt or Film.en.forced.vtt.",
    "Select a video with its subtitles.",
    "Unmatched subtitles",
    "Fields to fill",
    "Audio channels",
    "Audio Format",
    "Video Format",
    "Title",
    "File path",
    "File Size",
    "Media Count",
    "Year",
    "Resolution",
    "Length",
    "Languages",
    "Subtitles",
    "Framerate",
    "Fill custom media fields",
    "Save part sizes as text",
    "URL",
    "Copy URL",
    "Copied",
    "Read duration, resolution and track languages from a single video",
    "Video details unavailable. Use filename and size only?",
    "Get information from files",
    "Files stay on this device. Review the values before saving.",
    "Open when adding a movie",
    "Add part sizes to comments",
    "Replace existing values",
    "Clear year if missing",
    "Browse",
    "Only the file name is inserted. No file is uploaded.",
    "No matching filename. Choose the file listed in the catalog.",
    "Several files match. Choose the movie file directly.",
    "This browser cannot play the selected media.",
)

MEDIA_CSS = """
.media-info {padding:.6rem .8rem;background:var(--paper);border:1px solid var(--line);border-radius:.5rem;min-width:0}
.media-info summary {color:var(--accent);cursor:pointer}
.media-info input[type=file] {max-width:100%}
.media-info output {display:block;overflow-wrap:anywhere}
.media-info label {margin:.45rem 0;display:flex;align-items:center;gap:.45rem}
.media-info fieldset {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,12rem),1fr))}
.media-info input[type=checkbox] {width:1.15rem;flex:none}

#local-media {padding:.75rem;border:1px solid var(--line);border-radius:.5rem}
dialog#local-media {width:min(48rem,94vw);max-height:90dvh;background:var(--paper);color:inherit}
dialog#local-media::backdrop {background:#0009}
#play-movie::before {content:"▶";margin-right:.4em;font-size:.8em}
#local-media summary {color:var(--accent);cursor:pointer;font-weight:600}
#local-media label {display:block}
#local-media input {box-sizing:border-box;width:100%;margin-bottom:.5rem}
#local-media video {width:100%;max-height:65vh;background:#111}
#local-media [role=status] {overflow-wrap:anywhere}
"""

MEDIA_SCRIPT = (
    TRACK_SCRIPT
    + r"""
function setupMediaTools(root) {
  const movieLink = root.querySelector("#movie-url");
  if (movieLink) {
    const copy = desktopButton(say("Copy URL"), async () => {
      try {
        await navigator.clipboard.writeText(movieLink.href);
        copy.textContent = say("Copied");
      } catch {
        window.prompt(say("Copy URL"), movieLink.href);
      }
    });
    movieLink.after(" ",copy);
  }
  const localPanel = root.querySelector("#local-media");
  const play = root.querySelector("#play-movie");
  if (root === document && location.hash === "#movie-url") {
    if (movieLink) movieLink.focus();
    else if (play) requestAnimationFrame(()=>play.focus());
    else if (localPanel) {
      localPanel.open = true;
      requestAnimationFrame(() => localPanel.querySelector("summary").focus());
    } else {
      const message = document.createElement("p");
      message.setAttribute("role","status");
      message.textContent = say("No URL or media file is available for this movie.");
      document.querySelector("main.details section")?.prepend(message);
    }
  }
  const edit = root.querySelector("#field-finder")?.form;
  if (edit?.elements.namedItem("file_size")) {
    const details = document.createElement("details");
    details.className = "media-info";
    const summary = document.createElement("summary");
    summary.textContent = say("Get information from files");
    details.append(summary);
    const picker = document.createElement("input");
    picker.type = "file";
    const subtitleExtensions = [".srt",".vtt",".ssa",".ass",".sub",".idx",".sup",".smi",".ttml"];
    picker.accept = ["video/*", ...subtitleExtensions].join(",");
    picker.multiple = true;
    picker.setAttribute("aria-label", summary.textContent);
    const note = document.createElement("p");
    note.textContent = say("Files stay on this device. Review the values before saving.");
    const result = document.createElement("output");
    const hint = document.createElement("p");
    hint.textContent = say("Select matching subtitles with the video, for example Film.es.srt or Film.en.forced.vtt.");
    const subtitleNote = document.createElement("output");
    details.append(note, hint, picker, result, subtitleNote);
    // Subtitle files are identified by name only. Never count them as discs or read their content.
    function selectedFiles() {
      const files = [], subtitles = [], languages = new Set(), unmatched = [];
      for (const file of picker.files) {
        const name = file.name.normalize().toLowerCase();
        if (subtitleExtensions.some(ext => name.endsWith(ext))) subtitles.push(name);
        else files.push(file);
      }
      const stems = new Set(files.map(f => f.name.normalize().toLowerCase().replace(/\.[^.]+$/, "")));
      for (const name of subtitles) {
        const tokens = name.split(".");
        tokens.pop();
        while (tokens.length > 1 && ["forced","sdh","default","cc"].includes(tokens.at(-1)))
          tokens.pop();
        const label = tokens.pop();
        const code = label.split(/[-_]/)[0];
        const language = /^[a-z]{2,3}(?:[-_][a-z0-9]{2,8})*$/.test(label)
          ? trackLabels.languages[code]
          : Object.values(trackLabels.languages).find(value => value.toLowerCase() === label);
        if (language && stems.has(tokens.join("."))) languages.add(language);
        else unmatched.push(name);
      }
      return {files, languages:[...languages], unmatched};
    }
    function check(text, key, initial=false, parent=details) {
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = desktopPrefs.read("media-" + key, initial) === true;
      box.onchange = () => desktopPrefs.write("media-" + key, box.checked);
      label.append(box, say(text));
      parent.append(label);
      return box;
    }
    const show = check("Open when adding a movie", "open");
    details.open = show.checked && location.pathname === "/edit/new";
    const parts = check("Add part sizes to comments", "parts");
    const replace = check("Replace existing values", "replace");
    const clear = check("Clear year if missing", "clear");
    const probe = check("Read duration, resolution and track languages from a single video", "probe");
    const clearVideo = check("Clear missing track and video details", "clear-video");
    clearVideo.disabled = !probe.checked || !replace.checked;
    for (const control of [probe,replace]) control.addEventListener("change", () => {
      clearVideo.disabled = !probe.checked || !replace.checked;
    });
    const mapped = [...edit.querySelectorAll("label[data-media-source]")];
    const group = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = say("Fields to fill");
    group.append(legend);
    details.append(group);
    const enabled = {};
    for (const [name,text] of Object.entries({
      title:"Title",year:"Year",file_path:"File path",url:"URL",file_size:"File Size",
      media_count:"Media Count",length:"Length",resolution:"Resolution",framerate:"Framerate",
      languages:"Languages",subtitles:"Subtitles",audio_format:"Audio Format",
      video_format:"Video Format",audio_channels:"Audio channels"
    })) enabled[name] = check(text,"field-"+name,name!=="url",group);
    const custom = mapped.length && check("Fill custom media fields","mapped",true,group);
    const asText = mapped.some(label => label.dataset.mediaSource === "SizeStr")
      && check("Save part sizes as text","size-str",true,group);
    function videoDetails(file) {
      return new Promise(resolve => {
        const video = document.createElement("video");
        const url = URL.createObjectURL(file);
        const timer = setTimeout(() => finish(null),5000);
        function finish(data) {
          clearTimeout(timer);
          video.onloadedmetadata = video.onerror = null;
          video.removeAttribute("src");
          video.load();
          if (url) URL.revokeObjectURL(url);
          resolve(data);
        }
        video.preload = "metadata";
        video.onerror = () => finish(null);
        video.onloadedmetadata = () => {
          const data = {};
          if (video.videoWidth && video.videoHeight)
            data.resolution = video.videoWidth + "x" + video.videoHeight;
          if (Number.isFinite(video.duration) && video.duration > 0)
            data.length = Math.max(1,Math.round(video.duration / 60));
          function languages(tracks) {
            return [...new Set(Array.from(tracks || [], track => track.language)
              .filter(language => language && language !== "und"))].join(", ");
          }
          const audio = languages(video.audioTracks);
          const subtitles = languages(Array.from(video.textTracks)
            .filter(track => ["subtitles","captions"].includes(track.kind)));
          if (audio) data.languages = audio;
          if (subtitles) data.subtitles = subtitles;
          finish(Object.keys(data).length ? data : null);
        };
        video.src = url;
      });
    }
    const apply = desktopButton(say("Apply changes"), async () => {
      const {files,languages} = selectedFiles();
      if (!files.length) return;
      const title = files[0].name.replace(/\.[^.]+$/, "");
      const year = title.match(/\b(19\d{2}|20\d{2})\b/);
      const fields = {
        file_path:files[0].name, url:files[0].name, file_size:files.reduce((n,f) => n + f.size,0),
        media_count:files.length, title:title.replace(/[._]+/g, " ").trim()
      };
      if (probe.checked && files.length === 1) {
        picker.disabled = apply.disabled = true;
        apply.textContent = say("Working…");
        let data;
        try {
          const [video,tracks] = await Promise.all([
            videoDetails(files[0]), localTracks(files[0]).catch(() => ({}))
          ]);
          if (video || Object.keys(tracks).length) data = {...video,...tracks};
        }
        finally {
          picker.disabled = apply.disabled = false;
          apply.textContent = say("Apply changes");
        }
        if (!data && !confirm(say("Video details unavailable. Use filename and size only?"))) return;
        if (data) {
          if (clearVideo.checked && replace.checked) {
            for (const name of ["length","resolution","framerate","languages","subtitles",
              "audio_format","audio_channels","audio_codec","video_format"]) fields[name] = "";
          }
          Object.assign(fields,data);
        }
      }
      if (languages.length) {
        const embedded = fields.subtitles ? fields.subtitles.split(", ") : [];
        fields.subtitles = [...new Set([...embedded,...languages])].join(", ");
      }
      if (year || clear.checked) fields.year = year?.[0] || "";
      if (!enabled.audio_channels.checked && fields.audio_format)
        fields.audio_format = fields.audio_codec || "";
      if (custom && custom.checked) {
        const size = fields.resolution?.split("x") || [];
        const sources = {
          Name:title, NameFiltered:fields.title, NameExt:fields.file_path,
          Ext:files[0].name.slice(title.length), ExtWithoutDot:files[0].name.slice(title.length+1),
          Size:fields.file_size, SizeStr:asText.checked ? files.map(f=>f.size).join("+") : undefined,
          Disks:fields.media_count, Length:fields.length, Resolution:fields.resolution,
          ResWidth:size[0], ResHeight:size[1], Framerate:fields.framerate,
          VideoCodec:fields.video_format, AudioCodec:fields.audio_codec,
          AudioChannels:enabled.audio_channels.checked ? fields.audio_channels : undefined,
          AudioCodecAndChannels:fields.audio_format, Languages:fields.languages, Subtitles:fields.subtitles
        };
        for (const label of mapped) {
          const key = label.dataset.mediaSource;
          if (Object.hasOwn(sources,key) && sources[key] != null) fields[label.control.name] = sources[key];
        }
      }
      for (const [name,value] of Object.entries(fields)) {
        if (enabled[name] && !enabled[name].checked) continue;
        const input = edit.elements.namedItem(name);
        if (!input || input.value && !replace.checked) continue;
        input.value = value;
        input.dispatchEvent(new Event("input",{bubbles:true}));
      }
      if (parts.checked && files.length > 1) {
        const comments = edit.elements.namedItem("comments");
        if (!comments.value.split("\n").includes(result.textContent)) {
          comments.value += (comments.value ? "\n" : "") + result.textContent;
          comments.dispatchEvent(new Event("input",{bubbles:true}));
        }
      }
      picker.value = "";
      apply.disabled = true;
      details.open = false;
    });
    apply.disabled = true;
    picker.onchange = () => {
      const {files,languages,unmatched} = selectedFiles();
      subtitleNote.textContent = !files.length && unmatched.length
        ? say("Select a video with its subtitles.")
        : [languages.length ? say("Subtitles") + ": " + languages.join(", ") : "",
          unmatched.length ? say("Unmatched subtitles") + ": " + unmatched.join(", ") : ""]
          .filter(Boolean).join(" · ");
      apply.disabled = !files.length;
      result.textContent = files.length ? files.map(f => f.size).join("+") + " B" : "";
    };
    details.append(apply);
    edit.querySelector(".movie-tabs").before(details);
  }

  const paths = "form.editor-form:has(#field-finder) input:is([name=file_path],[name=url])," +
    "form[action*='/extras']:has([name=description]) input:is([name=url],[name=picture])," +
    "input[name=picture_link],form:is([action='/manage/media'],[action='/manage/rescan'],[action='/manage/import-nfo']) input[name=folder]";
  for (const field of root.querySelectorAll(paths)) {
    const tools = document.createElement("div");
    tools.className="media-file-tools";
    field.closest("label").after(tools);
    const kind = field.name==="folder" ? "folder" : field.name.startsWith("picture") ? "picture" : "media";
    const server = desktopButton(say("Browse server"),()=>browseServer(field,kind));
    server.dataset.serverFor = field.name;
    tools.append(server);
    if (kind === "folder") continue;
    const picker = document.createElement("input");
    picker.type = "file";
    picker.accept = kind === "picture" ? "image/*" : "video/*";
    const label = document.createElement("label");
    label.textContent = say("Browse") + " · " + say("Only the file name is inserted. No file is uploaded.");
    label.append(picker);
    tools.before(label);
    const title = field.name === "url" ? "Copy URL" : "Copy File Path";
    const copy = desktopButton(say(title), async () => {
      if (!field.value) return field.focus();
      try {
        await navigator.clipboard.writeText(field.value);
        copy.textContent = say("Copied");
      } catch {
        field.focus();
        field.select();
        window.prompt(say(title),field.value);
      }
    });
    field.addEventListener("input", () => { copy.textContent = say(title); });
    tools.append(copy);
    picker.onchange = () => {
      const file = picker.files[0];
      if (!file) return;
      field.value = file.name;
      picker.value = "";
      field.dispatchEvent(new Event("input", {bubbles:true}));
      field.dispatchEvent(new Event("change", {bubbles:true}));
      field.focus();
      field.select();
    };
  }
  const panel = localPanel;
  if (!panel) return;
  const player = panel.querySelector("video");
  const status = panel.querySelector("[role=status]");
  const close = panel.querySelector("button");
  const folder = panel.querySelector("#local-folder");
  const file = panel.querySelector("#local-file");
  const fallback=panel.querySelector("[data-fallback]");
  const parts = panel.dataset.path.split("/").reverse();
  let url;
  function release() {
    if (player.hasAttribute("src")) {
      player.pause();
      player.removeAttribute("src");
      player.load();
      if (url) URL.revokeObjectURL(url);
      url = null;
    }
    player.hidden = true;
    close.hidden = !play;
    fallback.hidden = false;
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
  function failed() {
    fallback.hidden=false;
    status.textContent=say("This browser cannot play the selected media.");
  }
  player.addEventListener("error", () => {
    if (player.hasAttribute("src") && player.error) failed();
  });
  if (file && folder) {
    file.onchange = folder.onchange = choose;
    folder.parentElement.hidden = !("webkitdirectory" in folder);
  }
  if (play) {
    play.hidden=false;
    close.hidden=false;
    play.onclick=()=>{
      release();
      panel.showModal();
      if (!panel.dataset.stream) return;
      fallback.hidden=true;
      player.src=panel.dataset.stream;
      player.hidden=false;
      player.focus();
      player.play().catch(error=>{
        if (error.name!=="AbortError" && panel.open && !url) failed();
      });
    };
    close.onclick=()=>{ release(); panel.close(); };
    panel.oncancel=release;
  } else {
    close.onclick = () => { release(); file.focus(); };
    panel.ontoggle = () => { if (!panel.open) release(); };
    panel.hidden = false;
  }
  if (root === document) window.addEventListener("pagehide", release);
  else root.addEventListener("amc-dispose", release, {once:true});
}
setupMediaTools(document);
"""
)
