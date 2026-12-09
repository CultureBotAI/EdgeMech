# Repair status of the 47-case December snapshot

Of 24 biologically supported claims, **13** received an incorrect primary relation judgment, **two** an unresolved one and **nine** a correct one. This is the frozen 47-original census. It records 36 incorrect primary relation judgments across all claims, eight incorrect subject judgments and three incorrect object judgments. One more object is unresolved. All 47 have separate per-original private entries for their relation, subject and object disposition. [Original census and relation bases](https://github.com/CultureBotAI/EdgeMech/blob/8273a303ea54c741c45cf98201de51fa9b427249/docs/validation/named-nonblind-six-axis-coverage-20261209.md)

| Supported claims | Reported relation | Existing decision or remaining question |
|---:|---|---|
| 11 strain-to-cell-shape assertions | Incorrect | All eleven fail strict domain and range in the historical checker and all eleven pass the project's phenotype convention. The biological observation and the endpoint categories remain separately assessed. [Historical replay](https://github.com/CultureBotAI/EdgeMech/pull/378) · [Project decision](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/643) |
| 2 enzyme-to-substrate assertions | Incorrect | The global slot permits the endpoint types. The range on MolecularActivity requires MolecularEntity, whereas the released object has only the broader ChemicalEntity category. Both subjects are also typed as Protein. The upstream issue covers both questions and links the compatibility rationale. [KG-Microbe #2068](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/2068) |
| 2 taxonomic hierarchy assertions | Unresolved | The MetaTraits strain-to-genus case falls under the project's documented strain-to-NCBITaxon convention. The separate MicrobeDecoder case has an LPSN target. Its strict class interpretation remains unresolved and an existing producer correction addresses a wrong strain selected within the same species. [Project taxonomy convention](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/834) · [Current project instructions](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/eea874265c1a08d02aa84ed55f61350b30eb4407/CLAUDE.md#L140) · [Strain attribution](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2090) |
| 9 deposit identity assertions | Correct | These are conservative record-to-deposit cross-references. The evidence identifies a strain or catalogue alias. Individual physical vials are outside the asserted identity. [Two-strain assessment](https://github.com/CultureBotAI/EdgeMech/pull/452) |

The mapped relation for 7,504 retains the unresolved kit, well and edition context alongside the activity-specific range issue. For 7,505 the target correction addresses one wrong molecule while the released assertion still lacks assay context. The map records both reasons for each primary category. [Review finding #513](https://github.com/CultureBotAI/EdgeMech/issues/513)

The two insufficiently supported claims have different outstanding needs. The PAL assertion combines lost assay context, conflicting kit editions and the activity-specific slot question. The filament assertion leaves an individual cell outline unresolved when the cited passage concerns multicell arrangement. Both have a source issue. [PAL evidence](https://github.com/CultureBotAI/EdgeMech/issues/416) · [Cell arrangement and ontology meaning](https://github.com/CultureBotAI/EdgeMech/issues/399)

The 21 contradicted claims match the earlier private repair inventory by ordinal. In the retained October graph, nine have a corrected directional assembly-to-taxon edge. One has a merged producer correction verified in a candidate output. Eleven have tested candidate corrections for bad inputs or projections. These are 21 distinct occurrences. A source correction for a specific occurrence can coexist with an unresolved strict relation or a separate display error. Among the eight incorrect subject judgments, four concern activity/protein typing, two concern the wrong strain selected for the source, and two concern the omitted subspecies rank marker. Among the three incorrect object judgments, one is a wrong substrate, one a rank-marker omission and one a generic trait in place of the specific source shape. [October release check](https://github.com/CultureBotAI/EdgeMech/pull/435) · [Numeric and GOLD inputs](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2118) · [FR-12](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2078) · [K24](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2097) · [Rank marker](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2098) · [Substrate](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2067) · [Specific shape](https://github.com/CultureBotAI/EdgeMech/pull/485)

Existing source corrections or recorded modeling policies cover the reported errors. The remaining strict interpretation and ontology questions need evidence or a policy decision. The reviewed code change separates primary categories from their strict or project basis. This map adds zero scientific, calibration or production admissions. [EdgeMech #508](https://github.com/CultureBotAI/EdgeMech/issues/508)

## Reproduce the private case map

Set `B` to the shared evidence directory containing the authenticated census and prior repair inventory. Use a new output directory, open the actual one-original result, and verify its checksum before running the full 47.

```bash
set -eu
umask 077
mkdir -m 700 "$OUT"
map_cases() {
  python scripts/adhoc/map_nonblind_model_repairs_20261209.py --root "$B" "$@"
}
map_cases --ordinal 7504 --out "$OUT/one.json"
(cd "$OUT" && echo '2a10d0b5b9cb6fddc066dceacab6c993e2fa597ae017fe1aca42792619beb1c3  one.json' | shasum -a 256 -c -)
jq -e '.rows[0].ordinal==7504 and .rows[0].categories.subject_node=="INCORRECT" and .summary.originals==1' "$OUT/one.json"
map_cases --out "$OUT/all.json"
(cd "$OUT" && echo '3df9c45611012a43fac6dbd136178ab980ca5db6f32c6740aef574c96b6734ac  all.json' | shasum -a 256 -c -)
jq -e --slurpfile c "$OUT/one.json" '[.rows[] | select(.ordinal==7504)]==$c[0].rows and .summary.originals==47 and .summary.previously_mapped_contradicted_claims==21' "$OUT/all.json"
```
