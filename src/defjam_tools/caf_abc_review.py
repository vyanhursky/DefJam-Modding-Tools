"""Optional read-only, immutable three-way CAF studies; no inspection-state writes."""
import copy
import json
import re

from .caf_batch_review import composed_assets
from .texture_workshop import Invalid


def validate_abc(index, corpus_id):
    if not isinstance(index, dict) or index.get("schema") != 1 or index.get("corpus_id") != corpus_id:
        raise Invalid("ABC study belongs to a different corpus or schema")
    studies = index.get("studies")
    if not isinstance(studies, list) or len(studies) > 64:
        raise Invalid("Invalid ABC studies")
    seen = set()
    for study in studies:
        if not isinstance(study, dict) or not isinstance(study.get("id"), str) or not re.fullmatch(r"[a-z0-9-]{1,80}", study["id"]) or study["id"] in seen:
            raise Invalid("Invalid ABC study identity")
        seen.add(study["id"])
        if not isinstance(study.get("label"), str) or not 1 <= len(study["label"]) <= 200:
            raise Invalid("Invalid ABC study label")
        cases = study.get("cases")
        if not isinstance(cases, list) or not 1 <= len(cases) <= 200:
            raise Invalid("Invalid ABC study cases")
        assets = set()
        for case in cases:
            if not isinstance(case, dict) or not isinstance(case.get("asset"), str) or not re.fullmatch(r"[0-9a-f]{64}", case["asset"]) or case["asset"] in assets:
                raise Invalid("Invalid or duplicate ABC source")
            assets.add(case["asset"])
            if any(not isinstance(case.get(k), str) or not 1 <= len(case[k]) <= 300 for k in ("name", "resource")):
                raise Invalid("Invalid ABC display fields")
            if not isinstance(case.get("original_sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", case["original_sha256"]):
                raise Invalid("ABC Original requires an exact source PNG hash")
            for key in ("current", "new"):
                revision = case.get(key)
                if not isinstance(revision, dict) or not isinstance(revision.get("revision"), str) or not re.fullmatch(r"r-[0-9a-f]{16}", revision["revision"]) or not isinstance(revision.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", revision["sha256"]):
                    raise Invalid("ABC current/new require exact imported revisions and hashes")
            if case["current"]["revision"] == case["new"]["revision"]:
                raise Invalid("ABC current and new must be distinct revisions")
    return index


def abc_review(viewer):
    path = viewer.file.parent / "abc-review.json"
    if not path.exists():
        return dict(schema=1, corpus_id=viewer.reader.corpus_id, studies=[])
    if path.is_symlink() or path.stat().st_size > 4 * 1024 * 1024:
        raise Invalid("Invalid private ABC index")
    result = copy.deepcopy(validate_abc(json.loads(path.read_text(encoding="utf8")), viewer.reader.corpus_id))
    snapshot = viewer.reader.snapshot()
    mapped = composed_assets(viewer.catalog)
    for study in result["studies"]:
        for case in study["cases"]:
            asset = case["asset"]
            case.update(available=False, reason="")
            try:
                if asset not in mapped:
                    raise Invalid("ABC source is not mapped to CAF geometry")
                record = viewer.reader.assets[asset]
                if record["original_hash"] != case["original_sha256"]:
                    raise Invalid("ABC Original source pin changed")
                candidates = {c["id"]: c for c in snapshot["candidates"].get(asset, [])}
                for key in ("current", "new"):
                    pin = case[key]
                    candidate = candidates.get(pin["revision"])
                    if not candidate or candidate["sha256"] != pin["sha256"]:
                        raise Invalid("ABC " + key + " revision pin is missing or changed")
                    viewer.reader.image(asset, pin["revision"], snapshot)
                if candidates[case["new"]["revision"]].get("parent") != case["current"]["revision"]:
                    raise Invalid("ABC new revision is not a child of the pinned current revision")
                viewer.reader.image(asset, "original", snapshot)
                choice = next((
                    (group["id"], dict(item=item["id"], style=style, color=color, palette="default"))
                    for group in viewer.catalog["groups"] for item in group["items"] if not item.get("limitation")
                    for style, s in enumerate(item["styles"]) for color, name in enumerate(s["variants"])
                    if name.lower() == case["resource"].lower()
                    and (viewer.catalog["resources"].get(name.lower(), {}).get("records") or [{}])[0].get("asset") == asset
                    and item.get("geometry")), None)
                if not choice:
                    raise Invalid("ABC source resource does not match supported geometry")
                outfit = viewer.default_outfit()
                outfit["slots"][choice[0]] = choice[1]
                case.update(available=True, outfit=outfit, slot=choice[0],
                            dimensions=[record["width"], record["height"]],
                            images={key: "/api/caf/image/" + asset + "/" + revision for key, revision in
                                    (("a", "original"), ("b", case["current"]["revision"]), ("c", case["new"]["revision"]))},
                            caf_url="/caf-viewer?asset=" + asset + "&revision=" + case["new"]["revision"])
            except (Invalid, KeyError) as error:
                case["reason"] = str(error)
    return result
