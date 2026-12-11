# September review coverage by released primary source

Of 16,044,752 eligible September originals, 202 have documented authored reviews and 488 have historical individual reviews. One original occurs in both groups. Public metadata identifies four additional LPSN originals as completed. Altogether, 693 distinct original rows have at least one of these records. M5's live queues and newer completions can contain further originals.

| Released primary source | Eligible originals | Documented authored | Historical | Additional reported completions | Outside these inventories |
|---|---:|---:|---:|---:|---:|
| assay-metadata | 563 | 1 | 3 | 0 | 559 |
| bacdive | 4518786 | 160 | 78 | 0 | 4518549 |
| bactotraits | 87856 | 2 | 13 | 0 | 87841 |
| bergey-manual | 15013 | 0 | 4 | 0 | 15009 |
| faprotax | 53171 | 0 | 2 | 0 | 53169 |
| gold | 705750 | 1 | 3 | 0 | 705746 |
| gtdb | 1471034 | 1 | 49 | 0 | 1470984 |
| gtdb-metatraits | 3417267 | 1 | 115 | 0 | 3417151 |
| lpsn | 290999 | 3 | 3 | 4 | 290989 |
| madin_etal | 182406 | 1 | 67 | 0 | 182338 |
| mediadive | 57286 | 0 | 2 | 0 | 57284 |
| metatraits | 4365897 | 8 | 106 | 0 | 4365783 |
| metpo | 1575 | 0 | 0 | 0 | 1575 |
| microbedecoder | 441228 | 22 | 4 | 0 | 441202 |
| microbedecoder-literature | 463 | 0 | 10 | 0 | 453 |
| prego | 237745 | 1 | 24 | 0 | 237720 |
| rhea | 196437 | 1 | 3 | 0 | 196433 |
| vpi-anaerobe-manual | 1276 | 0 | 2 | 0 | 1274 |

The only authored/historical overlap is in BacDive. PREGO now has one documented authored original. Bergey Manual, FAPROTAX, MediaDive, MicrobeDecoder Literature and VPI Manual have historical originals only at this cutoff. METPO has 1,575 eligible medium-typing assertions under the frozen scope. The original coordinator maintains the separate check for frozen assignments and live ownership before scheduling.

Each count uses the released `primary_knowledge_source`. A BacDive citation on an edge released by another source retains its role as citation evidence. An occurrence’s identity includes its original position, so repeated assertions can occupy distinct rows.

The reader checks the release manifest and physical edge member, then compares each enrolled original to the authenticated census shard and selected eligibility bitmap. The pilot exercises the overlap between historical and authored review. The full run reopens the saved pilot, reproduces its row and emits source totals. The private outputs include original identities. This calculation adds no assessments, calibration or production credit.

```sh
python scripts/adhoc/review_coverage_by_source_20261211.py \
  --root "$EVIDENCE" --release "$RELEASE" --census "$CENSUS" \
  --pilot --out "$OUTPUT/pilot.json"
python scripts/adhoc/review_coverage_by_source_20261211.py \
  --root "$EVIDENCE" --release "$RELEASE" --census "$CENSUS" \
  --verified-pilot "$OUTPUT/pilot.json" --out "$OUTPUT/full.json"
```

The pilot file has SHA-256 `5358f11073c41e0d163956382b442907e6b221545263883b22798002f2be6b5a`. The full report has SHA-256 `858c7ca60e61d4110b4c8c58a138079d404492ccfb6f5b975c68f8edb8396323`.
