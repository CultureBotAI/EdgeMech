# DataCite registration of frozen StrainInfo keys

The September BacDive typed citation inventory contains 46,260 distinct normalized identifiers matching the StrainInfo versioned DOI pattern. The naming-rule audit included a DataCite registration as a control. Two other retained single-record checks identified distinct frozen keys. The whole-cohort registry comparison uses the original verified 84,671-key roster. [Naming rule and source audit](https://github.com/CultureBotAI/EdgeMech/pull/432) · [Release witnesses](https://github.com/CultureBotAI/EdgeMech/pull/747)

The [reader](../../scripts/adhoc/check_straininfo_datacite_registration_20261210.py) splits the frozen keys into exact suffix queries restricted to the 10.60712 registration prefix. It requests the DOI, the DataCite type fields and the registered landing URL. For each retained response it checks the echoed query, complete result count, one-page boundary, both copies of the DOI, and membership in the requested group. It records an absent key separately from records with another type or landing URL. Requests ran serially with a one-second pause between groups. [DataCite search](https://support.datacite.org/docs/queries) · [Sparse field selection](https://support.datacite.org/docs/api-queries) · [Anonymous rate limit](https://support.datacite.org/docs/rate-limit)

The fresh single-key control confirmed a Dataset with the expected StrainInfo landing identifier. The first finite query returned all 200 requested versioned keys, each with the same two checks verified. The 66,084-byte source page has SHA-256 `40438d0acceddd521bf282e3b107b72daeadae8125d964fd7464b503341a3989`. The retained URL links the DOI to its numeric StrainInfo record. The registry snapshot does not measure landing-page availability, strain properties, article access or scientific review.

## Reproduce the comparison

Set `ROSTER` to the frozen normalized DOI list and `PAGES` to the private directory containing the sparse JSON responses. Set `OUT` to an existing private output directory. The default is an offline replay.

```sh
python scripts/adhoc/check_straininfo_datacite_registration_20261210.py \
  --roster "$ROSTER" --directory "$PAGES" --phase single --out "$OUT/one.json.gz"
python scripts/adhoc/check_straininfo_datacite_registration_20261210.py \
  --roster "$ROSTER" --directory "$PAGES" --phase page --out "$OUT/first.json.gz"
python scripts/adhoc/check_straininfo_datacite_registration_20261210.py \
  --roster "$ROSTER" --directory "$PAGES" --phase full --out "$OUT/full.json.gz" \
  --archive "$OUT/sparse-pages.tar.gz"
```

The full report records the exact keys requested on every page. The archive contains the original sparse responses, including the single-key control. DataCite releases its registry metadata under CC0. [DataCite metadata license](https://support.datacite.org/docs/harvesting-datacite-doi-metadata)
