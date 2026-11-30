# Operation return-pin repair, 2026-11-29

Issues220/228. Task71's independent source review found that the last hash read
used to construct the operation's return value followed the publication guard.
Its two refusal-test failures and one passing control are retained under receipt
534525f4f50986c91cb9eeb8491033acbee2e798908e323b993171c94d7b7064.
The source and report are preserved; the finding was filed before this repair.

The successor computes the complete return value, then checks the captured lease
token and monotonic deadline before returning. Its failure path preserves a
complete linked marker and records the failure, prevents finalization, leaves a
cooperating successor's lease intact and repeats no SAVE or CHECK. The maintained
three-case regression covers both adverse conditions and a control. All new lease
test ownership uses context managers. This is a cooperating-workspace operation,
not a hostile filesystem exclusion guarantee.

The affected32tests passed151.37s, exit0, receipt
fc3326dd51f603cd6a505fbae640a525c30e63c6ba821ec98d7cf345af58d537.
Required CI lint passed, receipt
5e26e9d377f3c35b03a1be4cf1fc0b2ea5cea8590cd43feab1754bf63c479d0e.
All tests use synthetic inputs and commands. Exact current source/test pins and
the historical-to-successor mapping are in the accompanying repairs71.json.

The superseded full-suite run was terminated for this concrete finding. Actual
child exit-15 is retained by receipt
1553bff52c9cb92bad6504e1872b4666829eb85454331ee4e4c300e98034c387.
The prior candidate's offline build remains historical. Neither result extends
to this successor. Final complete suite, build, independent public-tree review
and exact public-head readback remain pending at this candidate freeze.

The intended PR comparison base is the source-attribution branch of draft PR259,
exact head b31688ce97454456d2afe2300774840340983a6f. All fourteen canonical
files at that actual base are preserved. Extra blank EOF lines were removed from
the preserved prior candidate after review completion; no unrelated code changed.

No configured live runtime or readiness receipt is claimed. This advances the
science-purpose package's existing-worker readiness implementation only. Both
parent dispositions remain resolved in their stated scope. Original outerFAILED1,
childUNKNOWN, all694, A/B/cutoff, production0, two scientific sessions,
20initialpairs/10separatefinaldrafts and every scientific gate remain unchanged.
No provider call, canonical SAVE/CHECK, model change, merge or historical replay
is authorized by this record.
