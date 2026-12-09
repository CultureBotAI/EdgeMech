# Three September strain-identity assessments

One BacDive edge correctly links a strain record to its culture-collection accession. Two MicrobeDecoder edges use a symmetric taxon-to-assembly cross-reference for what the sources support as directional assembly membership. These are three individual, nonblind M1 assessments of the September release. They contribute zero production admissions or calibration cases.

| Original ordinal | Released assertion | Claim as stated | Literature support | Relation | Subject category | Object category | Source fidelity |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 3,076,423 | BacDive 10501 close match to NBRC 100961 | Supported | Supports | Correct | Correct | Correct | Supported |
| 7,682,713 | *Xanthomonas boreopolis* close match to GCF_014654535.1 | Contradicted | Partial | Incorrect | Correct | Correct | Supported |
| 7,750,710 | *Afipia carboxydohydrogena* close match to GCF_039539845.1 | Contradicted | Partial | Incorrect | Correct | Correct | Supported |

## What the papers support

**3,076,423.** Yang et al. identify KM-45 as the type strain of *Silvimonas terrae* and give NBRC 100961 and KCTC 12358 as its deposit identifiers. The four-page primary paper was inspected on M1, including the formal type-strain paragraph on printed p.2332, left column. The released BacDive record and the NBRC accession are both represented as strain-level OrganismTaxon nodes. Their close match is appropriate at that level. The raw culture-collection field supplies the exact NBRC token. [Primary paper, pp.2329–2332](https://doi.org/10.1099/ijs.0.63837-0)

**7,682,713.** The final sentence of the indexed primary abstract proposes reclassifying *Pseudomonas boreopolis* JCM 13306 as *Xanthomonas boreopolis*. The NCBI assembly record identifies JCM 13306, BioSample SAMD00245232 and the paired accessions GCA_014654535.1 and GCF_014654535.1. The original GSS record points to the released taxon, and the producing row, GTDB and BacDive agree on the collection deposit. The abstract supplies evidence for strain placement. The versioned assembly linkage comes from the registry and GTDB. [Primary abstract](https://pubmed.ncbi.nlm.nih.gov/40833889/) · [NCBI assembly](https://www.ncbi.nlm.nih.gov/datasets/genome/GCF_014654535.1/)

**7,750,710.** The same primary abstract proposes the new combination *Afipia carboxydohydrogena* for DSM 1083. The source GSS type list and BacDive record link DSM 1083 to JCM 12568. The NCBI and GTDB assembly records identify JCM 12568 and BioSample SAMD00645660 on GCF_039539845.1. The same sentence in the abstract identifies both strains. Each has a separately verified assembly record. For both assembly cases M1 inspected the indexed abstract. Article-body evidence remains unverified. [Primary paper](https://doi.org/10.1099/ijsem.0.006865) · [NCBI assembly](https://www.ncbi.nlm.nih.gov/datasets/genome/GCF_039539845.1/)

## Graph model and source citations

The assembly subjects are OrganismTaxon nodes and their objects are Genome nodes. Each category describes its endpoint correctly. The taxon and a particular genome assembly denote different things. The September MicrobeDecoder producer emitted both edges using `biolink:close_match` with `skos:closeMatch`. The native MicrobeDecoder CSV supplies identifiers together on a strain record. It makes no assertion of semantic equivalence. The original September edges are faithful to the producer output, and their versioned IDs and source-record pointers can be traced. That fidelity does not establish the relation’s scientific appropriateness.

In the retained October 18 graph the two cases have the directional `assembly → biolink:in_taxon → taxon` edge with `RO:0002162`. Original native rows 15,348 and 15,362 survive on October edge ordinals 16,896,827 and 16,094,543, respectively. The October comparison verifies the correction in that specific artifact. Public release verification is tracked separately. [Original graph comparison](https://github.com/CultureBotAI/EdgeMech/pull/435) · [Upstream correction](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1433)

The two assessed native CSV records also carry a contradictory `NCBI_Species` value. The same problem occurs on the separately reviewed edge 7,961,832. The frozen source ID, versioned assembly, strain evidence and produced predicate are traceable. The source-fidelity judgments above apply to those fields. The literal species-name values below are **contradicted** by the corresponding NCBI assembly records. Use the verified assembly and strain evidence for the organism assessment. [Source discrepancy #467](https://github.com/CultureBotAI/EdgeMech/issues/467) · [Separate third assembly case](https://github.com/CultureBotAI/EdgeMech/pull/465)

| Original edge | Native record | Literal `NCBI_Species` | Organism on the same assembly or its verified versioned partner |
| ---: | ---: | --- | --- |
| 7,682,713 | 15,348 | *Peribacillus simplex* | *Xanthomonas boreopolis* |
| 7,750,710 | 15,362 | *Chlamydia trachomatis* | *Afipia carboxydohydrogena* |
| 7,961,832 | 20,503 | *Salmonella enterica* | *Affinundibacterium amnicola* |

| Original ordinal | BacDive ID | Raw array index | Bibliography DOI mentions | Reference DOI mentions | Record-version DOI mentions |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3,076,423 | 10501 | 10463 | 5 | 5 | 1 |
| 7,682,713 | 13019 | 12922 | 0 | 3 | 1 |
| 7,750,710 | 12810 | 12730 | 0 | 2 | 1 |

The Yang paper appears in the raw bibliography of BacDive 10501. The two assembly records each include the LPSN infrastructure article and a StrainInfo dataset. Record 13019 also includes a prediction-method preprint. The independently located reclassification paper is absent from both frozen assembly-linked BacDive records. The private assessments retain the paper excerpts and passage locators. The appendix lists every raw DOI mention, original spelling, record owner, field path and span. [All 18 DOI mentions](strain-deposit-and-assembly-identity-dois-20261209.tsv) · [Raw-source lookup](https://github.com/CultureBotAI/EdgeMech/pull/454) · [Versioned assembly attribution](https://github.com/CultureBotAI/EdgeMech/pull/455)

| Original ordinal | SHA-256 of the private six-axis assessment |
| ---: | --- |
| 3,076,423 | `48dbe35d20f2c24a08c4dfb70d6f16379c73f07b6fac60718844c0d6335fc968` |
| 7,682,713 | `83e02950a55e19317d1087da7c7d50a73d25d71cd4bb0971f9455f9cfcf264ec` |
| 7,750,710 | `2c0fd1001e6c869a70188aa2b59fb1ba9d28ff19cc0693778272993fedfbe2bd` |

M1 reopened the primary PDF, the indexed abstract and both selected assembly records from local storage. The library registered all four locally. The transfer attempts returned exit 2, with Drive publication pending. The September release manifest SHA-256 was `f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2`.

## Verify the public DOI appendix

Use the original raw BacDive JSON, the frozen DOI catalogue and the three private assessments listed above. The exporter validates the bytes and checks the release occurrence and BacDive record identity in each assessment. The following commands run the one-case check and then compare the full replay against the published TSV. Use a private scratch directory for the outputs.

```sh
set -eu
exporter=scripts/adhoc/export_identity_assessment_dois_20261209.py
"$EDGE_PYTHON" "$exporter" --phase canary --raw "$BACDIVE_RAW" --catalog "$CATALOG" \
  --assessment "$ASSESSMENT_3076423" > "$PRIVATE/first.tsv"
test "$(shasum -a 256 "$PRIVATE/first.tsv" | cut -d ' ' -f 1)" = \
  6c115647e5705e3f32b444f2ef2422ef2c5c790c28962706e9ae483b765b31a3
"$EDGE_PYTHON" "$exporter" --phase full --raw "$BACDIVE_RAW" --catalog "$CATALOG" \
  --assessment "$ASSESSMENT_3076423" --assessment "$ASSESSMENT_7682713" \
  --assessment "$ASSESSMENT_7750710" > "$PRIVATE/all.tsv"
cmp "$PRIVATE/all.tsv" docs/validation/strain-deposit-and-assembly-identity-dois-20261209.tsv
```

To reproduce the source-label comparison, use the original CSV and the three original NCBI Datasets responses keyed by the assembly accessions. The checker verifies each input hash and checks the native assembly against the accession or explicit GenBank partner in the same registry record.

```sh
set -eu
checker=scripts/adhoc/check_native_assembly_species_fields_20261209.py
"$EDGE_PYTHON" "$checker" --phase canary --csv "$NATIVE_CSV" \
  --registry "$NCBI_014654535_1" > "$PRIVATE/label-canary.tsv"
test "$(shasum -a 256 "$PRIVATE/label-canary.tsv" | cut -d ' ' -f 1)" = \
  ea0639f526fc5457c5226cdb6060ad3c7c5e2580c2cdcc4d26a9fc6577fd5a8c
"$EDGE_PYTHON" "$checker" --phase full --csv "$NATIVE_CSV" \
  --registry "$NCBI_014654535_1" --registry "$NCBI_039539845_1" \
  --registry "$NCBI_014284275_1" > "$PRIVATE/labels.tsv"
test "$(shasum -a 256 "$PRIVATE/labels.tsv" | cut -d ' ' -f 1)" = \
  be11fb06ae4b005fe18c869edc143df63065a21a0f090f43d7f52591e8496668
```
