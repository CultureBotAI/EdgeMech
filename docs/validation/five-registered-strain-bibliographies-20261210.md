# Five publisher articles behind 14 BacDive strain-trait edges

Four papers in the July 2009 *International Journal of Systematic and Evolutionary Microbiology* carried incorrect DOI strings in print. On page 2646 of the October issue, the publisher named each article and printed its replacement DOI. The September BacDive strain bibliographies and the retained MED records still use the earlier strings. The DSMZ reference lookup returns the corrected article DOIs. The printed correction identifies the same paper in each pair. [Publisher’s complete corrections page](https://www.microbiologyresearch.org/docserver/preview/fulltext/ijsem/59/10/2646-1.gif)

| PMID | Strain | DOI in frozen bibliography and MED | Current publisher DOI | Eligible edges |
|---|---|---|---|---:|
| 19578148 | *Chelonobacter oris* 1662 | 10.1099/ijs.0.65867-0 | [10.1099/ijs.0.007203-0](https://doi.org/10.1099/ijs.0.007203-0) | 3 |
| 19578149 | *Serratia nematodiphila* DZ0503SBS1 | 10.1099/ijs.0.65718-0 | [10.1099/ijs.0.003871-0](https://doi.org/10.1099/ijs.0.003871-0) | 3 |
| 19578150 | *Enterobacter oryzae* Ola 51 | 10.1099/ijs.0.65484-0 | [10.1099/ijs.0.005967-0](https://doi.org/10.1099/ijs.0.005967-0) | 3 |
| 19578151 | *Spirochaeta dissipatitropha* ASpC2 | 10.1099/ijs.0.65862-0 | [10.1099/ijs.0.016733-0](https://doi.org/10.1099/ijs.0.016733-0) | 2 |
| 20371870 | *Indibacter alkaliphilus* LW1 | 10.1099/ijs.0.014076 | [10.1099/ijs.0.014076-0](https://doi.org/10.1099/ijs.0.014076-0) | 3 |

The *Indibacter* article appeared in April 2010. Its shorter MED DOI resolves to the publisher article with the trailing `-0`. The title, pages 721–726, type strain and collection numbers agree. The four earlier correction notices cover the other four papers. The frozen rice isolate carries the name *Kosakonia oryzae* and lists LMG 24251, CGMCC 1.7012 and Ola 51 in the collection field. The 2009 article uses *Enterobacter oryzae*. [Indibacter MED record](https://pubmed.ncbi.nlm.nih.gov/20371870/) · [Short DOI](https://doi.org/10.1099/ijs.0.014076) · [Rice isolate paper](https://pubmed.ncbi.nlm.nih.gov/19578150/)

M1 opened all five publisher abstracts. Three explicitly describe the selected properties of named type isolates, covering eight of the 14 article–trait comparisons. The *Chelonobacter* and *Enterobacter* abstracts leave the three selected traits unreported for each strain. A separate supplementary figure caption on the rice article page identifies the shape of Ola 51. The caption describes a flagellar structure and supplies no direct movement observation. [Chelonobacter article](https://doi.org/10.1099/ijs.0.007203-0) · [Rice article and supplementary caption](https://doi.org/10.1099/ijs.0.005967-0)

## Coverage

The earlier exact DOI–PMID search returned abstracts for the current candidate articles on 11,134 of 11,154 compilation-linked originals. The five publisher correspondences above identify the current articles on 14 more, bringing that total to **11,148**. The six other originals have separate, strain-matched bibliography articles, while their two literal DSMZ strings still lack exact registry matches. The three sets partition the 11,154 originals by release ordinal, occurrence identity, row digest and field family. Each of the 18 originals with two candidates retains both. This measures article access. Historical compiler use, evidence for a particular field value and M5’s six-axis assessments have their own records. [Exact abstract comparison](https://github.com/CultureBotAI/EdgeMech/pull/807) · [The other six originals](https://github.com/CultureBotAI/EdgeMech/pull/806)

## Reproduction

The reader authenticates the frozen BacDive file, the two saved MED responses, the dated registry comparison and the October errata image. It compares article titles and checks that the older DOI and PMID occur together on the subject strain’s own bibliography item. The expanded pass replays the ASpC2 control and checks all 14 original identities against the earlier 20 outstanding. Inspection of the publisher image and article pages supplies the correction and reading evidence.

```sh
python scripts/adhoc/compare_five_registered_bibliographies_20261210.py --root "$root" --raw "$raw" --one --out "$out/one-publisher.json"
python scripts/adhoc/compare_five_registered_bibliographies_20261210.py --root "$root" --raw "$raw" --verified-one "$out/one-publisher.json" --out "$out/full-publisher.json"
```

The one-article result has SHA-256 `a4f1fc7b86d10f5339a857101ab5067efdb0ae1f604037aa3e4ebf7088e3e163`. The five-article result has SHA-256 `f1610fdad449e4246521069676319d7a8364015a994981f48a48ea77b629583a`.
