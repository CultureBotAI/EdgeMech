# One incorrect local designation in the KG-Microbe 20260929 release

The name of `kgmicrobe.strain:bacdive_140893` should use `5GH18-14` for the *Lysobacter terricola* type strain. The two culture collection accessions, KACC 16954 and JCM 30862, agree across sources. The [candidate correction](bacdive-140893-node-name-candidate.json) changes one name in a private reconstruction. It awaits adjudication. [EdgeMech issue 318](https://github.com/CultureBotAI/EdgeMech/issues/318)

## Source evidence

The raw BacDive snapshot contains record 140893 once, at zero-based array index 63805 among 99,392 records. The following JSON pointers are relative to that record. The raw file SHA-256 is `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2`.

| Raw field | Nomenclature evidence |
| --- | --- |
| `/Name and taxonomic classification/strain designation` | `5GH218-14` |
| `/General/strain history/history` | Ends in `5GH18-14.` under source reference 67770 |
| `/External links/culture collection no.` | Exact value `KACC 16954, JCM 30862` |

The formal “Description of *Lysobacter terricola* sp. nov.” in Kim et al. identifies the type strain as 5GH18-14 and gives KACC 16954 and JCM 30862. The JCM deposit catalogue independently records the same designation and cross-references KACC 16954. The abstract opens with a third string, 5GH22-11. Its relationship to the type strain is unresolved. The live BacDive page also displays the 5GH218-14 spelling. [Primary article, DOI 10.1099/ijsem.0.000893](https://doi.org/10.1099/ijsem.0.000893) · [Full article uploaded by coauthor Jae-Hyung Ahn](https://www.researchgate.net/publication/290443095_Lysobacter_terricola_sp_nov_isolated_from_greenhouse_soil) · [PubMed abstract](https://pubmed.ncbi.nlm.nih.gov/26763907/) · [JCM deposit](https://www.jcm.riken.jp/cgi-bin/jcm/jcm_number?JCM=30862) · [BacDive record](https://bacdive.dsmz.de/strain/140893)

## Where the spelling entered the graph

The release manifest and both TSV member hashes were verified during a scan of 3,354,500 node rows and 17,637,435 edge rows. The scan compared all textual fields and the contents of all 15,476 nonempty base64 citation cells. It allowed ASCII case differences, common ASCII separators and a trailing type-strain T. These counts describe identifiers directly present in this release.

| Release location | Finding |
| --- | --- |
| Node data row 218776, `kgmicrobe.strain:bacdive_140893` | One occurrence of `5GH218-14`, in its name. Node IDs and all edge fields had zero occurrences. |
| All node and edge fields | Zero occurrences of either `5GH18-14` or `5GH22-11` under the tested spellings. |
| Edges using the affected BacDive node ID | 82 distinct edge rows, 76 as subject and six as object. These would display the corrected name whenever a consumer resolves the endpoint ID. The counts confer no evidence credit for the individual assertions. |
| Deposit links | Edge rows 4421354 and 4421355 connect the BacDive node to `kgmicrobe.strain:KACC-16954` and `kgmicrobe.strain:JCM-30862` respectively, both with `biolink:close_match`. The primary description and catalogue independently establish the deposit identity. |
| Accession-to-taxon edge, data row 3019806 | `kgmicrobe.strain:KACC-16954` → `biolink:subclass_of` → `NCBITaxon:1743261`, from `infores:bacdive`. The native lookup on both Macs returned `eligible` and `no_explicit_locator`. The exact collection-number field provides a separate record-level citation route through BacDive 140893. |

For that last row the exact collection field `/63805/External links/culture collection no.` links through reference ID 43725 to `/63805/Reference/1/doi~1url`, DOI `10.1099/ijsem.0.000893`. The article supports the deposit and species identification. The ontology identifier and chosen graph predicate require their own modeling assessment. Extending the accession-based lookup beyond this case is tracked separately. [Issue 321](https://github.com/CultureBotAI/EdgeMech/issues/321)

## Candidate and readback

The [checked specification](bacdive-140893-node-name-candidate.json) binds the release manifest, node ordinal, ID, source name and exact old/new row hashes, including the line ending. The private candidate changes the local designation from `5GH218-14` to `5GH18-14` within the name. All 12 other TSV fields, including the node ID, match byte for byte. The original node and edge members retain their published hashes. Scientific approval, calibration and production credit remain pending.

To reproduce the name trace, run each command using the same pinned raw and merged inputs. Choose a private candidate path outside the release directory. The writer stages a complete file before publishing it. Repeating the write accepts a byte-identical candidate and preserves any conflicting file. The verifier reopens the candidate, reconstructs it independently from the original release row and checks both graph-member hashes.

```sh
python scripts/adhoc/trace_kacc16954_designations_20261209.py raw "$BACDIVE_JSON"
python scripts/adhoc/trace_kacc16954_designations_20261209.py nodes "$RELEASE_DIR"
python scripts/adhoc/trace_kacc16954_designations_20261209.py edges "$RELEASE_DIR"
python scripts/adhoc/check_bacdive140893_name_candidate_20261209.py write "$RELEASE_DIR" "$PRIVATE_CANDIDATE"
python scripts/adhoc/check_bacdive140893_name_candidate_20261209.py verify "$RELEASE_DIR" "$PRIVATE_CANDIDATE"
```
