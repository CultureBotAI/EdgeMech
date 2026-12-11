"""Export released DOI occurrence identities for the #321 field comparison, 2026-12-11.

Read frozen physical rows, selection bitmaps and an independent per-work count.
Write a private TSV and manifest. Run --pilot first, then supply its directory.
"""

import argparse
import gzip
import io
import json
from collections import Counter
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_release_doi_roles_arrow_20261211 import (
    CENSUS,
    PILOT,
    PRIMARY,
    SCOPE,
    pinned,
    publication_keys,
    selected_rows,
)

REFERENCE_PILOT = "fcb25b792af39b0d0a353d41cdf2688225459aa628c7da2a06e49b42ecdd208b"
REFERENCE_FULL = "8844effd8aab69940b84e39fbb2f7174bb0da20fe8d21c004cadda4d33777b88"
HEADER = b"ordinal\trow_sha256\tpredicate\tdoi\n"
PILOT_TSV_SHA256 = "53495c3ef8866f2e3bc4c4df0c13435aebd0e1a802a9b0f1796aa5661c2b3a70"


def make_roster(rows, header, reference):
    source, publications, predicate = map(header.index, ("primary_knowledge_source", "publications", "predicate"))
    eligible = 0
    work_counts = Counter()
    predicates = Counter()
    output = io.BytesIO()
    output.write(HEADER)
    control_line = None
    previous = 0
    for ordinal, raw, row_hash in rows:
        cells = raw.rstrip(b"\r\n").split(b"\t")
        if len(cells) != len(header):
            raise ValueError(f"Physical column count differs at {ordinal}")
        if cells[source] != PRIMARY:
            continue
        eligible += 1
        if b"10." not in cells[publications]:
            continue
        _, keys, unsupported = publication_keys(cells[publications])
        if unsupported or len(keys) > 1:
            raise ValueError(f"Unexpected released DOI spelling or multiplicity at {ordinal}")
        if not keys:
            continue
        if ordinal <= previous or digest(raw) != row_hash:
            raise ValueError(f"Physical identity or ordering mismatch at {ordinal}")
        previous = ordinal
        work = next(iter(keys))
        relation = cells[predicate].decode()
        if not relation or any(c in relation + work for c in "\t\r\n"):
            raise ValueError(f"Invalid TSV field at {ordinal}")
        line = f"{ordinal}\t{row_hash}\t{relation}\t{work}\n".encode()
        output.write(line)
        work_counts[work] += 1
        predicates[relation] += 1
        if ordinal == PILOT:
            control = reference["physical_control"]
            if (ordinal != control["ordinal"] or row_hash != control["physical_sha256"]
                    or work not in control["publication_doi_to_native_role"]):
                raise ValueError("Control differs from the independent physical record")
            control_line = line
    expected_counts = {doi: sum(roles.values()) for doi, roles in reference["by_doi"].items()}
    if (eligible != reference["counts"]["eligible_primary_rows"] or work_counts != expected_counts
            or work_counts.total() != reference["counts"]["rows_with_publication_doi"] or control_line is None):
        raise ValueError("Physical roster differs from the independent occurrence counts or lacks the control")
    return output.getvalue(), control_line, {
        "eligible_primary_rows": eligible, "rows": work_counts.total(), "distinct_dois": len(work_counts),
        "by_predicate": dict(predicates),
    }


def roster_manifest(pilot, counts, raw, compressed, control):
    return {
        **counts,
        "phase": "pilot" if pilot else "full",
        "control_tsv": control.decode().rstrip("\n"),
        "census_sha256": CENSUS,
        "scope_sha256": SCOPE,
        "reference_sha256": REFERENCE_PILOT if pilot else REFERENCE_FULL,
        "roster_sha256": digest(compressed),
        "compressed_bytes": len(compressed),
        "uncompressed_sha256": digest(raw),
    }


def verified_pilot(directory):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    compressed = pinned(directory / "originals.tsv.gz", manifest["roster_sha256"])
    raw = gzip.decompress(compressed)
    if digest(raw) != PILOT_TSV_SHA256:
        raise ValueError("Expected the pinned one-occurrence pilot")
    control = raw.removeprefix(HEADER)
    predicate = control.decode().split("\t")[2]
    counts = {"eligible_primary_rows": 1, "rows": 1, "distinct_dois": 1, "by_predicate": {predicate: 1}}
    if manifest != roster_manifest(True, counts, raw, compressed, control):
        raise ValueError("Saved pilot manifest disagrees with its occurrence or frozen inputs")
    return control


def publish_roster(path, raw):
    try:
        save_once(path, gzip.compress(raw, compresslevel=6, mtime=0))
    except ValueError:
        # Existing gzip streams can have different headers for identical source bytes.
        if path.is_symlink() or not path.is_file():
            raise
    compressed = path.read_bytes()
    if gzip.decompress(compressed) != raw:
        raise ValueError("Existing roster differs from the verified physical rows")
    return compressed


def export(census_dir, scope_dir, reference_path, output, pilot_dir):
    pilot = pilot_dir is None
    census = json.loads(pinned(census_dir / "census-manifest.json", CENSUS))
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    reference_sha = REFERENCE_PILOT if pilot else REFERENCE_FULL
    reference = json.loads(pinned(reference_path, reference_sha))
    pilot_control = None if pilot else verified_pilot(pilot_dir)
    rows = selected_rows(census_dir, scope_dir, census, scope, pilot)
    raw, control, summary = make_roster(rows, census["source"]["header"], reference)
    if pilot_control is not None and pilot_control != control:
        raise ValueError("The verified pilot row differs from its full-sweep occurrence")
    if pilot and digest(raw) != PILOT_TSV_SHA256:
        raise ValueError("Physical pilot differs from the pinned one-occurrence TSV")
    compressed = publish_roster(output / "originals.tsv.gz", raw)
    payload = encoded(roster_manifest(pilot, summary, raw, compressed, control))
    save_once(output / "manifest.json", payload)
    pinned(output / "manifest.json", digest(payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "reference", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    export(args.census, args.scope, args.reference, args.output, args.verified_pilot)
