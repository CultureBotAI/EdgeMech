# Unresolved BacDive bibliography and September review coverage

Use `scripts/adhoc/unresolved_pmid_review_reach.py` with the full September physical citation lookup and its SHA-256. Supply the frozen September `full-v3.json.gz` same-item DOI/PMID archive. The reader writes a tab-separated table to stdout. `--pmid 9345789` runs one work through the same query.

```sh
python scripts/adhoc/unresolved_pmid_review_reach.py citations.duckdb \
  --database-sha256 "$lookup_sha256" --same-item full-v3.json.gz > by-pmid.tsv
```

Each row represents one PMID that appears on a native item with an unresolved work DOI. Items are counted by native data line and records by BacDive ID. For each PMID, the reader deduplicates eligible physical originals before counting documented and authored reviews. One original can occur on several PMID rows. The first eligible original outside the dated census is a witness to the count. Live scheduling requires a separate status check.

The last two columns identify other positions with the same PMID. One checks effective DOI assignments on other PMID-only or title-based items. The other checks the frozen raw-source DOI/PMID archive and preserves examples of DOI and PMID pointers on the same native item. Both are comparison evidence. A DOI can be assigned to the target only after its article identity has been established.

At the 1,120-original cutoff, 1,166 unresolved positions cover 960 PMIDs and 63,235 distinct eligible originals. The table has 239,909 original–PMID pairs. Of these, 120 reach a documented original and 239,789 reach originals outside the documented census. The underlying items include 105 PMIDs on records with a documented original and 20 on records with an authored review. All 960 had empty DOI comparisons on the other same-PMID positions checked. The full report preserves these unresolved identities for further source work.
