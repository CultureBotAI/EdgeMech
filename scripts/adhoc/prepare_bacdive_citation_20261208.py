"""Prepare private BacDive metadata citations for the EdgeMech PR #295 plan, 2026-12-08.

Index reads the pinned strain download and frozen case selection. Write publishes one
occurrence-bound sidecar in the selected output directory. Neither operation scores an edge.
"""

import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

from bacdive_citation_cases_20261208 import MANIFEST, STRAIN_ID, select_cases
from bacdive_citation_json_20261208 import load_artifact_json
from edge_recanary_20261113.source_extract import array_records

RAW_SHA = "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2"
PREFIX = "kgmicrobe.strain:"


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save_once(path, data):
    """Publish a fully written file exclusively. A repeated identical publication is harmless."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            try:
                os.link(tmp, path)
            except FileExistsError:
                try:
                    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                except OSError as exc:
                    raise ValueError(f"Cannot reopen the private output: {path}") from exc
                try:
                    mode = os.fstat(fd).st_mode
                    if not stat.S_ISREG(mode) or mode & 0o077:
                        raise ValueError(f"Existing output must be a private regular file: {path}")
                    with os.fdopen(fd, "rb", closefd=False) as saved:
                        if saved.read() != data:
                            raise ValueError(f"Existing output differs: {path}")
                finally:
                    os.close(fd)
        finally:
            tmp.unlink(missing_ok=True)


def read_cases(path, root):
    data = path.read_bytes()
    selection = load_artifact_json(data)
    if encoded(selection) != encoded(select_cases(root)):
        raise ValueError("Selected occurrences differ from the verified frozen selection")
    return digest(data), [selection["canary"], *selection["batch"]]


def objects(value, pointer):
    if isinstance(value, dict):
        yield pointer, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            if isinstance(item, dict):
                yield f"{pointer}/{index}", item


def tokens(value):
    return [part.strip() for part in value.split(",") if part.strip()]


def accession_matches(field, curie, label):
    return curie == PREFIX + label.replace(" ", "-") and label in tokens(field["value"])


def source_id(value):
    return type(value) in (int, str) and str(value) != ""


def extract_fields(record, prefix, node, key, base):
    fields = []
    for pointer, obj in objects(node, f"{prefix}/{base}"):
        if key not in obj or not source_id(obj[key]):
            continue
        if key in ("culture collection no.", "species") and not isinstance(obj[key], str):
            continue
        refs = obj.get("@ref", [])
        if not isinstance(refs, list):
            refs = [refs]
        ref_ids = [r for r in refs if source_id(r)]
        wanted = {str(r) for r in ref_ids}
        bound = [
            {"id": entry["@id"], "pointer": ref_ptr, "entry": entry}
            for ref_ptr, entry in objects(record.get("Reference"), f"{prefix}/Reference")
            if source_id(entry.get("@id")) and str(entry["@id"]) in wanted
        ]
        field = {"pointer": f"{pointer}/{key}", "value": obj[key], "ref_ids": ref_ids, "refs": bound}
        if key == "species":
            field["ref_owner_pointer"] = pointer if ref_ids else None
        if key == "NCBI tax id" and "Matching level" in obj:
            field["matching_level"] = obj["Matching level"]
        fields.append(field)
    return fields


def index_records(rows, stream):
    direct = set()
    indirect = {}
    lpsn_ids = set()
    for row in rows:
        subject = row["subject"]
        if STRAIN_ID.fullmatch(subject):
            bid = int(subject.split("_")[-1])
            direct.add(bid)
            if row["object"].startswith("lpsn:"):
                lpsn_ids.add(bid)
        elif subject == PREFIX + row["subject_label"].replace(" ", "-"):
            indirect[row["subject_label"]] = subject

    output = []
    for index, raw in enumerate(stream):
        general = raw.get("General", {})
        bid = general.get("BacDive-ID")
        prefix = f"/{index}"
        external = raw.get("External links")
        joins = set()
        for _, item in objects(external, f"{prefix}/External links"):
            literal = item.get("culture collection no.")
            if isinstance(literal, str):
                joins.update(indirect[t] for t in tokens(literal) if t in indirect)
        if bid not in direct and not joins:
            continue
        if type(bid) is not int or bid <= 0:
            raise ValueError(f"Accession match lacks a numeric BacDive ID at {prefix}")
        summary = {
            "record": {"bacdive_id": bid, "pointer": prefix, "doi": general.get("doi") or None,
                       "url": f"https://bacdive.dsmz.de/strain/{bid}"},
            "accession_joins": sorted(joins),
            "collections": extract_fields(raw, prefix, external, "culture collection no.", "External links"),
            "taxa": extract_fields(raw, prefix, general.get("NCBI tax id"), "NCBI tax id", "General/NCBI tax id"),
        }
        if bid in lpsn_ids:
            classification_key = "Name and taxonomic classification"
            species_fields = []
            for base, classification in objects(raw.get(classification_key), classification_key):
                species_fields.extend(extract_fields(
                    raw, prefix, classification.get("LPSN"), "species", f"{base}/LPSN"
                ))
            summary["lpsn_species"] = species_fields
        output.append(summary)
    return output


def build_index(raw, cases, root, dest):
    case_sha, rows = read_cases(cases, root)
    before = raw.stat()
    hasher = hashlib.sha256()
    with raw.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    if hasher.hexdigest() != RAW_SHA:
        raise ValueError("Raw BacDive SHA-256 differs from the pinned download")
    selected = index_records(rows, array_records(raw))
    after = raw.stat()
    attrs = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    if any(getattr(before, key) != getattr(after, key) for key in attrs):
        raise ValueError("Raw file changed during indexing")
    body = {"raw_sha256": RAW_SHA, "manifest_sha256": MANIFEST[3], "cases_sha256": case_sha,
            "records": selected}
    save_once(dest, encoded({"body_sha256": digest(encoded(body)), "body": body}))


def classify(row, matches):
    if not matches:
        return "missing_source", [], "No exact strain ID or literal collection accession in this download"
    if len(matches) != 1:
        return "ambiguous_join", [], "Multiple raw records match the strain locator"
    hit = matches[0]
    collections = hit["collections"]
    if row["predicate"] == "biolink:close_match":
        label = row["object_label"]
        chosen = [f for f in collections if accession_matches(f, row["object"], label)]
        if chosen:
            return "agreeing_field", chosen, "Raw field lists the exact collection accession"
        # This negative case needs a single explicit different accession of the same collection.
        # A missing alias or an additional accession from another collection supplies no contradiction.
        prefix = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*)\s+\S+", label)
        if (prefix and row["object"] == PREFIX + label.replace(" ", "-") and len(collections) == 1
                and len(tokens(collections[0]["value"])) == 1):
            other = tokens(collections[0]["value"])[0]
            if re.fullmatch(re.escape(prefix[1]) + r"\s+\S+", other) and other != label:
                return "conflicting_field", collections, "Single same-collection field contains a different accession"
        return "record_only", [], "Collection field did not establish the original accession"
    if row["predicate"] == "biolink:subclass_of" and row["object"].startswith("NCBITaxon:"):
        taxid = row["object"].split(":", 1)[1]
        chosen = [f for f in hit["taxa"] if str(f["value"]) == taxid]
        if chosen:
            accession = [] if STRAIN_ID.fullmatch(row["subject"]) else [
                f for f in collections if accession_matches(f, row["subject"], row["subject_label"])
            ]
            return "agreeing_field", accession + chosen, "Structured NCBI identifier present; rank and relation require review"
        return "record_only", [], "No matching typed NCBI identifier"
    return "record_only", [], "Resolving the target LPSN identifier requires the versioned external crosswalk"


def make_sidecar(row, index):
    subject = row["subject"]
    if STRAIN_ID.fullmatch(subject):
        bid = int(subject.split("_")[-1])
        matches = [rec for rec in index if rec["record"]["bacdive_id"] == bid]
    else:
        matches = [rec for rec in index if subject in rec["accession_joins"]]
    disposition, fields, reason = classify(row, matches)
    sidecar = {"occurrence": row, "raw_sha256": RAW_SHA, "manifest_sha256": MANIFEST[3],
               "review_status": "queued", "production_credit": 0, "release_binding": "unresolved",
               "disposition": disposition, "reason": reason,
               "records": [rec["record"] for rec in matches], "fields": fields}
    if disposition == "record_only" and row["object"].startswith("lpsn:"):
        leads = [dict(field, role="name_resolves_text_only") for field in matches[0]["lpsn_species"]
                 if field["value"] == row.get("object_label") and field["value"].strip()]
        if leads:
            sidecar["leads"] = leads
    return sidecar


def write(index_path, cases, case, directory, root):
    if not re.fullmatch(r"[0-9a-f]{64}", case):
        raise ValueError("Expected the 64-character lowercase occurrence hash")
    sha, rows = read_cases(cases, root)
    records = {r["occurrence_id"].rsplit(":", 1)[-1]: r for r in rows}
    if case not in records:
        raise ValueError("Occurrence outside frozen selection")
    index = load_artifact_json(index_path.read_bytes())
    body = index["body"]
    if (digest(encoded(body)) != index["body_sha256"] or body["cases_sha256"] != sha
            or body["raw_sha256"] != RAW_SHA or body["manifest_sha256"] != MANIFEST[3]):
        raise ValueError("Unexpected index digest or source bindings")
    save_once(directory / f"{case}.json", encoded(make_sidecar(records[case], body["records"])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index")
    index.add_argument("--raw", type=Path, required=True)
    index.add_argument("--out", type=Path, required=True)
    writer = commands.add_parser("write")
    writer.add_argument("--index", type=Path, required=True)
    writer.add_argument("--case", required=True)
    writer.add_argument("--output-dir", type=Path, required=True)
    for sub in (index, writer):
        sub.add_argument("--cases", type=Path, required=True)
        sub.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    if args.command == "index":
        build_index(args.raw, args.cases, args.repo_root, args.out)
    else:
        write(args.index, args.cases, args.case, args.output_dir, args.repo_root)


if __name__ == "__main__":
    main()
