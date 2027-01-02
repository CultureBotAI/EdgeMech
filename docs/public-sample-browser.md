# Public occurrence sample browser

The static browser publishes a projection of the **10,000-occurrence sample
selected on 2026-11-12**, with 8,500 occurrences retained in the curated derivative
and 1,500 omitted. It searches the original subject, predicate, object, labels,
transform and occurrence identifier. It does not search the complete KG-Microbe
graph. Occurrence multiplicity is preserved; matching triples are not collapsed.

The two committed 50-occurrence cohorts from November 12 and 13 contribute
separate historical source-fidelity and scientific-support fields. Missing
assessment is explicit for the other 9,900 occurrences. The canaries are purposive,
their automated assessments are historical, and independent calibration is not
claimed. The sample excludes assessments from open review branches. Inherited rule labels such as
`accurate_direct_evidence` are displayed as recorded provenance, never converted
into scientific approval. Original triples and recorded curated changes remain
distinct. Assessments retain their own recorded claim targets.

The review section links to both [historically assessed records](https://culturebotai.github.io/EdgeMech/?content-review=present#browse)
and [records unassessed in these cohorts](https://culturebotai.github.io/EdgeMech/?content-review=unassessed#browse).
Counts on these links follow the records in the build, including the one-record canary.
The links apply the same content facet available in the search form. They start
a new search across the sample and clear other filters.

The [citation section](https://culturebotai.github.io/EdgeMech/#citation-coverage)
links to the December 9 and December 13 analyses of the September 29, 2026 release.
The cell-shape and record-level counts use the December 9 population.
The December 13 count also excludes subclass edges. The counts overlap.
A DOI attached to a strain record can relate
to a different observation. Even a reference on the matching field requires
review of the claim against the cited source. These reports add no sample rows,
change no verdicts and confer no scientific credit.

The content strip shows whether the published occurrence has a separately recorded
curated change, historical assessment notes, and an applicability explanation in
those notes. Each state is filterable. The change is assessed against every
published sample row. Review-related features are unassessed outside the two
retained cohorts. A recorded applicability explanation can accompany any verdict.

A separate dated section summarizes the November 7 native-overlap census of
17,637,435 occurrences in the September 29 snapshot. Its zero `exact_eligible`
count means no exact inherited-scope transfers in that census. It does not mean
that the graph has no valid biology. The census population is not the sample's
assessment denominator. External Parquet partitions are not hosted or advertised
as downloadable. This browser does not extend the local reader's publication
authority or imply remote access to its private artifacts.

## API 20E CIT companion evidence

The first [November 12 sample row](../artifacts/edge-sample-review-20261112/manifest.jsonl)
and [historical ledger entry](../artifacts/edge-sample-review-20261112/canary-ledger.jsonl#L1)
describe AH 405, BacDive 171442. The original sample occurrence ends in
`aa8fb3ee82e3e42f14412a810092bfce9905eacfd7ae4c783d702011f59821eb`
(global row 4127777, transform row 3378887). The browser adds a separate
editorial note to that occurrence. Both historical rationales, model labels
and **Not assessable** verdicts remain as recorded.

The retained source record matches BacDive version
`10.13145/bacdive171442.20241212.9.2`. The API 20E CIT well is positive.
The September 29 release encodes the outcome in a chemical edge and the
procedure in a second edge. They have no shared unique event ID. The match
requires the source field, its local reference and the versioned mapping.
It does not establish that the November sample used identical release bytes.

The following are physical lines in September `merged-kg_edges.tsv`, including
the header. Both pairs have the same procedure predicate `METPO:2000511` and
object `kgmicrobe.assay:API_20E_CIT`. Each signed edge targets `CHEBI:30769`.

| BacDive | Source well and numbered item | Signed predicate and line | Procedure line |
| --- | --- | --- | --- |
| 171442 | `/94458/Physiology and metabolism/API 20E/CIT`, ref117337 at `/94458/Reference/3` | Positive, `METPO:2000002` at 6098653 | 6098662 |
| 171298 | `/94202/Physiology and metabolism/API 20E/CIT`, ref117016 at `/94202/Reference/3` | Negative, `METPO:2000027` at 6080140 | 6080139 |

The negative pair is a comparison only. Its procedure line comes first.
AH 405 also has a distinct metabolite utilization entry at index 41
(ref68368, `CHEBI:16947`, line 6098639). It cannot establish the API well result.
The mapping at KG-Microbe base `1408e7099d039026d7611c240938d8e177753406`
uses `data/raw/assay_kits_simple.json` and
`kg_microbe/transform_utils/bacdive/bacdive.py` lines 3396–3465.
The release reports `1408e7099-dirty`, so the base alone cannot prove the
historical execution. Predicate maintenance (#75), assay wording (#166)
and the separate native presentation work (PR #257) remain separate questions.

The M5-100 and M5-101 public traces checked the retained source and the
released rows. The [census manifest](validation/full-native-overlap-20261107/census-manifest.json)
binds the September release and edge member. SHA-256 identifiers for the
bounded comparison follow. Row hashes include the terminating LF.

| Evidence | SHA-256 |
| --- | --- |
| November sample and writer trace | `0f46ae1f7c7b253a4bb046908ebb7f75ebd6563f631e48c8df5f6f390c655780` |
| September physical trace | `f17acad3523395891300484157cec6ed195c543a7dc63ce93a31087d9e3feabd` |
| Independent saved readback | `53c3c7b1ddeadab398fead5e75b18cc913546a8efb9d2740873a628e3a738f3f` |
| 6098653 | `d6752ba5670194f21d0469d6243b5d5f61b1bb1c7eb76a48dc2bd3ae2c3cded1` |
| 6098662 | `a7f3dafa889beb81344b9a63e5c6eb9f188556124ad41a78a130424db563abee` |
| 6080140 | `3c93f09adaaf67773bb54984a2fa1cc15eeb3211191bb263be2484ab46c11bc4` |
| 6080139 | `60bde5c5016dd8c3edfc681fa5cc9cb13d525ab83df564b0e79ed36f6653caa2` |

## Publication boundary

`python -m edgemech.site` uses only seven named, committed public inputs. Every
input must be byte-identical to the full `--source-ref` Git commit (default:
`HEAD`), and the sample digest must also match its retained sampling metadata.
Unknown or duplicate occurrence IDs, mismatched original claims, overlapping
cohorts, incomplete assessment axes, and inconsistent census counts fail the
build before the destination is published. No external service is called.

The optional `assay_context` in the JSON and catalogue is fixed editorial text
outside `review`. The builder binds it to the occurrence, SHA-256 of the
complete sample and ledger rows serialized with `site.encode`, and September
manifest and edge member digests. Any change to those bindings withholds the
note. It adds no input files, searchable claims, CSV fields, assessments,
facet states, storage records or credit. See the
[reviewer checks](record-review-profile.md#reviewing-assay-observation-links).

The JSON/CSV projection allowlists identifiers, labels, sampling fields, recorded
states, authored rationales, model attribution, source paths and hashes. It omits
retrieved quotations, private paths, full source records, evidence packets and
bulk graph files. Original sampling metadata explicitly says full private input
SHA-256 hashes were not computed; hashes of public derivatives do not repair that
limitation. Details and the static catalogue link to the complete, pinned raw
source manifest and visibly retain its SHA-256 and the 1-based source line. They
do not use GitHub blob line anchors: GitHub cannot render this 7.85 MB JSONL file
as a line-addressable page. Original occurrence identity and tuples remain in
the browser and can be located at the stated line in the downloaded manifest.

No repository-wide license declaration was present when this browser was added.
The browser does not invent or grant one; upstream source terms still apply.
CSV cells starting with spreadsheet-formula characters (including after
whitespace) are prefixed with an apostrophe. JSON retains their exact text.

## Build and canary

The builder itself requires only the Python standard library. From this repository:

```sh
PYTHONPATH=src uv run --frozen python -m edgemech.site --plan
PYTHONPATH=src uv run --frozen python -m edgemech.site --canary --output build/pages
```

The canary traverses the same projection, file-writing, verification and staging
path as the full build, using one real assessed occurrence. It reopens the
persisted JSON and checks exact bytes and record count. The output is prominently
marked as a one-record canary. Inspect `build/pages/build-receipt.json`, verify the
nonempty JSON/CSV/catalogue outputs, and run the browser check below with `--canary`.
Then preserve the canary and use the same output path for the full build:

```sh
mv build/pages build/canary
PYTHONPATH=src uv run --frozen python -m edgemech.site --output build/pages
```

An existing output destination is refused; archive it under a new name before
rebuilding. Staging is private to the new build and published by a directory
rename after validation. Generated site files stay under ignored `build/`.
`sample.json`, `sample.csv`, `build-receipt.json`, and the paginated static
catalogue are deterministic for the same input revision and builder sources.
The site uses no CDN, remote JavaScript, analytics, embeddings or graph API.

The optional render check needs Playwright and an installed Chromium/Chrome.
Use the same Python launcher, browser and output path for canary and full checks:

```sh
python scripts/adhoc/check_browser_20261119.py --site build/pages \
  --output .temp/browser-qa --canary --browser /path/to/chrome
# Archive the canary receipt/screenshots before the full check.
python scripts/adhoc/check_browser_20261119.py --site build/pages \
  --output .temp/browser-qa --browser /path/to/chrome
uv run --frozen pytest -q
uv run --frozen ruff check src/edgemech tests scripts/adhoc
node --test tests/browser.test.cjs
```

The render check verifies desktop and 390px mobile layouts, detail permalink
reload, filter counts, independent assessment axes, empty/reset behavior, literal
markup queries, keyboard movement, CSV persistence, no-JavaScript catalogue,
asset-load failure, and every generated output hash. It writes screenshots and a
JSON receipt. The one-record canary does not exercise full-corpus filter counts or
pagination; the full check does.

## GitHub Pages

The Pages workflow checks PR builds and publishes **only from `main`** after a
reviewed merge. Repository Settings → Pages must select **GitHub Actions** before
the first deployment. This PR does not itself enable Pages or authorize a merge.
The intended URL after a successful deployment is
`https://culturebotai.github.io/EdgeMech/`. Do not advertise it as live before
verifying the actual deployment and served page. The workflow deploys only
`build/pages`, never the source checkout or `workspace/`.

Query parameters preserve search/filter/page state. `?id=<occurrence_id>#detail`
opens a stable detail within this fixed sample. Every table and detail value is
rendered as text; no content becomes HTML. A paginated catalogue, source links,
and downloads remain available with JavaScript disabled.
