# Historical sources for September Rhea cross-references

September has 196,437 eligible occurrences with Rhea as the primary source. The only relationships outside its [90,372 inputs](https://github.com/CultureBotAI/EdgeMech/pull/760) and [90,372 outputs](https://github.com/CultureBotAI/EdgeMech/pull/781) are **15,693 activity cross-references**. All use `biolink:close_match` and `oboInOwl:hasDbXref`. EC numbers account for 7,942 occurrences and GO identifiers for 7,751. This closes the source comparison for the three release predicates and adds zero individual reviews.

All 15,693 match the populated fields of an actual historical producer row. The 46,257 producer rows represent 15,692 distinct reaction–target pairs. One pair occurs in two distinct release rows. The first preserves the literal target from the PyOBO table. The second preserves the earlier target from a raw mapping file and a GO finalization record naming its replacement. The canonical identifiers agree, but the release preserves both histories.

| Evidence for the target before GO normalization | Released originals |
| --- | ---: |
| Raw EC/GO mapping and retained PyOBO table, independently present in Rhea 141 and 142 | 14,878 |
| PyOBO table and Rhea 142 only among those sources | 808 |
| Raw EC/GO mapping and Rhea 141 only among those sources | 7 |

Seven original targets are absent on the same reaction in v142. Each has its own raw mapping row and native 141 assertion. Six also lack the released target in v142 and match the previously documented snapshot-specific exclusions. For the seventh, v142 asserts the canonical GO target on the same reaction. The historical GO audit and frozen GO database identify both instances of GO identifier replacement in the release. Among the 15,686 original targets present in v142, 15,554 have Approved reaction status and 132 have Preliminary status. Seven GO references belong to explicit LR or RL variants.

The September execution receipt identifies the archived Rhea finalizer and completed producer. Protected before/after snapshots bind both raw EC/GO tables. The transform log names the GO mapping file and records 227,297 completed edge rows. The historical program traverses the PyOBO terms inside each of the two raw-table iterations. Its retained intermediate agrees with both the repeated producer lines and native v142 assertions. The run did not record a digest for the PyOBO archive it opened. These are cross-database activity references. They do not establish physical enablement, a reaction measurement or individual scientific approval.

## Reproduction

Run `scripts/adhoc/audit_rhea_release_xrefs_20261210.py` with the September release, Rhea producer directory, original raw mappings, protected execution directory, retained `all_terms.tsv`, six-row legacy disposition audit, 141/142 cache and KG-Microbe interpreter and source. The checker authenticates each input, including the native reader. Use `--one` with a private output file and reopen the product. Supply it with `--verified-pilot` for the full run.

The pilot has SHA-256 `a1a9f3a8728489c9db0745f86e59cd5de7180b61a4f582a8ec4f0b660bb1a106`. The complete private report has SHA-256 `0281146b629b9c669fa35993a5383db4a42239224994c699920e9630770f72d6`. It records raw-file lines, producer lines and hashes, release occurrence IDs and hashes, and each snapshot’s original and canonical RDF properties separately.
