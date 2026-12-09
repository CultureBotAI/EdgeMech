"""Independently read back PR #295 BacDive preparation sidecars (2026-12-08).

Read the frozen sample, selected case rows, private raw download and saved JSON
sidecars. Print a JSON accounting receipt. No files or review states are written.
"""

import argparse
import codecs
import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_citation_json_20261208 import load_artifact_json

RAW_SHA = "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2"
SAMPLE = "artifacts/edge-sample-review-20261112/"
MANIFEST = SAMPLE + "manifest.jsonl"
TRACKED = {
    MANIFEST: "1457df4e1528d7749f39bc47b6a00d06571ea215e39934216f4bc75a2dc6c4f4",
    SAMPLE + "canary.jsonl": "e4addcfec2703cf8ef2cf879d5d1c244f5eefbd0cde0096b5e7f7170e06c8641",
    "artifacts/edge-recanary-20261113/canary.jsonl":
        "76b4556e9bb62cde92eaed764710f8bbe4a420b016602be1945cb9ed3d53d703",
}
CANARY = "urn:kg-microbe:occurrence:v1:a0d20a03ee2084cd2aa63d6669843075aae99c32241d8d1535f1306c6cf91823"
SELECTION_SHA = "ad6e9d3df843f363fc4b0cd4449edcde1f503d710f9d151ab297c28f8a7cd476"
STRAIN = "kgmicrobe.strain:"
# Verifier-side interpretation for the persisted preparation format. A claim
# about paper evidence, predicate validity or scientific review cannot pass as
# the explanation for observing a database field, even when that field replays.
REASONS = {
    ("missing_source", "any"): "No exact strain ID or literal collection accession in this download",
    ("ambiguous_join", "any"): "Multiple raw records match the strain locator",
    ("agreeing_field", "collection"): "Raw field lists the exact collection accession",
    ("conflicting_field", "collection"): "Single same-collection field contains a different accession",
    ("record_only", "collection"): "Collection field did not establish the original accession",
    ("agreeing_field", "ncbi"): "Structured NCBI identifier present; rank and relation require review",
    ("record_only", "ncbi"): "No matching typed NCBI identifier",
    ("record_only", "lpsn"): "Resolving the target LPSN identifier requires the versioned external crosswalk",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same_json(left, right):
    """Distinguish true, 1, '1', and other JSON scalars which Python may conflate."""
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def read_selection(root, selected_path, phase, case=None):
    require((phase == "case") == (case is not None), "--case is required only for --phase case")
    cases = load_artifact_json(selected_path.read_bytes())
    require(set(cases) == {"canary", "batch"}, "unexpected selected case structure")
    canary, batch = cases["canary"], cases["batch"]
    require(canary["occurrence_id"] == CANARY and len(batch) == 24, "unexpected selected cohorts")
    selected = {row["occurrence_id"]: row for row in [canary, *batch]}
    require(len(selected) == 25, "duplicate selected ID")
    ordered_ids = "".join(key + "\n" for key in selected)
    require(hashlib.sha256(ordered_ids.encode()).hexdigest() == SELECTION_SHA,
            "selection differs from the frozen 9045 and 24-case assignment")
    for relative, expected_digest in TRACKED.items():
        data = (root / relative).read_bytes()
        require(hashlib.sha256(data).hexdigest() == expected_digest, f"wrong digest: {relative}")
        rows = [json.loads(line) for line in data.splitlines()]
        if relative == MANIFEST:
            matching = {row["occurrence_id"]: row for row in rows if row["occurrence_id"] in selected}
            require(same_json(matching, selected), "selected rows differ from the frozen manifest")
            require(all(row["origin_transform"] == "bacdive/edges.tsv" for row in matching.values()),
                    "selected row outside the BacDive transform")
        else:
            require(all(row["occurrence_id"] not in selected for row in rows),
                    "selected row already in historical 50-case cohorts")
    if phase == "case":
        require(re.fullmatch(r"[0-9a-f]{64}", case), "expected a lowercase 64-hex case")
        key = "urn:kg-microbe:occurrence:v1:" + case
        require(key in selected, "case is outside the frozen selection")
        return [selected[key]]
    return [canary] if phase == "canary" else [canary, *batch]


def iter_records(path):
    """Parse the hashed raw array once. Keep only a chunk and the current record in memory."""
    hasher = hashlib.sha256()
    utf8 = codecs.getincrementaldecoder("utf-8")()
    decoder = json.JSONDecoder()
    with path.open("rb") as stream:
        buffer, pos, eof = "", 0, False

        def refill():
            nonlocal buffer, pos, eof
            require(not eof, "truncated raw JSON")
            chunk = stream.read(256 * 1024)
            hasher.update(chunk)
            eof = not chunk
            buffer = buffer[pos:] + utf8.decode(chunk, final=eof)
            pos = 0

        def next_token():
            nonlocal pos
            while True:
                while pos < len(buffer) and buffer[pos] in " \t\n\r":
                    pos += 1
                if pos < len(buffer) or eof:
                    return buffer[pos:pos + 1]
                refill()

        require(next_token() == "[", "expected an array of raw BacDive records")
        pos += 1
        index = 0
        if next_token() != "]":
            while True:
                while True:
                    try:
                        record, pos = decoder.raw_decode(buffer, pos)
                        break
                    except json.JSONDecodeError:
                        refill()
                yield index, record
                index += 1
                token = next_token()
                if token == "]":
                    break
                require(token == ",", "invalid raw record separator")
                pos += 1
                next_token()
        pos += 1
        require(next_token() == "", "unexpected data after the raw array")
        require(hasher.hexdigest() == RAW_SHA, "raw file differs from the pinned BacDive input")


def nested_entries(container, name, base_pointer):
    """Yield object-valued historical fields in singleton and array representations."""
    value = container.get(name)
    if isinstance(value, dict):
        yield base_pointer + "/" + name, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            if isinstance(item, dict):
                yield f"{base_pointer}/{name}/{index}", item


def raw_accessions(record, idx):
    for pointer, link in nested_entries(record, "External links", f"/{idx}"):
        value = link.get("culture collection no.")
        if isinstance(value, str):
            yield pointer + "/culture collection no.", value, link


def accession_tokens(raw_value):
    return [part.strip() for part in raw_value.split(",") if part.strip()]


def accession_slug(token):
    return token.replace(" ", "-")


def graph_locator(row):
    """The subject is the strain assertion source; an object-only ID cannot silently replace it."""
    subject = row["subject"]
    direct = re.fullmatch(r"kgmicrobe\.strain:bacdive_([1-9][0-9]*)", subject)
    if direct:
        return "bacdive", int(direct[1])
    if subject.startswith(STRAIN):
        label = row["subject_label"]
        require(subject == STRAIN + accession_slug(label), "collection CURIE differs from label")
        return "accession", label
    return "unbound", None


def matching_records(raw_path, selected):
    wanted = {graph_locator(row) for row in selected}
    matches = defaultdict(list)
    for idx, record in iter_records(raw_path):
        bid = record.get("General", {}).get("BacDive-ID")
        by_id = ("bacdive", bid)
        keys = {by_id} if by_id in wanted else set()
        for _, value, _ in raw_accessions(record, idx):
            for token in accession_tokens(value):
                by_accession = ("accession", token)
                if by_accession in wanted:
                    keys.add(by_accession)
        for key in keys:
            matches[key].append((idx, record))
    return matches


def field_rows(row, index, record):
    """Inspect only fields relevant to the selected identity or taxonomy assertion."""
    obj = row["object"]
    if row["predicate"] == "biolink:close_match" and obj.startswith(STRAIN):
        require(STRAIN + accession_slug(row["object_label"]) == obj,
                "collection accession label does not encode the original graph object")
        for pointer, value, parent in raw_accessions(record, index):
            if row["object_label"] in accession_tokens(value):
                yield pointer, value, parent
    if row["predicate"] == "biolink:subclass_of" and re.fullmatch(r"NCBITaxon:[1-9][0-9]*", obj):
        exact = []
        for path, entry in nested_entries(record["General"], "NCBI tax id", f"/{index}/General"):
            taxid = entry.get("NCBI tax id")
            if type(taxid) in (str, int) and str(taxid) == obj.partition(":")[2]:
                exact.append((path + "/NCBI tax id", taxid, entry))
        if exact and graph_locator(row)[0] == "accession":
            for ptr, value, parent in raw_accessions(record, index):
                if row["subject_label"] in accession_tokens(value):
                    yield ptr, value, parent
        yield from exact


def collection_prefix(accession):
    match = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*)\s+\S+", accession)
    return match[1] if match else None


