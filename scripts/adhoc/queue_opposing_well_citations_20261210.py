"""Build the private bibliographic review queue for the two-well #569 cohort, 2026-12-10.

Inputs are the frozen BacDive JSON, #308 DOI SQLite, September release edges and
eligibility bitmap. The private gzip maps original occurrences to citation sources.
"""

import argparse
import gzip
import hashlib
import json
import os
import sqlite3
import stat
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from audit_bacdive_opposing_wells_20261210 import (
    MEMBER,
    SCOPE,
    WELL_2,
    WELL_12,
    checked_bytes,
    graph_evidence,
    read_panels,
)
from kg_microbe_curation.identity import occurrence_id
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
PANEL = "/Physiology and metabolism/API zym"
ACQUISITION = {"reference_doi", "bibliography_doi"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def raw_value(record, index, pointer):
    parts = pointer.split("/")
    require(parts[:2] == ["", str(index)], "Pointer leaves the selected record")
    value = record
    for token in parts[2:]:
        key = token.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def reference_key(raw):
    if type(raw) in (int, str):
        text = str(raw).strip()
        if text.isascii() and text.isdigit():
            return str(int(text))
    return None


def same_item_pmids(obj, pointer):
    out = []
    for key in ("pubmed", "Pubmed-ID"):
        if key in obj:
            normalized = reference_key(obj[key])
            require(normalized not in (None, "0"), "Malformed PMID in a selected source item")
            out.append({"pointer": pointer + "/" + key, "raw": obj[key], "pmid": normalized})
    return out


def panel_references(record, index, panel):
    root = f"/{index}"
    refs = record.get("Reference")
    items = defaultdict(list)
    if isinstance(refs, dict):
        entries = [(root + "/Reference", refs)]
    else:
        entries = [(root + f"/Reference/{i}", obj) for i, obj in enumerate(refs or [])]
    for ptr, obj in entries:
        if isinstance(obj, dict) and (key := reference_key(obj.get("@id"))) is not None:
            items[key].append((ptr, obj))
    loc = root + PANEL + "/@ref"
    if "@ref" not in panel:
        return []
    raw = panel["@ref"]
    tokens = (
        [(loc + f"/{i}", token) for i, token in enumerate(raw)]
        if isinstance(raw, list)
        else [(loc, raw)]
    )
    parents = []
    for ptr, token in tokens:
        candidates = []
        for item, obj in items.get(reference_key(token), []):
            urls = []
            link = obj.get("doi/url")
            if isinstance(link, str) and link.lower().startswith(("http://", "https://")):
                urls.append({"pointer": item + "/doi~1url", "url": link})
            candidates.append(
                dict(
                    pointer=item,
                    raw_id=obj["@id"],
                    pmids=same_item_pmids(obj, item),
                    urls=urls,
                    doi_mentions=[],
                )
            )
        status = {0: "unresolved", 1: "unique"}.get(len(candidates), "ambiguous")
        parents.append(dict(pointer=ptr, raw=token, status=status, candidates=candidates))
    return parents


def project_record(db, index, record):
    strain = record["General"]["BacDive-ID"]
    require(
        db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (strain,)).fetchall()
        == [(index,)],
        "Expected a unique catalog record at the raw index",
    )
    panel = record["Physiology and metabolism"]["API zym"]
    parents = panel_references(record, index, panel)
    mentions = []
    query = (
        "SELECT pointer, role, raw_token, start_char, end_char, normalized_doi, "
        "reference_pointer, reference_id FROM doi_occurrences WHERE record_index=? "
        "ORDER BY pointer, start_char, end_char"
    )
    for ptr, role, token, start, end, key, ref_ptr, ref_id in db.execute(query, (index,)):
        require(raw_value(record, index, ptr)[start:end] == token, "Raw DOI span differs")
        require(role in ACQUISITION | {"record_doi", "text_candidate"}, "Unknown DOI role")
        item = {
            "pointer": ptr,
            "role": role,
            "character_span": [start, end],
            "raw_doi": token,
            "normalized_doi": key,
            "reference_pointer": ref_ptr,
            "reference_id": ref_id,
        }
        if role in ACQUISITION:
            item_ptr = ptr.rsplit("/", 1)[0]
            item["same_item_pmids"] = same_item_pmids(raw_value(record, index, item_ptr), item_ptr)
        mentions.append(item)
        if role == "reference_doi":
            require(
                ref_ptr is not None and ptr == ref_ptr + "/doi~1url",
                "Reference DOI ownership differs",
            )
            for parent in parents:
                for candidate in parent["candidates"]:
                    if candidate["pointer"] == ref_ptr:
                        candidate["doi_mentions"].append(len(mentions) - 1)
    return {
        "bacdive_id": strain,
        "raw_record_index": index,
        "panel_pointer": f"/{index}" + PANEL,
        "well_pointers": {
            role: f"/{index}" + PANEL + "/" + name
            for role, name in (("well_2", WELL_2), ("well_12", WELL_12))
        },
        "panel_references": parents,
        "record_doi_mentions": mentions,
        "occurrences": [],
    }


