# BacDive references already available to M1 and M5

At 18:10 UTC on December 9, the two local research libraries held verified publication bytes for **20 of the 84,671 distinct DOI keys** in the frozen BacDive reference and bibliography fields. M1 had 14 keys and M5 had 11, with five in common. Fourteen keys had a PDF or full-text object on at least one Mac. The DOI match identifies material a reviewer can open locally. The reviewer still needs to establish article identity, organism, passage and support for each original assertion.

One database article accounts for 98,398 of the 98,445 matching raw DOI mentions. All 98,398 distinct raw strain records reached in this comparison cited that article. The remaining 19 keys account for **47 mentions across 37 strain records**, each with a verified eligible release occurrence that refers to the record. Of those 19 keys, eight already had a PDF or full-text object on M5. A record-level occurrence provides a lookup into the graph. It can concern a different property from the one discussed in the paper. [LPSN database article](https://doi.org/10.1099/ijsem.0.004332) · [Original record and release witness definition](all-bacdive-doi-release-witnesses-20261209.md)

The single-DOI check found a 1,015,296-byte PDF on M1 and a 1,405-byte abstract on M5 for the same original study. Both machines reopened their local objects and verified their content addresses. BacDive record 103 contains the DOI twice, in its external bibliography and reference entry. Both mentions resolve to the same record-level witness at original ordinal 3,065,806. The previously reviewed cell-shape edge for this record has a different ordinal. [Original study](https://doi.org/10.1099/00207713-45-2-297)

## Reproduce the lookup

On each Mac, run the following read-only catalog check against the original compressed typed roster from the release witness export. Verify one stored object before removing `--only-doi` to measure the full roster. Write each output to a private file on a host with available space. The command emits selected identifiers, hashes and sizes. It reads matching local objects without invoking a network lookup.

```sh
python3 scripts/adhoc/find_cached_bacdive_publications_20261209.py \
  --roster "$TYPED_ROSTER_GZ" --only-doi 10.1099/00207713-45-2-297
```

To combine matching measurements, pass the two saved JSON files and the full original mention table to the second command. Run it first on the one-DOI reports and then on the full reports. The private output lists the available versions on each machine and retains exact JSON pointers, token offsets, original occurrence IDs and row hashes for the 47 mentions outside the database article. The database article’s 98,398 pointers remain available in the original table by filtering `normalized_doi`.

```sh
python3 scripts/adhoc/bind_cached_bacdive_publications_20261209.py \
  --m1 "$M1_MEASUREMENT" --m5 "$M5_MEASUREMENT" --mentions "$FULL_MENTIONS_PARQUET" \
  --m1-sha256 "$RECORDED_M1_SHA256" --m5-sha256 "$RECORDED_M5_SHA256"
```

This measurement covers content-addressed objects registered with a matching DOI in the installed library. Records with several different DOI aliases need separate identity review. Private staging files, PMID-only entries, other catalogs and newly available sources can yield additional papers. Each host measurement has its own timestamps. Publication to Drive and actual inspection of a passage require separate evidence. These lookups add zero individual, calibration or production reviews.

The recorded M1 measurement SHA-256 is `b8b1b4d5e5e89bb121d1a6fa979ab0b3cb84405cc36598009032daa67bedd479`. The M5 value is `1f6bba7b07b427d884e7cd9d98d182e7e8fbe6faa61ea0442e54e48eed816614`. Supply the independently retained digests for the corresponding single-DOI or full run. The combined full readback is `effb90ca09b9af2c9186da6d5e94da53de04f4729c62ad83e12d072b1567919e`. The verified source mention table is `c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa`.
