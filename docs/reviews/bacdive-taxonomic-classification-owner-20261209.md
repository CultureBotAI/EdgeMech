# One taxonomic assignment with a classification reference

The September release links BacDive strain 133200 to `NCBITaxon:1856322` at occurrence 3,451,221. Its 13 producer fields match finalized BacDive row 760,958. The species label on the released endpoint matches the retained raw classification field. The raw numeric assignment is species-level and has no reference of its own. The immediately enclosing object for the species name cites reference 24998, which contains the DOI for Zhang et al.’s original species description. The record DOI, bibliography entry and LPSN registry publication retain their separate roles.

Zhang et al. identify LIP-5 as the type strain of *Haoranjiania flava* and give CCTCC AB 2015365 and KCTC 42956 as the deposits. Both deposit strings and the strain designation agree with the retained BacDive record. The formal species description begins on printed page 4689 of the version of record. Its type-strain clause appears on page 4690 (PDF page 5). The final sentence of the authors’ indexed abstract gives the same identification at Unicode character offsets 1274–1355 (end exclusive). The PDF bears the 2016 IUMS imprint. Reuse rights are unknown. The numeric NCBI identifier comes from BacDive. This preparatory check grants zero production reviews. [Original article](https://doi.org/10.1099/ijsem.0.001411) · [PubMed record](https://pubmed.ncbi.nlm.nih.gov/27958192/)

| Private artifact | SHA-256 |
| --- | --- |
| Field and release receipt | `2a5e245c435f1cd577416b822b01a99a992a16d0c0c37bf0885a861e2d86e872` |
| PubMed XML | `9affa64dfce2cc64e9bf2ca2c46da11cb72e7f7b8c57d1cd942955d1400d44a9` |
| Indexed abstract | `fa28db3cabe3cb06992e3825adf2da80ab99dc651fcfb34184c05c8d4d016612` |
| Original six-page publisher PDF | `8a927a192bf849ea03d51f8b641a1790082ff2de21fd2041205c962b3659b8f9` |
| Formal species description locator | `ee902bfd7df56053c4443413b578645cd4d87003802250ee55287adea002efc1` |
| Paper and raw-field readback | `7da73178632460f49ab701156cba1352528d5c8e3580c5acc787afc7a1e5cbbc` |

Run `scripts/adhoc/pilot_bacdive_taxonomic_classification_owner_20261209.py` against the frozen KG checkout and private eligibility and DOI evidence directory. Run `scripts/adhoc/verify_bacdive_taxonomic_owner_paper_20261209.py` with that receipt, the pinned publisher PDF, the PubMed XML and the retained raw download. The PDF readback uses Poppler’s `pdftotext` (verified with 26.06.0). Both helpers reopen their saved outputs. The paper receipt records the EFetch source URL and raw JSON Pointers for the species name, designation, type status and deposit field. Each deposit has its own character span within the original field.

The catalogue screen found 2,788 raw records and 1,696 distinct typed DOI keys linked to the top-level classification object after excluding the LPSN registry DOI. This search counts candidate records. Only the one release occurrence above was checked.
