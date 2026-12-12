"""Find existing direct-citation witnesses outside two frozen population products for #321, 2026-12-12.

Run pilot, then full, with private evidence root, frozen BacDive JSON and output directory.
Writes a private tabular lookup with native numbered citations and separate acquisition keys.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

CASES = (160219, 160339, 2918065, 3068004, 3152368)
PILOT = "953f447b6f03bbc976bf317f9fb29eaf47070cfca7097bf5abfff438bca4e67d"
CITATION = "task177-citation-attachment-286-20261212"
PINS = {
    "index": (
        CITATION + "/index-777.json",
        "e0408e74ab41cb183b9eb507e539fecf3fc7ede17bb02bfe91ad47b36e9e0240",
    ),
    "authored": (
        CITATION + "/case-to-work.tsv",
        "4bcce9ddb3c83fc43220e12566f5a0b2c76c99870a6222f65515246dd67510e3",
    ),
    "physical": (
        "task177-census-286-20261212/handoff/exact-777.tsv",
        "eae67ff713999e98f24d5a38433c3b1e85d1da8799d0ab2c62a0a7484034787b",
    ),
    "historical": (
        "historical-only-own-field-772-20261212/historical-77.tsv",
        "c3be1944398d04d13529d40adc6558b163496c5bb90dcdff3168a01e2c7eea6c",
    ),
    "aliases": (
        "portable-bacdive-doi-731-1100-20261211/literal-doi-holdings.tsv.gz",
        "b3aaec9e2cc1eaace5fb0aa16726308f7d6f0ea5b4de495e716a3d00ea408832",
    ),
    "bactotraits": (
        "bactotraits-native-citation-lookup-20261210/full-732.json.gz",
        "e06226a43d651346f642fa2a2b84357fb9fdb5ee201262d7d4bfe459d31963d8",
    ),
    "deposit": (
        "bacdive-collection-2918065-20261211/neutral/DEPOSIT-REFERENCE.json",
        "47ec9237fb686830b389cf58d5766d6bd6a0ed5a0786e13e661f15594d0580fe",
    ),
    "deposit_identity": (
        "bacdive-collection-2918065-20261211/neutral/ROW-AND-FIELD-LOCATORS.json",
        "71de3d8e4b33235642f6cf544d95fa0041a2c7ca62cea4a944ee53c047db4a8b",
    ),
    "deposit_scope": (
        "bacdive-collection-2918065-source-addendum-20261211/M1-SOURCE-READBACK.md",
        "d97a758dea55221de382f0eca28d98974a2358cdce8a66d0a35d79c7684121ff",
    ),
    "dictionary": (
        "historical-field-position-3068004-20261212/source-pilot.json",
        "3e01e98f2579f6604569f7ddba4035dea1ea717632ff3ca830f30ee57fc4cfcb",
    ),
    "dictionary_producer": (
        "historical-field-position-3068004-20261212/producer-release-readback.json",
        "1ae8e568ec2ade19f40a5981b39d91a00bb41d91786e619f6ac22110f6cebdb2",
    ),
    "list_item": (
        "historical-two-citation-position-check-20261212/source-3152368.json",
        "1e1ddffe4aab9d1f5028c73f0a1af799fa916a2048fa474897f0a0a782fd07d2",
    ),
    "parent": (
        "bacdive-reviewer-work-availability-776-20261212/verified/full.sqlite",
        "c3a28e199b40d22d3c76f38f3f22498ede5f85a52c96b6ea252ba1af5c2c8e00",
    ),
    "lpsn": (
        "bacdive-lpsn-reviewer-coverage-776-20261212/full.sqlite",
        "500d70077387247e98875827d118e4e971f440b20dd19065383ab55f21e9dd25",
    ),
}


def read_pin(root, spec):
    name, sha = spec
    data = (root / name).read_bytes()
    require(digest(data) == sha, f"Changed evidence: {name}")
    return data


def stored(root, key):
    blob = read_pin(root, PINS[key])
    return gzip.decompress(blob) if PINS[key][0].endswith(".gz") else blob


def table(blob):
    return csv.DictReader(io.StringIO(blob.decode()), delimiter="\t")


def population(root, key, ordinals):
    name, sha = PINS[key]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "population.sqlite"
        with (root / name).open("rb") as src, path.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        with path.open("rb") as copy:
            require(
                hashlib.file_digest(copy, "sha256").hexdigest() == sha, "Population digest differs"
            )
        db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            present = set()
            pairs = set()
            for n in ordinals:
                if db.execute("SELECT 1 FROM originals WHERE ordinal=?", (n,)).fetchone():
                    present.add(n)
                sql = (
                    "SELECT doi FROM field_citations WHERE ordinal=?"
                    if key == "parent"
                    else "SELECT doi FROM roles WHERE ordinal=? AND role='bacdive_name_field'"
                )
                pairs.update((n, doi) for (doi,) in db.execute(sql, (n,)))
            return present, pairs
        finally:
            db.close()


def direct_cases(root, index):
    aliases = {r["literal_doi"]: r for r in table(stored(root, "aliases"))}
    pairs = {}
    for n, doi, work in csv.reader(io.StringIO(stored(root, "authored").decode()), delimiter="\t"):
        key = int(n), doi
        require(
            key not in pairs and "authored" in index[int(n)]["census_role"],
            "Authored binding differs",
        )
        require(aliases[doi]["evidence_work_doi"] == work, "Authored acquisition DOI differs")
        pairs[key] = work
    historical = list(table(stored(root, "historical")))
    require(
        {int(r["ordinal"]) for r in historical}
        == {
            n
            for n, r in index.items()
            if r["census_role"] == "historical_only"
            and r["primary_knowledge_source"] == "infores:bacdive"
        },
        "Historical cohort differs",
    )
    for row in historical:
        n, doi = int(row["ordinal"]), row["qualified_literal_doi"]
        require(
            (row["occurrence_id"], row["row_sha256"])
            == (index[n]["occurrence_id"], index[n]["row_sha256"]),
            "Historical physical identity differs",
        )
        if doi:
            require(
                row["field_doi_disposition"] == "unique_own_field_doi" and (n, doi) not in pairs,
                "Historical reference is not unique",
            )
            pairs[n, doi] = aliases[doi]["evidence_work_doi"]
    return pairs, aliases


def route(root, entry, report, native):
    n = entry["ordinal"]
    if n in CASES[:2]:
        row = native[n]
        require(
            all(row[k] == entry[k] for k in ("ordinal", "occurrence_id", "row_sha256")),
            "BactoTraits identity differs",
        )
        (link,) = row["field_references"]
        return (
            "bactotraits_native_row_to_bacdive_field",
            link["field"],
            link["item"],
            link["reference_id"],
            row["producer_line"],
            row["producer_row_sha256"],
            row["native_line"],
            PINS["bactotraits"][0],
        )
    if n == 2918065:
        rec = json.loads(stored(root, "deposit_identity"))
        require(
            all(rec[k] == entry[k] for k in ("ordinal", "occurrence_id", "row_sha256")),
            "Collection identity differs",
        )
        ((ptr, field),) = json.loads(stored(root, "deposit"))["source_field"].items()
        (item,) = field["items"]
        (candidate,) = item["candidates"]
        (producer,) = rec["producer"]
        require(
            field["status"] == "unique_reference_items" and int(item["id"]) == field["ids"][0],
            "Collection citation differs",
        )
        stored(root, "deposit_scope")
        return (
            "bacdive_collection_field",
            ptr,
            candidate["item"],
            item["id"],
            producer["ordinal"] + 1,
            producer["sha256"],
            "",
            PINS["deposit"][0],
        )
    if n == 3068004:
        rec = json.loads(stored(root, "dictionary"))
        p = json.loads(stored(root, "dictionary_producer"))
        require(
            all(rec[k] == entry[k] for k in ("ordinal", "occurrence_id", "row_sha256"))
            and p["release_row_sha256"] == entry["row_sha256"],
            "Dictionary identity differs",
        )
        return (
            "reconstructed_bacdive_dictionary",
            rec["native_item_pointer"],
            rec["unique_numbered_reference_pointer"],
            rec["field_owner_ref"],
            p["producer_physical_line"],
            p["producer_line_sha256"],
            "",
            PINS["dictionary"][0],
        )
    rec = json.loads(stored(root, "list_item"))
    require(
        n == rec["ordinal"] == 3152368 and rec["release_row_sha256"] == entry["row_sha256"],
        "List item identity differs",
    )
    links = report["strains"][0]["records"][0]["record_internal_field_reference_links"]
    (owner,) = [
        link["owner_pointer"]
        for link in links
        if digest(link["owner_pointer"].encode()) == rec["raw_source_pointer_sha256"]
        and digest(link["ref_pointer"].encode()) == rec["raw_source_reference_pointer_sha256"]
        and int(link["reference_id"]) == rec["field_owned_reference"]
    ]
    return (
        "reconstructed_bacdive_list_item",
        owner,
        rec["unique_numbered_ref_pointer"],
        rec["field_owned_reference"],
        rec["producer_line"],
        rec["producer_line_sha256"],
        "",
        PINS["list_item"][0],
    )


def pointer(record, path):
    value = record
    for key in path.split("/")[2:]:
        value = (
            value[int(key)]
            if isinstance(value, list)
            else value[key.replace("~1", "/").replace("~0", "~")]
        )
    return value


def numbered(record, field, item, ref, doi):
    require(
        field.split("/")[1] == item.split("/")[1] and item.split("/")[2] == "Reference",
        "Owner and item differ",
    )
    node = pointer(record, field)
    owner = (
        node
        if isinstance(node, dict) and "@ref" in node
        else pointer(record, field.rsplit("/", 1)[0])
    )
    source = pointer(record, item)
    require(
        str(owner["@ref"]) == str(source["@id"]) == str(ref), "Numbered reference owner differs"
    )
    require(source["doi/url"].strip().lower() == doi, "Numbered DOI differs")
    return source["doi/url"], str(source.get("pubmed", ""))


def family_reference_counts(rows):
    refs = [ref for row in rows for ref in row["field_references"]]
    require(
        all(ref["field"] and ref["item"] for ref in refs), "Missing individual field/item pointer"
    )
    with_doi = sum(bool(ref["typed_keys"]) for ref in refs)
    return dict(
        bactotraits_individual_field_item_references=len(refs),
        bactotraits_field_item_references_with_doi=with_doi,
        bactotraits_field_item_references_without_doi=len(refs) - with_doi,
        bactotraits_individual_field_item_doi_links=sum(len(ref["typed_keys"]) for ref in refs),
    )


def run(root, raw, out, full):
    if full:
        read_pin(out, ("pilot.tsv", PILOT))
    index = {r["ordinal"]: r for r in json.loads(stored(root, "index"))["originals"]}
    physical = {
        int(n): (urn, sha, role)
        for n, urn, sha, role in csv.reader(
            io.StringIO(stored(root, "physical").decode()), delimiter="\t"
        )
    }
    require(
        len(physical) == len(index) == 777
        and physical
        == {n: (r["occurrence_id"], r["row_sha256"], r["census_role"]) for n, r in index.items()},
        "777-case ledger differs",
    )
    pairs, aliases = direct_cases(root, index)
    selected = CASES if full else CASES[:1]
    ordinals = {n for n, _ in pairs} if full else set(selected)
    parent, parent_pairs = population(root, "parent", ordinals)
    lpsn, lpsn_pairs = population(root, "lpsn", ordinals)
    considered = {p for p in pairs if p[0] in ordinals}
    missing = sorted(considered - parent_pairs - lpsn_pairs)
    require(
        [n for n, _ in missing] == list(selected) and not (set(selected) & (parent | lpsn)),
        "Residual pair or original selection differs",
    )
    source_map = json.loads(stored(root, "bactotraits"))
    native = {r["ordinal"]: r for r in source_map["rows"] if r["ordinal"] in selected[:2]}
    sources = []
    for n, doi in missing:
        entry = index[n]
        report = json.loads(read_pin(root, (entry["report_path"], entry["report_sha256"])))
        require(
            all(report[k] == entry[k] for k in ("ordinal", "occurrence_id", "row_sha256")),
            "Ordinary lookup differs",
        )
        sources.append(route(root, entry, report, native))
    target = {int(src[2].split("/")[1]) for src in sources}
    records = {i: r for i, r in iter_records(raw) if i in target}
    rows = []
    for (n, doi), (role, field, item, ref, line, producer_sha, native_line, source_path) in zip(
        missing, sources, strict=True
    ):
        idx = int(item.split("/")[1])
        spelling, pmid = numbered(records[idx], field, item, ref, doi)
        rows.append(
            dict(
                ordinal=n,
                occurrence_id=index[n]["occurrence_id"],
                release_row_sha256=index[n]["row_sha256"],
                census_role=index[n]["census_role"],
                primary_source=index[n]["primary_knowledge_source"],
                source_role=role,
                producer_line=line,
                producer_row_sha256=producer_sha,
                bactotraits_source_line=native_line,
                field_pointer=field,
                reference_id=ref,
                numbered_item=item,
                doi_pointer=item + "/doi~1url",
                source_doi=spelling,
                literal_doi=doi,
                acquisition_doi=pairs[n, doi],
                acquisition_basis=aliases[doi]["work_key_basis"],
                numbered_pmid=pmid,
                pmid_pointer=item + "/pubmed" if pmid else "",
                case_report=index[n]["report_path"],
                case_report_sha256=index[n]["report_sha256"],
                source_evidence=source_path,
            )
        )
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerow(rows[0])
    pilot = buf.getvalue().encode()
    if not full:
        save_once(out / "pilot.tsv", pilot)
        return
    require((out / "pilot.tsv").read_bytes() == pilot, "Persisted real control differs")
    writer.writerows(rows[1:])
    save_once(out / "witnesses.tsv", buf.getvalue().encode())
    save_once(
        out / "summary.json",
        encoded(
            dict(
                known_pairs=len(pairs),
                known_originals=len(ordinals),
                parent_pairs=len(considered & parent_pairs),
                lpsn_pairs=len(considered & lpsn_pairs),
                both_pairs=len(considered & parent_pairs & lpsn_pairs),
                outside_pairs=len(missing),
                outside_originals=len(selected),
                outside_literal_dois=len({d for _, d in missing}),
                outside_acquisition_works=len({pairs[p] for p in missing}),
                bactotraits_eligible_originals=len(source_map["rows"]),
                **family_reference_counts(source_map["rows"]),
                bactotraits_originals_with_field_doi=sum(
                    bool(r["field_typed_keys"]) for r in source_map["rows"]
                ),
                bactotraits_original_doi_pairs=sum(
                    len(set(r["field_typed_keys"])) for r in source_map["rows"]
                ),
                bactotraits_distinct_field_keys=len(
                    {d for r in source_map["rows"] for d in r["field_typed_keys"]}
                ),
                inputs=PINS,
                raw_bacdive_sha256=RAW_SHA,
            )
        ),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "raw", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    run(args.root, args.raw, args.out, args.phase == "full")
