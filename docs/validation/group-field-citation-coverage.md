# BacDive field citations and article availability by source and predicate

The 1,116-original review census includes 1,027 documented non-subclass originals and 555 authored reviews. The September release contains 14,036,783 eligible non-subclass originals in 219 source–predicate groups. At least one original has an authored review in 158 groups.

The physical citation index and the four temperature-category source comparisons identify 281,097 distinct originals with a qualifying source citation. These originals span 58 groups, 3,387 literal DOI keys and 3,386 indexed works after documented aliases are reconciled. Within this frozen population every qualifying original has one qualifying DOI. An inherited reference on a BacDive General keyword identifies its source. Establishing experimental support for the particular strain or condition requires separate evidence.

| Physical originals with a qualifying citation | Count |
|---|---:|
| Cited work had a verified PDF or full text on either host | 76,085 |
| Cited work had a verified PDF or full text on M5 | 62,097 |
| Cited work had a verified body on M5 after excluding the Barberán compilation | 2,230 |
| Of those 2,230, outside the combined documented cohort | 2,123 |
| Of those 2,230, outside the public M5 documented cohort | 2,142 |

The 2,123 outside the combined cohort span 34 groups and 22 indexed works. Each of those groups already has at least one authored review. The holdings observations finished at 21:28:50 UTC on December 13 for M1 and 06:09:23 UTC on December 12 for M5. They count verified payloads. Personal reading has its own evidence trail.

## Reproduction

Run `scripts/adhoc/report_group_field_citations.py` with the evidence directory, frozen release and a fresh output directory. First select the indexed DOI `10.1099/ijsem.0.003528` with `--work`. That pilot recovers 38 physical originals in ten groups, including the qualifying temperature keyword on original 5954681. Omit `--work` for the full report. Each run verifies the full release digest and reconciles the selected per-key counts across the eligible, combined, public M5 and registered M5 populations.

```sh
python scripts/adhoc/report_group_field_citations.py --evidence "$EVIDENCE" --release "$RELEASE" --work 10.1099/ijsem.0.003528 --out "$RESULT/pilot"
python scripts/adhoc/report_group_field_citations.py --evidence "$EVIDENCE" --release "$RELEASE" --out "$RESULT/full"
```

| File | Unit and scope |
|---|---|
| `physical-citations.tsv.gz` | One physical original with its occurrence ID, release-row digest, literal DOI, indexed work, host body flags and temperature-keyword flag. |
| `group-work.tsv` | One source–predicate–indexed-work combination with a qualifying citation. The full report contains 30,664 combinations. |
| `groups.tsv` | All 219 source–predicate groups, including those with zero qualifying citations. Census columns always cover the full dated group, including in a one-work pilot. |
| `cutoff.json` | Work selection, census size, host observation dates and report totals. |

In the physical file, `ordinal_status` encodes eligibility (1), non-subclass membership (2), combined documented and authored membership (4 and 8), public M5 membership (16 and 32), and registered M5 membership (64 and 128). The two outside-cohort counts use documented membership. The CLI verifies the source and holdings files against the digests in the script, including the physical index and the publisher-inclusive 85,186-key control table.
