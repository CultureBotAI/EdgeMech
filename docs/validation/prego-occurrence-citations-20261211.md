# Look up the publications for one PREGO edge

Use the September release ordinal to recover an edge’s physical identity, published fields, source and producer line hashes, ordered native PMIDs, and the saved evidence for each PMID. The lookup preserves repeated PMID mentions. Each article lists any BacDive DOI–PMID pairing separately from identifiers supplied by Europe PMC or the literature catalog.

Run the following from the repository root with a selected release ordinal, the local source file to check, and an existing private output directory. The input root must contain the pinned #786 lineage, #823 citation report and #837 MED abstract report in their original relative locations.

```sh
.venv/bin/python scripts/adhoc/prego_occurrence_citations_20261211.py \
  --root "$evidence_root" --ordinal "$release_ordinal" --source "$article_file" \
  --out "$private_output/pilot.json"
```

Omit `--source` for a metadata lookup. Supply it for each local file to verify. The check matches the file digest and the article’s PMID in the JATS front matter or MED response. Where the historical record measured the abstract, it also reproduces that fingerprint. Some earlier CORE sources have only a content hash in these reports. Their local filenames must be supplied by the holder. The output includes the identities verified on the machine that ran the command.

On M1, the pilot reopened an article XML file and verified the enrolled abstract. Its private case report SHA-256 is `f20ba5241dc76882410f21f67d05bbe50c38e9fbc527824d9b5ae8c449822ff5`. Additional local checks verified a second complete XML object and a MED CORE response.

To audit the enrollment, rerun the same command with the same ordinal and source, add `--audit-with-pilot "$private_output/pilot.json"`, and set `--out "$private_output/all.json"`. The audit reopens the exact private pilot, then resolves the citation metadata for every enrolled edge. All **5,360** release identities and their ordered citation lists matched across the three reports, comprising **5,627** mentions of **1,999** distinct native PMIDs. The private aggregate SHA-256 is `a417e286422a8f7a63bd991ba3cea42444d7bd7c1a7b707f1d66f13acbb57318`. Scientific assessments and article reading depth are recorded separately by the review owner.
