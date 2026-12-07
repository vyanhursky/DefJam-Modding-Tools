"""Read-only, revision-pinned indexes connecting batch galleries to CAF inspection.

The optional batch-review.json lives beside CAF's separate state file. It never
changes workshop reviews or the CAF state schema. Images still use the existing
hash-checked image endpoint; queue writes use the existing optimistic API.
"""
import copy
import json
import re
from urllib.parse import urlencode, urlsplit

from .texture_workshop import Invalid


def composed_assets(catalog):
    mapped = set()
    for group in catalog["groups"]:
        for item in group["items"]:
            if item.get("limitation"):
                continue
            for style in item["styles"]:
                for name in style["variants"]:
                    records = catalog["resources"].get(name.lower(), {}).get("records", [])
                    if not records:
                        continue
                    first = records[0]
                    placement = first.get("placement")
                    count = placement["parameters"][0] if placement else 0
                    eligible = {first["name"], *(f"al{i:02d}" for i in range(1, count + 1))}
                    mapped.update(r["asset"] for r in records
                                  if r.get("placement") and r["name"] in eligible and r.get("asset"))
    return mapped


def validate_index(index, corpus_id):
    if not isinstance(index, dict) or index.get("schema") != 1 or index.get("corpus_id") != corpus_id:
        raise Invalid("Batch review index belongs to a different corpus or schema")
    batches = index.get("batches")
    if not isinstance(batches, list) or len(batches) > 100:
        raise Invalid("Invalid batch review list")
    ids = set()
    total = 0
    for batch in batches:
        if not isinstance(batch, dict) or not isinstance(batch.get("id"), str) or not re.fullmatch(r"[a-z0-9-]{1,80}", batch["id"]) or batch["id"] in ids:
            raise Invalid("Invalid or duplicate batch ID")
        ids.add(batch["id"])
        if not isinstance(batch.get("label"), str) or not 1 <= len(batch["label"]) <= 200 or not isinstance(batch.get("items"), list):
            raise Invalid("Invalid batch label or items")
        seen = set()
        for row in batch["items"]:
            total += 1
            if not isinstance(row, dict) or not isinstance(row.get("asset"), str) or not re.fullmatch(r"[0-9a-f]{64}", row["asset"]):
                raise Invalid("Invalid batch source ID")
            if not {"revision", "sha256"} <= row.keys():
                raise Invalid("Batch review requires explicit revision and hash fields")
            revision, pin = row.get("revision"), row.get("sha256")
            if revision is not None and (not isinstance(revision, str) or not re.fullmatch(r"r-[0-9a-f]{16}", revision) or not isinstance(pin, str) or not re.fullmatch(r"[0-9a-f]{64}", pin)):
                raise Invalid("Batch review requires an exact imported revision and PNG hash")
            if revision is None and pin is not None:
                raise Invalid("Held source cannot declare a candidate hash")
            key = (row["asset"], revision)
            if key in seen:
                raise Invalid("Duplicate source/revision in batch")
            seen.add(key)
            if any(not isinstance(row.get(k), str) or len(row[k]) > 1000 for k in ("name", "resource", "category", "review_url")):
                raise Invalid("Invalid batch display fields")
            url = urlsplit(row["review_url"])
            if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost") or url.username or url.password or not url.path.startswith("/"):
                raise Invalid("Original gallery link must use a local HTTP origin")
    if total > 10000:
        raise Invalid("Batch review index is too large")
    return index


def batch_review(viewer):
    path = viewer.file.parent / "batch-review.json"
    if not path.exists():
        return dict(schema=1, corpus_id=viewer.reader.corpus_id, batches=[])
    if path.is_symlink() or path.stat().st_size > 8 * 1024 * 1024:
        raise Invalid("Invalid private batch review index")
    data = copy.deepcopy(validate_index(json.loads(path.read_text(encoding="utf8")), viewer.reader.corpus_id))
    snapshot = viewer.reader.snapshot()
    mapped = composed_assets(viewer.catalog)
    with viewer.lock:
        state = copy.deepcopy(viewer.state)
    queue = {(r["asset"], r["revision"]): r for r in state["queue"]}
    for batch in data["batches"]:
        for row in batch["items"]:
            ident, revision, pin = row["asset"], row["revision"], row["sha256"]
            candidate = next((r for r in snapshot["candidates"].get(ident, []) if r["id"] == revision), None)
            reason = ("No generated candidate; source held" if revision is None else
                      "Exact imported revision is missing" if candidate is None else
                      "Imported revision hash differs from the batch pin" if candidate["sha256"] != pin else
                      "No composed CAF garment mapping" if ident not in mapped else "")
            entry = queue.get((ident, revision))
            if entry and entry["sha256"] != pin:
                reason = "CAF queue pin differs; investigate before inspection"
            row.update(available=not reason, reason=reason, caf_url=None if reason else "/caf-viewer?" + urlencode(dict(asset=ident, revision=revision)),
                       inspection_status="unavailable" if reason else entry["status"] if entry else "not_queued",
                       inspection_notes=entry["notes"] if entry else "",
                       art_status=snapshot.get("reviews", {}).get(ident + ":" + str(revision), {}).get("status", "unreviewed"),
                       image_url="/api/caf/image/" + ident + "/" + revision if candidate and not reason else None)
    data["state_version"] = state["version"]
    return data
