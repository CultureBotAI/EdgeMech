# GTDB names behind the September negative degradation edges

A producer diagnostic maps 44,280 GTDB names to identifiers used in the graph. Using those observed mappings, 135,768 of the 211,315 GTDB–MetaTraits negative degradation edges have at least one native summary that agrees on the taxon identifier, substrate, negative majority and exact percentage of positive observations. For 12,408 edges, two or more distinct items meet all four conditions.

| Distinct agreeing archive items in the prior name comparisons | No compatible item through the diagnostic | One compatible item | Multiple compatible items |
| --- | ---: | ---: | ---: |
| Zero | 30,432 | 1,213 | 496 |
| One | 44,916 | 121,768 | 11,380 |
| Two | 199 | 379 | 532 |
| **All 211,315 physical edges** | **75,547** | **123,360** | **12,408** |

The earlier comparison used the preferred taxon names in the release and supplier node tables. Among 1,110 edges where those views identified different agreeing items, the diagnostic reproduced both earlier coordinates for 393, one for 491, and neither for 226. Conversely, 1,709 edges with no previously agreeing item have an agreeing item through the diagnostic. Of the 75,547 edges with zero compatible items in this comparison, 52,754 lacked a diagnostic mapping to the released subject altogether.

## What the diagnostic establishes

The supplier's log of indeterminate traits records a raw taxon name and its resolved graph identifier. The program keeps the first witness line for each such pair. A witness can come from a different trait. It gives evidence for the taxon mapping. The signed value comes independently from the raw degradation item. The diagnostic log has its own pinned SHA-256 and lies outside the producer finalization's list of authenticated audit members. The log covers only names occurring in it.

The program retains the [earlier comparison's substrate-spelling and signed-percentage checks](gtdb-negative-degradation-20261213.md). It tests spelling uniqueness among substrate identifiers in this group. A name shared by multiple observed taxon identifiers or chemical identifiers is ambiguous. Distinct raw items sharing a released identifier remain distinct. One compatible item under this procedure leaves open an origin outside the observed mappings or a different substrate spelling. Missing matches do not establish a biological contradiction. This aggregate run contributes no individual reviews.

## Single-edge check

Occurrence 57203 uses NCBITaxon:106590 (*Cupriavidus necator*), CHEBI:24632 (hydrocarbon) and 0.0% positive. The raw record bearing the released species name has four observations and 25% positive. The supplier logged that exact hydrocarbon item as indeterminate. Two other GTDB names resolve to the same NCBI identifier. Their hydrocarbon summaries report 100% negative across eight observations and one observation, respectively. The graph edge has no raw-item locator that selects between them.

## Reproduction

Use Python 3.11 or later. Set `KG_ROOT` to the checkout containing the frozen September files and `PRIOR` to the directory with the two complete outputs of the earlier comparison, `full-positions.tsv` and `supplier-nodes/full-positions.tsv`. The program verifies the four frozen input hashes and both prior table hashes. Provide a fresh output directory for each invocation.

```sh
python scripts/adhoc/check_gtdb_degradation_taxon_routes.py --kg-root "$KG_ROOT" --prior-dir "$PRIOR" --out pilot --pilot
cat pilot/candidates.tsv
python scripts/adhoc/check_gtdb_degradation_taxon_routes.py --kg-root "$KG_ROOT" --prior-dir "$PRIOR" --out full
```

The single-edge check produced one indeterminate raw item at line 14418, index 67, and compatible items at 14422/105 and 14438/14. All three use one-based archive lines and zero-based summary indices. After checking those three rows, the full run reproduced the independently projected September ordinal stream, SHA-256 `6c052ab0497721cb16b0a07af5129d3bf7a3bcb4f292e8f559fe563e4660bffd`. The full `positions.tsv` SHA-256 is `e3078bc5393b5cadc3e2941b107708964548e52e8d5d4ea4f7875a125c0eef7a`. The full `candidates.tsv` SHA-256 is `30c060f4305834ef290eb8c1e1d65ac8eeb801d937bb05dd24df7985dfb6649d`.
