# Typed adjudication NONPAPER profile validation

Date: 2026-12-07. Issues: 220, 228 and 267.

The typed adjudication selector now recognizes the existing NONPAPER profile.
It retains the initial-selector, frozen-member, runtime, case identity, namespace,
source-role and admission checks. The predecessor module was retained outside the
base commit; this change introduces that module with the single allowlist change.
The legacy scientific invocation route is unchanged.

Exact source inputs:

- Predecessor module: `116dd2b43125667dc31825e28a184fc00645e7cbd0e993f7ae6db511a0993e22`.
- Candidate module: `c187fc930296034cddfdb644eec1dd3a5be9ce28fc095ec15c28c896526c756c`.
- Focused test: `8d1fc9c37fec625a290cd2c5321333ea0651e33964bf8bdcd08fc0fccd5c5c31`.
- Source provenance: `533c7c98eb5af7dbb9a416af031873e079717e96b2fdb1e0e4b3a334f14a2b17`.
- Source base commit: `2dd836a79443312538aed879de4d2c265d8d3903`; this commit alone does not identify the complete test runtime.

Fresh-process focused checks passed: the predecessor passed two legacy/unknown-profile
controls, and its NONPAPER positive test failed at the original allowlist gate.
The candidate passed all ten focused tests. These tests reuse the existing synthetic
typed-selector fixture. Package verification, runtime observation and denied-role policy
replay are fixture stubs; actual selector readers and frozen membership, identity,
context and namespace checks execute. The initial collection failure from an incomplete
dependency environment was retained, then the separately pinned shared runtime was
selected without installation or alteration.

Contracts verified all 16 pinned contract files. Full lint over source, tests and adhoc
scripts passed. One offline build used an exclusive snapshot of 789 indexed files plus
the three additions above. Every selected source byte and the Git index matched before
and after validation. Temporary and cache files, snapshot build products and synthetic
fixtures were outside the source worktree. No dependencies were downloaded or installed.

The wheel contains 38 source-equal members and has SHA256
`5e8754fa0f0e6c0d0a3c29c750efb482ec8b6d4d73488be8009b9e534d39099d`.
The source distribution contains 371 source-equal members, including the new Python
module and focused test, and has SHA256
`291fb5fa13b5b44bdc9f5b5d131a3fa53c960a1730718469d298a8fc14854002`.
The existing packaging manifest excludes the JSON provenance addition from the source
distribution; its exact bytes remain in the source snapshot and repository proposal.
The snapshot manifest SHA256 is
`4fc44a36b996a004419194ee718a288296597a710349e340563302fc0bd20a02`.
The contracts/lint/build readback SHA256 is
`687418a8c18fab5a2002db7dc1cd014454a998eaf3d433d95a1d3e60a4cc4492`.

This note records the focused checks, contracts, lint and offline build only. The
coordinator owns the separate full test-suite run and its terminal receipt. This
documentation addition does not change the three tested files.

No campaign scientific assessment, package admission, canonical persistence, quotation
allocation change, calibration or production credit follows from these engineering checks.
