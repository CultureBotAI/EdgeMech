# September BacDive strain-to-TaxID citation sources

The private lookup covers 99,381 eligible original strain-to-NCBI TaxID occurrences from BacDive. It reuses the independently verified physical release rows, producer rows, raw name and numeric owners, reference items and DOI spans from [the direct taxonomy audit](https://github.com/CultureBotAI/EdgeMech/pull/390). The subsequent [build-input verification](https://github.com/CultureBotAI/EdgeMech/pull/406) binds the historical BacDive download and archived producer source. The two September raw guards also carry the same official NCBI taxdump digest. This establishes source versions at build boundaries. It does not attest each historical file open.

In that NCBI archive, 57,226 originals point to a TaxID explicitly listed in one or more native citation records. They cover 16,568 of the 24,673 distinct released TaxIDs and 15,424 distinct citation records. Of the 57,226 originals, 55,394 lack a uniquely linked non-registry DOI or PMID on either matching BacDive classification or numeric field. The new leads belong to the NCBI taxon. For the remaining 42,155 originals the native citation member has no entry listing their literal target. Status at this snapshot is active for 99,086 originals and merged for 295. The lookup preserves the archived redirect and queries the released target literally.

The taxdump README defines distinct PubMed and MedLine columns. Every selected native citation record has zero in its documented PubMed column. The MedLine column contains 11,343 distinct nonzero numbers across 44,277 originals. On 1,053 originals this decimal token also occurs as a typed PMID in a separately bound BacDive classification reference. The two fields keep their original namespaces. The native citation key, citation text, URL, member line and SHA-256 remain available for identity checks.

| DOI scope | Distinct source values | Exact matches to the 84,671-key typed BacDive roster |
|---|---:|---:|
| Matching BacDive numeric field | 0 | 0 |
| Matching BacDive species-name field, excluding the registry DOI | 1,449 | 1,449 |
| Matching species-name field, registry DOI | 1 | 1 |
| Any typed reference on the strain record | 49,661 | 49,661 |
| Bibliography anywhere on the strain record | 38,209 | 38,209 |
| Record-wide union of those two typed roles | 84,671 | 84,671 |
| BacDive record-version DOI | 99,381 | 0 |
| Raw NCBI citation text or URL DOI-shaped token | 2,009 | 687 |

The character spans preserve native punctuation. An exact match to the BacDive roster is an existing identifier spelling; the other 1,322 native values remain literal lookup candidates. The source records also retain the two untyped BacDive mentions separately. The older numeric selector supplies the released ID on 98,574 originals. All 807 without a selected numeric identifier have a prior taxonomy-cache witness, including one with an earlier independent rejection. Source preparation preserves that prior status. It adds zero scientific assessments.

To construct the lookup, run the maintained trace script with the frozen private evidence root, KG checkout, historical raw-guard directory and a new private output path. Verify the saved single-original result before repeating the command with `--verified-pilot` to expand. To retrieve one original locally:

```sh
python scripts/adhoc/read_bacdive_direct_taxid_citations_20261211.py \
  --full "$FULL" --ordinal "$ORDINAL" --out "$PRIVATE_OUTPUT"
```

The output includes each linked raw record, native taxon, taxdump citations and input digests. Each raw field match refers to its matching-index array in the preserved numeric or classification projection. Omit the ordinal to read the qualified population counts and representative controls.

The source preserves original whitespace in citation URLs. The population readback slices each native DOI from the saved column at its original offsets. An additional one-original mode (`--source-control-ordinal`) allows local replay of a leading-whitespace source from the same authenticated inputs. The six-original control for a repeated native DOI refers to an exact name-field DOI and an independently matching numeric target. The numeric field has no DOI. [Source offsets](https://github.com/CultureBotAI/EdgeMech/issues/866) · [Field-role label](https://github.com/CultureBotAI/EdgeMech/issues/867)
