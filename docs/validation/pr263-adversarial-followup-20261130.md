# PR263 adversarial follow-up

Independent read-only review of candidate `10ee54cdd8a9f44e4bbe017159ba70d846dbe246`
found two defects, filed before implementation:

- [#265](https://github.com/CultureBotAI/EdgeMech/issues/265): cleanup discarded
  the first cancellation. The producer now records the first SIGINT or SIGTERM
  throughout cleanup, preserves the command's actual exit status, and retains
  cleanup failure as the overriding failure when ownership cannot be released.
  Six regressions reproduced the old defect before repair.
- [#266](https://github.com/CultureBotAI/EdgeMech/issues/266): timeout, spawn and
  JUnit failures could abandon the validation summary and captured diagnostics.
  The control runner retains available bytes and an explicit failed terminal
  result. Infrastructure failures never count as intended behavioral failures.

Both repairs passed separate read-only review. Fresh validation on the repaired
candidate has passed 32 process-supervision tests, 13 control-provenance tests,
all 16 pinned CLAW contracts, configured lint, and an offline wheel/sdist build.
The fresh-process control runner passed its 32-test positive canary and observed
all four intended negative-control assertion failures, with no skipped run.
Complete-suite success remains a required merge gate; the exact-head test check
on [PR263](https://github.com/CultureBotAI/EdgeMech/pull/263) records that result.
The original
[validation](bounded-audit-command-supervision-20261129.md) and private receipts
remain historical evidence, without being restamped as results of this repair.

The reviewed implementation hashes are:

| File | SHA256 |
| --- | --- |
| `scripts/adhoc/preparation_repair_audit_20261126.py` | `f844c0fbf1039be6219496f549d233a168b11ea2a28f8258ad332fda56cdfe92` |
| `scripts/adhoc/prove_bounded_audit_supervision_20261129.py` | `d1f907f1b557e5ed6d1a60150aa55dee4da64d09d9f4c7109160e8415ebca2ad` |
| `tests/test_preparation_repair_audit_20261126.py` | `770158ca19ca79978071e11e2bbf3b845fc4e27e19b0ea87ed8f351b24760476` |
| `tests/test_prove_bounded_audit_supervision_20261129.py` | `d4317d6d9fc8ce13407be038422945b583110b832904d639180c314501330f78` |

The retained controls aggregate has SHA256
`b59d6f65fe554040c7c58e3fcb3d3840958c9190229d29cd8f09b34137bd1894`;
the supervising command receipt is
`41c9a04ab919a5549c1a1a99cc4759fed4ade5780c7f1ff2fa407c9290d3567a`.
The offline build receipt is
`479c1d6280085c15b8fbb941ddd77f93bba786025c0dff8de9fff886e3ee34b9`.
Private command receipts retain exact argv, outputs and cleanup observations.

For local full-suite execution through the audit wrapper, the pytest fixture
parent must exist under `.temp/fulltext/`; other repository-local locations are
correctly rejected by full-text staging guards. The corrected setup passed all
49 retrieval tests before the complete run. Earlier setup failures are retained
privately and are not counted as validation passes.

Scope remains the cooperating POSIX command group and synthetic engineering
controls. This change proves no scientific claim, calibration agreement, full
queue accounting, end-to-end lease release or production coverage. PR263 targets
the PR262 dependency branch; merging it does not deploy the stack to main.
