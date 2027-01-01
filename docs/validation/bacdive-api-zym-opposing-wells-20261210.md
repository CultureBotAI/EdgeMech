# Opposite API ZYM well results and enzyme claims in the September graph

**3,206 BacDive strain records** have explicit opposite signs for the alkaline phosphatase and naphthol-AS-BI-phosphohydrolase wells in a single dictionary. Every one has both positive and negative assertions for EC:3.1.3.1 and GO:0004035 in the September 29 release. These 3,206 records identify 12,824 molecular assertions for review. The two signed well observations per strain add 6,412 rows. All 19,236 physical occurrences pass the frozen eligibility rule. This is a screen. It adds zero scientific reviews.

| Alkaline well 2 | Naphthol well 12 | Distinct strain IDs | Both EC signs in graph | Both GO signs in graph |
| --- | --- | ---: | ---: | ---: |
| Positive | Positive | 5,943 | 202 | 0 |
| Positive | Negative | 1,382 | 1,382 | 1,382 |
| Negative | Positive | 1,824 | 1,824 | 1,824 |
| Negative | Negative | 1,584 | 154 | 0 |

The table covers all 10,733 single-dictionary records with explicit signs on both wells, out of 10,964 dictionary records. Other mappings and direct enzyme fields can also contribute edges, as the same-sign groups illustrate. Assigning causation to each molecular assertion requires its generating sources.

## What the BacDive record says

For Oenococcus oeni Baudry 1 (BacDive 6810), the CIP 106144 panel reference is 121401. The two wells are negative and positive, respectively. The automatically derived enzyme annotation assigns EC:3.1.3.1 to the negative result and supplies no EC for the positive naphthol result. The kit mapping assigns both wells EC:3.1.3.1 and GO:0004035. September occurrences 7,029,793 and 7,029,794 therefore carry opposing EC assertions. The manufacturer describes different substrates and test conditions for these two wells on physical PDF page 6. Four article DOIs, four reference DOIs and the record-version DOI occur in BacDive 6810. The two observation sources identify the CIP catalogue and its derived annotation. These nine DOI leads require field- and text-specific review. [BacDive 6810](https://bacdive.dsmz.de/strain/6810) · [Manufacturer insert, p. 6](https://labware.saccosystem.com/download-pdf/10729/l020673.pdf?typepdf=4&typeprod=sku#page=6) · [Upstream mapping and candidate correction](https://github.com/CultureBotAI/assay-metadata/pull/25)

## Repeated panels

Another 783 strain records store API ZYM as a list. Of these, 779 contain at least one panel with both explicit signs. Across 1,559 such panels, 423 distinct strains have at least one within-panel disagreement. We grouped each strain once, retaining a separate group for multiple observed sign patterns. Signs from different panel entries were never paired. The September producer skips list-valued API kit objects. Across these 779 strains, 81 have both EC signs in the graph and zero have both GO signs. The release edges for this group need a separate source trace. [Historical producer](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/kg_microbe/transform_utils/bacdive/bacdive.py)

## Reproduction

Run `scripts/adhoc/audit_bacdive_opposing_wells_20261210.py` with `--raw` pointing to the archived BacDive JSON, `--edges` to the September merged edge TSV, and `--scope` to the directory containing the reviewed selected-scope manifest and eligibility shards. First use `--strain 133` for the list-valued canary, then omit it for the whole file. BacDive 133 has one fully signed +/+ panel and a separate panel of equivocal results. Its canary found zero eligible graph rows for the four targets. The script checks complete source digests in both modes, restricts graph rows to the BacDive primary source and preserves physical multiplicity. [Frozen review scope](https://github.com/CultureBotAI/EdgeMech/blob/cbd35aeff17f87b2305a0d80de3a5e543d44677a/docs/validation/selected-release-review-scope-20261209.md)

| Output | SHA-256 |
| --- | --- |
| Strain 133 canary | `358e37a0d2e9761ac8d896a813b4ddde4568c2df5d3e70d03aaa0bcf64fe79cf` |
| Full aggregate | `ede2b4f5f5446149d0df502b1264dd7985339eea216bee3cb83dd82cabe15bd9` |
