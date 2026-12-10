# Institutional repository summaries for two historical BacDive references

The public Figshare API returned two journal contributions for the 43 article DOI keys whose publisher access remained unresolved in [the preceding check](https://github.com/CultureBotAI/EdgeMech/pull/824). Both University of Tasmania records carry the original article DOI in `resource_doi`. Both have an empty Figshare item DOI, version 1, an In Copyright rights statement and zero listed files.

| Article DOI | Institutional record | Basis for attribution | Description length |
| --- | --- | --- | ---: |
| 10.1099/00207713-48-4-1213 | [Glaciecola, item 22834841](https://api.figshare.com/v2/articles/22834841) | Exact registered title and resource DOI | 1,117 characters |
| 10.1099/00207713-48-4-1171 | [Colwellia, item 22834838](https://api.figshare.com/v2/articles/22834838) | Exact resource DOI and matching title through a final fatty-acid notation rendered differently by Crossref, the secondary index and the repository. The repository also identifies the journal, first author, year, volume and pages. | 1,709 characters |

The descriptions are work-specific summaries in public repository metadata. The access checks establish neither publisher authorship of that field nor a repository copy of either full paper. Both BacDive keys remain record-local field references with no same-item historical PMID. The other 41 exact resource-DOI searches returned empty lists. These counts apply only to that search field and service on 10 December 2026.

The program starts from the pinned 43-key population, reuses the first search and item, and reopens their measured result. A separate live control exercised the exact serial request path before expansion. It retrieves public item metadata after an exact resource-DOI hit and waits at least 1.2 seconds before each live request. It checks item version, work title and item type before attributing a summary; declared file counts and rights are retained independently. Figshare recommends at most one request per second. [Public article endpoints](https://docs.figshare.com/old_docs/api/articles/) · [API limits](https://docs.figshare.com/v2/) · [Metadata policy](https://info.figshare.com/user-guide/figshare-policies/)

Offline replay uses `scripts/adhoc/check_bacdive_repository_summaries_20261210.py` with the pinned prior report, original control directory and response directory. The `first`, `second` and `full` phases reproduce the strict-title measurements. The `final` phase also takes the preceding index report via `--index` to check the single title variant. The private 43-row result has SHA-256 `38192dd85d2f682d670c23691c65ced8e8404eed945754909e1150c433df0e71`.
