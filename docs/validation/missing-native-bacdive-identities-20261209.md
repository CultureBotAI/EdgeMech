# Recover BacDive record identities for ten missing source fields

Ten of the 185 previously traced September assembly occurrences have the literal value `NA` in the native MicrobeDecoder `BacDive_ID` column. A search of all 99,392 frozen BacDive records identified one independently corroborated record for each of eight occurrences. The original field remains `NA` on all ten. Two original ordinals, 7,689,385 and 8,111,288, have no corroborated record in the screened identity fields. [Original source inventory](https://github.com/CultureBotAI/EdgeMech/pull/454) · [Versioned assembly metadata](https://github.com/CultureBotAI/EdgeMech/pull/455)

Each of the eight raw records has the native species name, the exact GTDB strain identifier and at least two distinct collection codes from both the native source and its GSS type-strain row. Each has a unique plausible owner across the screened raw records. The private result preserves the original release occurrence and row digest, CSV record, both nomenclatural records, GTDB assembly and strain fields, and raw JSON pointers. It retains other candidates found through species names, designation variants and assembly accession stems.

The eight records contain 11 reference-field and three bibliography-field DOI mentions, representing seven distinct normalized keys. One key identifies a StrainInfo dataset. Eight separate DOI mentions identify the BacDive record versions. These are record-level source leads. The lookup applies no cumulative coverage update and awards zero scientific, calibration or production credit. [Resource types](https://github.com/CultureBotAI/EdgeMech/pull/432) · [Previous source assignments](https://github.com/CultureBotAI/EdgeMech/pull/465)

## Reproduction

Use the September release census, selected scope and frozen citation catalog. Set `EVIDENCE` to the private evidence directory, `KG` to the local KG-Microbe checkout, and `CENSUS` and `EDGE_PYTHON` to the verified census and EdgeMech interpreter. Choose a new private directory for `OUT`. In Bash, run the single RF4 control and reopen it before running the ten-row lookup.

```bash
set -e
umask 077
mkdir -m 700 "$OUT"
args=(
  --inventory "$EVIDENCE/remaining-assembly-citation-sources-20261209/full-v2.json"
  --gtdb "$EVIDENCE/gtdb-strain-citation-corroboration-20261209/full.json"
  --rf4-proof "$EVIDENCE/geomonas-8111288-source/source-check.json"
  --microbedecoder "$KG/data/raw/database.csv"
  --raw "$KG/data/raw/bacdive_strains.json"
  --census "$CENSUS" --scope "$EVIDENCE/selected-review-scope-v1"
  --catalog "$EVIDENCE/doi-full.sqlite"
  --verifier-receipt "$EVIDENCE/doi-full-readback-v2.json"
)
export PYTHONPATH=src
tool=scripts/adhoc/lookup_missing_native_bacdive_20261209.py
"$EDGE_PYTHON" "$tool" "${args[@]}" --phase canary --out "$OUT/canary-v2.json"
(cd "$OUT" && shasum -a 256 -c <<'DIGEST'
0874d89463c4fe7645eca029ea77b9d38079c3bb1c7928ebceddfadd7c90bb78  canary-v2.json
DIGEST
)
"$EDGE_PYTHON" "$tool" "${args[@]}" --phase full --out "$OUT/full-v2.json"
(cd "$OUT" && shasum -a 256 -c <<'DIGEST'
fe5fe2056f63ee70f1923a97cdf3db59c1ba163229883dc2dff4d252fedbe577  full-v2.json
DIGEST
)
```

The RF4 control retained the different type strain Red69 and two similarly spelled designations with different strain identities. The complete result repeats that control and preserves one row per original occurrence. A different BacDive edition or an additional documented deposit alias could resolve either open case.
