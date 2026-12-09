# Compound strain designations in the September release

The 56,370 eligible occurrences in the unsupported-only accession inventory contain 502 with newly resolved BacDive bibliography. On 251, the explicit BacDive route already supplied a record bibliography. The other 251 add citation leads to the union reported in [#388](https://github.com/CultureBotAI/EdgeMech/pull/388), taking that union from 4,557,360 to 4,557,611 of 16,044,752 eligible occurrences. None of these 56,370 rows had a DOI or PMID in a graph citation field. [Source inventory #395](https://github.com/CultureBotAI/EdgeMech/pull/395) and [graph citation baseline #335](https://github.com/CultureBotAI/EdgeMech/pull/335).

| Source scope | Original occurrences | Distinct identifiers |
| --- | ---: | ---: |
| Retained record reference or literature DOI | 502 | 960 DOIs |
| Reference attached to the collection field, with literal DOI | 12 | 4 DOIs |
| Reference attached to the collection field, with PMID | 8 | 2 PMIDs |
| Collection field with either publication identifier | 12 | |
| Compound route adds bibliography beyond both prior routes | 251 | |

The 251 distinct designations select 232 raw records in 17 registered collection namespaces. Their 213 distinct reference DOIs and 751 distinct literature-field DOIs overlap on four keys. The output also keeps the 232 BacDive record DOIs in a separate role. All eight occurrences with field PMIDs also have a field DOI. The graph's explicit BacDive locator occurred on 23,464 of the input rows, of which 23,322 had an explicit-record bibliography. The remaining 55,868 occurrences yielded no new route under this rule.

## What qualifies

The literal consists of one registered culture-collection prefix, one ASCII space, a positive integer, one hyphen and a numeric suffix. Suffix digits, including leading zeros, must match exactly. The release endpoint must encode this spelling, and its historical BacDive producer node and merged release node must each uniquely carry the same full label and OrganismTaxon category. The producer must have an explicit BacDive-to-designation closeMatch edge. All such links must identify the same raw strain and use the expected relation, direction and knowledge source.

The complete retained download must have precisely one record and one original collection-field spelling under the producer's collision rules. The private results retain each matching field, token offset, owner reference and record-level DOI role. Field publications require an unambiguous source reference on the collection field. A registered prefix identifies the collection namespace. Individual designation or deposit status needs collection-specific evidence.

The pilot used original release ordinal 3,001,385. The NITE catalogue lists IFO 3283-01 as the alternate number of NBRC 105184. BacDive record 140649 lists the exact alternate number and its collection field points to reference 43358, DOI 10.1093/nar/gkp612 and PMID 19638423. Two additional paper DOIs occur elsewhere in the record. They remain record-level candidates. A second implementation checked the original release row and node, producer closeMatch row and node, and the normalized DOI against the complete hash-verified raw download before the full run. After issue [#397](https://github.com/CultureBotAI/EdgeMech/issues/397), the checker also authenticates the complete saved control, every input binding and its derived occurrence ID. [NITE collection record](https://www.nite.go.jp/nbrc/catalogue/NBRCCatalogueDetailServlet?CAT=00105184&ID=NBRC).

The historical producer and merged release have authenticated byte identities. The September finalizer does not pin the generating BacDive download. The current [NCBI BioCollections registry](https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/Ccode_dump.txt) validates present registry namespaces. Individual claims, papers and model choices still require review. Calibration, scientific review and production counts increase by zero.

## Replay inputs and outputs

Use `project_biocollections_namespaces_20261209.py` to project the unique collection prefixes from the December 9 registry snapshot, SHA-256 `0918993581c8d4b354915484092883ea68faeb7c09799adb2b37bc067d2c246b`. The private contact-free projection is `328ffe09bd7101db34ffdc841161fe310e68bf1c530b7045589f40e85a1f50b2`.

Run `compound_accession_citation_routes_20261209.py --phase canary` using the paths specified by its CLI. Reopen the output with `verify_compound_designation_pilot_20261209.py` and the historical KG checkout. The full phase uses the same executable and input paths. Each original occurrence contains its ordinal, occurrence ID, release row hash, endpoint roles, accepted source pointers and baseline coverage. Each keyed source contains the graph provenance, typed publication keys and the raw origin of those keys. Access the per-occurrence DOI set by resolving its `source_linked` keys in `linked_or_held_sources`.

| Private product | SHA-256 |
| --- | --- |
| Pilot | `1b87aa6f921ac283c4c4e283c53200f960ef04c91d91596ea846141f5f40d247` |
| Pilot readback | `69331236ebbdeb66f59c7641f66bb683688ab740f952b1cbc941c19e97f679f9` |
| Full occurrence and source index | `bb4ca4ad1b5bbf3d035530867250a51ddb5ed8039f7424dd17ea558ca54fd459` |
