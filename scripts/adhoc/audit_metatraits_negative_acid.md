# Negative acid-formation edges in the September 2026 release

The merged release uses two secondary relations for `METPO:2000028` (negative acid formation from a substrate).

| Source | Secondary relation | Physical rows |
| --- | --- | ---: |
| BacDive | `RO:0000057` (has participant) | 323,282 |
| GTDB–MetaTraits | `RO:0002234` (has output) | 11,954 |
| Ordinary MetaTraits | `RO:0002234` (has output) | 16,631 |

The 16,631 ordinary MetaTraits rows match the supplier on all 13 shared columns, including multiplicity. They cover 2,772 subjects and 113 objects. Every publications cell is empty. The positive-percentage column is zero on 16,414 rows and greater than zero on 217. Two independently located native summary items have a negative majority. One reports zero positive observations out of nine, the other one out of ten. The reported percentage preserves the minority observation in the second case.

The release comparison counts physical rows. The supplier comparison covers the ordinary group, and the native-source readback covers the two controls. Interpreting the released substrate as the product of acid formation goes beyond that evidence. The aggregate confers no individual scientific review credit.

## Reproduce the comparison

Use Python 3.10 or later and the pinned local release and supplier files. Run a single physical control, inspect the saved result, then run the full group.

```sh
python scripts/adhoc/audit_metatraits_negative_acid.py --manifest inputs.json --pilot --output pilot.json
python scripts/adhoc/audit_metatraits_negative_acid.py --manifest inputs.json --output full.json
```

The JSON manifest supplies the following operands.

- `release`, `supplier`, `nodes` and `native` each have a `path` and hex `sha256`. Relative paths resolve against the manifest directory. The first three files are headered TSV. The fourth is the ordinary MetaTraits species-summary JSONL, stored as plain text in the source archive.
- `controls` is an ordered list. Each item has a one-based release data `ordinal`, the SHA-256 of its physical row including LF (`row_sha256`), the one-based `supplier_line` including its header, a one-based `native_line`, and a zero-based `summary_index`. The independently recorded `observations`, `positive_observations` and `databases` are checked against that item. The pilot uses the first item.
- `shared_sha256` pins the full ordinary multiset. Project by header name into this fixed order: `subject`, `predicate`, `object`, `relation`, `primary_knowledge_source`, `knowledge_level`, `agent_type`, `has_percentage`, `original_object`, `original_subject`, `publications`, `unit`, `value`. Sort the headerless TSV rows bytewise, retaining repetitions and LF. The September multiset is `b23f9a335dfc97643a2c7507ad21fa6b718bc5687853d3175a2c625128290d59`.

Each run reads and verifies all four source files and records the input and manifest digests in its aggregate JSON output.
