# September collection identifiers and taxonomic source citations

Of 151,616 eligible strain-to-NCBITaxon originals without a direct BacDive identifier in the subject, 151,558 come from BacDive and 58 from MetaTraits. Every original matches one physical row in its own finalized producer table, including all populated columns. The 58 MetaTraits originals carry the project’s inferred subclass relation. They have no matching collection-token owner in the frozen BacDive download. The previous taxonomy comparison measured 251,003 eligible originals, including 99,381 direct BacDive assignments and six other direct subjects. [September taxonomy cohort](https://github.com/CultureBotAI/EdgeMech/pull/390)

## BacDive field citations

The September collection identifier selects one raw record for 151,149 originals, two for 396 and three for 13. Eight single-record originals contain more than one matching token. The 151,141 remaining single-record, single-token originals qualify for the strict source-field comparison. Candidate fields and references remain individually attributable in the private report for shared deposits. The comparison uses the September executable’s token encoding and a protected whole-file lineage for the BacDive input. [Generating input evidence](https://github.com/CultureBotAI/EdgeMech/pull/406) · [Historical collection encoder](https://github.com/CultureBotAI/EdgeMech/pull/788)

| Evidence among the 151,141 single-record, single-token originals | Originals | Distinct identifiers |
| --- | ---: | ---: |
| One matching raw numeric taxon field | 150,062 | |
| DOI or PMID on that numeric field’s own reference | 0 | 0 |
| One species-name field matching the released taxon label | 113,721 | |
| Both numeric field and species-name field match | 113,658 | |
| Non-registry DOI on the matching name field’s own reference | 5,575 | 1,443 |
| PMID on the matching name field’s own reference | 4,731 | 1,099 |
| Taxonomy-registry DOI on the matching name field’s own reference | 8,874 | 1 |

All 5,575 name-DOI and 4,731 name-PMID originals share that field identifier and record/target pairing with an earlier direct BacDive original. On 3,508 of the 5,575, a name-field DOI also appears in the same record’s literal bibliography. Across all single-record owners, 77,720 originals have a literal bibliography DOI. The report tracks reference-item, bibliography and record-version DOI roles separately. These counts describe citation placement. Individual paper support and scientific review credit are outside the comparison.

## Deposit collisions and historical numeric selection

All claimant records select the released numeric ID on 150,394 originals. On 78, only some claimant records select it, and on seven none select it. These 85 deposits match the 85 collapsed rows in the separately retained disputed-claims table. The historical producer reconciles multiple assigned parents using taxonomy ancestry. The table also contains 439 suppressed deposits. The finalizer authenticates its released edges and nodes and four other audit files. The disputed-claims table has its own measured digest. It is outside that finalizer’s named files. Among single-node BacDive witnesses, zero literal taxon labels refer to two different released taxon IDs.

On 1,079 originals, no claimant has a numeric assignment that the historical selector would choose. The executable can reuse a name-keyed result or search species, genus, family, order, class, phylum and domain. Protected before/after snapshots name the same taxonomy database digest. The available log does not resolve the individual search or in-memory cache lookup for each row.

On 806 of those 1,079 originals, at least one literal raw rank equals the released node label. The matches comprise 455 genus, 171 domain, 82 family, 63 species, 17 class, eight order and ten with the same label at both genus and family. The other 273 have no literal rank match. Forty-three originals carry 17 non-registry DOI keys on the classification owning a uniquely matched domain field. Twenty-four originals have a linked PMID and 60 have a registry DOI on a uniquely matched rank. A citation on that parent identifies where the rank was recorded. The content of the paper and its support for the numeric assignment remain unassessed.

Two of the 17 domain-field DOI keys also occur among the 1,443 species-name keys. The union of these two literal source roles contains 1,458 keys. This is a count within the present cohort and does not extend the release-wide record-level union.

All 1,079 share the same raw record and target with one of 654 direct originals from the earlier cache investigation. Two are also the exact physical deposit originals that received a historical rejection for a cross-kingdom homonym. Their recorded decisions stay attached to those two occurrences. The other direct originals carry evidence at their original scope. [Historical cache investigation](https://github.com/CultureBotAI/EdgeMech/pull/418)

## Earlier accession evidence

The nine relevant partitions of the earlier accession audit identify the same record, subject token and collection field on 127,801 originals. They leave 350 ambiguous, six with an encoding-only discrepancy and 23,401 without a supported row. A further 58 are outside the earlier partition selection. The earlier record-bibliography flag is present on 126,613 originals and its collection-field DOI-or-PMID flag on 12,394. On 4,388 originals the latter coexists with a DOI on the current taxonomy-name field. The two fields have distinct source roles. [Earlier accession attribution](https://github.com/CultureBotAI/EdgeMech/pull/388)

## Reproduction

Run `scripts/adhoc/trace_bacdive_deposit_taxonomy_20261210.py` with `--root` pointing to the private evidence root and `--kg` to the September KG checkout. Write the one-original report with `--one --out`, reopen it, then pass it as `--verified-pilot` with a fresh output. The pilot binds a physical producer/release pair, an explicit numeric assignment without a citation and a separate classification owner with a uniquely resolved DOI/PMID. The full run rechecks that pilot against its actual member.

Use `compare_deposit_taxonomy_prior_accessions_20261210.py` with `--root` and the corresponding `--current` report to compare the earlier accession flags. Use `trace_other_deposit_taxonomy_producer_20261210.py` with `--root`, `--kg` and the full core result as `--source` for the separate MetaTraits source. Each runs one original first, then verifies it during the population run. For label and conflict counts, run `jq -f scripts/adhoc/profile_deposit_taxonomy_collisions_20261210.jq` on decompressed core JSON.

| Private reports | Pilot SHA-256 | Full SHA-256 |
| --- | --- | --- |
| Taxonomy field owners | `6e12e4363a066be17d87b50450ad46de94d02294d3150bee1a7a6f87686cec2c` | `d586980eb4c98c318675ca5e4aff14e486b957c378b3736a65158e3afd8fcf76` |
| Prior accession comparison | `39c623c6303fdab7b91779ced589998723027b25569dd251a6188510096ecf7c` | `34c4e5a7e21029989e4ba0d22f35406fb68a58ae3822d5f26e6d452daca4b24f` |
| MetaTraits producer | `3b0410f792fcbd740bee3df88f6201953a7aae039e1481bd8ba2afccec5514a7` | `56f95b3fc14151efe50890bfb55b2f25d960008f41c9077dda618954cde0b68c` |
| Missing numeric selector, raw ranks and earlier cache evidence | `88015cfeaac213eaa7284466771e580cf168b62701a785218126e0e9998db202` | `365d9e6757ce817f5f27a3538912e5e85b83d436267f815849d86569e8a3e9dc` |

The last comparison uses `trace_deposit_taxonomy_fallback_fields_20261210.py --root` with the evidence directory, `--source` with the complete core report and `--raw` with the frozen BacDive JSON. Its positive pilot exercises a family-level match and the historical direct-record lookup. Reopen that pilot before running the same command with `--verified-pilot`.
