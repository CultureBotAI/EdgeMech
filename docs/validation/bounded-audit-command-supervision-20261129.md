# Bounded audit command validation

This is the historical validation of candidate `10ee54cdd8a9f44e4bbe017159ba70d846dbe246`.
The subsequent PR #263 adversarial review found issues #265 and #266. Their
repairs and fresh validation are recorded in the
[follow-up](pr263-adversarial-followup-20261130.md); the original results and
source hashes below remain unchanged.

The intake deadline review found that checking elapsed time before a command cannot stop an in-flight writer. The existing audit producer now has optional finite timeout and same-host absolute monotonic-deadline arguments. It supervises its own POSIX child group, reserves cleanup time, joins the direct child, checks group absence and retains partial output with an exclusive receipt. Unproved cleanup returns failure and cannot authorize release of an enclosing lease. Legacy calls without bounds retain their existing behavior.

The four source/test/plan files passed independent source and privacy review. Validation on those unchanged code bytes completed:

- Complete suite: **2473 passed in685.42s**, exit0, empty stderr.
- Focused tests:26 passed; separate independent run:26 passed.
- Four fresh-process negative controls failed at their intended behavioral assertions. They distinguish legacy waiting, launch after budget exhaustion, direct-child-only termination and ignored cleanup failure.
- All16 pinned CLAW contracts and configured lint passed.
- Offline wheel and source distribution built from the retained frozen source snapshot.

The legacy negative control routes accepted options through the retained legacy implementation branch. It is not a replay of historical source with options that source never supported. All unsuccessful candidates, original executed bytes and actual command records remain privately retained. Public provenance contains only source and evidence hashes, outcomes and limits; it excludes operational identities, private paths and generated logs.

This is a command-supervision component. It does not own a repository lease or prove an end-to-end300-second intake protocol. The recorded deadline ends at group cleanup; subsequent stream flush/fsync and receipt publication require separate caller allowance. Commands must cooperate and remain in their process group. Kernel scheduling is not a hard real-time guarantee, and fatal producer termination cannot guarantee cleanup or a normal receipt.

The existing live lease/intake finding remains open until the exact caller demonstrates ownership/token checks, fail-stop sequencing, cleanup before release and captured-token removal. No retained input transfer, intake lease, scientific SAVE/CHECK/scoring, provider call, merge or scientific gate expansion occurred. Production remains zero. Complete-source publication and exact remote-head review are separate from scientific readiness.

Exact source pins and retained result mappings are in [the provenance record](../../scripts/adhoc/provenance/bounded-audit-supervision-20261129/validation.json). The [component plan](../plans/bounded-audit-command-supervision-20261129.md) retains the prospective integration obligations.
