"""Serve immutable private 2D galleries with links to separate CAF inspection.

Only HTML responses are augmented; no gallery, review or artwork files are written.
Run with ``python -m defjam_tools.caf_gallery_server --help``.
"""
from __future__ import annotations

import argparse
import html
import hashlib
import io
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

RESOURCE = Path(__file__).with_name("resources") / "caf_2d_links.js"


def gallery_batches(index: Path) -> dict[str, str]:
    """Map existing gallery paths to batch IDs without changing the index."""
    data = json.loads(index.read_text(encoding="utf-8"))
    if data.get("schema") != 1:
        raise ValueError("Expected CAF batch index schema 1")
    result: dict[str, str] = {}
    original_pins: dict[str, set[tuple[str, str, str]]] = {}
    for batch in data["batches"]:
        for item in batch["items"]:
            if item.get("review_url"):
                path = unquote(urlsplit(item["review_url"]).path)
                previous = result.setdefault(path, batch["id"])
                pin = tuple(item.get(key, "") for key in ("asset", "revision", "sha256"))
                if previous != batch["id"]:
                    # Later review cohorts may repeat exact original-batch pins.
                    # Keep the original gallery's batch link; reject ambiguous art.
                    if not all(pin) or pin not in original_pins.get(path, set()):
                        raise ValueError("Gallery path belongs to multiple batches")
                else:
                    original_pins.setdefault(path, set()).add(pin)
    return result


def augment_gallery(body: bytes, hub: str, script_pin: str = "") -> bytes:
    """Add navigation while preserving all original scripts and draft keys."""
    anchor = ('<a id="caf-batch-link" target="caf-batch-review" rel="noopener" '
              f'href="{html.escape(hub, quote=True)}">CAF 3D batch review ↗</a>')
    text = body.decode("utf-8")
    if 'id="caf-batch-link"' in text:
        return body
    if "</nav>" in text:
        text = text.replace("</nav>", anchor + "</nav>", 1)
    else:
        text = text.replace("</header>", anchor + "</header>", 1)
    if script_pin:
        text = text.replace('src="review.js"', 'src="review.js?caf=' + script_pin + '"', 1)
    return text.replace("</body>", '<script src="/caf-2d-links.js" defer></script></body>', 1).encode("utf-8")


class GalleryHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, directory: str, batches: dict[str, str], caf_origin: str, **kwargs):
        self.root = Path(directory).resolve()
        self.batches = batches
        self.caf_origin = caf_origin
        super().__init__(*args, directory=directory, **kwargs)

    def send_head(self):
        if self.headers.get("Host") not in {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }:
            self.send_error(403, "Use the loopback gallery address")
            return None
        path = unquote(urlsplit(self.path).path)
        if path == "/caf-2d-links.js":
            body = RESOURCE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return io.BytesIO(body)
        filename = Path(self.translate_path(self.path)).resolve()
        if not filename.is_relative_to(self.root):
            self.send_error(404)
            return None
        # SimpleHTTPRequestHandler follows directory index files internally.
        # Check their targets too, before delegating directory handling.
        if filename.is_dir():
            for name in ("index.html", "index.htm"):
                index = filename / name
                if index.is_file():
                    if not index.resolve().is_relative_to(self.root):
                        self.send_error(404)
                        return None
                    break
        if path.endswith("/review/index.html") and filename.is_file():
            hub = self.caf_origin + "/caf-batches"
            if path in self.batches:
                hub += "?batch=" + quote(self.batches[path], safe="")
            script = filename.with_name("review.js")
            pin = hashlib.sha256(script.read_bytes()).hexdigest()[:16] if script.is_file() else ""
            body = augment_gallery(filename.read_bytes(), hub, pin)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return io.BytesIO(body)
        if path.endswith("/review/review.js") and filename.is_file():
            # Old gallery fetches otherwise reuse heuristically cached trial data.
            body = filename.read_text(encoding="utf-8")
            for route in ["data.json", "../metrics/summary.json"]:
                body = body.replace("fetch('" + route + "')", "fetch('" + route + "',{cache:'no-store'})")
            encoded = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return io.BytesIO(encoded)
        return super().send_head()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--batch-index", required=True, type=Path)
    parser.add_argument("--port", type=int, default=59012)
    parser.add_argument("--caf-origin", default="http://127.0.0.1:8780")
    args = parser.parse_args()
    origin = urlsplit(args.caf_origin)
    if (origin.scheme != "http" or origin.hostname not in {"127.0.0.1", "localhost", "::1"}
            or origin.username or origin.password or origin.path or origin.query or origin.fragment):
        parser.error("CAF origin must be a loopback HTTP origin without path or credentials")
    if not args.root.is_dir():
        parser.error("Gallery root must exist")
    handler = partial(GalleryHandler, directory=str(args.root.resolve()),
                      batches=gallery_batches(args.batch_index), caf_origin=args.caf_origin)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"2D galleries with CAF links: http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
