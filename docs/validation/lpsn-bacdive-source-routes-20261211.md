# BacDive citation routes for September LPSN publication edges

Of 95,530 eligible LPSN taxon-to-publication originals, 39,871 have a publication identifier that resolves to a literal BacDive DOI key through one of the two measured routes. The matches cover 13,684 distinct DOI keys. LPSN supplied each released assertion. The BacDive index supplies a way to identify cited literature for subsequent review.

| September publication endpoint | Eligible originals | With a measured route | Without that route |
|---|---:|---:|---:|
| DOI matched to the literal BacDive key | 65,642 | 19,954 | 45,688 |
| PMID matched through the paired MED entries in the frozen BacDive index | 29,888 | 19,917 | 9,971 |

The private lookup retains the physical ordinal, occurrence ID and row digest, taxon, publication endpoint and all matched literal DOI keys. Raw citation-role counts describe the BacDive index as a whole for that DOI. A match to the article does not establish support for the taxon–article predicate. The PMID route uses the index’s matched MED group and retains its pair-evidence status. Exception records, work-identifier corrections and guessed replacements do not supply PMID matches in this calculation. No matching original produced two different DOI keys.

Select the PMID pilot from the private operator handoff. Inspect the saved row against its independent bibliographic record before running the full lookup. The full run reopens the pilot and verifies its correspondence to the same physical original.

```sh
python scripts/adhoc/lpsn_bacdive_source_routes_20261211.py \
  --root "$EVIDENCE" --pilot-ordinal "$PILOT_ORDINAL" --out "$OUTPUT/pilot.json.gz"
python scripts/adhoc/lpsn_bacdive_source_routes_20261211.py \
  --root "$EVIDENCE" --pilot-ordinal "$PILOT_ORDINAL" --verified-pilot "$OUTPUT/pilot.json.gz" --out "$OUTPUT/full.json.gz"
```

The pilot SHA-256 is `3368056bd89713a3fe26c9271baac36b824c1c9ecde425c0b83818b6570882a1`. The full result is `80a956d92bdae8aece57ee6af3374b2684cff0013cc8d2a23e558525af0f59ee`. This lookup adds citation metadata and zero assessments.
