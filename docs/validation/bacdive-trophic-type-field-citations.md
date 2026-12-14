# BacDive trophic-type citation coverage

The September BacDive–METPO mapping has 27 distinct synonyms under the trophic-type parent, including two descendants of nutrient adaptation. The historical mapper compares the stored categorical value as a whole. Both the nutrition-type entry and a General keyword can support a released class, with separately numbered reference owners.

| Matching routes | One DOI on every reference | DOI on only some references | Multiple DOI keys | No typed DOI |
| --- | ---: | ---: | ---: | ---: |
| Structured only | 33 | 0 | 0 | 0 |
| General keyword and structured | 161 | 319 | 7 | 0 |
| General keyword only | 0 | 0 | 0 | 1 |

All 521 release originals match the authenticated supplier and record. The 194 uniformly referenced pairs are disjoint from the preceding 281,364 signed pairs and the five earlier Li candidates. They add physical evidence on 173 previously represented literal DOI keys. The eligible union now has 281,558 physical original–DOI pairs across 3,387 literal keys (3,386 indexed works), or 281,559 pairs if the remaining Li candidate is included. None of the 194 occurs in the current mixed, M5 public or M5 registered review cohorts.

The verification uses the historical release and source snapshots. Numerical growth fields, bibliographic references elsewhere on a record and matches to part of a compound label receive no credit. An individual scientific review and a personal reading of the cited paper require separate evidence.

Reproduce the environmental pilot before the complete comparison. The output directory for each run must be new.

```sh
python scripts/adhoc/bacdive_trophic_type_citation_paths.py --kg "$kg" --evidence "$evidence" --pilot --out pilot.json
jq -f scripts/adhoc/summarize_bacdive_oxygen_references.jq pilot.json > pilot-reference.json
python scripts/adhoc/compare_trophic_type_citations_1117.py --evidence "$evidence" --source pilot.json --classification pilot-reference.json --pilot --out pilot-comparison
python scripts/adhoc/bacdive_trophic_type_citation_paths.py --kg "$kg" --evidence "$evidence" --out full.json
jq -f scripts/adhoc/summarize_bacdive_oxygen_references.jq full.json > full-reference.json
python scripts/adhoc/compare_trophic_type_citations_1117.py --evidence "$evidence" --source full.json --classification full-reference.json --out full-comparison
```

The complete comparison emits 313 columns in both rosters. Its first 285 columns preserve the prior halophily comparison. Each new block gives the three source roles, two deduplicated increments and the resulting unions for eligible, mixed, M5 public or M5 registered originals.
