# Numbered citations for the BacDive anaerobic phenotype

The frozen producer maps the literal `anaerobe` to `METPO:1000603`. Each of the 4,954 eligible September BacDive phenotype edges with this object matched one native record and one supplier row on all shared columns. The named oxygen field and a General keyword can both produce the same edge. The merged edge does not identify which path the compiler selected.

| Numbered-reference outcome | General only | Structured only | Both native positions | Total originals |
|---|---:|---:|---:|---:|
| One typed literal DOI on every reference | 38 | 37 | 60 | 135 |
| One DOI on some references | 0 | 6 | 547 | 553 |
| Multiple literal DOIs | 0 | 0 | 10 | 10 |
| No typed DOI | 151 | 138 | 3,967 | 4,256 |

The real water-kefir source control had three matching native positions. The General keyword and one structured observation cited the species paper. A second structured observation cited a culture catalogue URL. Its DOI is retained as partial. One other native record had a scalar General keyword, a structured match, and no DOI. Every keyword contributing to the 135 agreements had an array index. General keyword citations come from the enclosing section. Of the 38 General-only agreements, 35 identify the same taxonomic revision. These links establish bibliographic ownership; paper-level measurement and reading require individual evidence.

At the 1,112-original cutoff, the 135 agreement pairs on 43 literal keys have zero physical overlap with the previous signed map or the five separately tracked Li candidate pairs. They add 135 to the eligible signed union, now 280,307 pairs, or 280,309 with the two remaining Li candidates. All 43 keys already occurred in the signed map. The 3,387 literal DOI keys correspond to 3,386 indexed articles under the established alias reconciliation.

No newly agreed pair belonged to an enrolled cohort. The signed map contains 309 physical-original–literal-DOI pairs on 172 keys in the mixed M1/M5 census, 164 on 62 in public M5 and 152 on 52 in registered M5.

Run the three commands documented for the [preceding aerobic layer](bacdive-aerobe-numbered-citation-coverage.md) with `--endpoint METPO:1000603`; the intermediate jq classification uses the same filter. The source pilot uses the water-kefir partial case. The export pilot uses the taxonomic-revision DOI with 35 General-only agreement pairs. The registered and publisher-inclusive full downloads retain their entire 105-column predecessor and append 28 role and union columns. Projecting columns 1–105 and recompressing with `gzip -nc` restores each predecessor’s TSV and gzip bytes.
