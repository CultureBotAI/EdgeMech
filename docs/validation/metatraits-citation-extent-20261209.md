# Two sources account for 7,783,164 occurrences outside the measured citation routes

The September release has 11,472,897 eligible occurrences outside the graph, explicit BacDive, collection-accession and measured MicrobeDecoder citation routes. MetaTraits accounts for 4,365,897 and GTDB-MetaTraits for 3,417,267. Together they account for 67.84% of that residual. A source can still have papers or historical reviews discoverable by other means. [Original eligible census](eligible-citation-routes-20261209.md) · [Later union](https://github.com/CultureBotAI/EdgeMech/pull/472)

| Original primary source | Eligible | Strain namespace in subject | Strain namespace in object | Simple collection form in either endpoint | Compound collection form in either endpoint | Outside measured routes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `infores:metatraits` | 4,365,897 | 5,704 | 0 | 0 | 0 | 4,365,897 |
| `infores:gtdb-metatraits` | 3,417,267 | 0 | 0 | 0 | 0 | 3,417,267 |

The original citation census found zero ontology exclusions, zero graph citation text and zero explicitly linked BacDive bibliography leads for each of these sources. The later simple and compound routes require a `kgmicrobe.strain:` subject or object whose entire identifier matches the corresponding collection grammar. For MetaTraits, none of the 5,704 subject occurrences meets either grammar. The 14,244 additions from the versioned assembly study come from MicrobeDecoder. These three checks preserve the original per-producer counts across the later union. [Simple collection route](https://github.com/CultureBotAI/EdgeMech/pull/388) · [Compound route](https://github.com/CultureBotAI/EdgeMech/pull/398) · [Assembly route](https://github.com/CultureBotAI/EdgeMech/pull/472)

The check reads the original subject, object and primary knowledge source and counts each occurrence once. Full mode verifies every byte of the 17,637,435-row release edge file against `e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a`. It reconciles both full-source totals to #335's exact all-eligible, previously uncovered denominators. The earlier morphology comparison provides an entry point for an individual evidence search. Its 10,601 occurrences and matching raw species summaries have separate, narrower scope. [Morphology comparison](https://github.com/CultureBotAI/EdgeMech/pull/342) · [Historical input files](https://github.com/CultureBotAI/EdgeMech/pull/473)

The two public JSON files contain counts, input digests and the previously published control ordinal. The replay accepts an existing output with identical bytes. [Reopened individual control](metatraits-citation-extent-canary-20261209.json) · [Reopened full count](metatraits-citation-extent-full-20261209.json)

## Reproduce

Set `KG` to the KG-Microbe checkout with the frozen September 29 merged TSV. Point `UNION` at #472's verified full JSON (`3c08e47e0fe03e758449f3ebb2ac372d10b7a786c6cfe513e44bb9da86e7a52e`) and `OUT` at a private output directory. The one-occurrence run reopens #342's original row 649,340 with SHA-256 `83030d27e384dec17299e840571297dfcb6b29559d87f3294bf0deda94c26c92`. Only full mode authenticates the complete original TSV. [Streaming counter](../../scripts/adhoc/count_metatraits_accession_endpoints_20261209.py)

```sh
extent() {
    python scripts/adhoc/count_metatraits_accession_endpoints_20261209.py --kg "$KG" \
        --baseline docs/validation/eligible-citation-routes-full-20261209.json \
        --union "$UNION" --phase "$1" --output "$OUT/$1.json"
}
extent canary &&
    printf '%s  %s\n' 11c5be19020bd83f0d3d615e0e1e679ae6acde7def7d0106f455031bad91d7a7 "$OUT/canary.json" | shasum -a 256 -c - &&
    extent full &&
    printf '%s  %s\n' 5a1c867b59449f36eeae13d69875f79c71a913447e4f01b77bf23ccfd977a24a "$OUT/full.json" | shasum -a 256 -c -
```