def conflicting_collection(row, index, record):
    if row["predicate"] != "biolink:close_match" or graph_locator(row)[0] != "bacdive":
        return []
    candidates = list(raw_accessions(record, index))
    if len(candidates) != 1:
        return []
    pointer, value, parent = candidates[0]
    tokens = accession_tokens(value)
    expected = row["object_label"]
    if len(tokens) != 1 or tokens[0] == expected or not collection_prefix(expected):
        return []
    if collection_prefix(tokens[0]) == collection_prefix(expected):
        return [(pointer, value, parent)]
    return []


def qualified_field(pointer, value, parent, index, record):
    ids = parent.get("@ref")
    ids = ids if isinstance(ids, list) else ([] if ids is None else [ids])
    require(all(type(refid) in (int, str) and str(refid).strip() for refid in ids),
            "unrecognized raw reference identifier")
    ids_as_text = {str(refid) for refid in ids}
    refs = [{"id": ref["@id"], "pointer": path, "entry": ref}
            for path, ref in nested_entries(record, "Reference", f"/{index}")
            if "@id" in ref and str(ref["@id"]) in ids_as_text]
    field = {"pointer": pointer, "value": value, "ref_ids": ids, "refs": refs}
    if pointer.endswith("/NCBI tax id") and "Matching level" in parent:
        field["matching_level"] = parent["Matching level"]
    return field


