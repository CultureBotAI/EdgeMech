# Reject conflicting presentation implementation pins before output

Issues #220/#228; scoped finding CONTEXT-ADAPTER-MANIFEST-COLLISION-001.
A retained source manifest can name a presentation implementation at its
historical hash while the executing runtime has a newer version at that path.
Previously, read-only delivery planning returned successfully, but delivery
created partial output before preview validation rejected the inconsistent pin.

The prospective successor checks both implementation rows during state planning,
using the existing metadata-member contract and the same coordinator-only
visibility normalization used by preview. A mismatched hash, role or metadata
shape is refused before reservation. Original source metadata is never edited.
Compatible explicit or omitted original visibility retains existing behavior.

Six added offline cases cover both adapter paths under read-only planning and
synthetic writing, plus successful matching-pin planning/delivery with explicit
and omitted visibility. Before the repair, four negative cases failed for the
intended distinctions: two missing refusals and two premature output directories.
The matching controls passed. After repair, all62 delivery tests passed.

The source fix is isolated from the previously published runtime and retained
actual inputs/plan. A successful historical plan remains evidence of its own
reconstruction scope; it is not relabeled as successful delivery. No live
presentation write was used to reproduce the defect. The conflicting source
manifest remains immutable. A separately reviewed source-input successor must
bind its current runtime through maintained author/compiler/freeze lineage.
Changing historical hashes in place or weakening the metadata contract is not
an input remedy.

Final validation passed: 2,273 full tests in 421.81 seconds, 62 focused tests,
all 16 pinned contracts, lint, and offline wheel/source-distribution builds.
The build used a snapshot of tracked candidate source; its manifest and artifact
digests are retained. Test fixtures and caches were outside this checkout in
durable owned storage. The added public narrative/provenance records are reviewed
separately from that code snapshot. Independent exact-source/publication readback
remains required. Existing canonical pairs must match the actual comparison base.
No evidence body, operational identity or private command path is published.
No scientific package/readiness, production, SAVE/scoring or merge is authorized.
