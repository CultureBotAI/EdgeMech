# RO union validation helper successors

These are concrete, prospective publication versions of the fixed shared and combined Edge validation helpers. They were not used for the historical validation runs. `HISTORICAL-SOURCE-MAPPING-02.json` maps each file to the exact retained historical raw source hashes. Full private beforeimages and diffs remain separately retained; they are not public source files.

The shared group includes its source guard, validation supervisor, snapshot builder, wheel reader, offline overlay checker, dated group reader and separate core-coverage recovery supervisor. The combined group includes its applied-source/installed-byte guard, runtime observer, short-check supervisor, full-suite supervisor and offline build reader. Their dependencies are the extracted read-only application guard and the owned-process cleanup adapter/primitives. Mutation/control mains from the old application and cleanup-control programs are excluded.

The fixed candidate counts, source identities, test selections, coverage thresholds, command deadlines, exclusive outputs, postguards and cleanup bodies are retained. `FUNCTION-CORRESPONDENCE-01.json` records source equality after only the declared operational-input changes. The combined full-suite child/cleanup function and all cleanup-adapter functions remain unchanged. No generic launcher, transport or retry framework is added.

All machine-specific roots, interpreters, selected records, dependency paths/hashes and recovery process identities now come from `HELPER-INPUTS.template01.json`. The template is unissued, has execution authorization false and leaves real paths/hashes null. The input boundary accepts only the fixed 15 helper roles, requires an exact hash of the input record, authenticates its own and the selected helper's bytes, and rejects missing, additional, indirect or malformed fields before retained operations begin. A caller must bind coherent new selection/plan records to these new source hashes. Historical records must not be silently relabeled or rewritten for a relocated execution.

For a separately reviewed invocation, add these arguments before the retained helper arguments:

```
python -B run_short_bound_02.py \
  --helper-inputs <actual-inputs.json> \
  --helper-inputs-sha256 <actual-inputs-sha256> \
  --mode <observe-or-lint-or-contracts-or-focused-or-build> \
  --source-sha256 <this-successor-sha256> \
  --selection-sha256 <new-selected-record-sha256>
```

The same bound input path/hash is passed explicitly to child helpers through two dedicated environment keys. Conflicting CLI/environment bindings are refused. Each original helper's additional arguments and source-state checks remain in force. The shared full suite still uses a direct 10,800-second deadline and the combined suite a direct 7,200-second deadline; neither belongs inside an 1,800-second command wrapper. These sources grant no permission to start either run.

The shared recovery pair preserves the original child-0/supervisor-1 outcome. A separately selected exact owned group and original row are required for dated absence and core checks. It does not infer absence from an unrelated process query, rewrite an old result, rerun tests or send signals. The cleanup adapter retains its original EPERM handling and scoped-visibility limitation.

`test_ro_union_validation_inputs_20261202.py` exercises only the new input boundary with durable synthetic files and mocks that prohibit subprocess/process/signal operations. Forty controls passed: valid explicit inputs, malformed and unissued refusals, and refusal before entry for all 15 helpers. No positive live validation equivalence or historical re-execution is claimed. The public control summary omits private fixture paths.

This packet is prepared only. No current source tree, runtime, installed package, checkpoint or canonical artifact was changed, and no validation suite, build, native author/validator/SAVE or publication ran. Exact prospective source/privacy review and Root-selected publication remain required. Engineering provenance does not confer scientific approval or calibration/production credit.

## Public style successor

The PR282 CI run stopped at 772 Ruff errors in public helper sources. The style successor preserves historical execution hashes and the original control summaries. Current source hashes and unissued helper-input templates are rebound together. Newly dated offline checks are in `INPUT-BOUNDARY-CONTROLS-02.json`; earlier control counts do not attest to the new bytes. Formatting, standard-library import placement, explicit delayed wheel imports and named unused-binding normalization preserve operation order, guards and refusal behavior. No historical helper operation or scientific suite was rerun. The shared-dependency prerequisite remains separate.
