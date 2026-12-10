# Collection and assembly accession fields in the 51 unchecked originals

At the December 10 cutoff, three of the 51 September originals without a field binding in [the 191-original inventory](https://github.com/CultureBotAI/EdgeMech/pull/727) have exact BacDive collection deposit fields. Each released source identifies one raw strain, the complete target collection token appears in its collection field, and the enclosing item points to one catalogue reference. Two target prefixes were outside the earlier accession lookup. The third token also occurred on a different raw record. Its released subject identifies which strain owns the field.

This brings exact field bindings to **143 of 191** under the same criterion. The 105 originals with a qualifying field DOI stay at 105. The three additional field references provide catalogue URLs. The per-edge reader reopened both the physical eligible September row and the complete direct citation report for each of the 51 originals.

Of 11 MicrobeDecoder assembly originals, ten have a previously verified source record. Five of those ten have a BacDive field explicitly recording the base of an independently paired assembly accession. Each of the five fields cites a single catalogue or project reference with zero same-item DOI or PMID. Their raw accessions omit the version. These five remain outside the 143 exact original-field bindings. Five further source records lack a matching assembly field in the frozen BacDive array. The last original retains its previous unresolved strain identity.

The NCBI text report certifies an identical versioned GenBank/RefSeq pair for one original. Nine separate NCBI Datasets reports name paired accessions with status. These records support namespace pairing. They supply neither a missing raw field version nor an assertion of content identity for the Datasets pairs. Record-wide DOI mentions retain their own provenance. These checks add zero scientific assessments.

## Frozen population by released primary source

Numbers count physical eligible originals. Groups use the literal predicate and object namespace.

| Source (infores) | Predicate → object namespace (originals) | Total |
| --- | --- | ---: |
| assay-metadata | MICRO:0001206 → EC (1) | 1 |
| bacdive | close_match → kgmicrobe.strain (3), has_input → CHEBI (10) | 13 |
| gold | located_in → gold.ecosystem (1) | 1 |
| gtdb | subclass_of → GTDB (1) | 1 |
| gtdb-metatraits | has_phenotype → METPO (1) | 1 |
| lpsn | close_match → doi (2), same_as → lpsn (1) | 3 |
| madin_etal | has_phenotype → METPO (1) | 1 |
| metatraits | METPO:2000012 → CHEBI (1), METPO:2000034 → CHEBI (1), METPO:2000038 → CHEBI (2), METPO:2000102 → METPO (1), has_phenotype → METPO (1), subclass_of → NCBITaxon (1) | 7 |
| microbedecoder | close_match → NCBITaxon (5), gold (3), ncbi.assembly (11), subclass_of → lpsn (3) | 22 |
| rhea | close_match → EC (1) | 1 |

## Private replay

The command reads the deployed [191-original reports](https://github.com/CultureBotAI/EdgeMech/pull/723), the [accession-route report](https://github.com/CultureBotAI/EdgeMech/pull/712), the [native source-record report](https://github.com/CultureBotAI/EdgeMech/pull/720) and the previously frozen raw array. It checks complete bytes of the approved source report and each of the nine private Datasets reports. Keep the operator manifest and individual source files in the private evidence root.

```bash
set -euo pipefail
umask 077
reader=scripts/adhoc/trace_unchecked_authored_fields_20261210.py
common=(--root "$EVIDENCE" --raw "$RAW" --census "$CENSUS" --scope "$SCOPE"
        --assembly-report "$ASSEMBLY_REPORT" --datasets-manifest "$DATASETS_MANIFEST")
python "$reader" "${common[@]}" --phase canary --ordinal "$COLLECTION_ORIGINAL" --out "$OUT/collection-reviewed.json"
python "$reader" "${common[@]}" --phase assembly-canary --ordinal "$REPORT_ORIGINAL" --out "$OUT/assembly-reviewed.json"
python "$reader" "${common[@]}" --phase datasets-canary --ordinal "$DATASETS_ORIGINAL" --out "$OUT/datasets-pinned.json"
python "$reader" "${common[@]}" --phase full --pilot "$OUT/collection-reviewed.json" \
  --assembly-pilot "$OUT/assembly-reviewed.json" --datasets-pilot "$OUT/datasets-pinned.json" --out "$OUT/full-reviewed.json"
```

Each successful command reopens its mode-0600 output. The full command checks the complete pilot receipts and requires the three corresponding full rows to agree. It publishes the twenty source-property groups and each field's evidence level in the private result.
