"""Independently verify one field-reference join for the BacDive shape review, 2026-12-09.

Inputs are the release, finalized producer, selected scope, METPO sheet, raw JSON
and DOI catalogue. Persist a private one-row receipt containing source pointers.
"""

import argparse
import csv
import hashlib
import json
import zlib
from contextlib import contextmanager
from io import StringIO
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once
from verified_bacdive_catalog_20261209 import verified_catalog
from verify_bacdive_citation_sidecars_20261208 import iter_records

ORDINAL = 4_421_356
SUBJECT = "kgmicrobe.strain:bacdive_140893"
OBJECT = "METPO:1000681"
RAW = "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2"
SHEET = "ec9700569bf5e83d39fe4c29f525c06d3c396adfad2ce0bf33072b8b1a1b1409"
CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
FINAL = "149e31f40cbec682e80752e6e19f5fac8e4767e96af28846e5e8fad843db8725"
FP = "5445a83540c511026e4a02531083c5292ca3b892a8b750532033388e03b9594f"


def require(value, reason):
    if not value:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(path, expected):
    data = path.read_bytes()
    require(sha(data) == expected, f"Input changed: {path.name}")
    return data


@contextmanager
def verified_tsv(path, expected):
    """Bind the header and all rows to one stream, even for an early pilot hit."""
    with path.open("rb") as source:
        header = source.readline()
        digest = hashlib.sha256(header)

        def rows():
            for line in source:
                digest.update(line)
                yield line

        yield header, rows()
        # An early return from the caller must still authenticate the unselected tail.
        while block := source.read(1024 * 1024):
            digest.update(block)
        require(digest.hexdigest() == expected, f"Input changed: {path.name}")


def row_at(path, expected, ordinal):
    with verified_tsv(path, expected) as (raw_header, handle):
        header = raw_header.decode().rstrip("\r\n").split("\t")
        for number, line in enumerate(handle, 1):
            if number == ordinal:
                values = line.decode().rstrip("\r\n").split("\t")
                return dict(zip(header, values, strict=True)), sha(line)
    raise ValueError("Missing release row")


def producer_row(path, expected, release):
    matches = []
    with verified_tsv(path, expected) as (raw_header, handle):
        fields = raw_header.decode().rstrip("\r\n").split("\t")
        projected = [release[key] for key in fields]
        for number, line in enumerate(handle, 1):
            if line.startswith(SUBJECT.encode() + b"\t") and line.decode().rstrip("\r\n").split("\t") == projected:
                matches.append((number, sha(line)))
    require(len(matches) == 1, "Finalized producer projection is absent or repeated")
    return matches[0]


