# Batch texture review beside CAF

Open `/caf-batches` on the existing CAF service. The optional page reads a private
index and shows exact imported revisions, existing artwork status and live CAF
inspection status. It provides batch/search/status filters, paging, selection,
an exported handoff manifest and links to the original 2D galleries.

**Inspect in CAF** opens the existing source/revision link and queues that exact
revision. Save current CAF notes before switching items. The named inspector
window can be reused across links. **Queue selected in CAF** completes a read-only
preflight of the entire selection before making serial optimistic queue writes.
It checks the corpus, current composed mapping, exact revision and PNG file hash.
Existing entries retain notes/status. A conflict retries up to three times;
partial completion is reported and the remaining selection stays available.
Neither action imports artwork, changes workshop approval or marks game verification.

The page has no background queue writes. Browsing/filtering and refreshing status
use GET only. It refreshes when focused so CAF notes/results can be seen on return.
Selected counts persist across filters within the open page. Image previews use
CAF's existing hash-checked endpoint; no artwork is copied into the source tree.

## Private batch index

The service reads `batch-review.json` beside its existing `caf-state.json` in the
configured private state directory. This is a separate optional schema-1 index;
existing CAF state/outfit/queue schemas are unchanged. Absence gives an empty page.
Back up the preceding index, then publish a validated new index atomically. The
source helper `caf_batch_review.validate_index(index, corpus_id)` validates its
structure. Verify all revision hashes and mappings before publication using the
[secondary-inspection preflight](caf-secondary-inspection-agent-handoff.md).

The index has `schema: 1`, the matching `corpus_id` and a `batches` array. Each batch
contains a unique short `id`, a `label` and `items`. Each item has:

- `asset`, `revision`, `sha256`: exact source ID, imported r-ID and PNG file hash.
- `name`, `resource`, `category`: display labels, rendered as text.
- `review_url`: local HTTP link to the original batch's 2D detail view.

An explicitly held source has null `revision` and `sha256`; it is displayed as
unavailable with no queue action. Missing revisions, changed pins and unmapped or
auxiliary-only sources are blocked rather than replaced by similar-looking art.
Artwork and inspection statuses are joined from current stores at GET time;
the index never overwrites them. A pin conflict requires investigation, not a
rewritten hash. The index is bounded to 8 MiB / 100 batches / 10,000 item entries.

For a new source batch, add its exact final revisions to this index and retain
all detailed generation lineage/prompts/masks in its existing private ledger.
Keep original batch galleries/checkpoints and frozen production metrics unchanged.
CAF integration/review overhead is separate from generation throughput.

## Links from frozen 2D galleries

Use the optional read-only server at the existing private gallery origin:

```sh
python -m defjam_tools.caf_gallery_server --root /private/gallery-root --batch-index /private/inspection/batch-review.json --port 59012
```

The gallery path is matched to its batch index and gains **CAF 3D batch review**.
On an individual item, **Inspect displayed revision in CAF** follows the displayed
source and immutable r-ID, including when an older revision is selected. It is
hidden on Overview, held items and versions without an imported revision. Opening
it uses CAF's existing source/revision flow; queueing remains idempotent. The
original gallery's notes and source/revision draft keys remain on the same origin.
Save current browser notes before switching revision or following any inspection
link. Unindexed older galleries link to the general CAF batch hub.

HTML navigation is added only to HTTP responses. The response pins the gallery
script URL to its file hash and makes its data/metrics fetches bypass stale browser
caches. This keeps live acceptance counts current after a repair. Disk HTML, original scripts,
PNGs, saved notes and frozen checkpoints are untouched by the server. It binds
only loopback and writes no workshop or CAF state. Keep the existing workshop
writer running; replacing this static server does not require restarting CAF.
Restart with this command to retain the links; plain `http.server` lacks them.


## Read-only Original / current / new studies

Open `/caf-abc` to compare three exact texture revisions on the same geometry.
Cameras and atlas scrolling are linked; front/back, detail and full-garment views
share the same source outfit. The page can also show full 2D atlases at texture
pixel scale. Texture RGB and Studio lighting remain separate inspection modes.

Prepare `abc-review.json` beside `caf-state.json` in the private state directory.
It is optional and uses its own schema-1 document; it does not replace or migrate
saved outfits, the inspection queue or workshop approvals. The object contains:

- `schema: 1` and the matching `corpus_id`.
- `studies`: up to 64 studies, each with a unique short `id`, a `label` and `cases`.
- Each case: exact 64-character `asset`, display `name`, matching `resource`,
  `original_sha256`, and `current`/`new` objects with exact imported `revision`
  IDs and PNG-file `sha256` values. There may be up to 200 cases per study.

The new revision must be a child of the pinned current revision. Missing files,
changed hashes, a mismatched original or unsupported geometry make the case
unavailable. The index itself is limited to 4 MiB and must be an ordinary file.
All three panes use the same source geometry; neither the study index nor the
viewer creates artwork or silently substitutes another revision.

Loading a study and requesting its scenes do not save outfits, camera settings,
inspection notes or approvals. The explicit **Inspect new revision in CAF** link
uses the normal inspector flow and may queue that source/revision, as described
in the [secondary-inspection guide](caf-secondary-inspection-agent-handoff.md).

## Preview limits and validation

The inspection queue retains up to 10,000 revisions, preserving completed notes
when additional batches are submitted. Indexes and queue records are private;
none of the sample-specific artwork or production history belongs in source.

Upper-body hardware cutouts use the source material's own opacity independently
of the opaque shared body/cloth atlas. The isolated coverage follows A/B and
lighting changes. This is a static preview correction; geometry, UVs, original
textures and the native game are unchanged.

For clothing, compare complete material surfaces and front/back/sleeve seams,
not just a sharp logo crop. Review source palette, alpha/material roles, exact
lettering, borders, fittings and hardware at texture scale and on the model.
Artwork review, technical integrity, CAF inspection and native game verification
are distinct checks. A successful preview or queue submission grants no approval.