def summarize(records):
    role_counts = Counter()
    role_keys, role_records = defaultdict(set), defaultdict(set)
    typed, direct, direct_pmids = set(), set(), set()
    direct_rows, combinations, resolutions = Counter(), Counter(), Counter()
    for row in records:
        mentions = row["record_doi_mentions"]
        for m in mentions:
            r, key = m["role"], m["normalized_doi"]
            role_counts[r] += 1
            role_keys[r].add(key)
            role_records[r].add(row["bacdive_id"])
            if r in ACQUISITION:
                typed.add(key)
        indexes, pmids, urls = set(), set(), set()
        for parent in row["panel_references"]:
            resolutions[parent["status"]] += 1
            if parent["status"] != "unique":
                continue
            source = parent["candidates"][0]
            indexes.update(source["doi_mentions"])
            pmids.update(p["pmid"] for p in source["pmids"])
            urls.update(u["url"] for u in source["urls"])
        keys = {mentions[i]["normalized_doi"] for i in indexes}
        direct.update(keys)
        direct_pmids.update(pmids)
        direct_rows["doi_mentions"] += len(indexes)
        direct_rows["records_with_direct_doi"] += bool(keys)
        direct_rows["records_with_direct_pmid"] += bool(pmids)
        direct_rows["records_with_direct_url"] += bool(urls)
        direct_rows["records_with_acquisition_doi"] += any(
            m["role"] in ACQUISITION for m in mentions
        )
        kinds = [
            label for label, values in (("doi", keys), ("pmid", pmids), ("url", urls)) if values
        ]
        combinations["+".join(kinds) or "none"] += 1
    return dict(
        records=len(records),
        molecular_occurrences=sum(
            r["role"] in ("ec", "go") for row in records for r in row["occurrences"]
        ),
        well_occurrences=sum(
            r["role"].startswith("well_") for row in records for r in row["occurrences"]
        ),
        mentions_by_role=role_counts,
        distinct_keys_by_role={r: len(s) for r, s in role_keys.items()},
        records_by_role={r: len(s) for r, s in role_records.items()},
        all_role_distinct_keys=len(set().union(*role_keys.values())),
        all_role_mentions=sum(role_counts.values()),
        acquisition_distinct_keys=len(typed),
        acquisition_mentions=sum(role_counts[r] for r in ACQUISITION),
        direct_reference_distinct_doi_keys=len(direct),
        direct_reference_distinct_pmids=len(direct_pmids),
        direct_reference_counts=direct_rows,
        panel_reference_resolution=resolutions,
        direct_identifier_combinations_by_record=combinations,
    )


def build(args):
    selected = {}
    pairs = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked_bytes(args.catalog, CATALOG))
        for index, record in iter_records(args.raw):
            strain = record["General"]["BacDive-ID"]
            if args.strain is not None and strain != args.strain:
                continue
            if not isinstance(record.get("Physiology and metabolism", {}).get("API zym"), dict):
                continue
            panel = read_panels([(index, record)], strain)[0].get(strain, [])
            if not panel:
                continue
            a, b = panel[0][1]
            if a != b:
                require(strain not in selected, "Duplicate raw ID for a selected record")
                selected[strain] = project_record(db, index, record)
                pairs[strain] = (a, b)
    require(len(selected) == (1 if args.strain is not None else 3206), "Unexpected cohort size")

    def observe(strain, role, sign, ordinal, raw):
        sha = digest(raw)
        uid = occurrence_id(
            manifest_sha256=RELEASE,
            member="merged-kg_edges.tsv",
            member_sha256=MEMBER,
            row_number=ordinal,
            row_sha256=sha,
        )
        selected[strain]["occurrences"].append(
            dict(
                ordinal=ordinal,
                row_sha256=sha,
                occurrence_id=uid,
                role=role,
                sign=sign,
                scope="eligible",
            )
        )

    counts = graph_evidence(args.edges, args.scope, selected, observe)
    for strain, (a, b) in pairs.items():
        expected = Counter(
            [("well_2", a), ("well_12", b), ("ec", "+"), ("ec", "-"), ("go", "+"), ("go", "-")]
        )
        require(counts[strain] == expected, "Eligible original multiplicity differs from #569")
    rows = [selected[k] for k in sorted(selected)]
    return dict(
        raw_sha256=RAW_SHA,
        edge_member_sha256=MEMBER,
        release_manifest_sha256=RELEASE,
        eligibility_manifest_sha256=SCOPE,
        doi_catalog_sha256=CATALOG,
        summary=summarize(rows),
        records=rows,
        scientific_review_credit=0,
        scope="Record DOI leads; only uniquely resolved exact panel parents identify direct sources. "
        "A linked source may require acquisition and claim-specific reading.",
    )


def publish(path, content):
    """Create a fresh private file atomically and re-open its exact inode and bytes."""
    with tempfile.NamedTemporaryFile(dir=path.parent) as temp:
        temp.write(content)
        temp.flush()
        os.link(temp.name, path)
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as check:
            info = os.fstat(check.fileno())
            require(
                stat.S_ISREG(info.st_mode)
                and stat.S_IMODE(info.st_mode) == 0o600
                and os.path.samestat(os.fstat(temp.fileno()), info)
                and check.read() == content,
                "Private output readback differs",
            )
            final = path.lstat()
            require(
                os.path.samestat(final, info) and final.st_mode == info.st_mode,
                "Published identity or private mode changed",
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "catalog", "edges", "scope", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--strain", type=int, help="One selected BacDive dictionary record")
    args = parser.parse_args()
    result = build(args)
    raw = (
        json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
    ).encode()
    compressed = gzip.compress(raw, compresslevel=9, mtime=0)
    publish(args.out, compressed)
    print(
        json.dumps(
            {
                "sha256": digest(compressed),
                "uncompressed_sha256": digest(raw),
                "bytes": len(compressed),
                "summary": result["summary"],
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
