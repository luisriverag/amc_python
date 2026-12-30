"""Local barcode recognition and a script-free, portable public catalog."""

from html import escape

from .catalog import Catalog
from .title_display import shown_title


def offline_copy(catalog: Catalog, title: str) -> bytes:
    heading = escape(title)
    rows = []
    for movie in catalog:
        details = " · ".join(
            escape(str(value))
            for value in (movie.year, movie.director, movie.category, movie.media_label)
            if value
        )
        rows.append(
            f"<article><b>#{movie.number} {escape(shown_title(movie))}</b>"
            f"<div>{details}</div><p>{escape(movie.description)}</p></article>"
        )
    return (
        "<!doctype html><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width, initial-scale=1'>"
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; "
        "style-src 'unsafe-inline'\">"
        f"<title>AMC Python - {heading}</title><style>body{{font:1rem/1.5 system-ui;max-width:48rem;"
        "margin:auto;padding:1rem;overflow-wrap:anywhere;color-scheme:light dark}"
        "article{border-top:1px solid #888;padding:1rem 0}div{opacity:.8}</style>"
        f"<h1>{heading}</h1>" + "".join(rows)
    ).encode()


BARCODE_SCRIPT = """
(() => {
  const button = document.querySelector("#scan-barcode");
  if (!button || !window.isSecureContext || !window.BarcodeDetector) return;
  const input = document.createElement("input");
  input.type = "file";
  input.accept = "image/*";
  input.setAttribute("capture", "environment");
  button.hidden = false;
  button.onclick = () => input.click();
  input.onchange = async () => {
    const file = input.files[0];
    if (!file) return;
    input.value = "";
    const status = document.querySelector("#scan-status");
    status.textContent = "";
    button.disabled = true;
    let image;
    try {
      image = await createImageBitmap(file);
      const codes = await new BarcodeDetector().detect(image);
      const code = codes.map(item => item.rawValue).find(value => /^\\d{8,14}$/.test(value));
      if (!code) throw Error();
      const query = button.form.elements.namedItem("q");
      query.value = code;
      button.form.elements.namedItem("field").value = "media_label";
      button.form.elements.namedItem("reverse").checked = false;
      query.focus();
    } catch {
      status.textContent = say("No product barcode found. Try again or type the number.");
    } finally {
      image?.close();
      button.disabled = false;
    }
  };
})();
"""
