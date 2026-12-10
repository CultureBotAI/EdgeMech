# Indexed abstracts for the underlying BacDive compiler references

Europe PMC supplied nonempty indexed abstracts with matching article DOI and PMID for **3,520 of 3,527 candidate papers**, covering **11,134 of 11,154 originals**. Against the earlier offline article-access comparison, 10,931 originals gained underlying candidate text, 203 already had text and 20 still lack it. The current reference lookup identifies the candidate article. It does not establish that the historical compiler used it or that the article supports the field value. [Earlier article-access baseline](https://github.com/CultureBotAI/EdgeMech/pull/804)

| Current candidates per original | Originals | All candidates have abstracts | No candidate has an abstract |
|---|---:|---:|---:|
| One | 11,136 | 11,116 | 20 |
| Two distinct candidates | 18 | 18 | 0 |

The 18 ambiguous originals retain both candidates. Counting each candidate separately gives 11,172 original-to-article links. The frozen numbered-reference comparison and the strain's own bibliography provide different evidence for those links.

| Earlier numbered-reference evidence | DOI in the strain's frozen bibliography | Candidate links | Links with an exact abstract |
|---|---|---:|---:|
| Same record | Yes | 103 | 103 |
| Same record | No | 3 | 3 |
| Other record only | Yes | 32 | 32 |
| Current reference lookup only | Yes | 10,708 | 10,708 |
| Current reference lookup only | No | 326 | 306 |

All 3,263 candidate links with an exact strict compilation-dataset article match have an abstract. Separately, all 69 links with a named-movement-mode dataset match and all 256 structure-only matches have one. The remaining 7,584 candidate links have no matching dataset lead at those tiers, and 7,564 have an abstract. These counts concern accessible source text.

The September compilation records contain 3,527 distinct reference numbers across 11,154 physical Gram-stain, shape and motility originals. The dated DSMZ lookup supplies one current DOI per reference number. Of those DOI strings, 3,472 already had a literal DOI–PMID match in the frozen MED reconciliation, and 48 more had exact MED records in the December 10 registry check. Five other DOI strings had Crossref registrations only, and two remained unresolved on both exact registry lookups. None of those seven supplied a PMID to this lookup. [DSMZ occurrence comparison](https://github.com/CultureBotAI/EdgeMech/pull/798), [55-source bibliographic check](https://github.com/CultureBotAI/EdgeMech/pull/800)

The reader reopens the prior 34 field MED responses, the six earlier publication responses, and the saved official CORE searches in the 20:53 M1 catalogue. It joins MED source, PMID and normalized DOI before associating an abstract with a candidate article. The one-original live control returned an indexed abstract of 2,024 characters. Its identity, full abstract digest and raw response were independently reopened before the remaining serial requests, which each requested at most 100 PMIDs. Responses and per-occurrence evidence stay private. [Europe PMC REST API](https://europepmc.org/RestfulWebService)

Of the 3,520 matching articles, 37 reused the field MED responses, six reused the earlier publication responses and one reused another saved M1 CORE record. The 36 new requests covered the other 3,476 identifiers and returned all 3,476. The 20 uncovered originals are the 14 with Crossref-only DOI strings and the six with neither exact bibliographic identity.

## Reproduction

Use the private source workspace, the retained M1 catalogue objects and a private output directory with the saved response files. Both commands replay offline. An explicit `--fetch` is required for new requests.

```sh
python scripts/adhoc/compiler_med_abstract_access_20261210.py --root "$source_root" --library "$library" --out "$private_output"
python scripts/adhoc/compiler_med_abstract_access_20261210.py --root "$source_root" --library "$library" --out "$private_output" --full
```

The private output includes each returned article identifier, response and abstract digests, explicit missing results, candidate-specific source roles, and the release identity of each original. A candidate abstract can describe a different strain, distinguish several strains, or omit the relevant field. Article access alone adds zero scientific assessments. [Earlier offline coverage comparison](https://github.com/CultureBotAI/EdgeMech/pull/804)

| Private artifact | SHA-256 |
|---|---|
| One-original report | `7086b0d0fdf81a72f5d795990231355bcd6a998853b6a0430e5aedb632e08bdb` |
| Full occurrence report | `8ac67a6f1c451714c9b27ad29336ff37fe1316c7fdcdf75b54828071ed6cc263` |
| Archive of 36 new source responses and their manifest | `959893982509218d365598ddf73121874ac478a5485863aff55be69331b0b0ab` |
