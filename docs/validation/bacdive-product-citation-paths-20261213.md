# BacDive field citations for lactate, acetate and ethanol production

The September release contains 134 eligible BacDive originals with the signed production predicates METPO:2000202 (yes) and METPO:2000222 (no) for these three chemicals. Each has one matching raw metabolite-production field. In 107 originals, the numbered source for that field carries a DOI in the authenticated catalogue. These pairs cover 54 different works. The other 27 originals each have a numbered reference without a typed DOI. The frozen seven-map contains zero qualifying pairs on these 134 originals.

| Product | ChEBI | Positive originals | Negative originals | With a numbered-source DOI |
| --- | --- | ---: | ---: | ---: |
| Lactate | CHEBI:24996 | 38 | 3 | 29 |
| Acetate | CHEBI:30089 | 62 | 0 | 59 |
| Ethanol | CHEBI:16236 | 29 | 2 | 19 |

The canary, original 3243537, joins September physical line 3243538 and BacDive producer line 555319 on all 13 common columns. Its exact LF row digest is `15dbbb18529967cc9e59a3cd511bfbcdc6a3abb09de8078161e9a1a81fe0e7de`. The release gives a strain URL. Raw record 12272 contains a positive acetate-production field at `/12272/Physiology and metabolism/metabolite production/0`. Its own reference ID 27900 resolves to numbered item 3 and DOI `10.1099/ijs.0.63896-0`.

## Attribution

The reader authenticates the frozen release, supplier, raw records, scope and two SQLite main-file snapshots. For each eligible original it preserves the physical identity, every matching supplier line, the raw record and metabolite-production field pointers, the field’s own reference IDs and all matching numbered entries. An item matches on both the exact ChEBI ID and the production sign. The reader keeps singleton and array forms. It does not assign a parent section’s reference to an unreferenced production item.

The candidate set includes all typed DOIs reachable by these paths. For a single cited ID with multiple possible numbered entries, a conservative work must occur in each of those entries. Distinct IDs explicitly cited together contribute the union of their supported works. A DOI must then be supported at every possible matching field. A missing field in an alternative record contributes an empty set. The existing seven-map rows retain their original qualifications and an exact occurrence and row-hash check. The private report lists pair-level intersections and additions relative to its qualifying rows.

These links describe the attribution of a supplied database observation. They do not establish that an article independently verifies the phenotype, that an assessor read it, or that the individual edge received scientific approval. The counts cover these two predicates and three chemical identifiers on the BacDive source only. The ordinary MetaTraits original 295304 has its own provenance.

## Verify the canary, then reproduce the full report

Use the September KG-Microbe checkout and the existing directory holding the frozen citation databases and scope shards. Each output filename must be new.

```sh
python scripts/adhoc/bacdive_product_citation_paths.py --kg "$KG_ROOT" --evidence "$EVIDENCE_ROOT" --pilot --out pilot.json
jq -e '.eligible == 1 and .rows[0].ordinal == 3243537 and .rows[0].conservative_dois == ["10.1099/ijs.0.63896-0"]' pilot.json
python scripts/adhoc/bacdive_product_citation_paths.py --kg "$KG_ROOT" --evidence "$EVIDENCE_ROOT" --out full.json
```

Verified report SHA-256 values are `ac7eea327fe145aefce26dbfc630ac63371da76856fff602f6edd038a4c2cb14` for the canary and `a1e1769ac84db79bb0b6271bb45b5f02b4c9f9c91b38217110395765dc985299` for the full report. An independent physical and source replay reproduced all 134 ordinal, occurrence, LF hash, raw-record index, field pointer, owner, numbered-pointer and typed-work rows.

## Work-level coverage at the 1,104 census

The coverage reader uses the pinned case report and the two prior work tables in the evidence directory. It compares all retained cohort identities at 1,103 and 1,104. The only permitted difference is the independently documented ordinary MetaTraits addition 295304. The reader verifies that this original has zero qualifying seven-map or unique-catalogue field pairs. Its source and predicate also place it outside the BacDive oxygen supplement. The DOI pilot exercises a linked original in the mixed census.

```sh
python scripts/adhoc/bacdive_product_citation_coverage_20261213.py --evidence "$EVIDENCE_ROOT" --roster registered --doi 10.1099/00207713-46-1-183 --out coverage-pilot.tsv.gz
python scripts/adhoc/bacdive_product_citation_coverage_20261213.py --evidence "$EVIDENCE_ROOT" --roster registered --out coverage-registered.tsv.gz
python scripts/adhoc/bacdive_product_citation_coverage_20261213.py --evidence "$EVIDENCE_ROOT" --roster publisher-inclusive --out coverage-inclusive.tsv.gz
```

For a comparison across Python versions, hash the decompressed UTF-8 TSV bytes with `gzip -cd coverage-registered.tsv.gz | shasum -a 256` and repeat for the publisher-inclusive file. Supported Python versions can write different gzip headers for the same TSV.

| Work roster | Keys | SHA-256 of decompressed TSV | SHA-256 of the verified gzip in Python 3.13 |
| --- | ---: | --- | --- |
| Registered | 85,175 | `7c0076e948a28226f2d6cbdf9ff8efcdbcfb63f832d6fb01cfe4ed86ba5050c2` | `937f4d217259b2b7cb6e68e56eb4cac2e9ac3f4f21e49a6e657bc4c319460b0d` |
| Publisher-inclusive | 85,186 | `58ac24633ae626675808eb1b9e5d4a5bf83c6a40e5cd720977361d3ef5ab8ed8` | `1647913ac5a26b6c2d43b7cb1afa83dd2af8e9960aa88ea22fb299a3078e5851` |
