# Decisions on 72 culture-collection links

These decisions cover 72 `biolink:close_match` links in the KG-Microbe 20260929 release. Each one connects a BacDive strain record or an LPSN species name to a culture-collection number. The maintainer asked for these outcomes on 27 December 2026. They are proposals until this page is merged.

| Decision | Links | Meaning |
| --- | ---: | --- |
| `withhold` | 4 | Don't use the link. The number belongs to another strain. |
| `correct` | 2 | The number is wrong for this species. `supported_object` gives the right one. |
| `superseded` | 3 | A published correction replaced the number. `supported_ordinal` is the existing link to the right one. |
| `keep_on_hold` | 6 | The strain and number agree, but the sources give the species names the other way round. |
| `release_from_hold` | 57 | The paper supports the link, so the earlier hold can end. |

The [table](collection-link-decisions-20261227.tsv) lists every link with its release row, strain, evidence and decision.

## Evidence

- **Withhold, 4 links.** LPSN's entry for *Polaromonas potterensis* carries ATCC 51984, CCUG 39402, JCM 31171 and LMG 23393. The [paper naming the species](https://doi.org/10.1099/ijsem.0.007150) gives its type strain SM01 only two deposits, KCTC 8096 and DSM 116566. The naming papers give CCUG 39402 to [*P. aquatica*](https://doi.org/10.1099/ijs.0.63963-0), JCM 31171 to [*P. eurypsychrophila*](https://doi.org/10.1099/ijsem.0.001079) and LMG 23393 to [*P. ginsengisoli*](https://doi.org/10.1099/ijsem.0.002669). The earlier review traced ATCC 51984 to *P. vacuolata*, which was not rechecked here.
- **Correct, 2 links.** The [published table](https://doi.org/10.1099/ijsem.0.006445) gives *Oceanitalea stevensii* NCTC 14557 instead of 14568, and *Microbacterium commune* NCTC 14561 instead of 14570. Correct these two rows only. NCTC 14568 is right for *Microbacterium gallinarum* (ordinal 8147764), and NCTC 14570 is right for *Luteimonas colneyensis* (8147284).
- **Superseded, 3 links.** [Validation List 232](https://doi.org/10.1099/ijsem.0.007303) corrects *Oceaniferula flava* to KCTC 82748, *Zwartia panacis* to KCTC 42751 and *Streptococcus suis* subsp. *suis* to ATCC 43765. The release already has a link to each corrected number. Drop these three links only. LPSN gives the replaced numbers to other species: KCTC 82758 to *Kordiimonas marina*, KCTC 42741 to *Sphingomonas piscinae* and ATCC 43764 to *Staphylococcus chromogenes*.
- **Keep on hold, 6 links.** The [*Curtobacterium* paper](https://doi.org/10.1099/ijsem.0.006152) joins strain RHCJP20 to GDMCC 1.2668 and JCM 34829, and strain RHCKG23 to GDMCC 1.2669 and JCM 34830. The abstract's order makes RHCJP20 *C. subtropicum* and RHCKG23 *C. citri*. The earlier review found the names reversed in LPSN and the JCM catalogue. The numbers can stay with their strains, but don't use them to decide which species is which.
- **Release from hold, 57 links.** For each link, the naming paper joins the strain to the number. BacDive's page for the record shows the same species, strain and number. For *Paraburkholderia*, the evidence is the [2015 paper](https://doi.org/10.1099/ijs.0.000368) that named the three species under *Burkholderia*. It prints "NCAIM B 02539" where the release has "NCAIM B.02539", and the other two differ in the same way. For the two Marseille strains, the released number is the strain's own name.

## What was checked

- All 72 release rows were rebuilt from the table. Every row hash and occurrence ID matches, so the decisions apply to those exact links. The release file itself was not reopened.
- All 72 decisions were compared with their papers on 27 December 2026. For most papers this was the abstract, not the whole article. The `evidence_place` column says which.
- The BacDive pages were the live ones on that date, not the September 2026 download behind the release.
- As a control, 78 mismatched pairs of strain and number from the same papers were tested. None was accepted.

```sh
uv run python scripts/adhoc/collection_link_decisions_20261227.py rows
uv run python scripts/adhoc/collection_link_decisions_20261227.py papers
```

`rows` works offline. `papers` contacts Europe PMC, Frontiers and BacDive.

## What this does not do

- It doesn't change the release, the census, any review credit or a live review decision.
- It doesn't correct LPSN or KG-Microbe. The wrong numbers will return in the next release unless they are corrected there or filtered out.
- It doesn't cover two more links with the same superseded numbers: *Oceaniferula flavus*, an earlier spelling, to KCTC 82758 (ordinal 16859418), and the species *Streptococcus suis* to ATCC 43764 (7880692). They need their own decision.
- It doesn't cover 18 similar held links in two later groups, *Micromonospora* and *Methanoculleus*.
