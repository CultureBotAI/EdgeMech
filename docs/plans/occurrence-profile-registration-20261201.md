# Explicit local actions for the v4 inspection candidate

Issues [220](https://github.com/CultureBotAI/EdgeMech/issues/220),
[228](https://github.com/CultureBotAI/EdgeMech/issues/228) and
[267](https://github.com/CultureBotAI/EdgeMech/issues/267).

The v4 adapter validates a complete review with separate literal proofs and
nonpaper inspection context. It deliberately exposes no SAVE operation. A new
`occurrence_profile` module adds explicit local validate/save/check actions by
reusing that validator and pinned shared persistence. Existing adapters, shared
schemas, legacy commands and calibration tools remain unchanged.

The closed local action binding pins the full review, caller anchors, validation
protocol, exact input root, repository, optional exact Git head, allowed actions
and wrapper runtime. Every invocation also requires external expected binding,
anchor and runtime digests. These expected values come from the reviewed caller;
computing hashes of untrusted submitted data does not establish authority. The
wrapper never creates or approves its own action binding. No production binding
is included with this source.

SAVE requires separate explicit authorization to append the named shared review
pair. A historical validation protocol with `save: false` is not rewritten or
treated as storage authorization. The wrapper is pinned independently of the
unchanged v4/base runtime. Runtime manifests describe disk observations, not
loaded-process attestation or scientific qualification.

Each attempt has an exclusive directory outside the input root. The validator's
return is retained before postchecks. SAVE first validates, calls shared save,
reads the exact YAML/Markdown bundle, and replays that persisted whole review.
Its two v4 calls belong to this single persistence operation. The shared atomic
publication marker is the YAML link, not a Git commit. A failure after publication
retains the canonical pair; a shared failure before publication may clean its
temporary bundle, while the external attempt evidence remains.

Synthetic tests cover actual validation, persistence/readback, CLI behavior,
wrong external pins, wrong root/head/origin, action/storage mismatches, duplicate
IDs, proof failures, partial publication failures, post-save replay failures and
unchanged false admission flags/zero credits. Fixtures and cache directories
belong outside the source checkout. The complete suite and package checks run
only after the final source is frozen. These planned checks are not completed
results.

A real persistence canary is a later, separately reviewed action. Its actual Git
root/base/origin, current input closure, outer storage authorization, exact runtime
and persisted pair must be checked. A bare input directory cannot satisfy shared
Git provenance. An exposed retained case is not blind calibration, and successful
local storage grants neither scientific approval nor batch eligibility.
