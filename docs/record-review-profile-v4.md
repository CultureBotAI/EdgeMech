# V4 candidate: explicit local validate, save and check

The separately versioned `edgemech.occurrence_profile` command binds one local
action to externally expected review, protocol, anchor and runtime identities.
It does not register a fleet capability or adopt a scientific/native profile.
The v4 validator still returns its original candidate status, false admission
flags and zero scientific credits. It still has no SAVE entrypoint itself.

Use `python -m edgemech.occurrence_profile --help` for the required inputs.
All three actions require an exact caller-supplied local binding and external
expected SHA256 values. The binding includes `actions`, the exact root, review
and anchor digests, validation protocol and a separate wrapper runtime digest.
SAVE additionally requires an explicit `append_shared_review_pair` authorization
for that repository, source revision and review ID. No usable production action
binding is distributed here.

Expected binding, anchor and runtime digests are SHA256 over canonical JSON
**objects**, using the existing `authority_witness_composition._canonical` rule:
UTF-8 `json.dumps(value, sort_keys=True, separators=(",", ":"),
ensure_ascii=False, allow_nan=False)`, with no trailing newline and only finite
plain JSON values. A pretty-printed file's raw SHA256 can differ. Raw artifact
pins remain separate provenance. The reviewed caller must supply the expected
object digests; recomputing them from submitted files does not authorize an action.

The CLI reads relative review/anchor/binding paths through the shared bounded
regular-file reader. `check --review` names a canonical shared `review.yaml`;
`validate` and `save` accept a source review document. `--attempt-dir` names a new
directory outside the input root whose parent already exists. Attempts are never
overwritten or automatically retried. The small helper in
`scripts/adhoc/run_occurrence_profile_canary_20261201.py` invokes this same CLI;
it does not construct fixtures, registrations, environments or scientific data.

SAVE prevalidates, appends through the shared writer, reads the exact persisted
YAML/Markdown pair, and invokes the same whole-review validation on that pair.
The original review and nested results are retained unchanged. The shared YAML
publication marker is atomic; this operation does not commit or push Git. A
post-publication error retains the pair and an external failure record. An
unpublished shared temporary bundle may be cleaned by the shared writer; its
failure evidence remains outside the bundle.

Catchable interruptions are recorded and rethrown. Uncatchable termination and
failure to write the attempt record still require the outer supervisor's actual
terminal/stream evidence; the wrapper does not promise universal failure capture.
CLI control files are distinct from the scientific input closure. A later
materialization plan must name them without silently changing the anchored review.

The exact local Git head/origin is checked before and after persistent actions.
Shared historical-source readback alone does not prove the current canary's
root/base/input state. The original validation protocol's `save: false` remains
historical validation scope; the separate outer action record is the only
prospective storage authorization. None of these checks infer scientific approval,
native admission, calibration credit, production credit or permission to batch.

See the [implementation plan](plans/occurrence-profile-registration-20261201.md)
for the bounded source/test scope and remaining real-path review requirements.
