# Released BacDive EC field citations

`report_bacdive_ec_field_citations.py` joins the pinned September projection of
495,501 physical originals on 89 EC objects to a complete signed physical citation
lookup and its authenticated review cohort. Run a single original through the same
reader before running the full report.

```sh
python scripts/adhoc/report_bacdive_ec_field_citations.py \
  --projection "$release_ec_ordinals" --database "$physical_lookup" \
  --database-sha256 "$lookup_sha256" --cohort "$cohort_sqlite" \
  --ordinal "$original" --out "$pilot_directory"
```

Omit `--ordinal` for the full output and specify a new destination. The reader
publishes complete files together. The projection contains the original, EC object
and signed primary predicate. Its fixed digest pins the September release comparison.
The lookup supplies the field DOI, indexed article alias, physical row identity,
eligibility and review membership.

The totals and EC tables include originals without field citations. The work and
EC/work tables contain only cited originals. A literal pair counts an original and
one source DOI spelling. An indexed pair counts that original once for the article.
Rows for different EC objects can share an indexed work. The per-work table folds
those rows and retains every distinct source spelling. Positive and negative counts
use the released predicates for shows activity of and does not show activity of.

Mixed, public M5 and registered M5 columns follow nested documented membership.
The M1 six-axis column uses the explicit `m1_only_six_axis` role. The strict column
counts field links that also match the reviewed literal DOI, indexed work, physical
occurrence and row digest. The other membership columns describe coverage of a
documented original. The report awards no individual assessment or reading credit.
