# Numbered sources for the seven BacDive halophily categories

The September release includes 367 eligible BacDive phenotype edges on the seven mapped categories under METPO:1000629. All 367 have a matching categorical source field. Of these, 159 also have a matching General keyword. The field and keyword can have different reference owners. The census covers the descriptive labels stored by BacDive, with no numerical culture measurements or personal paper readings assigned.

| Matching sources | One DOI on every reference | DOI on some references | Multiple DOI keys | No typed DOI |
| --- | ---: | ---: | ---: | ---: |
| Structured field only | 207 | 0 | 0 | 1 |
| Structured field and General keyword | 60 | 96 | 3 | 0 |

The 267 all-reference agreements add 267 distinct physical original–DOI pairs on 253 literal keys to the earlier 1,116 union. All 253 keys already had another signed citation. The new total is 281,364 eligible pairs on 3,387 literal keys, corresponding to 3,386 indexed works after the documented alias. Including the one residual Li candidate gives 281,365 pairs. The 267 additions fall outside all three reviewed cohorts. Mixed coverage remains 311 signed pairs on 172 keys, public M5 164 on 62 and registered M5 152 on 52.

With the authenticated September data and previous signed coverage in place, run the same entry points first with one control and then for the full comparison. The comparison writes a local physical candidate table, per-work counts and both complete 285-column roster tables. Each output directory must be new.

```sh
python scripts/adhoc/bacdive_halophily_citation_paths.py --kg "$kg" --evidence "$evidence" --pilot --out pilot.json
jq -f scripts/adhoc/summarize_bacdive_oxygen_references.jq pilot.json > pilot-reference.json
python scripts/adhoc/compare_halophily_citations_1116.py --evidence "$evidence" --source pilot.json --classification pilot-reference.json --pilot --out pilot-comparison
python scripts/adhoc/bacdive_halophily_citation_paths.py --kg "$kg" --evidence "$evidence" --out full.json
jq -f scripts/adhoc/summarize_bacdive_oxygen_references.jq full.json > full-reference.json
python scripts/adhoc/compare_halophily_citations_1116.py --evidence "$evidence" --source full.json --classification full-reference.json --out full-comparison
```

An eligible row must match all shared supplier cells and exactly one archived BacDive record. The release occurrence, supplier position, raw categorical pointer, owner, numbered item, earlier physical citation and all cohort memberships remain separate in the source and comparison outputs. The seven mapped labels occur verbatim in the frozen vocabulary. All matching General keywords for these endpoints were array elements. The two other children, METPO:1000626 and METPO:1000627, carry no BacDive synonym in the pinned mapping.
