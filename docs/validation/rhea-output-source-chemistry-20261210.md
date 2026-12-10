# September Rhea product assertions

The September KG-Microbe release contains 90,372 eligible Rhea product occurrences. Each has a distinct directed reaction–chemical pair, uses `biolink:has_output` and carries `RO:0002234`. Every pair appears in the historical producer. Its 90,520 physical rows include 128 pairs present twice and ten present three times. First-appearance order agrees with the merged release at 88,530 of 90,372 positions.

Native Rhea 142 places 90,367 of the released chemical identifiers on the product side of the stated reaction. The five remaining occurrences use replacement ChEBI identifiers. The supplement checks the old object in both physical rows, the producer’s retirement record, the exact directed native product and ChEBI’s explicit deprecation and replacement.

| Native relationship to the chemical identifier | Literal matches | Matches through a retired identifier |
| --- | ---: | ---: |
| Direct chemical identifier of a participant | 82,650 | 5 |
| Chemical identifier of a participant’s reactive part | 7,056 | 0 |
| Underlying chemical identifier of a polymer participant | 661 | 0 |

The comparison retains the compound, participant and available reactive-part identifiers for each native path. A reactive-part or underlying-polymer reference identifies only that component of the native description. The edge does not encode participant multiplicity, compartments or stoichiometry. All reaction nodes have the native v142 label. On 100 occurrences, the 31 corresponding object nodes have the literal category `biolink:MacromolecularComplex` alone.

The cached v142 relation table shares the same 90,367 literal pairs. The retained v141 table shares 90,105. The producer’s finalization did not identify the cache it read by digest. These snapshots establish source correspondence. The audit adds zero individual reviews or scientific approvals.

## Reproduction

Use the two checkers from [the input-side comparison](https://github.com/CultureBotAI/EdgeMech/pull/760) with `--side output`. Supply the frozen September release directory, Rhea producer edge table, PyOBO cache root and KG-Microbe interpreter and source checkout. The scripts pin the release, reference files and native reader.

1. Run `scripts/adhoc/audit_rhea_release_inputs_20261210.py` with `--one 14374711`, inspect its private report, then pass that report to `--verified-pilot` for the full comparison.
2. Run `scripts/adhoc/resolve_rhea_input_replacements_20261210.py` with the resulting `--full`, producer retirement table, frozen ChEBI database and `--one`. Reopen the selected replacement, then use its report with `--verified-pilot`.

The complete literal report has SHA-256 `b97ab706ede95512952683685f840c51a9852a47be324d065dc74c55aafa1b05`. The five-row supplement has SHA-256 `2e0a6c008e998f8aba0d77b12924d7fef716d8fcda761f09591a559a15357755`. The input-side pilot reproduced its original bytes under the default selector. As a separate direction check, reversing LR and RL within each Rhea family reproduced all 90,372 product family–direction–chemical tuples from the earlier substrate audit.