def normalized(items):
    """Ignore list ordering for sets of bindings while retaining duplicates and JSON types."""
    return sorted(json.dumps(item, sort_keys=True) for item in items)


def assertion_family(row):
    if row["predicate"] == "biolink:close_match" and row["object"].startswith(STRAIN):
        return "collection"
    if row["predicate"] == "biolink:subclass_of":
        if re.fullmatch(r"NCBITaxon:[1-9][0-9]*", row["object"]):
            return "ncbi"
        if re.fullmatch(r"lpsn:[1-9][0-9]*", row["object"]):
            return "lpsn"
    raise ValueError("outside the bounded metadata citation assertion families")


def raw_lpsn_leads(row, matches):
    """Bind a textual name and that source object's own references; the graph ID stays unresolved."""
    if len(matches) != 1:
        return []
    index, record = matches[0]
    leads = []
    for path, classification in nested_entries(record, "Name and taxonomic classification", f"/{index}"):
        for lpsn_path, lpsn in nested_entries(classification, "LPSN", path):
            species = lpsn.get("species")
            if isinstance(species, str) and species and species == row["object_label"]:
                lead = qualified_field(lpsn_path + "/species", species, lpsn, index, record)
                lead["role"] = "name_resolves_text_only"
                lead["ref_owner_pointer"] = lpsn_path if lead["ref_ids"] else None
                leads.append(lead)
    return leads


