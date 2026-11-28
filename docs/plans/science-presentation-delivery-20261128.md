# Native presentation delivery — 2026-11-28

Issues #220 and #228. The existing native presentation contract returns an
in-memory receipt and evidence directory. The initial package builder requires
those artifacts and the view byte pins to exist before assembly. This change
supplies that missing private delivery step without changing the two native
projection modes or the original source/evidence identities.

The delivery specification binds a fresh delivery ID, exact local source
manifest, already reviewed original/view/mode tuples, exact committed runtime
head, and a private gitignored output namespace. Planning reconstructs the native
contract before reserving anything. Writing takes one exclusive attempt directory,
copies the supplied view bytes without rewriting numeric tokens, composes and
persists native receipt/directory metadata, then validates a contract-only preview
against the actual saved files. Original IDs, roles, versions, case associations
and hidden raw byte aliases remain governed by native reconstruction.

The contract preview lacks calibration round/cohort headers and is not an initial
scientific package. This producer does not make all required evidence visible.
Complete case coverage, payload/context/visibility and exposure review remain
separate requirements before the maintained initial-package builder can run.
There is no new projection mode, paper-access credit, scientific proof admission,
reviewer creation, canonical SAVE, scoring, threshold change or production credit.

The helper requires co-located import-observed source and an unhidden, clean,
committed runtime. Exact input/runtime/ownership checks surround reservation,
copy, reconstruction and completion. File reads use the maintained bounded
nonblocking regular-file path; private writes reuse the maintained exclusive
fsync/readback primitive. Concurrent attempts cannot overwrite the same output.
Failures preserve partial output, including any complete marker after a late
failure. Actual terminal evidence remains necessary; never retry or clean a
failed attempt.

Metadata serialization preserves native parsed integer/decimal token distinctions.
Copied view bodies are always exact original supplied bytes. The real tests cover
native delivery-to-initial-builder integration, original preservation, partial
contract scope, numeric precision, changed source/runtime/owner, duplicate keys,
nonregular inputs, input/output overlap, invalid modes, concurrent writers and
early/late injected failures. Synthetic fixtures remain outside the candidate
repository; tests do not authorize any live scientific operation.

The unchanged helper and test bytes passed 38 focused tests, an independent
38-test run, and the complete 2,201-test suite (447.45 seconds, exit 0, empty
stderr). All 16 pinned contracts, repository-wide lint and offline wheel/sdist
builds passed. Build artifacts came from the retained tracked-file snapshot;
the later changes only record validation in this plan and its provenance file.
The independent source/privacy review found no blocking source defect.

The actual dependency base is `bea021fb8e9ae7fa0e7f7922c3377afa972d8e8c`
on `campaign/science-evidence-projection-20261128` (PR #255). The native
append-only check passed against that base with seven valid canonical pairs.
The ignored-inclusive canonical inventory contains exactly those fourteen files;
their base diff is empty. This is preservation of the actual comparison tree,
not a claim about canonical files on other branches or historical Git privacy.

Exact receipts, source/test pins, build artifacts and the independent source
review are indexed by sanitized hashes in
`scripts/adhoc/provenance/science-presentation-delivery-20261128/implementation.json`.
Final narrative/provenance review, committed/public-head readback and hosted CI
are separate publication checks. Any real delivery retains its own exact
input/runtime/command/output review boundary; none has run on live evidence.
Existing scientific source bundles, original canonical pairs, historical evidence
and prior failed attempts remain unchanged. Preserve all candidates, unset global
queues/cutoff and scientific/calibration/resource gates. No merge or release.

