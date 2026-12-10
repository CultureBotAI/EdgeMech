# Independent title records for twelve historical DOI assignments

The twelve historical DOI candidates outside the previous title-check sources cover 89 distinct September originals. Crossref returned twelve journal articles. Their normalized titles, including one separately registered subtitle, match all twelve native citations. Eleven also match the first author and year directly. The remaining citation has a damaged byte in its first author’s surname. The title, two coauthors, year, volume and first page identify the work. One historical search result misspelled a title word that agrees between the registered record and the native citation.

The historical search selected seven candidates (59 originals) through Europe PMC and five (30 originals) through Crossref. The new check looked up the DOI itself, requesting only bibliographic fields. For the latter five, the historical search and the new lookup share a registry. The returned records identified no additional correction notice or version relationship in the requested fields. Combined with the preceding 24 confirmed candidates, the title checks identify 36 primary citations across 267 original occurrences. The two previously identified correction notices account for the other 11 of the 278 historical assignments. The 185 literal DOI occurrences have their own provenance. These counts describe bibliographic identity. Scientific review credit is zero. [Preceding title check](https://github.com/CultureBotAI/EdgeMech/pull/756)

The single-record lookup was repeated after the first request omitted the subtitle field. The corrected response and its registered local object matched before one further request for the eleven remaining records. The private report retains the original citation bytes, release row identities, historical assignments and registry fields. Both accepted source responses were registered locally with deferred publication.

| Evidence | SHA-256 |
| --- | --- |
| One-record response including subtitle | `cd4934be32f450b0cf84bbec153f91e9c1c3337588084ac34b149545a6ac9094` |
| Eleven-record response | `a7276c6949d1cd34ff5bfdaa04015d241954462db22a8beae366090690b42e0d` |
| Private pilot covering four original rows | `e7a4005221d0f5ec54c2d9b83dcbcd757f6bee7b87cbb8854f0cd5047578368b` |
| Complete private report | `1fc62b98fdf29017120e72bddb33bfc5fe37712235375b414c668a5c188b94e0` |

Run `scripts/adhoc/check_remaining_microbedecoder_titles_20261210.py` with the #756 title map, qualified cohort report and enrolled original occurrence file. Use `--part pilot` with the first response and a private output path. Use `--part remainder` with the second response, `--verified-pilot` and a separate output path to reproduce the complete report. Omitting the response and output prints the exact query URL without making a request.
