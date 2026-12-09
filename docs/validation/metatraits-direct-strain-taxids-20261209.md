# Direct strain taxon IDs in the September MetaTraits sources

Neither admitted producer supplied a direct NCBITaxon identifier on a taxonomy or mapping statement that BacDive explicitly matched at strain rank. The screen accounted for all 99,392 records in the frozen BacDive download. It adds zero eligible occurrence assignments and zero scientific reviews. [September producer admission](https://github.com/CultureBotAI/EdgeMech/pull/473) · [Raw-field and citation inventory](https://github.com/CultureBotAI/EdgeMech/pull/390)

| Original producer | Taxonomy or mapping rows | Rows with a direct NCBITaxon endpoint | Distinct direct taxon IDs on those rows | IDs with any BacDive strain-level assignment |
| --- | ---: | ---: | ---: | ---: |
| MetaTraits NCBI | 195 | 186 | 92 | 0 |
| MetaTraits GTDB | 9,348 | 4,674 | 2,346 | 0 |

The observed taxonomy or mapping predicates were `biolink:subclass_of`, `biolink:close_match` and `biolink:broad_match`. A row with the same identifier in both endpoints is counted once. The screen compares the exact positive numeric part of each direct NCBITaxon identifier to the raw `General/NCBI tax id` field and its own `Matching level`. The original producer tables precede endpoint folding in the merge. This result therefore leaves open the status of identifiers introduced by the merge.

The single-identifier control was `NCBITaxon:1678136`, labeled *Lactobacillus sp. ATCC 15578* by the NCBI producer. Its 59 incident producer rows include zero taxonomy or mapping rows. One BacDive record, 161188, contains the identifier at `/84113/General/NCBI tax id/0/NCBI tax id`. The owning object specifies species rank. The record contains two distinct typed citation keys. Its accession-like display name and bibliography supply no source assertion of a strain-level numeric match.

Across all predicates there were 54,130 distinct direct IDs in the NCBI producer and 27,254 in the GTDB producer. The GTDB source contains 982 IDs outside the taxonomy/mapping slice with a unique BacDive record, an explicit strain-level assignment there, and at least one typed reference or bibliography key. Those 982 are distinct identifiers. The screen did not evaluate their individual release occurrences, deposit equivalence, field-level citations, or paper support. The corresponding NCBI count was zero.

## Reproduction

Use the released KG data directory, the retained full `raw-taxonomy.jsonl.gz` from #390 and the full #473 build receipt. The checker authenticates both native edge streams, the compressed projection and the complete raw BacDive JSON. The #390 projection contains 99,387 records. The remaining five records were checked against the original raw file through EOF and contain no numeric NCBI assignment. [Checker](../../scripts/adhoc/screen_metatraits_direct_strain_taxids_20261209.py)

Run with a fresh private output directory in a POSIX shell. Set `KG_DATA`, `PROJECTION`, and `BUILD_RECEIPT` to the three inputs and `OUT` to a new directory. Reopen the canary before proceeding.

```sh
set -euC
umask 077
mkdir -m 700 "$OUT"
screen() {
  python scripts/adhoc/screen_metatraits_direct_strain_taxids_20261209.py \
    --kg-data "$KG_DATA" --taxonomy-projection "$PROJECTION" \
    --build-receipt "$BUILD_RECEIPT" "$@"
}
screen --taxid 1678136 > "$OUT/canary.json"
cd "$OUT"
echo '5e1cfb688f2a89a9430fd8aaa03d4f324a588f0025118a294f5f4a6be83bb832  canary.json' | shasum -a 256 -c -
cd - >/dev/null
screen > "$OUT/full.json"
cd "$OUT"
echo '99539a25d294bd278a076b382d705a5486c6a7a20ca9614756e4199f4bc595c9  full.json' | shasum -a 256 -c -
```
