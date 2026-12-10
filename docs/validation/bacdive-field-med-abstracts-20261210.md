# Abstract access for field-referenced BacDive citations

On 10 December 2026, Europe PMC MED records supplied nonempty abstract text for 3,299 of 3,300 DOI keys with a record-local field reference and a previously verified PubMed identity. The retrieved DOI and PMID agreed for every enrolled key. One matched publication had no indexed abstract. Of the 3,299 with text, 3,263 lacked a separately catalogued abstract, PDF or full-text item on both M1 and M5 in the 20:00 UTC holdings snapshot. The private source responses preserve the actual abstract strings, including any provider markup. [Europe PMC REST service](https://europepmc.org/RestfulWebService)

## Coverage of September release originals

Each original is a distinct physical release occurrence. A publication contributes only when its DOI is attached to the relevant BacDive field. The holdings comparison checks **all** literal field DOIs on that original, including DOIs outside this MED cohort.

| Field | Originals | With a literal field DOI | With exact CORE abstract | With 20:00 held text | With CORE abstract and no 20:00 held text |
|---|---:|---:|---:|---:|---:|
| Shape | 15,576 | 7,111 | 6,981 | 3,757 | 3,235 |
| Gram stain | 15,615 | 7,319 | 7,195 | 3,914 | 3,293 |
| Motility | 14,422 | 6,757 | 6,636 | 3,654 | 2,993 |
| **Total** | **45,613** | **21,187** | **20,812** | **11,325** | **9,521** |

The two routes together supply citation text for 20,846 originals. Among the 21,187 with a literal field DOI, 341 lack text through either route. Multiple originals can cite the same paper. These counts establish source access and add zero scientific assessments.

## Citation identity and observation scope

The frozen role inventory identifies 3,199 enrolled DOI keys with both a field link and a bibliography mention and 101 with the field link only. Among the 3,300, a retained example places the matched PMID on the very same raw field-reference item for 2,548 keys. For the other 752 the report preserves the DOI/PMID item and the field-owner example separately. This distinction matters when preparing an individual field for review. The earlier article-index flags identified 66 open-access publications and 110 with a PDF flag, with 65 in both groups. Those flags describe the index. Local holdings count only rehashed abstract, PDF or full-text payloads from each host. [Same-item citation inventory](https://github.com/CultureBotAI/EdgeMech/pull/522), [MED access flags](https://github.com/CultureBotAI/EdgeMech/pull/757), [three-family holdings comparison](https://github.com/CultureBotAI/EdgeMech/pull/768)

The audit checked six previously retained CORE responses for reusable records. Five enrolled records matched both identifiers. The first live request used one PMID tied to one original. Its saved response and resulting original-level citation match were reopened before the serial expansion. Thirty-three more requests covered the remaining 3,294 PMIDs, with at most 100 PMIDs per request. The run consequently retained 34 new response pages for 3,295 PMIDs. The comparison records the returned DOI, PMID, abstract digest and response digest separately. A missing or different article identifier cannot provide abstract credit. The live canary tested one successful identity, disk persistence and the field join. Completeness and identities for the rest were checked on the actual saved responses.

## Offline replay

Use the source workspace containing the hash-pinned role, MED, holdings, same-item, three-family and earlier CORE inputs. The private output directory contains the 34 saved response files under `responses/`. With both directories present, these commands use no network. The second rechecks the one-original report before computing the full result.

```sh
python scripts/adhoc/field_med_abstract_access_20261210.py --root "$source_root" --out "$private_output"
python scripts/adhoc/field_med_abstract_access_20261210.py --root "$source_root" --out "$private_output" --full
```

| Private artifact | SHA-256 |
|---|---|
| One-original report | `3124d1c68bae82f893c3367037712303fc91234f2ab505c3a461b41ef1f32a02` |
| Complete report | `def4a0bf57771559ac05989246a86b08b5a8becb8c7e2b1eedcbbe401c391a50` |
| Archive of 34 new provider responses and their manifest | `96f44958a3cb07306ccf33495a6c83a4b2379a0df856d4b2d6860f3e28cf9ff2` |
