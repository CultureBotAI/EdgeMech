# September BacDive citation provenance for METPO:2000303

The single-predicate lookup covers 841,227 eligible original release rows from 26,433 raw records. Each original matched exactly one finalized producer row. The maintained reconstruction identifies raw source candidates whose historical output is consistent with that row. The release did not preserve which individual write survived when several sources yielded the same edge.

| Raw fields that could supply this original | Originals | At least one candidate DOI | At least one candidate PMID |
| --- | ---: | ---: | ---: |
| One explicit entry | 86,670 | 18,849 | 13,941 |
| One panel cell | 555,022 | 1,186 | 192 |
| Multiple explicit entries | 2,761 | 677 | 612 |
| Multiple panel cells | 33,866 | 24 | 3 |
| Both explicit entries and panel cells | 162,908 | 1,370 | 1,019 |
| **Total** | **841,227** | **22,106** | **15,767** |

Exactly one reconstructed candidate supplies a DOI for 20,035 originals, covering 2,570 distinct normalized DOI keys. Across all alternatives, 22,106 originals have a candidate DOI, covering 2,633 keys. Every original has at least one candidate with a resolved same-record reference item. All raw reference tokens on these candidates resolve uniquely. Many resolved reference items lack a typed publication identifier.

Of 2,071 multi-candidate originals with a DOI somewhere among the alternatives, 50 have a DOI common to every candidate and 2,021 have no common DOI. The lookup retains the individual assignments.

The same-record bibliography has a DOI for 235,270 originals. Some record-level reference item has a DOI for 832,180. All 841,227 have a record-version DOI. The private lookup preserves these citation roles and every alternative field. It records source fields by numeric coordinates within each authenticated raw record. No generating parent is imputed for the 199,535 originals with several candidates. Source access, scientific assessments and review counts are outside this lookup.

## Reproduction

Run `scripts/adhoc/bacdive_activity_field_citations_20261211.py` with `--root` set to the frozen evidence directory, `--kg` to the retained KG-Microbe checkout and `--out` to an existing private directory. Inspect the actual saved pilot for original 4842406. The canary matches its physical release and producer rows and resolves one source parent with zero typed DOI or PMID. Repeat with `--full`. The helper reopens the private pilot, verifies its pinned content, reproduces it before expansion and compares it with the same original in the complete output.

The historical September producer source, mapping loader, before/after raw selector snapshots, literal DOI catalogue, raw BacDive array, physical graph inputs and eligibility partitions are hash-verified. The reader checks the actual published relation when selecting the two documented producer paths. Original rows carry member-derived occurrence identities, row digests and exact matching producer ordinals. Every candidate has a source class, field position, raw-reference resolution path and separately attributed DOI/PMID. The private item table preserves literal and normalized DOI/PMID spellings.

Next run `scripts/adhoc/verify_activity_field_sources_20261211.py` with the same `--root` and `--out`, inspect the one-original verification, then repeat with `--full`. It regroups all source positions and reconstructs identifiers from the cited items. It checks every one of the 9,618 earlier enrolled predicate originals against its physical-row digest, panel-reference item and DOI set.

| Private product | SHA-256 |
| --- | --- |
| One original | `db4ac697557e96fea40db8e61b1854523622a476591a6e38ed2ffc58da39de50` |
| 841,227-original lookup, 118,766,240 compressed bytes | `b585dff865c1aedda2f8e872ed2560d3391dc0a3b66fb577ad6fe9882b5f5c20` |
| Summary | `5835bc9d1430e54f41b6df67501266535f869392a6a06df6aadbf280943687d6` |
| Source-class and prior-cohort verification | `7d039f023f42f8d13cbc7d87f10a7abaa6698f8a9647be43d01551f022a12dd5` |
