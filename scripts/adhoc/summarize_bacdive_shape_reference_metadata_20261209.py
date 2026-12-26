"""Count lookup metadata at the original cell-shape references lacking a unique DOI (#345, 2026-12-09).

Inputs are the certified shape occurrence JSONL and raw BacDive JSON array. Select one
released ordinal for the pilot, then omit --ordinal for the same full path. Publish only
aggregate JSON; reference text, strain-level identifiers and URLs stay in the inputs.
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

OCCURRENCES = "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"
SUMMARY = "b9178a0aab0164714b4b8a007f2218189bd42fff693e9cffbb402162f6fb07e7"
DISPOSITION = "shape_field_without_unique_literal_bibliographic_doi"
PMID = r"[1-9][0-9]{0,7}"
PMID_FIELDS = {"pmid", "pubmed", "pubmedid", "pubmedidentifier"}
PMID_HOST = {"pubmed.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov"}
MARKED_PMID = re.compile(rf"\bPMID(?:\s*:\s*|\s+)({PMID})(?![\w-]|\.\d)", re.I)
HTTP_URL = re.compile(r"""(?<![\w/])https?://[^\s<>"']+""", re.I)


def checked(path, sha):
    data = path.read_bytes()
    if digest(data) != sha:
        raise ValueError(f"Pinned input differs: {path.name}")
    return data


def at(record, index, path):
    components = path.split("/")
    if components[:2] != ["", str(index)]:
        raise ValueError("Pointer belongs to another record")
    for token in components[2:]:
        token = token.replace("~1", "/").replace("~0", "~")
        record = record[int(token)] if isinstance(record, list) else record[token]
    return record


def metadata(entry):
    """Accept numeric IDs only in named PMID fields, explicit PMID labels, or NCBI PubMed URLs."""
    fields, pmids, url_hosts = {}, defaultdict(set), Counter()
    json_types = {str: "string", int: "number", float: "number", type(None): "null",
                  bool: "boolean", list: "array", dict: "object"}
    for key, value in entry.items():
        kind = json_types[type(value)]
        if isinstance(value, str) and not value.strip():
            kind = "empty_string"
        fields[key] = kind
        if key == "@id":
            continue
        name = re.sub("[^a-z0-9]", "", key.lower())
        values = value if isinstance(value, list) else [value]
        for part in values:
            if type(part) not in (int, str):
                continue
            token = str(part).strip()
            if name in PMID_FIELDS and re.fullmatch(PMID, token):
                pmids[key].add(token)
            pmids[key].update(MARKED_PMID.findall(token))
            for candidate in HTTP_URL.findall(token):
                try:
                    url = urlsplit(candidate.rstrip(".,;:)]}"))
                    host = (url.hostname or "").lower().rstrip(".")
                except ValueError:
                    continue
                if not host or url.username is not None or url.password is not None:
                    continue
                url_hosts[(key, host)] += 1
                if host in PMID_HOST:
                    route = "/" if host == "pubmed.ncbi.nlm.nih.gov" else "/pubmed/"
                    match = re.fullmatch(route + f"({PMID})/?", url.path)
                    if match:
                        pmids[key].add(match[1])
    return fields, {k: v for k, v in pmids.items() if v}, url_hosts


