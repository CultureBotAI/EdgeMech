# BacDive citations for facultative-anaerobe edges in the September 2026 release

Of the 4,310 eligible BacDive edges linking a strain to the facultative-anaerobe phenotype, 975 have a matching source position whose numbered reference carries a DOI. These references yield 981 occurrence/DOI pairs across 428 distinct normalized DOI keys. The seven-map citation index used for comparison has zero strict bindings for these 4,310 occurrences.

| Location of the matching literal in the BacDive record | Release occurrences | Occurrences with a DOI on at least one matching source position |
| --- | ---: | ---: |
| General keyword and structured oxygen tolerance | 3,491 | 812 |
| Structured oxygen tolerance alone | 817 | 162 |
| General keyword alone | 2 | 1 |
| **Total** | **4,310** | **975** |

Each occurrence matched one supplier row and one frozen raw record. A raw record can contain several matching positions. Across these records, 322 of 3,493 keyword positions and 974 of 4,484 structured positions point to a numbered reference with a typed DOI. A source position, a release occurrence and a distinct work therefore have different denominators here.

For 399 occurrences, **every numbered reference on every matching position carries the same single DOI**. These occurrences point to 197 distinct works. The 399 comprise 284 with both source paths, 114 with the structured field alone and one with the keyword alone. Another 570 occurrences each have one candidate DOI and an alternative reference path that does not establish that DOI. Six have multiple candidate DOIs. For the remaining 3,335, none of the inspected numbered references supplied a DOI. Agreement identifies which citation survives the choice of source path. The relationship of the cited work to the biological claim still requires a reading of that work.

For strain L88 (occurrence 5926416), the keyword points to JCM catalogue reference 67770, whose numbered item has no DOI. The structured field points to reference 67914 and DOI 10.1099/ijsem.0.003346. Both positions contain the same phenotype literal. The release row does not identify which position supplied it. This comparison records the two paths and leaves the generating-field attribution open. [Publisher article](https://doi.org/10.1099/ijsem.0.003346)

## Reproducing the comparison

Run the reader with the paths to the frozen KG-Microbe checkout and the local directory holding the citation indexes and eligibility bitmap. Use a fresh output filename for each run. The JSON contains source pointers and row hashes for individual occurrences.

```sh
python scripts/adhoc/bacdive_oxygen_citation_paths.py --kg "$KG_ROOT" --evidence "$EVIDENCE_ROOT" --pilot --out pilot.json
python scripts/adhoc/bacdive_oxygen_citation_paths.py --kg "$KG_ROOT" --evidence "$EVIDENCE_ROOT" --out full.json
printf '%s  full.json\n' 9b836bcb5834e04021298575987fcb1394588a9c6fb0c00ebecfd00d5f6ad4ce | shasum -a 256 -c -
jq -c -f scripts/adhoc/summarize_bacdive_oxygen_references.jq full.json > citation-agreement.json
```

The pilot and full run verify the release, supplier and raw input streams, the selected-scope manifest and relevant bitmap partitions, and the two citation indexes. The reader copies each SQLite main file to temporary storage, verifies its digest and queries that copy in immutable mode. The L88 result was identical in both runs. An independent replay reproduced all 7,977 source pointers and all 981 candidate pairs. The full JSON has SHA-256 `9b836bcb5834e04021298575987fcb1394588a9c6fb0c00ebecfd00d5f6ad4ce`.

The reader selects physical BacDive `biolink:has_phenotype` rows with object `METPO:1000605` that pass the eligibility bitmap. It looks for the literal `facultative anaerobe` in the General keywords and structured oxygen-tolerance fields, trimming surrounding whitespace. It follows each field's reference IDs to the record's numbered references and retains every matching numbered item, including items with empty DOI lists. The comparison measures correspondence in the frozen data. It does not evaluate the contents of the cited papers.
