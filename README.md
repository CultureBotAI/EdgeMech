# EdgeMech

Release-occurrence accounting and inherited native-review eligibility for KG-Microbe.

## Public sample browser

The [static sample browser](docs/public-sample-browser.md) provides search, filters,
stable occurrence details and downloads for the committed 10,000-occurrence sample.
It keeps the 100 historical canary assessments separate from inherited rule labels
and from the dated full-population census. It does not host the complete graph or
grant scientific approval. The Pages workflow builds pull requests and publishes
only after a reviewed merge to `main` and repository Pages setup.

EdgeMech keeps bulk rows and decision histories in immutable external Parquet artifacts and queries them with DuckDB. Shared contracts are owned by CultureBotAI/culturebotai-claw. Scientific records and decisions remain in their native Mechs.

Development scope: CLAW issues #766 and #767. No live curation worker, published site, or scientific approval is implied.

## Install and verify contracts

`uv sync --frozen --extra dev` installs the exact reviewed CLAW commit recorded
in `pyproject.toml` and `uv.lock`. Run `uv run edgemech check-contracts` to check
the installed contract bytes against `src/edgemech/contract-pins.json`.
Owner routes and their scientific boundaries are in `conf/routing.yaml`.

## External storage

```bash
uv run edgemech migrate-sqlite --ledger /path/ledger.sqlite \
  --export /path/verified-export --store workspace/new-store
uv run edgemech verify workspace/new-store/generations/GENERATION/manifest.json
uv run edgemech stats workspace/new-store/generations/GENERATION/manifest.json
uv run edgemech lookup workspace/new-store/generations/GENERATION/manifest.json OCCURRENCE_ID
```

Migration requires a frozen SQLite ledger without WAL/journal sidecars and a
new destination. It replays the canonical history from the original verified
export, compares every field of the five SQLite tables, writes partitioned
Parquet and derived indexes, then verifies physical and logical hashes before
publishing `CURRENT`. It preserves source rows, duplicate occurrences, exact
memberships, decisions and historical canonical bundles. It never changes the
input ledger. Recovery means selecting a successfully verified immutable
manifest; a failed staging directory does not become the current generation.

`verify` checks all tables and replayed decisions. `stats` reports declared
manifest counters without scanning partitions. `lookup` verifies touched
partitions and returns the exact source row, current decision and complete
history within a 2 MiB response budget; larger histories require the bulk
artifact. Neither fast operation is a replacement for a full audit.

## Native assertions and overlap

Native exporters remain in MediaIngredientMech, TraitMech, HabitatMech and
TaxonMech. Each export includes `assertions.jsonl` and a hash/count manifest.
The shared CLAW envelope preserves native locators, complete selected payloads,
evidence dependencies, native review decisions and explicit inherited scope.
Unreviewed examples and proposed taxonomic mappings remain unassessed.

```bash
uv run edgemech census --snapshot /path/pinned-snapshot \
  --source-sha256 MANIFEST_SHA256 \
  --native-export /path/native-export --native-sha256 NATIVE_MANIFEST_SHA256 \
  --output workspace/first-census --limit 1000 --workers 4
uv run edgemech verify-census workspace/first-census/census-manifest.json --workers 4
```

Repeat the two native options for each exporter. First inspect a persisted
bounded run, then use the same path without `--limit` for the full population.
Native validation uses one to four processes with bounded ordered batches; the
parent owns file hashing and database writes. Each native batch contains at most
512 rows or 4 MiB (a single larger legal envelope travels alone). One private
transaction commits its native rows and evidence/ancestry bindings together,
releasing temporary Arrow inputs before the next batch. This scratch catalogue
is separate from the final manifest publication boundary. The public verifier independently
revalidates persisted native data. Timing receipts label parent-process memory
separately from the worker pool.
Even bounded runs verify every original source member, including unselected
tails. Verification later requires that pinned source snapshot to remain
available at its recorded path. Bulk accounting rows stay outside Git.
The publisher reserves a new destination exclusively, persists verified files,
then publishes `census-manifest.json` as its final atomic marker. Interrupted
publication can leave a reserved directory without that manifest; use a new
destination for a retry. Existing destinations and filenames are never replaced.

Exact subject–predicate–object matches are candidates. `exact_eligible` requires
an identical embedded `native_assertion` envelope and explicit `native_scope`
in the KG source row; this is inherited transport conformance. It is not a
reviewed biological projection or a new scientific approval. Missing bindings,
different scope, ambiguous candidates and unavailable review remain explicit.
Shared evidence is counted separately from independent experiments; unknown
native observation, claim and experiment counts remain null.

