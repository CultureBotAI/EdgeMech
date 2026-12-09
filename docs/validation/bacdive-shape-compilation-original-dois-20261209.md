# Original article DOI lookups through the IJSEM compilation

Among the 3,702 eligible BacDive cell-shape occurrences that cite Barberán et al., **538** match one row of the published compilation by strain identity and cell shape. Those rows supply **483 distinct original article DOI leads**. The original DOI also appears in the retained BacDive record for 525 of the 538 occurrences. These counts cover citation discovery. Scientific, calibration and production credits are all zero. [Compilation article](https://doi.org/10.1128/mSphere.00237-17) · [Versioned Figshare dataset](https://doi.org/10.6084/m9.figshare.4272392.v3)

| Outcome | Release occurrences |
| --- | ---: |
| One strain and shape match with an original article DOI | 538 |
| No candidate under the specified identity rules | 1,993 |
| A single candidate lacks sufficient confirming identity | 895 |
| Missing or incompatible cell-shape literal | 113 |
| Conflicting strain designations | 104 |
| Multiple candidate source rows | 52 |
| Conflicting accessions within a named collection | 7 |
| **Total** | **3,702** |

The BacDive compiler references also contain a literal cross-reference ID. In 35 occurrences this points to a unique entry in the same raw record carrying a bibliographic DOI. Seven agree with the computed original DOI and 28 supply a separate lead where the dataset match was held. In 3,667 occurrences the cross-reference ID has no target in that raw record. In total, 566 occurrences have at least one DOI through these two routes. Both sources keep their original pointers. A DOI encountered in a raw cross-reference can still require article-type and strain verification.

### How the source match works

The input is the frozen #345 shape occurrence stream. Each compiler hit retains the exact release occurrence, producer row, raw reference owner, DOI role, literal and token span. Each selected dataset row retains its one-based data-row number and only the six fields for genus, species, strain designation, deposit codes, cell shape and original article DOI. The comparison uses the retained BacDive raw data. Its relationship to the historical release-generating raw version remains uncertified. [Source file and occurrence audit](../reviews/bacdive-cell-shape-citations-20261209.md)

A match requires a unique compilation candidate, compatible shape and a syntactically usable original DOI. Confirmation uses either a matching taxonomic name, strain designation and deposit or matching accessions in at least two named collections. Distinct designations, disjoint accessions in a shared collection and additional candidate rows cause a hold. Fifteen explicit collection prefixes may supply positive evidence. The helper preserves the other literal codes and considers parseable shared collection prefixes when testing for conflicts. Name and designation comparisons normalize case and whitespace. Shape comparisons use a single literal, allowing the suffix `-shaped`. Taxonomic synonyms, historic accession aliases, compound measurements and source passages require separate review.

### One source chain

Ordinal 3,063,547 has the retained name *Nakamurella lactea*. Dataset row 1,507 uses *Saxeibacter lacteus*. Both name DLS-10 and share the accessions DSM 19367 and KCTC 19285. The cell-shape values agree under the suffix rule. The matched row gives `10.1099/ijs.0.65558-0`, also present separately in the BacDive record bibliography. The raw field's reference ID 32480 points to the compilation, and its cross-reference 28700 remains unresolved inside that record. [Original DOI lead](https://doi.org/10.1099/ijs.0.65558-0)

### Reproduction

Stream public Figshare file 6994457 to the helper. It verifies the complete 1,955,556-byte input in memory before projecting the six fields. Only the selected private records and aggregate report are written. Supply the exact frozen BacDive JSON, #345 occurrence stream and DOI catalog. The private output directory must be new.

```sh
set -o pipefail
curl -fsSL https://ndownloader.figshare.com/files/6994457 |
  python scripts/adhoc/trace_ijsem_shape_original_dois_20261209.py \
    --raw "$BACDIVE_RAW" --inventory "$SHAPE_OCCURRENCES" --catalog "$DOI_CATALOG" \
    --ordinal 3063547 --output "$PRIVATE_PILOT"
python scripts/adhoc/check_ijsem_shape_original_doi_pilot_20261209.py \
  --output "$PRIVATE_PILOT" --pilot-source "$INDEPENDENT_DLS10_CHAIN"
```

After checking the saved pilot, omit `--ordinal` and provide a new private directory to produce the 3,702-occurrence report. Reopen the full result with the same signed pilot checker. Row-level outputs are private. The 11 focused tests cover strong identity, disagreement in a common collection, raw pointer substitution, readback snapshot identities and zero scientific credit.

| Artifact | SHA-256 |
| --- | --- |
| Figshare file 6994457 | `048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26` |
| Independent one-case source chain | `fa2b4dc95cdca7a9f015cfb658333d61511c0dd78aca55669e3bdc6f7f42d67d` |
| Pilot occurrence | `10b2e75d8d6909c01b55d24f077537e2ded0037d4dbc17de7d006a65b4e6061d` |
| Full occurrence stream | `344725c90b4ce5e4c0ebe85a387081aaeec8cc1287367cfd2c06af51ec22fea4` |
| Full aggregate summary | `739c672ab1a54bbe9d4dca1fe66966636730a453471ebfff18d26e2faa913076` |
