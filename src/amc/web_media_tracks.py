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
  const limit = 8 * 1024 * 1024;
  const read = async (start, length) =>
    new Uint8Array(await file.slice(start, start + length).arrayBuffer());
  const decoder = new TextDecoder();
  const text = bytes => decoder.decode(bytes?.subarray(0,64)).split("\0")[0].trim();
  const view = bytes => new DataView(bytes.buffer, bytes.byteOffset, bytes.length);
  const number = bytes => {
    if (!bytes || bytes.length > 6) return 0;
    return bytes.reduce((v,b) => v * 256 + b, 0);
  };
  const tracks = [], data = {};
  function track(type, language, codec = "", count = 0) {
    const code = language.toLowerCase().split(/[-_]/)[0];
    const lang = /^(?!und$|zxx$|mis$|mul$|qaa$)[a-z]{2,3}$/.test(code)
      ? trackLabels.languages[code] || code : "";
    const channels = count > 0 && count < 64 ? trackLabels.channels[count] || String(count) : "";
    tracks.push({type,lang,codec,channels});
  }
  let budget = 8192;
  // EBML variable-length integers. Keep marker bits for element identifiers.
  function* elements(bytes) {
    let pos = 0;
    function vint(id) {
      const first = bytes[pos++];
      if (!first) throw new RangeError();
      const n = Math.clz32(first) - 23;
      if (pos + n - 1 > bytes.length || (id && n > 4)) throw new RangeError();
      let v = id ? first : first & (255 >> n);
      for (let i=1;i<n;i++) v = v*256 + bytes[pos++];
      return v;
    }
    while (pos < bytes.length && --budget > 0) {
      const id = vint(true), n = vint(false);
      if (id !== 0x18538067 && pos+n > bytes.length) break;
      yield [id,bytes.subarray(pos,pos+n)];
      pos += n;
    }
  }
  function matroska(bytes) {
    for (const [id,segment] of elements(bytes)) {
      if (id !== 0x18538067) continue;
      for (const [tag,body] of elements(segment)) {
        if (tag !== 0x1654ae6b) continue;
        for (const [kind,entry] of elements(body)) {
          if (kind !== 0xae || tracks.length >= 200) continue;
          const fields = new Map(elements(entry));
          const type = number(fields.get(0x83));
          const lang = text(fields.get(0x22b59d) || fields.get(0x22b59c)) || "eng";
          const raw = text(fields.get(0x86));
          const codec = Object.hasOwn(trackLabels.mkv,raw) ? trackLabels.mkv[raw]
            : raw.replace(/^[AV]_/, "").split("/")[0];
          if (type === 17) track("subtitles",lang);
          if (type === 2) {
            const audio = new Map(elements(fields.get(0xe1) || []));
            track("languages",lang,codec,number(audio.get(0x9f)) || 1);
          }
          if (type === 1 && !data.video_format) {
            if (codec) data.video_format = codec;
            const size = new Map(elements(fields.get(0xe0) || []));
            const w = number(size.get(0xb0)), h = number(size.get(0xba));
            if (w && h) data.resolution = w + "x" + h;
            const duration = number(fields.get(0x23e383));
            if (duration) data.framerate = +(1e9/duration).toFixed(3);
          }
        }
        return;
      }
    }
  }
  function* chunks(bytes, riff=false) {
    const d = view(bytes);
    for (let i=0;i+8<=bytes.length && --budget>0;) {
      const name = text(bytes.subarray(i+(riff?0:4), i+(riff?4:8)));
      let size = d.getUint32(i+(riff?4:0),riff), header = 8;
      if (riff) size += 8;
      else if (size === 1) { size = Number(d.getBigUint64(i+8)); header = 16; }
      else if (!size) size = bytes.length-i;
      if (size < header || i+size > bytes.length) break;
      yield [name,bytes.subarray(i+header,i+size)];
      i += size + (riff ? size%2 : 0);
    }
  }
  async function mp4() {
    // Skip mdat with a seek. The movie atom can follow gigabytes of video.
    for (let i=0,n=0;i+8<=file.size && n<256;n++) {
      const head = await read(i,16);
      const atom = text(head.subarray(4,8));
      const size = view(head).getUint32(0);
      const header = size === 1 ? 16 : 8;
      const length = size === 1 ? Number(view(head).getBigUint64(8)) : size || file.size-i;
      if (length < header || i+length > file.size) return;
      if (atom !== "moov") { i += length; continue; }
      if (length > limit) return;
      const movie = await read(i+header,length-header);
      for (const [name,body] of chunks(movie)) {
        if (name !== "trak" || tracks.length >= 200) continue;
        const media = new Map(chunks(body)).get("mdia");
        if (!media) continue;
        const boxes = new Map(chunks(media));
        const type = text(boxes.get("hdlr")?.subarray(8,12));
        if (!["soun","sbtl","subt","text","clcp"].includes(type)) continue;
        const mdhd = boxes.get("mdhd");
        const offset = mdhd?.[0] === 1 ? 32 : 20;
        const packed = number(mdhd?.subarray(offset,offset+2));
        const lang = packed < 1024 ? trackLabels.quicktime[packed] || ""
          : [10,5,0].map(shift=>String.fromCharCode(96+((packed>>shift)&31))).join("");
        if (type !== "soun") { track("subtitles",lang); continue; }
        let entry = media;
        for (const key of ["minf","stbl","stsd"]) {
          entry = new Map(chunks(entry)).get(key);
          if (!entry) break;
        }
        const raw = text(entry?.subarray(12,16));
        track("languages",lang,trackLabels.mp4[raw] || raw.toUpperCase(),number(entry?.subarray(32,34)));
      }
      return;
    }
  }
  function avi(bytes) {
    if (text(bytes.subarray(8,12)) !== "AVI") return;
    for (const [id,header] of chunks(bytes.subarray(12),true)) {
      if (id!=="LIST" || text(header.subarray(0,4))!=="hdrl") continue;
      for (const [name,stream] of chunks(header.subarray(4),true)) {
        if (name!=="LIST" || text(stream.subarray(0,4))!=="strl" || tracks.length>=200) continue;
        const parts = new Map(chunks(stream.subarray(4),true));
        const info = parts.get("strh"), fmt = parts.get("strf");
        if (!info || info.length<16) continue;
        const type = text(info.subarray(0,4));
        const lang = trackLabels.windows[view(info).getUint16(14,true)] || "";
        if (["subs","txts"].includes(type)) track("subtitles",lang);
        if (type==="auds" && fmt?.length>=4) {
          const codec = {1:"PCM",85:"MP3",255:"AAC",8192:"AC-3",8193:"DTS"}[view(fmt).getUint16(0,true)];
          track("languages",lang,codec,view(fmt).getUint16(2,true));
        }
      }
      return;
    }
  }
  const header = await read(0,12);
  if (number(header.subarray(0,4)) === 0x1a45dfa3) matroska(await read(0,limit));
  else if (text(header.subarray(0,4)) === "RIFF") avi(await read(0,limit));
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
