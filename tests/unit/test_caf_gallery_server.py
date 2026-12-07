"""Read-only gallery augmentation: synthetic files only."""
import functools
import json
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from defjam_tools.caf_gallery_server import GalleryHandler, augment_gallery, gallery_batches


def test_batch_mapping_and_ambiguity(tmp_path):
    index = tmp_path / "index.json"
    row = {"review_url": "http://127.0.0.1:59012/test/review/index.html#source"}
    data = {"schema": 1, "batches": [{"id": "branding", "items": [row]}]}
    index.write_text(json.dumps(data))
    assert gallery_batches(index) == {"/test/review/index.html": "branding"}
    data["batches"].append({"id": "other", "items": [row]})
    index.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="multiple"):
        gallery_batches(index)
    index.write_text('{"schema":2}')
    with pytest.raises(ValueError, match="schema"):
        gallery_batches(index)


def test_safe_idempotent_augmentation():
    original = b'<html><body><header></header><nav></nav><script src="review.js"></script></body></html>'
    changed = augment_gallery(original, 'http://localhost:8780/caf-batches?batch=x&more="y"')
    assert b'&amp;more=&quot;y&quot;' in changed
    assert b'<script src="review.js"></script>' in changed
    assert b'/caf-2d-links.js' in changed
    assert augment_gallery(changed, "ignored") == changed


def test_read_only_http_and_package_resource(tmp_path):
    gallery = tmp_path / "test" / "review"
    gallery.mkdir(parents=True)
    original = b'<html><body><nav>Review</nav></body></html>'
    (gallery / "index.html").write_bytes(original)
    script = "fetch('data.json');fetch('../metrics/summary.json')"
    (gallery / "review.js").write_text(script)
    asset = b'unchanged synthetic asset bytes'
    (gallery / "texture.png").write_bytes(asset)
    outside = tmp_path.parent / (tmp_path.name + "-outside.txt")
    outside.write_text("outside")
    (gallery / "escape").symlink_to(outside)
    index_escape = tmp_path / "directory-index-escape"
    index_escape.mkdir()
    (index_escape / "index.html").symlink_to(outside)
    handler = functools.partial(GalleryHandler, directory=str(tmp_path),
        batches={"/test/review/index.html": "branding"}, caf_origin="http://127.0.0.1:8780")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base + "/test/review/index.html") as response:
            body = response.read()
            assert b'caf-batches?batch=branding' in body
            assert int(response.headers['Content-Length']) == len(body)
            assert response.headers['Cache-Control'] == 'no-store'
        assert (gallery / "index.html").read_bytes() == original
        assert urlopen(base + '/test/review/review.js?caf=pin').read().count(b"cache:'no-store'") == 2
        assert (gallery / 'review.js').read_text() == script
        assert urlopen(base + "/test/review/texture.png").read() == asset
        assert b'Inspect displayed revision' in urlopen(base + '/caf-2d-links.js').read()
        with pytest.raises(HTTPError) as error:
            urlopen(base + '/test/review/escape')
        assert error.value.code == 404
        with pytest.raises(HTTPError) as error:
            urlopen(base + "/directory-index-escape/")
        assert error.value.code == 404
        with pytest.raises(HTTPError) as error:
            urlopen(Request(base + "/test/review/index.html", headers={"Host": "outside.invalid"}))
        assert error.value.code == 403
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
        outside.unlink()


def test_exact_subset_cohorts_keep_original_gallery_links(tmp_path):
    index = tmp_path / "index.json"
    def row(asset, revision="r-original", sha="same-png"):
        return {"asset": asset, "revision": revision, "sha256": sha,
                "review_url": "http://127.0.0.1:59012/test/review/index.html#" + asset}
    data = {"schema": 1, "batches": [
        {"id": "production", "items": [row("one"), row("two")]},
        {"id": "subset", "items": [row("two")]},
        {"id": "another-subset", "items": [row("one")]},
    ]}
    index.write_text(json.dumps(data))
    before = index.read_bytes()
    assert gallery_batches(index) == {"/test/review/index.html": "production"}
    assert index.read_bytes() == before
    for changed in [row("missing"), row("two", revision="r-other"), row("two", sha="other-png")]:
        data["batches"][-1]["items"] = [changed]
        index.write_text(json.dumps(data))
        with pytest.raises(ValueError, match="multiple"):
            gallery_batches(index)
