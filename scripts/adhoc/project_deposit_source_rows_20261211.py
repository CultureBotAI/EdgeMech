"""Project neutral collection-deposit evidence for one pinned September occurrence.

2026-12-11, EdgeMech #321. Inputs are a maintained release lookup, deposit
field map, archived source, public graph and producer. Outputs are selected
physical rows, identifier fields and separate reference roles for private use.
"""

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path

from append_task104_citation_indexes_20261211 import require
from bacdive_private_report_20261210 import publish
from deposit_field_citation_evidence_20261211 import deposit_roles
from join_task103_citation_reports_727_20261211 import encoded, raw_mentions, triple
from lookup_release_bacdive_citations_20261209 import checked, digest
from summarize_bacdive_locator_join_20261209 import MEMBER, RAW, RELEASE
from verify_bacdive_citation_sidecars_20261208 import iter_records

PRODUCER = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
FIELD_MAP = "928041d9083f19142e3281375f46ff012af5dadb793751f1874c86118b6f900e"


def selected_lines(path, expected, accept):
    """Match exact physical lines while authenticating the entire source member."""
    result = []
    with path.open("rb") as source:
        header = next(source)
        checksum = hashlib.sha256(header)
        for line_number, line in enumerate(source, 2):
            checksum.update(line)
            if accept(line_number, line):
                result.append((line_number, line))
    require(checksum.hexdigest() == expected, "Physical source member differs")
    return header, result


def fields(header, line):
    return dict(
        zip(
            header.decode().rstrip("\r\n").split("\t"),
            line.decode().rstrip("\r\n").split("\t"),
            strict=True,
        )
    )


def graph_rows(data, record):
    release = data / "merged/20260929"
    members = json.loads(checked(release / "manifest.json", RELEASE))["members"]
    require(members["merged-kg_edges.tsv"]["sha256"] == MEMBER, "Different release member")
    header, selected = selected_lines(
        release / "merged-kg_edges.tsv", MEMBER, lambda n, _: n == record["ordinal"] + 1
    )
    ((_, line),) = selected
    require(digest(line) == record["row_sha256"], "Joined physical line differs from lookup")
    row = fields(header, line)
    require(
        row["primary_knowledge_source"] == "infores:bacdive"
        and row["predicate"] == "biolink:close_match",
        "Different released source or relation",
    )
    prefix = ("\t".join(row[k] for k in ("subject", "predicate", "object")) + "\t").encode()
    producer = data / "transformed/bacdive/edges.tsv"
    phead, candidates = selected_lines(producer, PRODUCER, lambda _, item: item.startswith(prefix))
    nonempty = {k: v for k, v in row.items() if v}
    (producer_match,) = [
        (n, item)
        for n, item in candidates
        if {k: v for k, v in fields(phead, item).items() if v} == nonempty
    ]
    targets = {row[k].encode() for k in ("subject", "object")}
    nhead, nodes = selected_lines(
        release / "merged-kg_nodes.tsv",
        members["merged-kg_nodes.tsv"]["sha256"],
        lambda _, item: item.split(b"\t", 1)[0] in targets,
    )
    require(
        len(targets) == len(nodes) == 2
        and {item.split(b"\t", 1)[0] for _, item in nodes} == targets,
        "Expected two unique endpoint rows",
    )
    return (
        row,
        producer_match[0],
        {
            "RELEASE.tsv": header + line,
            "PRODUCER.tsv": phead + producer_match[1],
            "ENDPOINTS.tsv": nhead + b"".join(item for _, item in nodes),
        },
    )


