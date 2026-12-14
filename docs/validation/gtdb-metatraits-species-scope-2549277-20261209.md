# GTDB species scope on September occurrence 2,549,277

The frozen MetaTraits source names *Mesorhizobium australicum*. On line 32,428 of the species summary, element 118 records one categorical observation and reports rod-shaped at 100%. It has no identifier for the organism that supplied that observation. The 17 distinct GTDB assemblies describe this taxonomic cluster. They do not establish which organisms contributed observations.

| Native producer or release | Subject | Shape object | Percentage |
| --- | --- | --- | ---: |
| September released occurrence | NCBITaxon:754035 | METPO:1000666 (generic cell shape) | 0.0 |
| KG-Microbe `eea874265` | NCBITaxon:754035 | METPO:1000681 (rod shaped) | 100.0 |
| KG-Microbe candidate `e3c92bd8a` | GTDB:s__Mesorhizobium_australicum | METPO:1000681 (rod shaped) | 100.0 |

The second row establishes that the merged categorical-value correction applies to the GTDB producer through its shared MetaTraits implementation. The WSM2073 member was selected by the existing tie-break between 17 different member taxids. In the retained NCBI taxdump, 754035 has rank strain and its parent 536018 has rank species. GTDB metadata gives this same parent and the versioned accession RS_GCF_000230995.2. The native candidate preserves the named GTDB species, emits two node declarations and supplies no new taxonomy mapping. The comparison covers one species summary field. A subsequent merged graph remains to be verified. This replay adds zero literature, calibration or production assessments. [Endpoint bibliography](https://github.com/CultureBotAI/EdgeMech/pull/491) · [KG-Microbe source correction](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2135)

## Reproduce

Use the KG-Microbe Python environment. Set `KG` to the clean, pinned producer checkout, `KG_DATA` to the retained KG data directory, `GUARD` to the September build's `raw-before.json` and `EVIDENCE` to the authenticated #491 source-evidence-v2.json. Choose a fresh private directory for each invocation. The input paths may point outside the checkout. Both bacterial and archaeal metadata members are authenticated and checked for the versioned accession.

```sh
"$KG_PYTHON" scripts/adhoc/replay_wsm2073_gtdb_shape_20261209.py \
  --kg "$KG" --source-data "$KG_DATA" --kg-commit "$KG_COMMIT" \
  --guard "$GUARD" --evidence "$EVIDENCE" --new-directory "$NEW_DIRECTORY"
shasum -a 256 "$NEW_DIRECTORY/readback.json" "$NEW_DIRECTORY/producer/metatraits_gtdb/"{edges,nodes}.tsv
```

The baseline revision is `eea874265c1a08d02aa84ed55f61350b30eb4407` and the candidate is `e3c92bd8aa4fcf985214f4b042e07de44631ad73`. Each receives the same four-column projection of the genuine metadata members and a single genuine summary field. The baseline reads the accession, taxonomy and taxid. The candidate also checks the species parent. Each run receives its own private copy of the authenticated NCBI taxdump and canonical GTDB mapping file. The September original row SHA-256 is `c7749aca9b6248e80faf677d90db157f2053e61f18b16068dd310255776512b0`. The build guard is `750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a`.

| SHA-256 | Baseline | Candidate |
| --- | --- | --- |
| Edges | `832ad534c30a678c367cf19a9cde579cb705c227940ab38b62ca2e50cbd0bf85` | `7a68ce3b078a48a8e9620b3466a9b105ea40d2b53dcbc029d4eca0dcaaef6b4d` |
| Nodes | `60a7f59682431c4d19d1953fe9abc6f7dafaa183ebac536ad7181aae9fd5c109` | `3d793a95aff8bc7760e4f40129d13da66fbc54ddbe4cca14de2c2e238d2fa030` |
| Reopened receipt | `dcd6b2b9bf530009014cf8dbeab01d5ff5b11e5faa6b0f928b2b727a865acc7b` | `a720d46a977670c675a97267b7a174186578baef5786a8c10bc7172366605ecc` |
