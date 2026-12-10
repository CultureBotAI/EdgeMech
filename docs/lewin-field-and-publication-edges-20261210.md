# One BacDive reference on 19 September edges

Lewin’s 1969 paper *A Classification of Flexibacteria* has PMID 5360476 and DOI 10.1099/00221287-58-2-189. Of the 3,300 field-linked article DOI keys with a verified MED identity in the earlier audit, this was the only one for which the retrieved MED entry lacked abstract text. The journal displays a summary of the classification. The reader verified the DOI, author, title and pages 189–206 independently against the Crossref record. These are two distinct observations about access to the same article. [Journal summary](https://www.microbiologyresearch.org/content/journal/micro/10.1099/00221287-58-2-189) · [Field DOI audit](https://github.com/CultureBotAI/EdgeMech/pull/799)

**Five BacDive edges** have this DOI in the publications field. In the frozen record for *Cellulophaga lytica* LIM-21, BacDive 5499, numbered reference 43379 is the parent of five positive assimilation observations. The physical September release and the BacDive producer contain each of the five. The predicate label is *assimilates*.

| September original | Substance | Raw utilization item |
|---:|---|---:|
| 6,916,286 | Agar | 0 |
| 6,916,392 | Starch | 32 |
| 6,916,420 | Carboxymethylcellulose | 4 |
| 6,916,438 | Gelatin | 20 |
| 6,916,447 | Alginate | 3 |

The later genome paper identifies LIM-21 as the type strain and reports degradation of four of the substances, citing Lewin and a subsequent manual. For carboxymethylcellulose it reports conflicting hydrolysis results and identifies the publications on each side. Demonstrating substrate breakdown does not establish assimilation by the strain. The public 1969 journal summary describes the classification and gives no outcome for these five substrate tests. [Type-strain paper, “Classification and features”](https://link.springer.com/article/10.4056/sigs.1774329)

**Fourteen LPSN edges** use the DOI or PMID as the object of a close-match assertion. Each of seven names has two distinct September occurrences. Their producer is the LPSN API transformation. They share an article identity with the five BacDive fields.

| Released LPSN taxon | DOI endpoint original | PMID endpoint original |
|---|---:|---:|
| *Cytophaga latercula* | 16,813,599 | 16,813,601 |
| *Cytophaga lytica* | 16,813,612 | 16,813,614 |
| *Flexibacter aurantiacus* | 16,822,908 | 16,822,910 |
| *Flexibacter litoralis* | 16,822,969 | 16,822,971 |
| *Flexibacter roseolus* | 16,823,022 | 16,823,024 |
| *Flexibacter ruber* | 16,823,033 | 16,823,035 |
| *Flexibacter sancti* | 16,823,044 | 16,823,046 |

All 19 physical original identities passed the selected-scope bitmap. The 488 historical reviews, the frozen calibration ten, and the 191-original authored census had zero overlaps with them. Subsequent live M5 assignments require a separate check. This source comparison adds zero assessments.

The private single-original comparison reopens original 6,916,420, including its source field, producer and physical release hashes. Its SHA-256 is `a9b45b9bdbd093f26235639b7ae120de09b969b875f4e22e9ec835ade234ff1e`. The full comparison reopens that saved result and preserves both endpoint representations for every LPSN name. Its SHA-256 is `3b4719871122ceef024750e043de169b5b9620d1350485d0ae4c145fb75138f9`. [Source reader](../scripts/adhoc/trace_lewin_release_citations_20261210.py)
