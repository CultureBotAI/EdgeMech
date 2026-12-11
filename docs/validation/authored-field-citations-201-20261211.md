# Field-linked publications for 201 September originals

The 201-original enrollment contains 152 originals with a checked BacDive observation field. For 114 originals the exact field owner leads to a publication DOI. The 115 field bindings identify 33 distinct papers. Another 38 have an identified field without a qualifying publication DOI. For the remaining 49 the comparison has no exact BacDive field. Each of the 191 predecessor rows retains its earlier result and subsequent field check.

| 23:00 UTC holdings on 10 December | Distinct field papers with a verified PDF or full text | Originals with a cited body |
| --- | ---: | ---: |
| M1 | 33 | 114 |
| M5 | 23 | 100 |
| Either host | 33 | 114 |

Nine newly enrolled cell-shape originals each point through their morphology field to BacDive reference 68191 and the Wei–Gu DOI. Its reference object has no PMID. Eight of the nine records separately list PMID 31339481 in the bibliography, and all nine contain a database paper reference and a record-version DOI. The tenth original, 295154, has a species-level MetaTraits urea summary and an empty producer publication cell. Its methods DOI and two separately located literature leads retain their own roles. These results describe holdings and citation provenance. Historical generating-run access and additional scientific review credit were outside the comparison.

## Reproduction

Run the reader locally with the September census directory, the original BacDive JSON array and the evidence root containing the 201-entry index. It verifies input bytes, selects physical release occurrences, and checks the observation's own parent in the raw array and SQLite catalogue. The second command requires the first command's private, regular output. The stored availability records come from the fixed 23:00 measurement.

```bash
python scripts/adhoc/extend_authored_field_worklist_201_20261211.py \
  --root "$evidence" --census "$census" --raw "$bacdive" --out "$out/pilot.json"
python scripts/adhoc/extend_authored_field_worklist_201_20261211.py \
  --root "$evidence" --census "$census" --raw "$bacdive" \
  --verified-pilot "$out/pilot.json" --out "$out/final.json"
```

| Private product | SHA-256 |
| --- | --- |
| Original 5924051 | `0847ca5f60a6e02eb41dffa49b53b3259d15d21cb0f16dac4b8f9282df002621` |
| All 201 | `9776ef2e3408f81f80289a1360bf92fe4f97a611e8b0e587d7036b26ce391bcf` |
