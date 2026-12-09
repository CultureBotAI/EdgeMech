# Recorded-state projection

The maintained filter `scripts/adhoc/extract_recorded_poststate_20261209.jq`
extracts the complete `recorded_poststate` value from one already accepted
native placement or SAVE completion. It exists to replace future ad hoc
extraction expressions with reviewable tracked source (2026-12-09; issues
#228, #220 and #267). Historical commands and receipts remain separate evidence.

The supported invocation is:

```sh
jq -s -e -S -f scripts/adhoc/extract_recorded_poststate_20261209.jq completion.json
```

The caller supplies a previously pinned, bounded regular completion file.
The filter requires exactly one parsed JSON value, one of the two known
completed operation statuses, and an object containing the eight existing
owner-state members with their expected types. It emits that entire state,
including additional retained members, without constructing or updating it.
It refuses malformed, concatenated, missing or incomplete input before
emitting a state.

This is a structural projection. Independent review still establishes the
receipt's provenance, operation outcome, whole-state preservation and exact
source/input hashes. The filter does not inspect targets, validate scientific
claims, authorize operations or perform canonical persistence. The caller must
create any private output exclusively and retain failed attempts; shell
redirection can leave an empty file when jq refuses an input.

Focused tests in `tests/test_extract_recorded_poststate_20261209.py` use
synthetic completions and standard-library subprocess calls to jq. They cover
both supported statuses, preservation of complete nested values and JSON scalar
types, order independence, and malformed or incomplete input refusal.
The tracked filter and the test version beginning `6b1ef613` received independent
static review, followed by 17 passing focused synthetic tests in 0.188 seconds.
That command exited 0; ordinary unittest text was written to stderr. A subsequent
Ruff check required removal of one excess blank line. The original test bytes and
failed lint receipt remain preserved; the final test SHA256 is
`07f7e32ba5327956ab76d32e416c6e1b1060847fdfb0b5f44e2168c6401e0623`.

The final combined suite collected this corrected test file and passed 2,133
tests and 120 subtests in 370.97 seconds, exit 0. All 16 contracts, full-scope Ruff
and the offline sdist/wheel build passed. The built sdist contains the exact
filter SHA256 `41b38ef6acd485aa6071e5458a3926ce342b7179d605b9a49c9fe2ce7c1bb089`
and final test bytes. The build used the existing qualified backend without
build isolation and retained two byte-compilation warnings. Earlier comparer-only
suite results do not cover this later filter. Actual live-input receipts and
exact published-head checks remain separate from local synthetic validation.

The source distribution manifest includes `scripts/*.jq` alongside the existing
Python and shell helper patterns so the maintained filter accompanies its tests.
Historical inline extractions were not replayed or reclassified as executions
of this filter. No private operational identifiers or source bodies are needed
in this public provenance note.
