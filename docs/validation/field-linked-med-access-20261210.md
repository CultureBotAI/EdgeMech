# Reported access to field-linked BacDive citations

The frozen Europe PMC responses contain 38,287 exact DOI/PMID pairs covering 38,286 distinct DOI keys. Of the 3,300 keys that at least one BacDive field links to through an unambiguous reference item, **66 were flagged open access, 110 had a PDF flag and 65 had both flags on the same provider record**. A DOI can occur in more than one strain or raw source role. The table assigns each DOI to its full combination of roles and counts it once.

| Raw BacDive roles | DOI keys | Open access | PDF flag | Both |
| --- | ---: | ---: | ---: | ---: |
| Bibliography only | 34,985 | 6,334 | 10,967 | 6,293 |
| Bibliography and field-linked reference | 3,199 | 52 | 89 | 51 |
| Field-linked reference only | 101 | 14 | 21 | 14 |
| Reference item without a linked field | 1 | 1 | 1 | 1 |
| **Total** | **38,286** | **6,401** | **11,078** | **6,359** |

Screening all reference items with both flags yields 66 keys. One is a database-methods citation whose reference item recurs without a record-local link from any field. Separately, one field-linked open-access key lacks a PDF flag. A food-title search over the 65 field-linked keys with both flags therefore covers a small subset of the corpus. Establishing which articles document a food isolate and directly report a particular strain result requires checking the article and the matching BacDive record.

The counts reuse the [frozen raw-role assignment](https://github.com/CultureBotAI/EdgeMech/pull/735) and the [archived MED responses](https://github.com/CultureBotAI/EdgeMech/pull/748). The flags describe provider metadata at that cutoff. Physical holdings have a separate library inventory.

Run `scripts/adhoc/cross_tabulate_bacdive_med_field_access_20261210.py` with `--fields` and `--med` pointing to the two enrolled reports. Run once with `--one-doi` selecting a field-linked exact pair with both flags and `--out` pointing to the private pilot. Reopen the pilot, then supply it via `--pilot` and select another output path for the full result. Its aggregate SHA-256 in this replay is `27575cba4c9e885c61ab8cd23a983d2229422981a2c80a24a3e537411d48d4bd`.
