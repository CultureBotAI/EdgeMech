# Article holdings for BacDive deposit, Gram, shape and motility citations

This December 10, 2026 snapshot joins the immediate field references of 197,608 eligible September release edges to the files verified in the two local literature libraries. The M1 measurement finished at 23:01 UTC and the M5 measurement at 23:40 UTC. A body means a verified nonempty PDF or full-text object under the cited DOI.

| Eligible original edges | Originals | With a direct DOI | At least one cited body on M1 | At least one on M5 |
|---|---:|---:|---:|---:|
| Collection deposits | 151,995 | 16,550 | 12,279 | 2,445 |
| Gram, cell shape and motility | 45,613 | 21,187 | 11,331 | 11,292 |
| All four families | 197,608 | 37,737 | 23,610 | 13,737 |

The 37,737 originals with at least one literal field DOI form 37,897 distinct original–DOI pairs across 3,286 DOI keys. Of these originals, 23,471 had a body on M1 for **every literal DOI on the field** and 13,591 did on M5. A field can also cite items without a DOI. Those references require separate evidence. Downloaded articles may describe databases, methods or compilations. Collection identity and the extent of a reviewer's reading require case-specific checks.

The difference between the host counts for deposits is 9,834 originals. A single LPSN database paper accounts for 9,821 of them. In the full four-family population, the Barberán compilation was the only cited body available on M1 for 13,541 originals and on M5 for 13,548. These measurements can direct existing readers to shared publications without crediting the same reading as thousands of completed reviews.

## Reproduce

Use the pinned field table, full two-host measurement, literal DOI roster and previous three-family report under the private evidence root. Select one previously verified deposit whose field DOI has a body on both hosts. Use a private output directory.

```sh
python scripts/adhoc/four_family_direct_body_access_20261211.py \
  --root "$EVIDENCE_ROOT" --pilot-ordinal "$PILOT_ORDINAL" --out "$OUT/pilot.json.gz"
gzip -dc "$OUT/pilot.json.gz" | jq '.all_literal_field_dois_have_body'
python scripts/adhoc/four_family_direct_body_access_20261211.py \
  --root "$EVIDENCE_ROOT" --pilot-ordinal "$PILOT_ORDINAL" --out "$OUT/full.json.gz" \
  --verified-pilot "$OUT/pilot.json.gz"
```

The full run rechecks the persisted pilot, compares each of the three earlier families against the previous report and verifies that the pilot's release identity, source keys and host records recur in the population. The private output retains per-original DOI bindings and the catalog and payload hashes for positive body records. Each host count counts an eligible original once, including when two catalog entries point to the same payload.
