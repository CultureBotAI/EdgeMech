# PubMed status of 24 BacDive citation identifiers

NCBI lists all 24 PMIDs for which the December 10 PubMed lookup returned no document summary. Each of their DOI strings identifies a registered journal article. Use the DOI for retrieval and preserve the raw PMID with its deletion status. The NCBI file contains identifiers only. It gives no reason for deletion and makes no determination about the paper's publication status. [NCBI documentation for deleted PMIDs](https://www.ncbi.nlm.nih.gov/sites/books/NBK3812/?report=reader)

The check covered all 26 exceptional raw DOI–PMID pairs. The preprint's confirmed PMID 34704101 and the cross-paper PMID 10319519 were both absent from the deletion list. For the latter, the two identifiers appear on the same raw BacDive citation in record 5117, reference 22945. Its 1987 DOI and its 1999 PMID locate separate works. The September release lookup for eligible ordinal 6,867,146 reaches this record in both its subject and publications fields. The 123 internal pointers to reference 22945 belong to the raw record. This check establishes record-level citation provenance and adds zero individual assessments. [1987 DOI](https://doi.org/10.1099/00207713-37-4-465) · [1999 PubMed record](https://pubmed.ncbi.nlm.nih.gov/10319519/) · [Prior provider comparison](https://github.com/CultureBotAI/EdgeMech/pull/695)

The checked NCBI snapshot is 3,025,253 bytes. Its server modification time is December 6, 2026 at 12:00:15 UTC. Its SHA-256 is `9cb70f4379104446b209e0d17ea0a0426bf86c8ab49cc9752c4ab4ca44a20b3f`. The script reads the complete compressed list, checks an exact decimal PMID per line and keeps the acquisition decision from the pinned 26-pair comparison. The live download URL can change over time. Use the hash-matched December 6 bytes to reproduce this result. [NCBI source file](https://ftp.ncbi.nlm.nih.gov/pubmed/deleted.pmids.gz)

```sh
python scripts/adhoc/check_bacdive_deleted_pmids_20261210.py \
  --exceptions "$PRIOR_COMPARISON" --deleted-list "$NCBI_SNAPSHOT" \
  --only-pmid 33107792 --output "$PRIVATE_DIR/one.json"
python scripts/adhoc/check_bacdive_deleted_pmids_20261210.py \
  --exceptions "$PRIOR_COMPARISON" --deleted-list "$NCBI_SNAPSHOT" \
  --output "$PRIVATE_DIR/full.json"
```

The single PMID result was saved and reopened before the full comparison. Its SHA-256 is `734c7563fb8a8eaade5796f7c1117eed2776b5b437d72e7209ddd2be9232eb69`. The full result SHA-256 is `d4cb0dd3582517362d29d3f3f07c10fc9b32133e240446c4c15b969d02d67300`. Pass fresh output paths for a replay.
