# September collection-to-TaxID citation evidence

The lookup joins the 151,558 eligible BacDive collection-subject taxonomy originals to the NCBI Taxonomy bibliography in the archived build input. It preserves the earlier physical release and producer witnesses and the precise BacDive field or reference item behind each identifier. The earlier comparison also includes 58 MetaTraits originals; the new lookup retains their identities in a separate excluded-source table. [Collection assignments](https://github.com/CultureBotAI/EdgeMech/pull/794) · [Deposit field sources](https://github.com/CultureBotAI/EdgeMech/pull/788) · [Archived NCBI citation source](https://github.com/CultureBotAI/EdgeMech/pull/865)

An operator can retrieve one original by physical ordinal. Its packet contains the recorded deposit token, field and reference candidates for each claimant, the selected numeric TaxID and matching classification fields, and the complete raw DOI occurrences for the candidate records. Reference, bibliography and record-version identifiers retain their distinct roles. A unique field reference on one of several candidate records remains possible evidence. Rank fallback, normalization evidence, disputed deposit mappings and earlier historical judgments remain identifiable where present.

A separate table attaches each native citation to the TaxID explicitly listed in the NCBI archive. Each association retains its member line, digest and position in the list. The lookup measures the released TaxID literally and retains the archived status and redirect for retired targets. The documented PubMed and MedLine columns remain separate, including where a MedLine number also occurs in a BacDive PMID field. A native citation establishes taxon bibliography. It does not establish paper support for a collection assignment or a scientific assessment.

Run the maintained reader on the private source directories. Reopen the one-original pilot before expanding the cohort. The operator export accepts a full digest from the receiving manifest.

```sh
reader=scripts/adhoc/trace_collection_taxid_citations_20261211.py
python "$reader" --root "$EVIDENCE" --kg "$KG" --guards "$GUARDS" --pilot --out "$PILOT"
python "$reader" --root "$EVIDENCE" --kg "$KG" --guards "$GUARDS" --verified-pilot "$PILOT" --out "$FULL"
python scripts/adhoc/read_collection_taxid_citations_20261211.py --full "$FULL" --sha256 "$FULL_SHA256" --ordinal "$ORDINAL" --out "$PACKET"
```

## Population and source scope

The 151,558 collection originals and the 99,381 direct BacDive originals in the earlier lookup have zero shared physical ordinals or occurrence identifiers. All 24,610 distinct released collection TaxIDs also occur in the earlier direct family. The additional coverage is the link from each distinct collection original to the eligible source fields and the archive bibliography for its target.

| Archive measure | Count |
| --- | ---: |
| Collection originals whose literal target appears in the citation member | 120,107 |
| Collection originals whose literal target has no citation membership | 31,451 |
| Distinct collection TaxIDs with a citation | 16,525 |
| Distinct citation records listing a collection TaxID | 15,388 |
| Explicit taxon-to-citation memberships | 27,966 |
| Originals with a nonzero native MedLine number | 84,592 |
| Distinct nonzero native MedLine numbers | 11,318 |
| Nonzero identifiers in the documented native PubMed column | 0 |

The BacDive source has 151,141 single-record, single-token assignments, eight assignments with two or more tokens on one raw record, and 409 assignments with two or three claimant records. The native citation counts above include those ambiguous assignments because they concern the released taxon target. The per-original packet keeps the possible deposit references separate.

The supplementary count of originals with a native citation and no qualified field DOI uses the union of strictly attributed deposit, numeric, species-name and disambiguated rank DOIs. It includes the recorded registry DOI on both name and rank fields. Among originals with no qualified field DOI, a separate count identifies those that still have a possible deposit DOI on a candidate owner. Raw record bibliography, record versions and NCBI taxon bibliography keep their own roles.
