# L-rhamnose growth evidence for *Oenococcus oeni*

September occurrence 295096 asserts negative use of L-rhamnose for growth by *Oenococcus oeni* (NCBITaxon:1247, METPO:2000038, CHEBI:62345). The MetaTraits input reports 133 observations from two databases, all negative. The source summary supplies neither strain identifiers nor citations. The proposed producer correction replaces the incompatible “capable of” relation with the signed predicate. The biological scope requires a separate assessment. [KG-Microbe #2173](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2173)

**Direct growth evidence.** Cibrario and colleagues tested 41 *O. oeni* strains. In the publisher PDF, page 2 identifies the single-carbohydrate comparison. Table 1 on pages 3–4 identifies the strains and gives the L-rhamnose column total as **0 (0%)**. The phenotyping results on page 5 and discussion on page 14 confirm the negative result. This supports the cohort-specific statement. A universal claim about every strain and a claim that any particular observation contributed to the 133-source aggregate both remain unverified. [Cibrario et al. (2016), DOI 10.1186/s12864-016-3338-2](https://doi.org/10.1186/s12864-016-3338-2)

**BacDive evidence.** Five records in the frozen 99,392-record download have exactly the species value *Oenococcus oeni*. The metabolite-utilization and API RHA fields provide the following evidence.

| BacDive record | Source measurement | Reference ownership |
| --- | --- | --- |
| 6812, strain 45b | Negative acid formation from L-rhamnose and a negative API 50CHac RHA well | The metabolite field credits automatic annotation from the acid panel (68371). The well credits the DSM 20257 collection catalogue (8666). Treat the pair as potentially dependent. |
| 173344 | The API 50CHac RHA well is recorded as `+/-` | The field credits the CRBIP24.201 collection catalogue (121402). |
| 6810, 6811 and 138251 | No matching structured metabolite or API RHA field in this extraction | These records contribute no direct measurement to this comparison. |

All three fields have a resolvable reference and none has a DOI on that reference. Across the five records there are five bibliography DOI appearances, eleven reference DOI appearances, and five record-version DOI appearances. The first two roles contain twelve distinct identifiers together. The frozen catalog has no DOI appearance for the Cibrario paper. Its DOI is an independently found literature citation. Acid formation, an equivocal well and growth with L-rhamnose as the tested substrate remain distinct observations. [Frozen catalog method](https://github.com/CultureBotAI/EdgeMech/pull/522)

The readback script checks the raw input and DOI catalog hashes, emits each original JSON pointer and retains record-level DOI appearances separately from field ownership. A single-record run on 6810 reproduced its four bibliography citations, four reference DOI appearances and record DOI. Its private receipt SHA-256 is `c54159a08d0766869b7680c6436313acebc7797d979c848c71de726058879789`. The five-record receipt is `a67899e05fe3dc476f286a44739a1aa79a1e7732c80952c3a7a0d65594fc7206`. This evidence preparation adds zero assessments or production credit. [Readback script](../../scripts/adhoc/check_oeni_rhamnose_evidence_20261210.py)
