# Collection-accession citations for 167 authored September originals

The accepted collection-accession lookup added **zero distinct reference or bibliography DOI keys** to the explicit BacDive lookup for any of these 167 originals. All 43 originals without an explicit BacDive locator also lacked a supported collection accession in their released endpoints. One of the 43 had a strain endpoint outside the accession parser's supported syntax. Other identifiers, taxonomic crosswalks and evidence in source publications are outside this lookup. [Accepted accession lookup](https://github.com/CultureBotAI/EdgeMech/pull/393)

| Explicit BacDive lookup | Originals | Unique accession | Ambiguous accession | No supported accession |
| --- | ---: | ---: | ---: | ---: |
| Raw record present | 124 | 24 | 1 | 99 |
| No explicit locator | 43 | 0 | 0 | 43 |

Each unique route reached a record already identified on that original. Together these 24 routes reached 50 distinct normalized DOI keys in raw references or bibliography, out of 254 in the direct lookup. Eleven of the 50 identify StrainInfo culture deposits. Separately, the `record_doi` field supplied 16 versioned BacDive data-record DOIs. Seven originals had a DOI in the matched collection field's reference (four distinct keys), and five had a PMID there (three distinct IDs).

The ambiguous accession matched two candidate records and contributed zero accepted keys. None of the enrolled originals reached the six externally reviewed acquisition aliases via a unique accession. These results locate citations and contribute zero scientific or production reviews. [Reviewed external aliases](https://github.com/CultureBotAI/EdgeMech/pull/546)

From this checkout, use the frozen census directory, the private evidence root with its original directory layout, and a private output directory. Supply the enrolled canary ordinal from the operator handoff.

```sh
set -eu
reader=scripts/adhoc/replay_authored_accession_citations_20261210.py
python "$reader" --census "$CENSUS" --evidence "$EVIDENCE" \
  --ordinal "$CANARY_ORDINAL" --out "$OUTPUT/canary.json.gz"
shasum -a 256 "$OUTPUT/canary.json.gz"
python "$reader" --census "$CENSUS" --evidence "$EVIDENCE" \
  --verified-pilot "$OUTPUT/canary.json.gz" --out "$OUTPUT/full.json.gz"
```

The direct-lookup index SHA-256 is `3c7c3e95f685f3c17cbbdd5b621541acde324ac23c4a0968abbcd9f0961577cd`. The genuine one-original canary matched one collection field. It reached the same seven record-level keys as the explicit lookup and supplied no DOI or PMID on the field's own reference. Its SHA-256 is `f26009c0a7f8f3ffc6e7beae791a3520f353429199a10ad12ba2175c6fd5aae3`. The complete private result SHA-256 is `7b421fb84bf10cd283924bbe3bb89c7599bde4e9414a0274d9f9484977c573f3`. It retains each release ordinal, occurrence identifier, original row hash, accession candidate status, raw record and field-reference pointers, including the ambiguous route.