`edgemech.packets.inherited_bundle()` creates a bounded canonical candidate
packet for explicitly selected, verified occurrence IDs. It preserves whole
native envelopes in candidate observations and leaves decisions deferred and
withheld, with no fabricated claims, reviewers or scientific reviews.

## Validation and reproducibility

The [local reader interface](docs/reader-interface-v1.md) defines bounded exact
detail, ID search, pagination and artifact downloads for a future browser.
Its pinned manifests and explicit byte budgets do not imply a hosted service.

Run `uv run --frozen pytest -q` and
`uv run --frozen ruff check src/edgemech tests scripts/adhoc`.
The retained launchers in `scripts/adhoc/` produce storage/census receipts with
hashes, persisted counters, elapsed time and peak process memory. Their outputs
belong in ignored `workspace/` or another explicitly selected artifact store.
Small canary benchmarks do not establish a production partition size or
graph-wide review quality.

The retained native packet canary checks real native envelopes in an explicitly
labeled transport fixture. Those fixture IDs are separate from KG release
occurrences and contribute no eligible-overlap counts or scientific approvals.

See the [persisted validation evidence](docs/validation/20261107.md) and the
[cross-repository milestone review](docs/milestone-status-20261107.md) for input
pins, measured results, native scope limits and the separate fleet-admission
dependency. Its policy repair is reviewed and green; protected admission remains
inactive until the required PR is explicitly approved and merged. Bulk data and
full receipts remain outside Git.

## Copy a literature source for review

For BacDive or other citation reviews, resolve the selected source through
the shared `literature` client. A hard link makes the store reject the
original, which can stall unrelated publications. Never run `ln`, `cp -l`,
or `os.link` on a library object.

Use Python 3.11 or newer and a client that supports `literature get --local-only`.
Older clients can reject this option even when the source is cached. If the
client rejects the lookup arguments, check its version and the arguments.
Keep the offline flag in place and use a compatible client.

Select the identifier, kind and **object**
SHA-256 from the library record. Use the original suffix for each file.
For example, with `SOURCE_ID` and `OBJECT_SHA256` set for one cached XML file,
run the following from the checkout.

```bash
mkdir -p -m 700 workspace/private-review
python3 scripts/adhoc/copy_literature_evidence.py \
  --id "$SOURCE_ID" --kind fulltext --sha256 "$OBJECT_SHA256" \
  --output workspace/private-review/pmc.xml
```

For a supplement, select its own hash, set `--kind supplement` and use a
new filename. The helper performs an offline lookup, checks the bytes and
refuses existing destinations. A missing source requires the usual shared
library retrieval before retrying. Do not bypass the client by reading an
object-store path directly.

Check the exit status and the JSON receipt. Require the expected digest and
size, `independent: true` and one link on each file before using the evidence
or processing another item. Preserve the receipt with the private review
materials. Copying verifies file identity and conveys no scientific judgment.

Use a private directory on macOS or Linux with exclusive rename support.
The helper publishes a new, single-link file without overwriting a racing
writer. If the final checks fail after publication, the command exits with
an error and reports `status: unverified` and `output_created: true`. It
leaves the destination alone because another writer may have replaced it.
Treat any file without a verified receipt as unusable. Inspect it and retry
with a new filename.

## Content-review preparation

The [corrected 17M review plan](docs/plans/content-review-20261109.md) separates
endpoint presence, evidence availability and scientific support. Prepare one
real partition before scaling, using the exact census-manifest SHA-256:

```bash
uv run python scripts/adhoc/prepare_content_inventory_20261109.py \
  --manifest workspace/validation-20261107/full-native-overlap-expanded/census-manifest.json \
  --sha256 a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e \
  --output workspace/content-inventory-canary
uv run python scripts/adhoc/inspect_content_inventory_20261109.py \
  workspace/content-inventory-canary/manifest.json
```

After verifying the canary, use the same preparation command with `--all` and a
new output directory. Outputs preserve occurrence identities and raw evidence
fields, join pinned nodes, and compute exact source profiles. Every content state
remains `unassessed`; these files are preparation artifacts, not scientific reviews.

The [scientific follow-up report](docs/validation/scientific-followups-20261110.md)
records revised source-level judgments, exact legacy/current coverage and distinct
node-metadata triage. The derived coverage view separates population disposition
from individual scientific assessments; it preserves the historical ledger.
Tool-extracted primary text is explicitly distinguished from retained raw provider
responses. Supported source interpretations remain withheld from KG admission.

The [chemical-scope and upstream metadata report](docs/validation/chemical-scope-metadata-20261110.md)
records the subsequent finite acid/anion decisions, verified coverage, upstream
label repairs and the remaining source/release work.
