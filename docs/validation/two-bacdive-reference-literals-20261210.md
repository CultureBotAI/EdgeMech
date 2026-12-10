# Strain bibliography for two unresolved BacDive reference identifiers

Crossref and Europe PMC returned no exact record for two DOI strings from the December 10 DSMZ reference lookup. The six associated September edges concern two type strains. Each strain’s frozen BacDive bibliography names an article with a DOI differing from the DSMZ string by one zero. Its DOI and PMID agree with a retained Europe PMC MED record, and the article identifies the strain by designation and collection number. This evidence gives reviewers a route to the paper. The original reference values and exact-lookup dispositions are preserved. [DSMZ lookup](https://github.com/CultureBotAI/EdgeMech/pull/798) · [Exact identifier queries](https://github.com/CultureBotAI/EdgeMech/pull/800)

| Frozen strain record | DSMZ reference and literal DOI | Article on the same strain record | September originals |
|---|---|---|---|
| *Pedobacter borealis* G-1, DSM 19626, BacDive 14112 | 25360, `10.1099/ijs.0.00158-0` | `10.1099/ijs.0.000158-0`, PMID 19542109 | 4,440,014 shape, 4,440,022 motility, 4,440,036 Gram stain |
| *Anaerobranca californiensis* PAOHA-1, DSM 14826, BacDive 17964 | 26492, `10.1099/ijs.0.0299-0` | `10.1099/ijs.0.02909-0`, PMID 15143017 | 6,535,881 Gram stain, 6,535,883 motility, 6,535,891 shape |

For all six fields the direct reference is Barberán et al., DOI `10.1128/mSphere.00237-17`. The compiler entry points back to the numbered DSMZ reference. The candidate primary articles appear separately in the strain bibliography. The available evidence establishes a strain and article match. It leaves the origin of the shorter DOI spelling unresolved. [Compilation](https://doi.org/10.1128/mSphere.00237-17)

Gordon et al. identify G-1 as the type of *P. borealis* and DSM 19626 as a deposit. Their abstract includes G-1 among three rod-shaped, Gram-negative isolates. The *P. borealis* species description also reports nonmotile cells. The text available for this check was the indexed species account. [Publisher abstract](https://www.microbiologyresearch.org/content/journal/ijsem/10.1099/ijs.0.000158-0) · [Article text, species description](https://www.academia.edu/79682978/Pedobacter_nyackensis_sp_nov_Pedobacter_alluvionis_sp_nov_and_Pedobacter_borealis_sp_nov_isolated_from_Montana_flood_plain_sediment_and_forest_soil)

Gorlenko et al. identify PAOHA-1 as DSM 14826. The abstract describes rod shape and motility. The indexed article text reports that only individual cells in young cultures moved. Cells stained Gram-negative in two growth phases, while electron microscopy showed a wall structure of the Gram-positive type. The stain field and the structural observation measure different properties. The source comparison used the article text and figure caption; the micrograph itself was outside this reading. [PubMed abstract](https://pubmed.ncbi.nlm.nih.gov/15143017/) · [Article text, morphology and Figure 1](https://paperzz.com/doc/8925280/anaerobranca-californiensis-sp.-nov.--an-anaerobic)

## Reproduction

The offline reader authenticates the complete frozen raw file, the public-identifier comparison and the archived MED result. It preserves the exact raw bibliography and morphology pointers, the compiler reference and all six release occurrence identities. The G-1 pilot report has SHA-256 `c26762323bb1e98874152569feb397fa61a0b5527c252efc749e9b10516d2b6a`. The two-strain report has SHA-256 `593c9c8c304094448253efd03e2d72491479cf97faeca9967b26c7e65313ce35`. Both reports add zero M5 scientific assessments.

```sh
python scripts/adhoc/compare_two_bacdive_reference_literals_20261210.py --root "$source_root" --raw "$raw_bacdive" --one --out "$private_output/one.json"
python scripts/adhoc/compare_two_bacdive_reference_literals_20261210.py --root "$source_root" --raw "$raw_bacdive" --verified-one "$private_output/one.json" --out "$private_output/both.json"
```
