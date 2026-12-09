# Native context capture provenance

Issues [#228](https://github.com/CultureBotAI/EdgeMech/issues/228),
[#220](https://github.com/CultureBotAI/EdgeMech/issues/220) and
[#267](https://github.com/CultureBotAI/EdgeMech/issues/267). Prepared 2026-12-09.

This change maintains a parameterized producer for private native execution-context
records under `scripts/adhoc/`, with synthetic regression tests. Callers supply the
private execution and output bindings. Public source and examples must contain no
real session identifiers, host-specific paths, terminal bindings, raw conversations,
licensed evidence or credentials.

Historical captures remain evidence of their original executions. Their exact
producer bytes, inputs, outputs and receipts are retained privately and unchanged.
The maintained implementation is a prospective successor: its tests or later use
do not retroactively execute, replace or validate a historical capture. Historical
actions are not replayed to recreate provenance.

A captured context is an observation, not an execution grant. It does not establish
scientific correctness, reviewer independence, current whole-workspace ownership or
permission for a native operation. Existing source, protocol, calibration, quotation
and publication requirements remain in force. This change grants no scientific
approval, calibration credit, production coverage, canonical write or merge.

The exact helper and test bytes remained unchanged through the checks below.
Earlier campaign suites are not counted as coverage of this helper. Actual command
receipts retain environment bindings, stdout, stderr, exit codes and source hashes.

| Frozen file | SHA256 |
| --- | --- |
| `scripts/adhoc/capture_native_turn_context_20261209.py` | `38d04be9a67647f7d390af2d1231bf6218bb75e32307f855f7061f778b9c43fa` |
| `tests/test_capture_native_turn_context_20261209.py` | `78d835657e4a67445241c1459c6b70bfc9ad66f09e3490740d5fb585a07b4df8` |

| Final-candidate check | Status |
| --- | --- |
| Focused synthetic component tests | 34 passed in the separately retained component run; not repeated |
| Maintained lint and installed contract verification | PASS; 16 contracts at pinned CLAW `4fad8df5b2367da68faca6379ce32eb9b8f4ba9b` |
| Complete repository test suite | 2,088 passed, 8 subtests passed in 352.81 seconds; exit 0, empty stderr |
| Offline wheel/source-distribution build and source readback | PASS; both artifacts nonempty; archived helper and test hashes match |
| Public source/test privacy review | Static PASS for the exact helper/test bytes; final narrative/publication readback remains separate |
| Canonical preservation against comparison base `fa79c6a8c7422998857e80814f621837fc7538d1` | All seven pairs / 14 base blobs unchanged; no extra normal or ignored untracked canonical files |
| Exact published head and its hosted checks | Pending |

The complete-suite receipt is
`c35700ec0de2051bd07c39c0678c38a6378d6284ee88fb65acc5defc7943255c`;
its stdout is `fbf5b38ad296964368457e068b6f579c2a9e9e050654d770f8d83432a3b9ee1c`.
The run completed at 2026-12-09T03:13:15.582213Z. Test fixtures, temporary files and
caches used a durable private location outside the source checkout.

The local build used an isolated tracked-source snapshot and explicit
`uv build --offline --no-build-isolation` with the existing Python 3.13.2 and
setuptools 81.0.0 environment. No dependency was installed or upgraded. The sdist
hash is `a98acfb69a6f903f360ecc540ac08513295aeaddf2fb5c5b6259c4d3fe65127a`;
the wheel hash is `58158adcbd885ebc201a598592b8ad8604266b1638d38331e6fc3b7f41deffc5`.
The source distribution contains the exact helper and test bytes. Build stderr
retains two byte-compilation-disabled warnings; it is not empty.

An optional staged Git whitespace check returned exit 2 for one new blank EOF
line in each helper/test file. That observation is retained separately from the
passing required Ruff check. The frozen source was not edited to erase it.
Independent functional review and the later private context capture have their
own records; no capture was repeated for publication validation.

Publication must preserve every canonical blob from the actual comparison base.
Only reviewed source, synthetic tests and sanitized provenance belong in the public
change. Private captures, operational identities and source bodies stay private.
A later exact-head result must not inherit a predecessor's hosted-check status.
