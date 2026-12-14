# Look up BacDive citations on a September release original

The lookup accepts a **one-based data ordinal** from the September 2026 release. The header is physical line 1, so data ordinal 3442702 is line 3442703. Use the project's pinned Python environment to open the database.

```sh
python scripts/adhoc/build_physical_citation_lookup.py --evidence "$evidence_dir" --out "$output_dir"
python scripts/adhoc/lookup_physical_bacdive_citations.py "$output_dir/citations.duckdb" 3442702
```

For a one-original pilot, pass `--ordinal 3442702` to the builder. It writes to a new output directory. To apply a later review census on the same release, pass `--review-manifest /path/to/manifest.json --manifest-sha256 <verified-digest> --review-cohort /path/to/cohort.sqlite`. The ledger and the manifest's sibling `coverage.bin` must match their pinned digests. The builder verifies the entire census count and independently reconstructs the six review flags on each retained ordinal. It also checks that review membership carries forward from the baseline. The database records the review cutoff and input digests.

For the geyser original 3442702, BacDive record 133098 has four citing positions on three literal DOIs. Only one DOI, 10.1099/ijsem.0.001820, has qualified evidence for the nutrition-type field on this original. The associated article appears twice in the source record, once in the numbered references and once in the bibliography. Each appears with its own pointer.

| Relation | Unit and interpretation |
| --- | --- |
| `ordinal_status` | One row for each physical data ordinal in scope. Bits 1 and 2 together select eligible non-subclass originals. The six higher bits retain the combined, public M5 and registered M5 documented/authored flags. |
| `record_locators` | An eligible original, occurrence identity and explicitly located BacDive record, with each locator role. |
| `native_positions` | One citing position from the native source. Fields retain its escaped pointer, literal span, raw spelling, PMID, series, registered-series DOI, effective DOI and reconciled article key. Effective DOI stays null for unresolved positions. |
| `record_position_context` | Each eligible original and citing position reached through its BacDive record. The locator roles stay together to avoid multiplying positions. |
| `unresolved_context` | The subset of record positions whose own-work DOI is unresolved. Join `data_line` to `unresolved_source_reports.native_data_line::BIGINT` for the dated bibliographic observations and limits. |
| `field_citations` | A qualified physical original and DOI with the source occurrence and release-row hash. Includes known source or compiler citations on originals with no explicit BacDive record locator. |
| `coverage_summary` | Counts with their denominators, including positions, literal keys, indexed works, originals and original–position pairs. |

The full build contains **233,185 native citing positions**. The 84,671 DOI keys present literally in the source and the independently attributed identifiers together yield 85,186 effective keys for 85,183 indexed works. There are 1,166 positions still lacking an assigned own-work DOI. Those unresolved positions occur in records explicitly linked to 63,235 eligible originals and give 239,909 original–position pairs. Every one of those originals also links to at least one assigned position. A different assigned position on the same record cannot supply the missing DOI.

The strict field comparison includes 281,558 original–DOI pairs across the source families verified through the nutrition-type comparison. An empty field result means the checked families supply no qualifying citation for that original. Citation positions, qualified field links, documented scientific assessments and personal article reading are distinct measures.

For an independently reviewed worksheet extending this baseline, pass
`--numbered-field-manifest HANDOFF.sha256 --numbered-field-manifest-sha256 DIGEST`.
The SHA-256 manifest must identify the sibling `field-pairs.tsv` exactly once.
The packet reviewer establishes the field's native owner and reference number
from the raw source. The builder verifies the worksheet bytes, physical occurrence,
eligible record and numbered reference position, including its literal DOI and
indexed article identity. It preserves the two pointers in `numbered_field_sources`
and the two input digests in `input_digests`. A duplicate physical original/DOI
pair fails the build. The review flags continue to come from the review manifest
and cohort independently of the worksheet.
