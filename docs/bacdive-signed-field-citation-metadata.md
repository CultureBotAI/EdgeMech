# September signed field citation metadata

This offline lookup covers all eligible September BacDive originals with predicate `METPO:2000028`. Each original retains its release identity, matching physical producer positions, and the candidate positions in the historical raw record. Candidate DOI and PMID identifiers come from a reference token on the matching source item that resolves to one reference in the same record. The lookup keeps the other record-level, reference and bibliography identifiers under their own roles.

The generator and property map determine the family and its native field selector. The release eligibility bitmap and the complete release, producer, raw and citation-catalog inputs are hash checked. A single source field qualifies its own linked identifiers. For several candidate fields, the output keeps every alternative and measures any DOI found on all of them. Matching candidate positions alone does not establish which source item supplied a particular historical edge.

Set `ROOT` to the retained EdgeMech inputs directory, `KG` to the matching KG-Microbe checkout and `OUT` to the private output directory. Run the control in the project Python environment first.

```sh
export PYTHONPATH=src
python scripts/adhoc/bacdive_signed_utilization_sources_20261211.py \
  --root "$ROOT" --kg "$KG" --out "$OUT"
```

Reopen `pilot.jsonl.gz` and `pilot-verification.json` to confirm the single producer, native reference and DOI. Supply the measured SHA-256 of the latter with `--full --pilot-verification "$PILOT_SHA"` on a second invocation. The full reader reproduces the persisted control before expanding, checks the pinned earlier publication-specific subset, and writes `originals.jsonl.gz` and `verification.json`.

The companion `compare_signed_utilization_coverage_20261211.py` reads this family's frozen lookup from its retained input-tree location and the eleven-family, variable-field and catalogue-category reports. Use its `--help` for inputs. First write a one-original control, reopen it, then use `--verified-pilot` to write the full key comparison. It checks physical identities against both smaller cohorts, reports new keys separately for qualified and possible links, and identifies previously possible keys that acquired qualified evidence. Its reports measure citation metadata. They add zero scientific assessments.
