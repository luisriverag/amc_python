"""Small bounded browser readers for track details absent from HTMLMediaElement."""

import json
from locale import windows_locale

from . import media_tracks

# Match the importer's language and channel labels without shipping a second dictionary.
_LABELS = {
    "languages": media_tracks._CODES,
    "channels": media_tracks._CHANNELS,
    "windows": windows_locale,
    "quicktime": media_tracks._QUICKTIME,
    "mkv": media_tracks._MATROSKA_CODECS,
    "mp4": {k.decode(): v for k, v in media_tracks._MP4_AUDIO.items()},
}

TRACK_SCRIPT = (
    "const trackLabels = "
    + json.dumps(_LABELS, separators=(",", ":"))
    + ";\n"
    + r"""
async function localTracks(file) {
  // Read only box headers and short metadata fields. Skip media, artwork,
  // attachments and padding by offset, even inside large metadata containers.
  const root = {start:0, end:file.size};
  let reads = 3072;
  async function prefix(box, count=64) {
    if (!box) return new Uint8Array();
    if (--reads < 0 || count > 64) throw new RangeError();
    return new Uint8Array(await file.slice(box.start,Math.min(box.start+count,box.end)).arrayBuffer());
  }
  const decoder = new TextDecoder();
  const text = bytes => decoder.decode(bytes).split("\0")[0].trim();
  const view = bytes => new DataView(bytes.buffer,bytes.byteOffset,bytes.length);
  const number = bytes => bytes.reduce((v,b) => v*256+b,0);
  const tracks = [], data = {};
  function track(type, language, codec = "", count = 0) {
    const code = language.toLowerCase().split(/[-_]/)[0];
    const lang = /^(?!und$|zxx$|mis$|mul$|qaa$)[a-z]{2,3}$/.test(code)
      ? trackLabels.languages[code] || code : "";
    const channels = count > 0 && count < 64 ? trackLabels.channels[count] || String(count) : "";
    tracks.push({type,lang,codec,channels});
  }
  // An unknown EBML segment length means the segment extends to EOF.
  function ebml(bytes) {
    let pos = 0;
    function vint(id) {
      const first = bytes[pos++];
      if (!first) throw new RangeError();
      const n = Math.clz32(first)-23;
      if (pos+n-1 > bytes.length || (id && n>4)) throw new RangeError();
      let v = id ? first : first & (255 >> n);
      let unknown = !id && v === (255 >> n);
      for (let i=1;i<n;i++) {
        if (bytes[pos] !== 255) unknown = false;
        v = v*256+bytes[pos++];
      }
      return unknown ? -1 : v;
    }
    const name = vint(true), size = vint(false);
    return {name,size,header:pos};
  }
  async function* children(parent,format) {
    if (!parent) return;
    let pos = parent.start;
    const min = format === "ebml" ? 2 : 8;
    while (pos+min <= parent.end) {
      const head = await prefix({start:pos,end:parent.end},16);
      if (head.length < min) return;
      let name, size, header = 8, pad = 0;
      if (format === "ebml") {
        ({name,size,header} = ebml(head));
        if (size === -1 && name === 0x18538067) size = parent.end-pos-header;
      } else if (format === "riff") {
        name = text(head.subarray(0,4));
        size = view(head).getUint32(4,true);
        pad = size % 2;
        if (name === "LIST") {
          name = text(head.subarray(8,12));
          header += 4;
          size -= 4;
        }
      } else {
        name = text(head.subarray(4,8));
        size = view(head).getUint32(0);
        if (size === 1) {
          if (head.length < 16) return;
          size = Number(view(head).getBigUint64(8));
          header = 16;
        } else if (!size) size = parent.end-pos;
        size -= header;
      }
      const start = pos+header, end = start+size;
      if (size < 0 || !Number.isSafeInteger(end) || end > parent.end) return;
      yield {name,start,end};
      pos = end+pad;
    }
  }
  async function find(parent,format,name) {
    for await (const part of children(parent,format)) if (part.name === name) return part;
  }
  async function fields(parent,format) {
    const result = new Map();
    for await (const part of children(parent,format)) result.set(part.name,part);
    return result;
  }
  async function matroska() {
    const segment = await find(root,"ebml",0x18538067);
    const entries = await find(segment,"ebml",0x1654ae6b);
    for await (const entry of children(entries,"ebml")) {
      if (tracks.length >= 200) break;
      if (entry.name !== 0xae) continue;
      const parts = await fields(entry,"ebml");
      const type = number(await prefix(parts.get(0x83),4));
      const lang = text(await prefix(parts.get(0x22b59d) || parts.get(0x22b59c))) || "eng";
      const raw = text(await prefix(parts.get(0x86)));
      const codec = Object.hasOwn(trackLabels.mkv,raw) ? trackLabels.mkv[raw]
        : raw.replace(/^[AV]_/, "").split("/")[0];
      if (type === 17) track("subtitles",lang);
      if (type === 2) {
        const channels = await find(parts.get(0xe1),"ebml",0x9f);
        track("languages",lang,codec,number(await prefix(channels,4)) || 1);
      }
      if (type === 1 && !data.video_format) {
        if (codec) data.video_format = codec;
        const size = await fields(parts.get(0xe0),"ebml");
        const w = number(await prefix(size.get(0xb0),4)), h = number(await prefix(size.get(0xba),4));
        if (w && h) data.resolution = w + "x" + h;
        const duration = number(await prefix(parts.get(0x23e383),8));
        if (duration) data.framerate = +(1e9/duration).toFixed(3);
      }
    }
  }
  async function mp4() {
    const movie = await find(root,"mp4","moov");
    for await (const part of children(movie,"mp4")) {
      if (tracks.length >= 200) break;
      if (part.name !== "trak") continue;
      const media = await find(part,"mp4","mdia");
      const boxes = await fields(media,"mp4");
      const type = text((await prefix(boxes.get("hdlr"),12)).subarray(8));
      if (!["soun","sbtl","subt","text","clcp"].includes(type)) continue;
      const mdhd = await prefix(boxes.get("mdhd"),34);
      const offset = mdhd[0] === 1 ? 32 : 20;
      const packed = number(mdhd.subarray(offset,offset+2));
      const extended = text((await prefix(boxes.get("elng"))).subarray(4));
      const lang = extended || (packed < 1024 ? trackLabels.quicktime[packed] || ""
        : [10,5,0].map(shift=>String.fromCharCode(96+((packed>>shift)&31))).join(""));
      if (type !== "soun") { track("subtitles",lang); continue; }
      const table = await find(boxes.get("minf"),"mp4","stbl");
      const entry = await prefix(await find(table,"mp4","stsd"),34);
      const raw = text(entry.subarray(12,16));
      track("languages",lang,trackLabels.mp4[raw] || raw.toUpperCase(),number(entry.subarray(32,34)));
    }
  }
  async function avi(head) {
    if (text(head.subarray(8,12)) !== "AVI") return;
    const end = Math.min(file.size,8+view(head).getUint32(4,true));
    const header = await find({start:12,end},"riff","hdrl");
    for await (const stream of children(header,"riff")) {
      if (tracks.length >= 200) break;
      if (stream.name !== "strl") continue;
      const parts = await fields(stream,"riff");
      const info = await prefix(parts.get("strh"),16);
      if (info.length < 16) continue;
      const type = text(info.subarray(0,4)), id = view(info).getUint16(14,true);
      let lang = trackLabels.windows[id] || (id && id<1024 && trackLabels.windows[id|1024]) || "";
      if (!lang) {
        const label = text(await prefix(parts.get("strn"))).toLowerCase();
        lang = Object.keys(trackLabels.languages).find(code =>
          code === label || trackLabels.languages[code].toLowerCase() === label) || "";
      }
      if (["subs","txts"].includes(type)) track("subtitles",lang);
      if (type === "auds") {
        const fmt = await prefix(parts.get("strf"),4);
        const codec = fmt.length<4 ? "" :
          {1:"PCM",85:"MP3",255:"AAC",8192:"AC-3",8193:"DTS"}[view(fmt).getUint16(0,true)];
        track("languages",lang,codec,fmt.length<4 ? 0 : view(fmt).getUint16(2,true));
      }
    }
  }
  const header = await prefix(root,12);
  if (number(header.subarray(0,4)) === 0x1a45dfa3) await matroska();
  else if (text(header.subarray(0,4)) === "RIFF") await avi(header);
  else if (/\.(mp4|mov|m4v)$/i.test(file.name)) await mp4();
  const unique = values => [...new Set(values.filter(Boolean))].join(", ");
  for (const name of ["languages","subtitles"]) {
    const names = unique(tracks.filter(t=>t.type===name).map(t=>t.lang));
    if (names) data[name] = names;
  }
  const audio = tracks.filter(t=>t.type==="languages");
  if (audio.length) {
    data.audio_format = unique(audio.map(t=>(t.codec+" "+t.channels).trim()));
    data.audio_channels = unique(audio.map(t=>t.channels));
    data.audio_codec = unique(audio.map(t=>t.codec));
  }
  return data;
}
"""
)
