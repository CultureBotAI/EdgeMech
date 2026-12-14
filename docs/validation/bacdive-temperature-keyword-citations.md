# Citations inherited by BacDive temperature categories

The frozen September BacDive supplier emitted 45,095 eligible strain–phenotype originals for four descriptive temperature categories. The source replay found one matching supplier tuple, one native strain record and a matching General keyword for every physical release row.

| Native category | Eligible physical originals | Array tags | Scalar tags | Same typed DOI on all references | No typed DOI |
|---|---:|---:|---:|---:|---:|
| Psychrophilic | 1,189 | 1,173 | 16 | 77 | 1,112 |
| Mesophilic | 42,205 | 41,965 | 240 | 607 | 41,598 |
| Thermophilic | 1,522 | 1,515 | 7 | 44 | 1,478 |
| Hyperthermophilic | 179 | 179 | 0 | 5 | 174 |
| Total | 45,095 | 44,832 | 263 | 733 | 44,362 |

The source reference is inherited from the enclosing General object. The archived writer has two paths capable of consuming a General array tag. Its shared phenotype reader also matches a scalar string in full, while the standalone keyword writer iterates a scalar string by character. All 733 DOI-bearing tags were array elements. The historical producer did not configure the temperature-preference parent among its eight dedicated structured phenotype routes. Temperature observations, environmental descriptions and record bibliography therefore supply no generating-field DOI for this comparison. The linked paper may cover a different aspect of the strain. Its measurement or an assessor's reading requires individual evidence.

The 1,115 physical comparison found 733 new signed pairs on 421 previously represented keys. One of those pairs was already tracked in the separate Li candidate set, leaving 732 additions to that broader union. No newly agreed pair is enrolled in the mixed, public M5 or registered M5 cohort. The eligible totals reach 281,097 signed pairs or 281,098 with the remaining Li candidate, on 3,387 literal keys corresponding to 3,386 indexed works. The enrolled signed counts remain 311 pairs on 172 literal keys, 164 on 62 and 152 on 52, respectively. There were no partially matched or conflicting reference DOIs in this frozen population.

## Reproducing the comparison

Run the source reader with the frozen KG-Microbe and evidence roots. Use the food-starter pilot first and repeat each step without the pilot filter to produce the whole cohort. Supply fresh output paths.

```sh
python scripts/adhoc/bacdive_temperature_keyword_citations.py --kg "$KG" --evidence "$EVIDENCE" --pilot --out pilot.json
jq -cf scripts/adhoc/summarize_bacdive_oxygen_references.jq pilot.json > pilot-reference.json
python scripts/adhoc/compare_temperature_keyword_citations_1115.py --evidence "$EVIDENCE" --source pilot.json --classification pilot-reference.json --mode pilot --out-dir pilot-links
```

The pilot's inherited Li reference yields one additional signed pair and zero additional candidate-inclusive pairs. After producing `full-links/per-doi-delta.tsv` with `--mode full`, run `append_temperature_keyword_citations_1115.py --evidence "$EVIDENCE" --delta full-links/per-doi-delta.tsv --roster registered --pilot --out pilot.tsv`. Omit `--pilot` and use each of `registered` and `publisher-inclusive` for the complete tables. Their 257 columns preserve the 217-column predecessors and append per-class, tag-shape, incremental and cumulative counts for each cohort. Projecting columns 1–217 and recompressing with `gzip -nc` recovers the corresponding previous TSV and gzip bytes.
