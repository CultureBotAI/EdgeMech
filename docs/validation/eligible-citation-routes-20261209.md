# Citation leads for the September EdgeMech release

Of the 16,044,752 eligible edge occurrences, 4,366,626 have a DOI or PMID in a graph citation field, a bibliography DOI in an explicitly linked BacDive strain record, or both. These routes tell reviewers where to look for a paper. Assigning scientific credit still requires checking whether a passage supports the specific claim.

| Citation leads on an eligible occurrence | Occurrences |
| --- | ---: |
| Graph DOI or PMID only | 20,558 |
| BacDive strain bibliography only | 4,147,574 |
| Both | 198,494 |
| Neither measured route | 11,678,126 |
| **Total eligible** | **16,044,752** |

The unit is one original row of the September 29, 2026 merged release. The scope excludes 1,592,683 rows matching subject, predicate, object and primary source in the admitted ontology inputs. The graph route checks four fields: `publications`, `source_citation`, `prego_evidence` and `prego_evidence_url`. The BacDive route follows an explicit release-row strain locator to a reference or bibliography DOI. Collection accessions form an additional route. The KACC 16954 pilot recovered a field-specific paper through that route for an occurrence classified under neither measured route. [BacDive intersection](bacdive-eligible-intersection-20261209.md) · [Accession pilot](https://github.com/CultureBotAI/EdgeMech/pull/329)

## Graph citation fields

| Primary knowledge source | Eligible occurrences | With DOI | With PMID |
| --- | ---: | ---: | ---: |
| BacDive | 4,518,786 | 198,494 | 0 |
| Bergey’s Manual | 15,013 | 15,013 | 0 |
| MicrobeDecoder literature | 463 | 185 | 0 |
| PREGO | 237,745 | 0 | 5,360 |
| All remaining sources | 11,272,745 | 0 | 0 |
| **Total** | **16,044,752** | **213,692** | **5,360** |

The eligible graph rows contain 5,146 distinct candidate DOI strings and 1,999 distinct candidate PMIDs. No eligible row had both identifier types in its graph citation fields. Another 4,400,878 eligible rows have citation-field text without a recognized DOI or PMID, and 11,424,822 have empty citation fields. A recognized identifier can refer to a dataset. A BacDive bibliography can include a paper about another property of the strain.

Two large sources require a different route to evidence. All 4,365,897 MetaTraits and 3,417,267 GTDB-MetaTraits occurrences fall outside both measured routes. For these, trace the producer’s source field and look for a paper matched to the organism and assertion. Preserve counts and source denominators when assessing a percentage.

## Reproduction

The writer rehashes the original TSV member, checks its manifest and applies the frozen eligibility bitmap. The independent checker verifies the source bytes and occurrence IDs in the archived census shards, joins locator IDs to the SQLite catalog, and uses a separate citation parser. The outputs agree for each of 31 primary sources. Both programs ran on a single 20,000-row partition before the full run. On partition 153, 391 rows had both leads, 18,836 had only the strain bibliography and 773 had neither. [Writer](../../scripts/adhoc/profile_eligible_citation_routes_20261209.py) · [Independent checker](../../scripts/adhoc/verify_eligible_citation_routes_20261209.py) · [Full aggregate by source](eligible-citation-routes-full-20261209.json)

| Material | SHA-256 |
| --- | --- |
| Partition 153 writer output | `57f16f96139a77e9302eef14a8cdd8627d5501f68d68b96ef8b2b785b0f4f590` |
| Partition 153 independent output | `2c79d92c4f5086eae3338d0078a7e529b450f287b6b8cd671482e2e16142148d` |
| Full writer output | `e428ec077cac259f12b711ae3b0db398b4476c4fb0b16cd441a4ddfb631c53dc` |
| Full independent output | `3d2120e73a09d87c69372d1eaa01a4f28ef05ad4c66c5f0b22e3e1593278c646` |
