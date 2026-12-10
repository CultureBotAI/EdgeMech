# Bibliographic resolution of 26 BacDive DOI–PMID exceptions

Of 38,313 DOI–PMID pairs recorded on the same BacDive reference or bibliography item, 38,287 matched the DOI returned from Europe PMC's MED index. We checked the other 26 against three independent lookup routes on December 10: PubMed by the raw PMID, Europe PMC by the raw DOI across its sources, and Crossref by the raw DOI. The 78 cached metadata responses are sufficient to reproduce the result offline. [Initial comparison](https://github.com/CultureBotAI/EdgeMech/pull/670) · [Independent verification](https://github.com/CultureBotAI/EdgeMech/pull/675)

| Cases | What the source lookups established | Acquisition identifier |
| ---: | --- | --- |
| 1 | BacDive 5117 reference 22945 names a 1987 article and gives its DOI. The accompanying PMID, 10319519, belongs to a different article published in 1999. | Retain the 1987 DOI for the cited work. Preserve the raw PMID as a conflicting identifier. [1987 article](https://doi.org/10.1099/00207713-37-4-465) · [1999 PubMed record](https://pubmed.ncbi.nlm.nih.gov/10319519/) |
| 1 | PubMed itself confirms the preprint DOI of PMID 34704101. Europe PMC returns a separate preprint record, PPR408586. Crossref identifies posted content. | PMID 34704101 and the raw DOI identify the same preprint. [PubMed](https://pubmed.ncbi.nlm.nih.gov/34704101/) · [Europe PMC preprint record](https://europepmc.org/article/PPR/PPR408586) |
| 24 | Crossref returns the exact raw DOI as a journal article. PubMed cannot provide a document summary for the raw PMID, and the Europe PMC DOI query finds no record. | Retain the 24 DOIs for retrieval. The original PMID associations are unresolved. |

The 1987 and 1999 citations concern separate nomenclatural proposals. Substituting the 1999 article would silently change the paper attached to the record. The relevant raw pointers are `/5086/Reference/3/doi~1url` and `/5086/Reference/3/pubmed`. The frozen source retains both. [Historical BacDive entry](https://bacdive.dsmz.de/pdf/5117?doi=10.13145%2Fbacdive5117.20191129.4.1#page=10)

The cross-provider check found an exact Crossref identity for all 26 DOIs. The additional PubMed confirmation for the preprint supplements the MED table. The source DOI from that table with two matching PMIDs still counts once in literal-key totals. These checks verify publication identity and add zero paper-read or edge-review credit.

The [replay script](../../scripts/adhoc/resolve_bacdive_med_exceptions_20261210.py) checks the frozen input table digest and writes the original identifiers, each provider response digest, and the identifiers suitable for retrieving the named work. The final result SHA-256 is `22dda315e30d31ab2aa4b3a3316d158b46614f22939b5e4e5fecdd03b0c75903`. A provider timeout during acquisition resumed from saved pages.
