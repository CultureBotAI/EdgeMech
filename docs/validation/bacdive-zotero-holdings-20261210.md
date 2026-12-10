# M1 Zotero coverage of the frozen BacDive DOI roster

On 10 December 2026, **0 of 84,671 typed BacDive DOI keys matched an active item's DOI field** in the selected M1 Zotero database. The same query first checked the real roster DOI `10.1099/ijsem.0.000893` and returned zero matches. Both outputs were saved privately and reopened. The database's last modification time was 23 July 2026 at 20:23 UTC.

| Run | Keys tested | Matching items | Stored PDF attachment candidates | PDFs opened | Receipt SHA-256 |
|---|---:|---:|---:|---:|---|
| Pilot | 1 | 0 | 0 | 0 | `5717524fe0a7be77283eb83903788e68bc287b0952638b2a6eea4733046844be` |
| Full | 84,671 | 0 | 0 | 0 | `3f05580720f12efc1dbd74ebe3692576fc16fd438940db57b9e3c2c8bac3fe2c` |

The script verifies the compressed roster and its decompressed bytes against the two recorded SHA-256 values. SQLite holds the requested identifiers in memory and opens the existing Zotero database read-only, with an identity and modification check before and after the query. It compares the entire DOI field after removing surrounding common whitespace, lowercasing ASCII letters and recognizing a bare DOI, a DOI resolver URL or a `doi:` label. Trashed items and attachments are excluded. The output contains only matched roster keys and aggregate item and stored-PDF candidate counts. Directory and filename searches for other papers are outside this measurement.

This is a snapshot of one M1 Zotero library. An item catalogued solely by title or PMID, a PDF lacking an item DOI, and holdings in other storage systems remain outside its scope. The separate M1/M5 shared-literature inventory has its own source and cutoff. The assessment census and scientific credit receive no increment.

Use an existing private output directory. Run the pilot and check its receipt before the full query.

```bash
set -eu
umask 077
python scripts/adhoc/check_bacdive_zotero_holdings_20261210.py \
  --phase pilot --roster "$ROSTER" --database "$ZOTERO_DB" --output "$OUT/pilot.json"
jq -e '.phase == "pilot" and .roster_dois_tested == 1 and .physical_pdfs_opened == 0' "$OUT/pilot.json"
python scripts/adhoc/check_bacdive_zotero_holdings_20261210.py \
  --phase full --roster "$ROSTER" --database "$ZOTERO_DB" --output "$OUT/full.json"
shasum -a 256 "$OUT/full.json"
```

The private results include a `physical_pdfs_opened` counter. A future metadata hit would first need a distinct on-disk verification to establish PDF availability. [Frozen DOI roster and source roles](all-bacdive-doi-release-witnesses-20261209.md)