def verify(kg, scope_dir, catalogue):
    merged = kg / "data/merged/20260929"
    producer = kg / "data/transformed/bacdive"
    raw = kg / "data/raw"
    release = json.loads(pinned(merged / "manifest.json", RELEASE))
    final = json.loads(pinned(producer / "source_finalization.json", FINAL))
    fp = json.loads(pinned(producer / "source_fingerprint.json", FP))
    for item in release["provenance"]["configured_source_markers"]["bacdive"].split():
        key, prefix = item.split("=")
        marker = fp["schema"]["digest"] if key == "schema" else fp[key]
        require(marker.startswith(prefix), "Release producer fingerprint mismatch")
    require(final["producer_code"]["fingerprint"] == fp["code"], "Finalized code mismatch")
    edges = release["members"]["merged-kg_edges.tsv"]["sha256"]
    row, row_sha = row_at(merged / "merged-kg_edges.tsv", edges, ORDINAL)
    require([row[k] for k in ("subject", "predicate", "object", "relation", "primary_knowledge_source")] ==
            [SUBJECT, "biolink:has_phenotype", OBJECT, "RO:0002200", "infores:bacdive"], "Release identity mismatch")
    producer_ordinal, psha = producer_row(producer / "edges.tsv", final["members"]["edges.tsv"]["sha256"], row)
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    require((scope["release_manifest_sha256"], scope["edge_member_sha256"]) == (RELEASE, edges), "Scope release mismatch")
    part, = [p for p in scope["partitions"] if p["first"] <= ORDINAL <= p["last"]]
    bits = zlib.decompress(pinned(scope_dir / part["file"], part["sha256"]))
    byte, bit = divmod(ORDINAL - part["first"], 8)
    require(sha(bits) == part["bitmap_sha256"] and bits[byte] & (1 << bit), "Selected bit missing")
    with StringIO(pinned(raw / "metpo_sheet.tsv", SHEET).decode(), newline="") as handle:
        children = [r for r in csv.DictReader(handle, delimiter="\t") if r["parent classes (one strongly preferred)"] == "cell shape"]
    term, = [r for r in children if r["ID"] == OBJECT]
    require(len(children) == len({r["ID"] for r in children}) == 30 and term["bacdive keyword synonym"] == "rod-shaped",
            "Shape concept or exact BacDive synonym differs")
    node_file = "data/transformed/ontologies/metpo_nodes.tsv"
    node_sha, = [r["sha256"] for r in final["inputs"] if r["path"].endswith("/" + node_file)]
    with StringIO(pinned(kg / node_file, node_sha).decode(), newline="") as handle:
        node, = [r for r in csv.DictReader(handle, delimiter="\t") if r["id"] == OBJECT]
    require(node["name"] == term["label"] and term["bacdive keyword synonym"] in node["synonym"].split("|"),
            "Finalized METPO node and retained sheet disagree")

    # The streaming reader hashes the entire original array; exhaust it before using the selected record.
    record_index, selected = None, None
    for index, record in iter_records(raw / "bacdive_strains.json"):
        if index == 63805:
            record_index = index
            selected = record
    require(selected is not None and selected["General"]["BacDive-ID"] == 140893, "Raw record identity differs")
    field = selected["Morphology"]["cell morphology"]
    require(field["cell shape"] == term["bacdive keyword synonym"], "Raw field is not the exact BacDive synonym")
    reference_id = field["@ref"]
    refs = [(i, r) for i, r in enumerate(selected["Reference"]) if str(r["@id"]) == str(reference_id)]
    require(len(refs) == 1 and str(reference_id) == "43725", "Missing or duplicate field reference")
    i, citation = refs[0]
    owner = f"/{record_index}/Morphology/cell morphology"
    entry = f"/{record_index}/Reference/{i}"
    with verified_catalog(catalogue, CATALOG) as db:
        meta = dict(db.execute("SELECT key, value FROM metadata"))
        require(meta["phase"] == "full" and meta["raw_sha256"] == RAW, "Catalogue input mismatch")
        require(db.execute("SELECT record_index FROM records WHERE bacdive_id=140893").fetchall() == [(record_index,)],
                "Catalogue strain is missing or ambiguous")
        links = db.execute("SELECT ref_pointer, reference_id FROM field_reference_links WHERE record_index=? AND owner_pointer=?",
                           (record_index, owner)).fetchall()
        require(links == [(owner + "/@ref", str(reference_id))], "Catalogue field reference differs")
        hits = db.execute("SELECT pointer, reference_id, role, raw_token, normalized_doi, start_char, end_char FROM doi_occurrences "
                          "WHERE record_index=? AND reference_pointer=?", (record_index, entry)).fetchall()
    hit, = hits
    pointer, rid, role, literal, doi, start, end = hit
    require(rid == str(reference_id) and role == "reference_doi" and pointer == entry + "/doi~1url",
            "Catalogue DOI reference has a different role or pointer")
    source = citation["doi/url"]
    require(0 <= start < end <= len(source) and source[start:end] == literal == doi == "10.1099/ijsem.0.000893",
            "Raw bibliography disagrees with the catalogue span")
    return {"schema": "independent-bacdive-shape-pilot/1", "ordinal": ORDINAL, "release_row_sha256": row_sha,
            "producer_ordinal": producer_ordinal, "producer_row_sha256": psha, "eligible": True, "term": OBJECT,
            "raw_bacdive_id": 140893, "raw_field_pointer": owner + "/cell shape", "owner_reference_pointer": owner + "/@ref",
            "raw_reference_id": reference_id, "reference_entry_pointer": entry, "doi_pointer": pointer,
            "doi_role": role, "normalized_doi": doi, "scientific_review_credit": 0,
            "extent": "Retained BacDive field reference and bibliographic DOI; paper support unassessed."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "scope", "catalog", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    data = encoded(verify(args.kg, args.scope, args.catalog))
    save_once(args.output, data)
    require(args.output.read_bytes() == data, "Persisted pilot differs")
    print(sha(data))


if __name__ == "__main__":
    main()