def check_saved(row, matches, saved):
    family = assertion_family(row)
    require(same_json(saved["occurrence"], row), "sidecar occurrence differs from manifest")
    require(saved["manifest_sha256"] == TRACKED[MANIFEST] and saved["raw_sha256"] == RAW_SHA,
            "sidecar cites a different input")
    require(saved["review_status"] == "queued" and same_json(saved["production_credit"], 0)
            and saved["release_binding"] == "unresolved", "invalid scientific status")
    records = []
    for index, record in matches:
        bid = record["General"]["BacDive-ID"]
        records.append({"bacdive_id": bid, "pointer": f"/{index}", "doi": record["General"].get("doi") or None,
                        "url": f"https://bacdive.dsmz.de/strain/{bid}"})
    require(normalized(saved["records"]) == normalized(records), "raw record identities differ")
    fields = []
    if not matches:
        expected = "missing_source"
    elif len(matches) > 1:
        expected = "ambiguous_join"
    else:
        index, record = matches[0]
        fields = [qualified_field(ptr, value, parent, index, record)
                  for ptr, value, parent in field_rows(row, index, record)]
        expected = "agreeing_field" if fields else "record_only"
        if not fields:
            fields = [qualified_field(ptr, value, parent, index, record)
                      for ptr, value, parent in conflicting_collection(row, index, record)]
            if fields:
                expected = "conflicting_field"
    require(saved["disposition"] == expected, f"expected {expected}, got {saved['disposition']}")
    kind = "any" if expected in {"missing_source", "ambiguous_join"} else family
    require(saved["reason"] == REASONS[expected, kind], "incorrect rationale for disposition and assertion")
    require(normalized(saved["fields"]) == normalized(fields), "field values, pointers or references differ")
    keys = {"occurrence", "raw_sha256", "manifest_sha256", "review_status",
            "production_credit", "release_binding", "disposition", "reason", "records", "fields"}
    leads = raw_lpsn_leads(row, matches) if expected == "record_only" and family == "lpsn" else []
    if leads:
        keys.add("leads")
        require(normalized(saved.get("leads", [])) == normalized(leads),
                "LPSN name lead, scope, pointer or references differ")
    require(set(saved) == keys, "unexpected sidecar schema")


def main():
    started = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "batch", "case"), required=True)
    parser.add_argument("--case", help="Selected occurrence hash for single-case replay")
    args = parser.parse_args()
    rows = read_selection(args.repo_root, args.cases, args.phase, args.case)
    expected_files = {row["occurrence_id"].rsplit(":", 1)[1] + ".json" for row in rows}
    if args.phase == "case":
        require((args.output_dir / (args.case + ".json")).is_file(), "missing requested sidecar")
    else:
        actual_files = {path.name for path in args.output_dir.glob("*.json")}
        require(expected_files == actual_files, "missing or extra sidecar JSON files")
    matches = matching_records(args.raw, rows)
    counts, sidecar_hashes = Counter(), {}
    for row in rows:
        key = row["occurrence_id"]
        path = args.output_dir / (key.rsplit(":", 1)[1] + ".json")
        require(path.is_file() and not path.is_symlink(), f"expected regular sidecar: {path}")
        data = path.read_bytes()
        try:
            saved = load_artifact_json(data)
            check_saved(row, matches[graph_locator(row)], saved)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{key}: {exc}") from exc
        counts[saved["disposition"]] += 1
        sidecar_hashes[key] = hashlib.sha256(data).hexdigest()
    print(json.dumps({"phase": args.phase, "elapsed_seconds": round(time.monotonic() - started, 3),
                      "raw_sha256": RAW_SHA, "manifest_sha256": TRACKED[MANIFEST],
                      "checked": len(rows), "new_in_phase": {"canary": 1, "batch": 24, "case": 0}[args.phase],
                      "queued": len(rows), "production_credit": 0,
                      "dispositions": dict(counts), "sidecar_sha256": sidecar_hashes}, sort_keys=True))


if __name__ == "__main__":
    main()
