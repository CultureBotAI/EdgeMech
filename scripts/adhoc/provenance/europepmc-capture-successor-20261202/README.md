# Bounded Europe PMC capture source companion

This is a prospective, disabled parameterized successor for the retained Europe PMC capture family (issues 220, 228 and 267). Historical requests used separate private source files. Their exact source and receipt hashes are mapped in SOURCE-MAPPING.json; this public source was not used for those requests.

The fixed-provider transport, response validator, regular-file evidence checks, interpreter link-chain checks, exclusive output writes and postchecks are retained. 12 helper/class ASTs are unchanged. Five functions differ only by enumerated invocation-boundary substitutions; one new function validates the private request. The new private boundary rejects extra endpoint fields, DOI query injection, changed pins, malformed interpreter flags and output collisions.

The public request.example.json is intentionally unissued. A future operation requires a separately reviewed private request containing all eight evidence pins, the source-review pin, measured interpreter invocation/link-chain/regular-target metadata, source hash, absent private output directory and an actual explicit one-request selection. It also requires a separately selected READY-only source successor. These files create no acquisition permission.

After that separate review and selection, the invocation shape is:

    <exact-private-interpreter> -I -B <selected-capture-source> --request <absolute-private-request> --request-sha256 <exact-request-sha256>

The helper uses exactly one anonymous Europe PMC core-JSON request, no redirects or retries, a 60-second overall bound, a 30-second socket timeout and a 2 MiB maximum response. Raw response bytes, parsed headers and timestamps, validation, provenance and final result are written exclusively to the private output directory. Acceptance requires exactly one MED record with the exact selected DOI and consistent returned string PMID/MED ID, plus readable abstract content. Identity can be verified while an absent abstract still refuses successful completion. No source excerpt, native proof, library registration or scientific approval is produced.

The original preflight interpreter refusal and both .128 zero-hit results remain historical failures. The subsequent .28 source identity/abstract-availability result does not establish a scientific witness, quotation permission or complete paper availability. This source companion does not alter the separate historical narrative or applicability supplement.

The retained offline run passed 59 synthetic controls: 15 interpreter-link checks, 20 private request/evidence-boundary checks and 24 returned-identity checks. It compiles only extracted pure/local functions; neither capture nor main is invoked. The actual result is private and hash-bound. Repository lint passed on both selected Python files. There is no full-suite, live-network, native-runtime or historical-re-execution claim.

For a separately authorized offline reproduction using new owned fixture/result paths:

    <python> -I -B scripts/adhoc/tests/europepmc_capture_offline_controls_20261202.py --source scripts/adhoc/capture_selected_europepmc_core_20261202.py --source-sha256 <source-sha256> --fixture-root <new-owned-fixture-directory> --result <new-private-result-json>

Fixture directory and result are exclusive and retained. Historical receipts, provider responses and live library are not used by those synthetic controls. Mapping covers this capture family only; trace/selectors and scientific preparation producers remain separate publication work.
