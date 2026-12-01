# Exact private occurrence-input transport

The published local-action CLI reads a historical Git input root separately from
its current code root. The earlier private materializer required an absent bare
directory; the navigation intake adapter accepts its own ten-file bundle. This
adapter fills the narrow gap: copy an exact scientific input set and three
separate controls into an already created Git checkout without changing either
scientific source closure or the checkout's tracked files.

`scripts/adhoc/intake_occurrence_profile_inputs_20261201.py` reuses the maintained
intake module pinned to
`473779993ab114e1279699fccaa9102c7fb1c203826f110b5de0cc37bff5ffa0`.
Its reader, path rules, exclusive writes, directory flushing and metadata lease
remain separate from this adapter's closed request and partition checks. The
dependency is passed explicitly with its hash, following the existing navigation
adapter. No historical producer is rerun or relabeled.

The private request has exactly these fields:

- `schema`: `edgemech-occurrence-private-input-transport/v1`.
- `owner`: exact `root` and `head`.
- `source_root`: the existing complete scientific donor directory.
- `controls_root`: a directory containing the three explicitly named control
  source files; unrelated contents are neither traversed nor copied.
- `destination`: exact `root`, `head`, `tree`, `branch` and `origin`.
- `base_inventory` and `scientific_inventory`: each an absolute `path` and raw
  `sha256` of an existing JSON record with a fixed `files` map. Base rows contain
  `sha256`, `bytes`, physical `mode`, `git_mode` and `git_blob`. Scientific rows
  contain only `sha256`, `bytes` and `mode`.
- `control_inputs`: exactly `review`, `anchors` and `registration`. Each row has
  `source_path` relative to the controls root, destination `path`, raw `sha256`,
  `bytes` and `mode`.

All new files use mode0600 under named private `.temp` paths with mode0700
parents. Scientific input paths and hashes must equal the entire original
review's `source.inputs` and the anchors' `source_inputs`. The canonical JSON
digest of the unchanged whole review must also equal its anchor. The three
controls remain outside that scientific map. Registration is transported as
exact opaque control bytes; copying it grants no action authority.

The default command only produces a bounded plan. Applying requires that plan's
externally supplied digest, then repeats its checks under the maintained lease.
The external attempt directory is reserved before copying. Every destination
must be absent; all tracked base files, the index and the actual canonical
inventory are preserved. Partial outputs and failure evidence remain on errors;
the same attempt is never retried or cleaned up automatically.

Expected hashes come from the reviewed caller and retained evidence, not from
untrusted submitted files used to authorize themselves. The private request
names exact case-specific roots and files; public source and tests contain no
scientific source bodies or operational bindings. The adapter performs no native
validation, qualification, source acquisition, quotation selection, SAVE,
Git mutation, runtime registration or scientific approval. A later separately
bound local action uses the unchanged CLI and its actual persistence readback.

Issues: #220, #228 and #267. Validation results belong to their actual execution
receipts; this design document does not claim a completed transport or canary.
