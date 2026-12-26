# BacDive DOI coverage in the frozen graph

Of the 17,637,435 occurrences in the September merged graph, **4,346,068** have an explicit strain locator that leads to a BacDive record with at least one bibliographic DOI. These are candidates for paper inspection. Every occurrence still needs a decision about whether a particular paper supports its exact assertion.

## Download accounting

The M5 catalogue covers all 99,392 strain records in the frozen BacDive JSON. It preserves each literal DOI, character offsets, escaped JSON Pointer and local reference owner. A second implementation reconstructed each row from the original download, including 883,541 field-to-reference links. The readback checked the SQLite contents and source digest and found 184,064 distinct case-normalized token strings.

| Raw field | Literal DOI occurrences | Interpretation |
| --- | ---: | --- |
| Strain record DOI | 99,392 | Version of a database record |
| Reference entry | 173,899 | Reference for the record or a field when explicitly linked |
| Linked bibliography | 57,456 | Publication associated with a strain record |
| Free text | 2 | Untyped candidates, one of which is a numeric ratio |

Two further fields bring the count to 330,751 DOI-shaped starts. Strain 688 has an empty suffix and strain 140652 has whitespace in its suffix. The machine-readable supplemental receipt preserves both originals, their pointers, their source PMIDs and separately attributed DOI leads. [Strain 688 publication metadata](https://openalex.org/W2006917758) · [Strain 140652 publisher record](https://apsjournals.apsnet.org/doi/10.1094/MPMI-19-0181)

## Release lookup

The lookup retains each original occurrence ID, release row number, explicit BacDive strain ID and locator role. It uses exact strain endpoints and strain URLs in the publications field. Shared papers and repeated source tokens retain separate locators. This method can run locally without a provider request per edge.

| Release occurrence group | Count |
| --- | ---: |
| Explicit strain ID, raw record found, bibliographic DOI available | 4,346,068 |
| Explicit strain ID, raw record found, no reference or linked-bibliography DOI | 38,584 |
| Explicit strain ID absent from this download | 1,171 |
| No explicit locator in the three inspected fields | 13,251,612 |
| **Total before ontology exclusions** | **17,637,435** |

The 8,707,014 explicit locators on 4,385,823 occurrences name 100,161 different strain IDs. All 99,392 raw strain records are reachable. All 1,171 occurrences involving the 769 missing IDs name BacDive as their primary source. Of those, 1,170 use `METPO:2000517` and one uses `METPO:2000518`. The reachable references and linked bibliography contain 84,671 distinct literal DOI keys. Occurrences with no explicit locator may still be traceable through the generating transform, another identifier or a different source family. [Missing-ID source check](../../scripts/adhoc/trace_missing_bacdive_sources_20261209.py)

A follow-up resolved all 769 missing IDs in the actual MediaDive input used for this release. Each affected occurrence matched exactly one MediaDive transform row, including the same BacDive record URL. The other 26 admitted edge files had zero matching rows. The MediaDive source is available for citation even though the frozen BacDive JSON lacks those records. [Aggregate source audit](https://github.com/CultureBotAI/EdgeMech/pull/314)

## Field and paper check

Across the [25 previously prepared occurrences](bacdive-citation-preparation-20261208.md), 106 DOI locators comprise 25 record-version identifiers, 77 record-context leads, two field-linked references and two references linked to name-only leads. All 25 remained queued on readback.

One field-linked reference belongs to BacDive 140893. The original graph assertion links collection accession KACC 16954 to taxon 1743261 using `subclass_of`. The paper identifies KACC 16954 and JCM 30862 as deposits of the type strain of *Lysobacter terricola*. The check replayed the literal type-strain sentence in the PubMed abstract at character offsets 1704–1763. The numeric taxon ID comes from the database field. Choosing the appropriate edge relation and endpoint categories requires the graph's version-bound node definitions. This evidence preparation contributed zero production reviews. [Kim et al., DOI 10.1099/ijsem.0.000893](https://doi.org/10.1099/ijsem.0.000893) · [PubMed abstract](https://pubmed.ncbi.nlm.nih.gov/26763907/)

The merged release contains this same assertion at edge row 3,019,806 and labels both endpoints `biolink:OrganismTaxon`. Biolink 4.4.2 permits this category for strains and subspecies, but its `subclass_of` slot declares `ontology class` as its domain and range. KG-Microbe explicitly adopted the strain hierarchy as a project modeling exception. An independent reviewer can therefore record the supported identity, the documented local convention, and the strict domain/range mismatch separately. The two snapshots agree on the inspected fields. Their individual occurrence IDs still lack producer-to-release lineage. [Frozen KG-Microbe modeling decision](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/docs/BIOLINK_4_4_2_REVALIDATION.md#taxon-hierarchy-convention) · [Biolink 4.4.2 definition](https://github.com/biolink/biolink-model/blob/v4.4.2/biolink-model.yaml) · [Upstream tracking issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/834)

## Graph scope and historical review

All 882 census partitions and the original merged edge member passed hash verification. The release acceptance receipt identifies the configuration and all 14 admitted ontology and ontology-stub input files by byte count and SHA-256. On December 9 the user selected the broad scope rule. Exclude all occurrences whose subject, predicate, object and primary knowledge source match one of these ontology tuples, even when another transform also contains it. The final row of the table gives the campaign scope.

| Exclusion rule on those four-field matches | Excluded | Retained |
| --- | ---: | ---: |
| Subclass only | 1,401,323 | 16,236,112 |
| Subclass and part–whole (`part_of` and `has_part`) | 1,436,336 | 16,201,099 |
| **Selected: all 36 predicates found in the ontology inputs** | **1,592,683** | **16,044,752** |

The [ordinal index and independent replay](https://github.com/CultureBotAI/EdgeMech/blob/cbd35aeff17f87b2305a0d80de3a5e543d44677a/docs/validation/selected-release-review-scope-20261209.md#source-verification) document the frozen counts. To count again with the [census audit](../../scripts/adhoc/audit_census_ontology_scope_20261209.py), supply the verified 14-file receipt as `--authority`, its root as `--repository`, and the frozen `--census`, `--member` and `--candidates`. Run `--mode plan`, then `--mode canary` with a fresh `--output`. Inspect the saved partition counts and pass that file as `--canary` to `--mode full` with another fresh output. Sum tuple matches by predicate in `by_predicate` for the narrower rules.

The later M5 export (`--keys`) and the loose 18-file reconciliation are diagnostics only. Another 2,007,969 subclass occurrences in the release fall outside the admitted ontology tuple matches. A global predicate exclusion would discard these along with ontology hierarchy. A four-field match establishes that an admitted ontology input contains the tuple. It can coexist with provenance from other generating inputs. The [later non-subclass index](https://github.com/CultureBotAI/EdgeMech/blob/df182791b3ad2df4c3ffc3de89c1c1887c74acb9/docs/validation/non-subclass-ordinal-index.md) covers 14,036,783 of the 16,044,752 eligible occurrences.

Of 1,287 historical candidate IDs, 593 matched release occurrence IDs directly. A source-byte replay resolved 593 of the other 694 as storage aliases for those same 593 occurrences. The remaining 101 consist of 100 transform-archive IDs and a labeled test fixture. We separately recovered all ten quotation-pilot assessments by original row bytes, row numbers and hashes. Three occur among the original 593 and seven were omitted from the candidate list. The result is 600 distinct release occurrences with an identified historical decision or quotation assessment across those sources. Their review depths differ. Freeze a baseline cutoff and qualify the prior individual assessment criteria before assigning either queue. [Historical quote replay](../../scripts/adhoc/verify_historical_quote_release_20261209.py) · [Alias and transform reconciliation](../../scripts/adhoc/reconcile_historical_candidate_origins_20261209.py)

Among the 100 transform-archive cases, 14 original triples are absent from the release, 66 occur once, and 20 occur multiple times. Neither the global archive row number nor the local transform row number identifies the same triple at that position in the merged release for any of the 100. The historical decisions remain valid within their source archive. Release-level review credit requires a proven mapping to a release occurrence.

## Reproduction

Private run products are under `~/agent-work/EdgeMech/doi-and-scope-20261209/`. The DOI catalogue was created on M5. The audit Mac built the release lookup from verified inventory partitions, and M5 independently regenerated it from the original release TSV. Both the saved Parquet and the catalogue join receipt were byte-identical across machines. Each path ran a real pilot and reopened its persisted results before expansion. [M5 release reader](../../scripts/adhoc/derive_bacdive_bridge_from_release_20261209.py)

| Artifact | SHA-256 |
| --- | --- |
| Source BacDive JSON | `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2` |
| Merged graph edge member | `e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a` |
| Full DOI catalogue | `06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8` |
| Release locator Parquet, both Macs | `802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b` |
| Catalogue-to-release summary with release and phase identity, both Macs | `5ebb6393f42c54f28c081da8b6b7763a9b9cdfc901eba51f52b0376c77c5420f` |
| Release ontology input verification | `667070867f17dec5b1e3d1d4394dc99409e1b315d9bc4379fc2dbd69d053f908` |
| Independent release replay | `ad9e8775d81c4aeca648430245b6a63225b55590367fe25b35a2db854d3c7d0e` |
| Selected scope aggregate verification | `3ee8ffc808f8fb08f31943bf59bc5af6244d95ecd6415d5baf6828d3a7108028` |
| 25-occurrence DOI bundle with verified catalogue identity | `3f9754acfab9ea6de45dd8d2cccce4b9e105b76727e7ee9d87f8e213382030bf` |

Use the [catalogue writer](../../scripts/adhoc/catalog_bacdive_dois_20261209.py) with `--raw`, `--output` and `--phase canary|full`. Run its [independent verifier](../../scripts/adhoc/verify_bacdive_doi_catalog_20261209.py) with the same source and phase and the saved `--catalog`. Retain the verifier receipt alongside the SQLite file so the two malformed source fields remain accessible. The [release lookup](../../scripts/adhoc/bridge_release_bacdive_locators_20261209.py) takes the pinned inventory manifest, an output directory and an optional single partition. The [join summary](../../scripts/adhoc/summarize_bacdive_locator_join_20261209.py) requires the verified bridge, catalogue, pinned `doi-full-readback-v2.json` and explicit `--phase canary|full`. The [field binder](../../scripts/adhoc/bind_bacdive_doi_leads_20261209.py) and [paper replay](../../scripts/adhoc/replay_kacc16954_paper_20261209.py) reproduce the bounded 25-case and single-paper results from the verified catalogue and PubMed XML respectively.