def native_projection(index, native, paper_item):
    ref = native["External links"]["@ref"]
    refs = native["Reference"]
    (owner,) = [n for n, item in enumerate(refs) if encoded(item.get("@id")) == encoded(ref)]
    (sibling,) = [
        n for n, item in enumerate(refs) if item.get("doi/url") == paper_item["normalized_doi"]
    ]
    require(
        type(ref) is int
        and type(refs[sibling]["@id"]) is int
        and str(refs[sibling]["@id"]) == str(paper_item["reference_id"])
        and paper_item["reference_pointer"] == f"/{index}/Reference/{sibling}"
        and paper_item["pointer"] == f"/{index}/Reference/{sibling}/doi~1url",
        "Paper reference identifier or native position differs",
    )
    require(owner != sibling, "Paper and immediate field source have the same owner")
    routes = [
        ("General", "BacDive-ID"),
        ("Name and taxonomic classification", "species"),
        ("Name and taxonomic classification", "strain designation"),
        ("Name and taxonomic classification", "type strain"),
        ("External links", "@ref"),
        ("External links", "culture collection no."),
    ]
    projection = [
        [[index, group, key], native[group][key]] for group, key in routes if key in native[group]
    ]
    for n in (owner, sibling):
        for key in ("@id", "authors", "catalogue", "title", "journal", "doi/url"):
            if key in refs[n]:
                projection.append([[index, "Reference", n, key], refs[n][key]])
    return projection


def pinned_field_map(path, lookup):
    compressed = checked(path, FIELD_MAP)
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        (row,) = [item for item in map(json.loads, stream) if item["ordinal"] == lookup["ordinal"]]
    require(triple(row) == triple(lookup), "Different field map occurrence")
    return row


def project(args):
    lookup = json.loads(checked(args.lookup, args.lookup_sha256))
    require(
        lookup["scope_disposition"] == "eligible"
        and lookup["raw_bacdive_sha256"] == RAW
        and lookup["edge_member_sha256"] == MEMBER,
        "Different physical or native evidence",
    )
    (strain,) = lookup["strains"]
    (record,) = strain["records"]
    field_map = pinned_field_map(args.field_map, lookup)
    row, producer_line, products = graph_rows(args.data, lookup)
    idx = int(record["record_pointer"].removeprefix("/"))
    (native,) = [v for n, v in iter_records(args.data / "raw/bacdive_strains.json") if n == idx]
    mentions = list(raw_mentions(lookup))
    (paper_item,) = [
        r for r in mentions if r["role"] == "reference_doi" and r["normalized_doi"] == args.paper
    ]
    selected = native_projection(idx, native, paper_item)
    roles, _ = deposit_roles(field_map, selected, strain, record, row, triple(lookup))
    for mention in mentions:
        components = mention["pointer"].split("/")[1:]
        require(components.pop(0) == str(idx), "Different native record pointer")
        value = native
        for component in components:
            key = component.replace("~1", "/").replace("~0", "~")
            value = value[int(key)] if isinstance(value, list) else value[key]
        start, end = mention["character_span"]
        require(value[start:end] == mention["raw_doi"], "Native DOI span differs")
    identity = dict(
        ordinal=lookup["ordinal"],
        occurrence_id=lookup["occurrence_id"],
        release_row_sha256=lookup["row_sha256"],
        release_locators=lookup["release_locators"],
    )
    keys = ("role", "normalized_doi", "pointer", "reference_id")
    table = ["\t".join(keys)] + [
        "\t".join("" if mention[k] is None else str(mention[k]) for k in keys)
        for mention in mentions
    ]
    products.update(
        {
            "IDENTITY.json": encoded(identity),
            "FIELD-SOURCE.json": encoded(field_map),
            "NATIVE-LOCATORS.json": encoded(selected),
            "RECORD-DOI-ROLES.tsv": ("\n".join(table) + "\n").encode(),
        }
    )
    for filename, contents in products.items():
        publish(args.out / filename, contents, allow_identical=True)
    print(
        json.dumps(
            {"ordinal": lookup["ordinal"], "producer_line": producer_line, **roles}, sort_keys=True
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("data", "lookup", "field-map", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--paper", required=True)
    parser.add_argument("--lookup-sha256", required=True)
    project(parser.parse_args())