def summarize(source, raw, ordinal):
    base = json.loads(checked(source / "summary.json", SUMMARY))
    if base["occurrence_jsonl_sha256"] != OCCURRENCES or base["raw_sha256"] != RAW_SHA:
        raise ValueError("Pilot parentage differs")
    selected = defaultdict(list)
    selected_ids = set()
    for line in checked(source / "occurrences.jsonl", OCCURRENCES).splitlines():
        row = json.loads(line)
        if row["disposition"] != DISPOSITION or ordinal is not None and row["row_number"] != ordinal:
            continue
        idx, = row["raw_record_indices"]
        selected[idx].append(row)
        selected_ids.add(row["occurrence_id"])
    expected = base["dispositions"][DISPOSITION] if ordinal is None else 1
    if len(selected_ids) != expected:
        raise ValueError("Wrong partition, repeated occurrence or missing canary")

    field_types, key_sets, host_counts, resolutions = Counter(), Counter(), Counter(), Counter()
    key_sets_with_hosts = Counter()
    ref_ids, connected, with_pmids, with_title, with_url = set(), set(), set(), set(), set()
    titles, title_author_pairs = set(), set()
    pmids_by_field, all_pmids = defaultdict(set), set()
    fields_with_pmids = Counter()
    entries = seen_rows = 0
    for idx, record in iter_records(raw):
        if idx not in selected:
            continue
        seen_entries = {}
        for row in selected[idx]:
            seen_rows += 1
            oid = row["occurrence_id"]
            if row["bacdive_id"] != record["General"]["BacDive-ID"]:
                raise ValueError("Strain identity mismatch")
            for shape in row["matching_field_observations"]:
                if at(record, idx, shape["field_pointer"]) != shape["raw_shape"]:
                    raise ValueError("Original cell-shape value differs")
                for link in shape["reference_links"]:
                    resolutions[link["resolution"]] += 1
                    if at(record, idx, link["ref_pointer"]) != link["raw_reference_id"]:
                        raise ValueError("Owner reference differs")
                    if link["resolution"] != "unique":
                        continue
                    info, = link["entries"]
                    ptr = info["reference_pointer"]
                    if not re.fullmatch(rf"/{idx}/Reference(?:/[0-9]+)*", ptr):
                        raise ValueError("Outside the selected reference entry")
                    entry = at(record, idx, ptr)
                    if (entry["@id"] != info["raw_reference_id"] or info["reference_id"] != link["reference_id"]
                            or any(d["role"] in {"reference_doi", "bibliography_doi"} for d in info["doi_occurrences"])):
                        raise ValueError("Reference identity or DOI scope differs")
                    connected.add(oid)
                    if ptr not in seen_entries:
                        entries += 1
                        ref_ids.add(info["reference_id"])
                        fields, found, hosts = metadata(entry)
                        key_sets[tuple(sorted(fields))] += 1
                        key_sets_with_hosts[tuple(sorted(fields)), tuple(sorted(hosts))] += 1
                        field_types.update(fields.items())
                        host_counts.update(hosts)
                        fields_with_pmids.update(found.keys())
                        for field, ids in found.items():
                            pmids_by_field[field].update(ids)
                            all_pmids.update(ids)
                        title = entry.get("title")
                        has_title = isinstance(title, str) and bool(title.strip())
                        if has_title:
                            titles.add(title)
                            title_author_pairs.add((title, json.dumps(entry.get("authors"), sort_keys=True)))
                        seen_entries[ptr] = bool(found), has_title, bool(hosts)
                    has_pmid, has_title, has_url = seen_entries[ptr]
                    if has_pmid:
                        with_pmids.add(oid)
                    if has_title:
                        with_title.add(oid)
                    if has_url:
                        with_url.add(oid)
    if seen_rows != expected:
        raise ValueError("Unmatched source records")
    return {
        "release_manifest_sha256": base["release_manifest_sha256"], "scope_sha256": base["scope_sha256"],
        "shape_occurrences_sha256": OCCURRENCES, "raw_sha256": RAW_SHA, "selected_disposition": DISPOSITION,
        "ordinal": ordinal, "selected_graph_occurrences": expected, "distinct_raw_records": len(selected),
        "occurrences_with_unique_reference_entry": len(connected),
        "occurrences_without_unique_reference_entry": expected - len(connected),
        "occurrences_with_title": len(with_title), "distinct_literal_titles": len(titles),
        "distinct_literal_title_author_pairs": len(title_author_pairs),
        "occurrences_with_absolute_url": len(with_url), "occurrences_with_both_title_and_url": len(with_title & with_url),
        "field_reference_links_by_resolution": dict(resolutions), "distinct_raw_reference_entries": entries,
        "distinct_bacdive_reference_ids": len(ref_ids), "reference_key_sets": [
            {"fields": keys, "entries": count} for keys, count in sorted(key_sets.items())],
        "reference_key_sets_with_url_hosts": [
            {"fields": keys, "url_fields_and_hosts": [{"field": k, "host": h} for k, h in hosts], "entries": count}
            for (keys, hosts), count in sorted(key_sets_with_hosts.items())],
        "reference_field_types": [{"field": k, "json_type": t, "entries": n}
                                  for (k, t), n in sorted(field_types.items())],
        "absolute_http_urls_by_field_and_host": [{"field": k, "host": h, "values": n}
                                                 for (k, h), n in sorted(host_counts.items())],
        "entries_with_pmids_by_field": dict(fields_with_pmids),
        "distinct_pmids_by_field": {k: len(ids) for k, ids in pmids_by_field.items()},
        "distinct_well_formed_pmids": len(all_pmids), "occurrences_with_well_formed_pmid": len(with_pmids),
        "online_resolutions": 0, "additional_literal_dois": 0, "scientific_review_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "raw", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    data = encoded(summarize(args.source, args.raw, args.ordinal))
    save_once(args.output, data)
    checked(args.output, digest(data))
    print(digest(data))
