# September GTDB species to NCBI Taxonomy mappings

All 322,327 eligible September mapping occurrences agree with the historical GTDB producer and the retained source metadata. The physical rows encode 321,818 distinct GTDB species and canonical NCBI TaxID pairs. The comparison covers the `broad_match` and `close_match` predicates under `infores:gtdb`. Assembly classifications are covered separately. [Generating-run evidence](https://github.com/CultureBotAI/EdgeMech/pull/778)

The producer chose the predicate using the number of distinct GTDB species that mapped to each normalized NCBI TaxID. One species yielded `close_match` and two or more yielded `broad_match`. The producer log described close matches as “1:1.” Among 109,375 distinct close-match pairs, only 24,690 have degree one in both directions. This degree counts distinct endpoints observed in the frozen metadata. It supplies no independent scientific determination of taxonomic equivalence or breadth.

| NCBI targets per GTDB species | GTDB species per NCBI target | Released predicate | Normalized pairs | Eligible physical occurrences |
| --- | --- | --- | ---: | ---: |
| One | One | close_match | 24,690 | 24,925 |
| Multiple | One | close_match | 84,685 | 84,878 |
| One | Multiple | broad_match | 135,250 | 135,278 |
| Multiple | Multiple | broad_match | 77,193 | 77,246 |
| **Total** | | | **321,818** | **322,327** |

Of 199,923 GTDB species, 39,983 map to multiple NCBI targets (maximum 4,208). Of 117,991 NCBI targets, 8,616 receive multiple species (maximum 3,695). After applying the historical TaxID replacement chains, 1,308 distinct source assertions retained a retired original TaxID. Preserving raw TaxID multiplicity adds 509 physical rows beyond the normalized pair count.

## Reproduce the comparison

The reader joins the division-specific taxonomy and metadata TSVs on the versioned, archive-qualified assembly accession. It uses the terminal taxonomy name and the metadata row’s `ncbi_taxid`, then applies the retained NCBI `merged.dmp` chains before calculating degrees. All 901,341 native metadata rows matched same-division taxonomy records and contributed TaxID evidence. The historical producer and the release each contain every source assertion exactly once when its original TaxID is included. Every selected release row passed the September eligibility mask and matched the predicate, SKOS relation, original TaxID provenance, prediction and automated-agent fields.

Run `scripts/adhoc/replay_gtdb_ncbi_mapping_sources_20261210.py --help` for the inputs. Supply the retained November sample (`artifacts/edge-sample-review-20261112/canary.jsonl`), #778’s verified full receipt, protected transform-attempt directory, native raw directory, producer edge file, September scope and release. The first run writes a private pilot. Reopen it, verify its native and physical hashes, then supply it through `--verified-pilot` on a new output path. The historical sample located a producer row; the matching September ordinal and occurrence ID were established from the actual September file, including the original TaxID field. The two graph ordinals differ.

| Private replay | Bytes | SHA-256 |
| --- | ---: | --- |
| One eligible occurrence | 2,302 | `5ab52f40473a67bbbeae71660413ed36817cba604e943785aad5eac3d3975b0d` |
| Full September mapping population | 5,489 | `c3add64d12ef95e1630ebdc1dc8e793ffe82e9cd34f149a332349d2a04ecd566` |

This metadata comparison contributes zero individual assessments and zero production credit.
