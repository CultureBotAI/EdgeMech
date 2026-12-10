# Citation sources for the opposing-well review queue

Only **2 of 3,206** dictionary panels in the September cohort cite a reference with a DOI. One also gives a PMID in that same reference. The other **3,204** panels cite a URL alone. Every panel reference resolves to exactly one raw reference item in its own record. Both well fields inherit that panel source. These are the references to examine first when reviewing the original observations. [Cohort and eligibility](https://github.com/CultureBotAI/EdgeMech/blob/cbad43d96a38c4dc77da0d7c37fa2506132e0dae/docs/validation/bacdive-api-zym-opposing-wells-20261210.md)

| Frozen raw DOI role | Mentions | Distinct normalized keys | Records |
| --- | ---: | ---: | ---: |
| Reference item | 7,790 | 2,806 | 3,157 |
| External literature item | 6,193 | 5,707 | 1,084 |
| Record version | 3,206 | 3,206 | 3,206 |
| All roles, deduplicated within each column | 17,189 | 11,639 | 3,206 |

Across the reference and external-literature fields together, 3,157 records have 13,983 mentions of 8,433 distinct keys. The remaining 49 have only a record-version DOI. Other references and external-literature entries provide record-level leads. Their DOI strings can identify datasets as well as papers. The queue preserves raw item ownership, DOI spans and same-item PMIDs. A reviewer still needs to establish the source and meaning of each molecular assertion and check any cited evidence at that scope. [Data-resource distinction](https://github.com/CultureBotAI/EdgeMech/pull/432) · [Same-item PMID rule](https://github.com/CultureBotAI/EdgeMech/pull/522)

The private queue retains all 12,824 eligible molecular assertions and 6,412 corresponding signed-well occurrences. Every occurrence carries its September data ordinal, full-row SHA-256 and maintained occurrence ID. References resolve independently per raw record. The measured roster contains 19,236 distinct ordinals and occurrence IDs. It adds zero scientific reviews.

## Reproduction and lookup

Use the EdgeMech Python environment, the raw JSON and eligible release inputs named in the cohort proof, and the frozen #308 SQLite catalogue. Set `PILOT` to the ID in the private manifest. Use a fresh private output directory. Each invocation verifies the raw JSON and entire release member, the eligibility bitmap and its partitions, and the catalogue bytes it queries.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
queue() {
  "$EDGE_PYTHON" scripts/adhoc/queue_opposing_well_citations_20261210.py \
    --raw "$RAW" --catalog "$CATALOG" --edges "$EDGES" --scope "$SCOPE" "$@"
}
queue --strain "$PILOT" --out "$OUT/canary.json.gz"
printf '%s  %s\n' 5ccdc553ff0d1171b601388e312bccd9ed2b369e0b635e3f8a4906e813ac96e3 "$OUT/canary.json.gz" | shasum -a 256 -c -
gzip -dc "$OUT/canary.json.gz" | jq -e '.summary.molecular_occurrences == 4 and .summary.well_occurrences == 2 and .summary.all_role_mentions == 9'
queue --out "$OUT/full.json.gz"
printf '%s  %s\n' bee110a5cddcb403d0d5e32d00978807093c4fcaed04a604eb929b9e0b171411 "$OUT/full.json.gz" | shasum -a 256 -c -
gzip -dc "$OUT/full.json.gz" | jq -e --argjson ordinal "$ORDINAL" '.records[] | select(any(.occurrences[]; .ordinal == $ordinal))'
```

The full file contains 2,219,113 compressed bytes. Its decoded JSON has SHA-256 `dc672221776d6360ead6ae4f376e47555e7dced019b425a6f79892c2bf99ce30`. Each panel reference lists its original item and its `doi_mentions` indexes into the same record’s complete DOI array. An empty list leaves any URL or PMID on that source visible. The output contains private strain and citation details.
