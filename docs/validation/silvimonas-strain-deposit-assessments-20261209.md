# Two Silvimonas type strains and their eight deposit links

The September 29, 2026 KG-Microbe release links two BacDive strain records to eight culture-collection identifiers. All eight strain-identity claims are supported. Six identifiers appear in the primary species description. The two DSM identifiers require the additional link from the corresponding NBRC catalogue. Each row below represents a separate, provisional six-axis assessment. The checked historical inventories had no prior individual assessment for these occurrences. The historical search remains incomplete across other archives. These M1 assessments add zero calibration or admitted production reviews.

## Evidence by original release occurrence

Muramatsu, Suzuki and Nakagawa identify the deposits of *S. iriomotensis* ir6-1 in the formal type-strain paragraph on printed page 177 and those of *S. amylolytica* ir6-4 on page 178. Each paragraph names its NBRC, CGMCC and KCTC accessions. In the NBRC catalogue, the fields **Other No.** and **Other Culture Collection No.** supply the strain designation and corresponding DSM accession. A second paper’s abstract identifies both NBRC strains as comparators. The DSM links in this assessment come from the collection entries. [Primary paper, pp. 177–178](https://doi.org/10.1099/ijs.0.011007-0) · [NBRC 103188](https://www.nite.go.jp/nbrc/catalogue/NBRCCatalogueDetailServlet?CAT=103188&ID=IFO) · [NBRC 103189](https://www.nite.go.jp/nbrc/catalogue/NBRCCatalogueDetailServlet?CAT=103189&ID=IFO) · [Comparison paper](https://doi.org/10.1099/ijs.0.034447-0)

| September ordinal | BacDive ID and strain | Released deposit | DOI-paper assessment | Decisive locator | Original row SHA-256 |
|---:|---|---|---|---|---|
| 3,076,456 | 10502 · ir6-4 | KCTC 22514 | SUPPORTS | p. 178 | `8771a63572cd942d505bd63f0b0069edc83f920390dfe5f20ddc8be58d48baa1` |
| 3,076,461 | 10502 · ir6-4 | DSM 24239 | PARTIAL | p. 178 gives NBRC 103189. Its catalogue lists DSM 24239. | `f483184d8f3afbe3571c67461cb53283844bd4b412000cdd1e87095bfbaec226` |
| 3,076,462 | 10502 · ir6-4 | CGMCC 1.8860 | SUPPORTS | p. 178 | `3cb79534e26cdcaacdb6e5625bc553dcd1140accc281d6f80eed86d5711a0a80` |
| 3,076,469 | 10502 · ir6-4 | NBRC 103189 | SUPPORTS | p. 178 | `03ded3d5a9d18e68facf6befaf2ae46608daaef9c61f13283c883347496bdb74` |
| 3,076,499 | 10503 · ir6-1 | NBRC 103188 | SUPPORTS | p. 177 | `8d8cfb5e577c8d988754a723c09d7ff8c4310ab52b67f506023277ca7d57acfc` |
| 3,076,501 | 10503 · ir6-1 | CGMCC 1.8859 | SUPPORTS | p. 177 | `a40089ca30d2b930a5f96a8a0c4e06b119d3bc11316476fdfd890cb019483525` |
| 3,076,502 | 10503 · ir6-1 | DSM 24036 | PARTIAL | p. 177 gives NBRC 103188. Its catalogue lists DSM 24036. | `d76158b692eb3f8a82275015d5920eb1488292df5d784b22a14ab0eaf80dcd22` |
| 3,076,507 | 10503 · ir6-1 | KCTC 22513 | SUPPORTS | p. 177 | `e213ebc03ae4c95afe4fc838988d23a8db9c103b2b0da4e66b8bad82d730680f` |

For each occurrence the claim assessment is **SUPPORTED_AS_STATED**, the relation and both endpoint-node assessments are **CORRECT**, and source fidelity is **SUPPORTED**. The subject identifies a strain in BacDive and the object identifies the corresponding catalogued strain. The released `biolink:OrganismTaxon` categories fit those referents under Biolink 4.4.2. The symmetric `biolink:close_match` predicate and `skos:closeMatch` relation conservatively express the identifier correspondence. This judgment concerns the designations. It makes no assertion about the contents of individual physical vials. For fidelity, each accession was found in the generating raw record, the finalized producer row and the original release row. The paper and collection observations were checked independently of that transformation.

## All DOI mentions on the two raw records

In the frozen BacDive JSON, zero-based record index 10457 is BacDive 10502, and 10456 is BacDive 10503. For both, `External links/culture collection no.` contains four literal deposit identifiers. The field and its parent have no attached reference. The release’s publication field points to the corresponding BacDive strain URL. Each original case retains the raw field pointers, literal token spans and reference owners. The table gives normalized DOI keys by their actual location. [BacDive 10502](https://bacdive.dsmz.de/strain/10502) · [BacDive 10503](https://bacdive.dsmz.de/strain/10503)

| Raw path within record | Role | BacDive 10502 | BacDive 10503 |
|---|---|---|---|
| `External links/literature/0/DOI` | Record bibliography, primary description | `10.1099/ijs.0.011007-0` | `10.1099/ijs.0.011007-0` |
| `External links/literature/1/DOI` | Record bibliography, comparison paper | `10.1099/ijs.0.034447-0` | `10.1099/ijs.0.034447-0` |
| `Reference/1/doi~1url` | Raw reference 20215 | `10.1099/ijsem.0.004332` | `10.1099/ijsem.0.004332` |
| `Reference/2/doi~1url` | Raw reference 29329 | `10.1128/msphere.00237-17` | `10.1128/msphere.00237-17` |
| `Reference/6/doi~1url` | Raw reference 69481 | `10.21203/rs.3.rs-2527258/v1` | `10.21203/rs.3.rs-2527258/v1` |
| `Reference/7/doi~1url` | StrainInfo dataset, raw references 79779 and 79780 respectively | `10.60712/si-id396740.1` | `10.60712/si-id401383.1` |
| `General/doi` | BacDive record version | `10.13145/bacdive10502.20241212.9.2` | `10.13145/bacdive10503.20241212.9.2` |

Each record has seven DOI mentions. Four distinct occurrences for each record reuse its citations. To reproduce the assessment, look up the original ordinal and its raw references, compare the producer and endpoint rows, and inspect the cited passages. [Original-ordinal citation lookup](https://github.com/CultureBotAI/EdgeMech/blob/736c19e411c481d9f4423d381a6613f3abdd2026/scripts/adhoc/lookup_release_bacdive_citations_20261209.py)

The review used the following SHA-256 digests.

| Input | SHA-256 |
|---|---|
| September release manifest | `f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2` |
| Released edge member | `e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a` |
| Released node member | `0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5` |
| Finalized BacDive edge file | `94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591` |
| Raw BacDive JSON | `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2` |
| Biolink 4.4.2 model | `b6a1320772a92d69e84b8c700cd6386dffe45ed635c8197d61e22b6a6fa3b35e` |
| Primary paper PDF | `f16b92df18d9b038e36e2e75bd6329aa5659bd3d37ae117bcba4959526024bec` |
| NBRC 103188 original catalogue HTML, retrieved 2026-12-09 18:37:30 UTC | `b6986ea7681261f7084824c6864f9f2b62e3db2f589a5ed49214249c4c87e1e0` |
| NBRC 103189 original catalogue HTML, retrieved 2026-12-09 18:33:01 UTC | `0220614e827b6d4d1ea0e36af07ae5b4c172ddaadbe3932143eeee78a4578b46` |
