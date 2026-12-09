# The original citation for the DLS-10 cell-shape observation

KG-Microbe release row **3,063,547** links BacDive 10174 to the rod-shaped morphology term. The raw cell-shape field cites reference 32480, the Barberán et al. compilation. Row 1,507 of the compilation identifies the original source as Lee et al. (2008), DOI **10.1099/ijs.0.65558-0**. The same row gives the shape as rod and identifies DLS-10 under its original name *Saxeibacter lacteus*. Two deposits, DSM 19367 and KCTC 19285, match the retained *Nakamurella lactea* record. [Species description](https://doi.org/10.1099/ijs.0.65558-0) · [Compilation](https://doi.org/10.1128/mSphere.00237-17) · [Source table, version 3](https://doi.org/10.6084/m9.figshare.4272392.v3) · [BacDive record](https://bacdive.dsmz.de/strain/10174)

| Evidence in the retained BacDive download | Location | What it establishes |
| --- | --- | --- |
| Shape and its reference owner | `/10001/Morphology/cell morphology/0/cell shape` and sibling `@ref` | The observation explicitly cites the compilation. |
| Compilation record | `/10001/Reference/3/doi~1url` and sibling `ID_cross_reference` | The literal DOI belongs to the compilation. The cross-reference value is 28700. The retained record's Reference array has no entry with that ID. |
| Original paper in the strain bibliography | `/10001/External links/literature/0/DOI` | The strain bibliography independently contains Lee et al.'s DOI. The matching compilation row supplies its connection to this shape observation. |

The live BacDive catalogue also identifies the original reference under its current references section. It provides a later cross-check. The frozen release and retained download keep their own provenance. [BacDive references](https://bacdive.dsmz.de/strain/10174#ref)

The one-case replay reads the frozen observation index, hash-verifies the entire raw array and Figshare file, and retains six selected fields from the matching compilation row. Its saved receipt has SHA-256 `fa2b4dc95cdca7a9f015cfb658333d61511c0dd78aca55669e3bdc6f7f42d67d`. The source lookup confers zero calibration or production credit. Each other occurrence with the same compilation DOI requires its own identity and citation match. [Replay helper](../../scripts/adhoc/trace_bacdive_10174_shape_sources_20261209.py)
