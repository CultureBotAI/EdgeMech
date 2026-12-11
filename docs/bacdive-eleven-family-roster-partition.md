# Field attribution of the literal BacDive DOI roster

The eleven source families attribute at least one candidate reference to 3,336 of the 84,671 distinct DOI keys in the frozen BacDive bibliography and reference roster. The other 81,335 keys represent **96.06%** of that roster. Restricting attribution to a direct or single source leaves 81,342 keys, including seven with alternative-only evidence.

| Disjoint group among the 81,335 keys | Keys |
| --- | ---: |
| Versioned StrainInfo dataset DOI | 46,260 |
| Bibliography-only DOI | 35,010 |
| Non-dataset DOI with an unambiguous raw-field reference outside the eleven mapped families | 63 |
| Reference-item DOI without a matching record-local field link | 2 |

A raw field link qualifies when its reference ID resolves to exactly one reference item in that record. Several fields can point to the same item, and the same DOI can occur in several records. The family lookup separately ties those references to physical release occurrences. Every one of the 46,260 dataset keys has a raw-field link. Of the 42 keys in the dated local primary-text gap audit, 37 have some mapped-family field attribution. The remaining five are among the 63 unassigned raw-field DOI keys. Membership of that dated audit says nothing about subsequent source acquisition.

The eleven families cover 2,719,804 distinct eligible release originals. Of the 712 identities in the dated review ledger, 160 authored and nine historical-only entries match an enrolled original by ordinal, occurrence identifier and row hash. This roster partition adds zero scientific reviews.

## Private replay

Use `scripts/adhoc/partition_eleven_family_literal_dois_20261211.py` on the pinned local aggregates. Run `--root "$EVIDENCE" --pilot --out "$OUT/pilot.json"` and inspect the one-key result. The documented dataset control has one raw-field reference and zero eligible field candidates across the eleven families. Then run `--root "$EVIDENCE" --verified-pilot "$OUT/pilot.json" --out "$OUT/full.json.gz"`. The report retains each key’s typed role counts, strongest field attribution, dataset classification and dated text-gap membership. Its source inputs are #432, #735, #879 and the saved 42-key audit.
