# September source-reference ownership for METPO:2000037

This offline lookup links eligible primary BacDive originals to their immediate raw
reference owners using the physical release and producer row, including its relation.
The archived generator emits the same predicate from two separate source branches.
One relation identifies a reference on the individual entry. The other identifies the
reference on the enclosing panel. Both branches can yield the same subject, predicate
and target in different release rows. The lookup preserves multiple matching positions
within the indicated branch. An unresolved reference stays unresolved.

The private JSONL stores physical identities, positions and citation metadata.
Record references, bibliography and record-version identifiers retain their own roles.
Summary counts distinguish a single source position, identifiers common to all
possible positions and identifiers present on any candidate. Citation availability
and scientific review are separate from this source accounting.

Use the project environment and set `B`, `KG`, `OUT` and `ORDINAL` to the local
source directory, KG checkout, private output directory and enrolled control ordinal.

```sh
python scripts/adhoc/bacdive_fermentation_citation_sources_20261211.py \
  --root "$B" --kg "$KG" --out "$OUT" --ordinal "$ORDINAL"
```

Reopen the single original in `pilot.jsonl.gz` and check its unique producer and
record-local parent reference. Supply the measured digest of `pilot-verification.json`
as `--pilot-verification` together with `--full` to produce the population lookup.
The full command checks the enrolled control files before opening the population inputs
and compares its complete control row and citation inventory in the saved output.

`compare_bacdive_fermentation_citations_20261211.py` takes the same source directory
(`--root`), lookup directory (`--folder`) and authenticated `--pilot-summary` digest.
Run it once with `--out` to produce the one-original key comparison. Reopen that
file before supplying its path as `--verified-control`, the digest of
`verification.json` as `--full-summary`, and a distinct output path. The comparison
measures ordinal intersections against the constituent earlier lookup files and
distinguishes citation keys newly present from those newly qualified. The number
of mapped records has no effect on scientific assessment counts.
