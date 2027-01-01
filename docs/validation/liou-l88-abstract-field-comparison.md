# Which BacDive claims about L88ᵀ appear in its species-description abstract?

Liou and colleagues described the type strain *Lactobacillus suantsaii* L88ᵀ, isolated from fermented mustard greens. The archived strain record uses the later combination *Levilactobacillus suantsaii*. Independent readers examined the complete indexed primary abstract (PMID 30888315), including the strain designation in its opening and closing sentences. They found explicit support for seven of the 71 non-subclass September originals with the BacDive strain as subject. Reading covered the indexed abstract only. [Liou et al., IJSEM, 2019](https://doi.org/10.1099/ijsem.0.003346)

| Relationship to the paper in the frozen field map | Specific observation or identifier stated in abstract | No specific result stated in abstract | Non-subclass originals |
|---|---:|---:|---:|
| Qualified generating field | 4 | 58 | 62 |
| Other strain original | 3 | 6 | 9 |
| Total | 7 | 64 | 71 |

The four qualified matches are Gram-positive staining, nonmotility, negative catalase activity and rod-shaped cells. Each structured item or its parent points to BacDive reference 67914. Across the 62 qualified originals, 49 metabolite-utilization entries have the paper DOI in the released publication cell. The remaining 13 have the paper DOI at the mapped native field only (10 enzyme entries and the three morphology entries). A field citation establishes attribution. An empty abstract-finding cell means the reader found no corresponding specific result in the abstract. The article body, figures, and supplements were outside this comparison.

The three additional matches have different provenance. A structured oxygen-tolerance item cites reference 67914 and is consistent with the abstract. The same oxygen label occurs under the general keywords. The historical phenotype writer can use either path and removes duplicate edge rows. The oxygen edge retains the strain-page URL and has no qualified field link in this frozen map. Rod shape is also present as a general keyword, alongside the qualified morphology field. The shape field’s citation is documented, while the released edge does not distinguish which input first produced it.

The article abstract equates BCRC 12945 and NBRC 113535 with L88ᵀ. The native collection field lists both and also JCM 34120 under reference 67770, a JCM catalogue URL. The last accession is absent from the abstract. The two corroborated deposit identities keep their catalogue provenance.

## Reproducing the comparison

The reader requires the checksum-pinned September KG release, BacDive producer and raw record, field-map union and its two source databases, and retained Europe PMC MED response. External archive roots are supplied by the operator. See `PINS` in the reader for the relative operands and their SHA-256 digests. It verifies the native record, numbered citation, source-family qualification, release-row hash, producer projection, and the directed signed endpoint of each qualified field. Output rows preserve original multiplicity. Three subclass rows are excluded.

```sh
python scripts/adhoc/check_liou_l88_abstract_evidence.py \
  --kg "$KG_ROOT" --evidence "$EVIDENCE_ROOT" --pilot --out pilot.tsv
python scripts/adhoc/check_liou_l88_abstract_evidence.py \
  --kg "$KG_ROOT" --evidence "$EVIDENCE_ROOT" --out full.tsv
```

The real pilot exercises nonmotility original 5926397 against its source, supplier and publication. Its two-line TSV has SHA-256 `2378099a19b2028276cab5da829c9ba433ac6963ec95a693cf40eec70475e394`. The full TSV contains 71 data rows and has SHA-256 `a2c0572c1d698d4afed34e87a0587ded7d62b6098a58e1a2151b3a7a1f137a7d`. Classification uses seven manually interpreted, strain-specific observations and identifiers from this pinned abstract. This comparison makes no individual scientific review or census allocation.
