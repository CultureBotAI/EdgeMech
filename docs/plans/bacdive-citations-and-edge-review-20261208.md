# Use BacDive strain records to prepare citations for edge review

Start with one previously unassessed occurrence from the frozen November sample. Give it a replayable citation to the exact field in the raw BacDive download and keep it in the scientific review queue. This work can proceed while the M5 coordinator completes the ten-case calibration.

## First case on M5

The original assertion links `kgmicrobe.strain:bacdive_9045` to `kgmicrobe.strain:DSM-51449` with `biolink:close_match`. It is occurrence `urn:kg-microbe:occurrence:v1:a0d20a03ee2084cd2aa63d6669843075aae99c32241d8d1535f1306c6cf91823`, partition 259, transform member `bacdive/edges.tsv`, transform row 4,443,168. The sample also records a curated change to `biolink:same_as`. Cite the original assertion and carry the proposed stronger relation separately. [Frozen manifest](../../artifacts/edge-sample-review-20261112/manifest.jsonl)

On M5, `kg-microbe/data/raw/bacdive_strains.json` is a 784,112,058-byte JSON array with SHA-256 `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2`. In the record with `General.BacDive-ID` 9045, the JSON field `/8915/External links/culture collection no.` reads `DSM 51449`. Its sibling `@ref` is 13141 and `/8915/Reference/0` maps that ID to the DSMZ catalogue entry for DSM 51449. A provisional edge citation can therefore say **“BacDive strain 9045 lists DSM 51449 as its culture collection number.”** The record DOI identifies the version of the database entry. Predicate strength, endpoint categories and the relationship between the download and the generating graph release still require review. [DSMZ catalogue link recorded in the download](https://www.dsmz.de/collection/catalogue/details/culture/DSM-51449) · [Versioned BacDive record](https://doi.org/10.13145/bacdive9045.20241212.9.2)

## Citation preparation

1. **Pin the inputs.** Record the sample manifest, occurrence ID, original triple, graph member and row number, and hash the raw JSON file. Look for the producing run's raw-input and transform digests. If that link is missing, label the result as a match in the inspected snapshot and leave its generating release unresolved.
2. **Bind the field.** Use the original BacDive ID or a uniquely documented strain-accession crosswalk. Check the literal value, units, polarity and qualifiers appropriate to the assertion. Retain the record ID, stable strain URL, record DOI when present, exact JSON Pointer and field value, and how the strain was matched. Follow the field's own reference ID into the same record. Keep multiple references and record missing or ambiguous matches. A name, species or publication elsewhere in the record supplies a search lead. The existing extractor already distinguishes exact strain matches from taxon candidates. [Source extractor](../../scripts/adhoc/edge_recanary_20261113/source_extract.py) · [Existing field-to-reference adapter](../../src/edgemech/occurrence_packet.py)
3. **Save a provisional citation.** Write an occurrence-bound citation alongside the frozen review packet. Distinguish the BacDive record DOI, a field-linked catalogue, a candidate paper DOI/PMID and a paper inspected for the exact claim. Keep prior reviews immutable. Record citation outcome and reason independently of scientific review status. Every occurrence, including a successful match, stays queued for review.
4. **Run exactly one end-to-end canary.** Use 9045 through the intended M5 worker launcher and output store. A second reader must reopen the saved citation, reselect the exact record and field from the pinned bytes, resolve the catalogue reference and recover the original occurrence. Verify that retrying preserves the citation, the review queue entry and the scientific counters. The raw-file inspection above supplies expected values for this test. Release binding may remain explicitly unresolved.
5. **Then prepare a small batch.** Start with 24 additional occurrences drawn from distinct field types and include difficult or missing joins. Scan or index the pinned raw file once. Assign disjoint occurrence IDs to helpers, reuse the read-only index, and combine outputs by occurrence and field. Reconcile every assigned ID to a field citation, a record-only lead, an ambiguous join or a missing source, with coverage counts per occurrence. Track multiple citations on one occurrence separately. After independent readback, expand the preparation queue and remeasure throughput before increasing concurrency.

## Which edges come next

The frozen sample manifest (SHA-256 `1457df4e1528d7749f39bc47b6a00d06571ea215e39934216f4bc75a2dc6c4f4`) contains 10,000 occurrences. Excluding the two disjoint historical 50-case cohorts leaves 9,900. Of these, **648** came from `bacdive/edges.tsv`. **432** contain an explicit BacDive endpoint ID, including 216 original `biolink:close_match` assertions. The remaining **216** require a trace through the transform or a documented strain accession. Prepare citations for previously unreviewed occurrences first. Revisit the earlier reviews by adding a dated evidence record. Track secondary BacDive references from other transforms separately. [First cohort](../../artifacts/edge-sample-review-20261112/canary.jsonl) · [Second cohort](../../artifacts/edge-recanary-20261113/canary.jsonl)

Reproduce the planning counts from the repository root.

```sh
jq -n \
  --slurpfile manifest artifacts/edge-sample-review-20261112/manifest.jsonl \
  --slurpfile first artifacts/edge-sample-review-20261112/canary.jsonl \
  --slurpfile fresh artifacts/edge-recanary-20261113/canary.jsonl \
  -f scripts/adhoc/count_bacdive_citation_candidates_20261208.jq
```

## Scientific review and corrections

At the December 8 M5 checkpoint, the two reviewers had saved 20 initial reviews and the adjudicator had saved all ten cases. Initial agreement was 59/60 categorical comparisons. Neither reviewer found exact directional paper evidence for any of the seven applicable cases. Production credit was zero. The coordinator's next step is to verify which evidence the reviewers saw, starting with first43, then score the frozen calibration criteria. Preserve a failed round, address the failed criteria and register a fresh round before rescoring. [Calibration thresholds](edge-calibration-20261115.md#thresholds-fixed-before-scoring)

After a pass, reassess the other 90 retained occurrences on all six axes. For a biological claim, inspect the field-linked primary paper when available through the shared literature catalogue and LBNL services. Verify DOI identity, a short verbatim passage and its locator, organism or strain, direction and conditions. Record access failures, insufficient evidence, conflicts and explicit inapplicability. For identity links such as 9045, inspect the versioned strain authorities and both node definitions, and judge whether the relation is appropriate. Review each finding, file an issue with its source and affected IDs, and independently check any correction against regenerated output.

Open the first new scientific batch only after the retained 100 are accounted for and the existing correction and calibration criteria are met. Select from the previously unreviewed queue across transforms, including BacDive cases with and without a usable citation. Report how many received database citations, independent paper evidence, six-axis review and verified corrections. The verified BactoTraits candidate can serve as the existing correction demonstration. Verification in a released graph remains a separate open item. [Edge correctness and expansion criteria](edge-correctness-review-20261115.md#4-correction-closure-and-expansion-gates) · [Merged BactoTraits quarantine](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/1867)
