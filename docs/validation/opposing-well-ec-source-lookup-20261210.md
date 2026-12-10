# Citation owners for the 282 retained EC assertions

The [producer comparison](opposing-well-cohort-native-20261210.md) found 282 records where an explicitly signed EC entry survives when both API ZYM observations are withheld. The private lookup identifies each September **EC occurrence** with the naphthol well’s sign, its source row hash, and the separate well occurrence. It joins the physical outputs of the combined-input and enzyme-array-only candidate arms to the exact contributing enzyme entry, its own reference, the panel reference and every original record DOI role. The projected enzyme index is relative to the bounded producer input. The original raw record index and stable reference IDs are retained.

All 282 panel owners have neither DOI nor PMID. Thirty records have at least one literal DOI on a contributing enzyme reference, comprising eight distinct keys. Twenty-eight have a PMID on such a reference, comprising six distinct PMIDs. Across whole records there are 177 bibliography and 679 reference DOI mentions, with 438 distinct keys between them. Another 282 DOI mentions identify the BacDive record versions. Citation ownership alone gives no biological support or new review credit.

H-12, BacDive 140730, has a negative naphthol well and positive enzyme-array EC output. HY002, BacDive 169820, has a positive naphthol well and negative enzyme-array EC output. Their September EC originals 4,407,354 and 6,034,659 are recorded separately as exclusions. The roster contains 144 retained negative and 138 retained positive EC occurrences.

The one-record pilot for BacDive 10496 identifies positive EC original 3,076,069. Panel reference 122585 identifies a collection source. The competing enzyme entry points separately to 29848, a compilation article with DOI 10.1128/mSphere.00237-17 and PMID 28776041. [Publication](https://pubmed.ncbi.nlm.nih.gov/28776041/)

### Reproduction from existing outputs

Use the authenticated full #573 gzip and the directory with the full #577 receipt, two saved candidate edge tables and the combined projected BacDive input. The [lookup](../../scripts/adhoc/lookup_opposing_well_ec_sources_20261210.py) verifies their identities before selecting any original. Only the private roster and its canary are written.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
lookup() {
  "$PYTHON" -I -B scripts/adhoc/lookup_opposing_well_ec_sources_20261210.py \
    --queue "$QUEUE_573" --replay "$FULL_577" "$@"
}
lookup --canary --out "$OUT/canary.json"
pin=6a8bd52da4194a0e5ca63705d2d3fd278e26270fbd372a93988c11524a0dcbdd
printf '%s  %s\n' "$pin" "$OUT/canary.json" | shasum -a 256 -c -
lookup --accepted-canary "$OUT/canary.json" --canary-sha256 "$pin" --out "$OUT/full.json"
printf '%s  %s\n' fed160b0dfaa549b5db3df31050c435abb9ea114589e12c8dc8ee7b4583bab65 "$OUT/full.json" | shasum -a 256 -c -
```

To list the original ordinal, sign and normalized DOI keys from the matching enzyme owners, run the following against the private roster. An empty third column means no DOI at that owner.

```sh
jq -r '.records[] | [.original_ec.ordinal, .original_ec.sign,
  ([.competing_enzyme_entries[].owner.typed_reference_dois[].normalized_doi] | unique | join("|"))] | @tsv' "$OUT/full.json"
```
