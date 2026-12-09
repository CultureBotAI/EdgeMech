# A strain-record citation for September occurrence 2,549,277

The released subject `NCBITaxon:754035` identifies *Mesorhizobium australicum* WSM2073. BacDive record 133469 identifies this taxon at strain rank and names deposits LMG 24608, HAMBI 3006 and WSM 2073. The frozen GTDB metadata independently names WSM2073 for the same taxid and pairs the versioned assemblies GCF_000230995.2 and GCA_000230995.3. This gives one previously uncovered original a strain-record citation lead. The candidate union increases from 4,571,856 to **4,571,857 of 16,044,752**, leaving 11,472,895 outside the measured routes. [Earlier union](https://github.com/CultureBotAI/EdgeMech/pull/484) · [Direct-ID screen](https://github.com/CultureBotAI/EdgeMech/pull/489)

The release emits a generic cell-shape term, METPO:1000666, at 0.0 percent. The admitted GTDB MetaTraits summary names the **species** and reports one rod-shaped observation at 100 percent, on source line 32,428, summary index 118. The retained GTDB metadata lists 17 distinct assembly accessions and 17 NCBI taxids for that species cluster. The set of possible observation donors is unknown. The summary gives no strain or assembly for the observation. The WSM2073 endpoint has independent strain identity, while the strain responsible for the original observation remains unresolved. [Historical input proof](https://github.com/CultureBotAI/EdgeMech/pull/473)

Three citation scopes apply to this original.

| Source | Evidence for WSM2073 |
| --- | --- |
| Numeric BacDive field | Raw index 56,433, `General/NCBI tax id/1`, assigns 754035 at strain rank. This object has no field citation. |
| Cell-shape field in BacDive | `Morphology/cell morphology/cell shape` gives rod-shaped, owned by reference 29081. Its DOI is 10.1128/mSphere.00237-17. Its article was outside this one-paper check. |
| Complete strain-record inventory | Five bibliography DOIs, four reference DOIs and one separate record-version DOI. One of the four references is a StrainInfo dataset. These are typed resources on the strain record. |

The one inspected paper names WSM2073 and both culture collection deposits in its Introduction. Table 1 gives rod morphology and attributes this entry to reference 7, with the evidence code TAS. The publication corroborates the shape of the named strain through that attributed description. The MetaTraits observation’s strain owner remains unresolved, and the table gives no zero-percent measurement. The open article came from Europe PMC. Its XML entered the local shared-literature store, and remote publication was pending at readback. [Reeve et al. 2013, DOI 10.4056/sigs.4568282](https://pmc.ncbi.nlm.nih.gov/articles/PMC4062642/)

The occurrence was eligible and absent from the 488 dated original assessments, 1,287 historical candidate IDs, 58 named nonblind history files and the ten original IDs in calibration package 215-02. These checks do not cover every past review or reserve the case. The preceding GTDB MetaTraits census found all 3,417,267 eligible occurrences outside existing citation routes, and the subsequent single MetaTraits addition was a different producer and occurrence. Scientific, calibration and production credits remain zero. [Residual census](https://github.com/CultureBotAI/EdgeMech/pull/479)

## Reproduction

Run the following from the repository with the project's Python environment. Set `KG_DATA` to the frozen data directory, `B` to the retained evidence root, `SHARD` to census partition 127, and `ARTICLE` to the Europe PMC JATS XML. Set `OUT` to a fresh destination.

```sh
set -euC
umask 077
mkdir -m 700 "$OUT"
S=scripts/adhoc
PROJECTION="$B/taxonomy-source-cohort/full/raw-taxonomy.jsonl.gz"
BUILD="$B/metatraits-generating-input-20261209/full.json"
python "$S/select_food_strain_taxid_control_20261209.py" \
  --nodes "$KG_DATA/transformed/metatraits_gtdb/nodes.tsv" \
  --taxonomy "$PROJECTION" --build "$BUILD" > "$OUT/selection.json"
python "$S/inspect_gtdb_metatraits_2549277_20261209.py" \
  --kg-data "$KG_DATA" --build "$BUILD" --taxonomy "$PROJECTION" \
  --shard "$SHARD" --scope "$B/selected-review-scope-v1" > "$OUT/evidence.json"
python "$S/verify_gtdb_metatraits_2549277_context_20261209.py" \
  --root "$B" --article "$ARTICLE" --evidence "$OUT/evidence.json" \
  --selection "$OUT/selection.json" \
  --scope-screen "$B/direct-strain-taxid-metatraits-20261209/full-post490.json" > "$OUT/verified.json"
cd "$OUT"
echo 'db7496fb5c2868efd6d194cc05c91b1501c9a54c750c0605a53593bf034e107b  verified.json' | shasum -a 256 -c -
```

The source selection, one original and crossed-source receipt have SHA-256 digests `227f44be6b2d3f4f06c20c039f8682ef8582de31f0eb8b48e0ab8b3dc265e34b`, `b0baaab98932c2ddbbe85fb55518a0e35f251c6946374feae019b96b91d0f45e` and `db7496fb5c2868efd6d194cc05c91b1501c9a54c750c0605a53593bf034e107b`. All individual materials remain local. The check adds no other GTDB member or source record to the union.
