"""Reconcile the #723 residual against released and historical producer citation cells.

Inputs are the 191-case index, its source-route companion, September shards and
scope, and #404's registered producer members. Outputs stay private. 2026-12-10.
"""

import argparse
import gzip
import hashlib
import json
import re
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from extend_authored_citation_index_20261210 import require
from lookup_release_bacdive_citations_20261209 import CENSUS, SCOPE, ReleaseLookup, checked, digest
from replay_authored_bacdive_citations_20261210 import encoded
from summarize_bacdive_locator_join_20261209 import MEMBER, RELEASE

DIRECT = "a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de"
NATIVE = "2f70b936cce43de680e5c3cffd631afeaccaa84bc05ff474f7bf023a2ea8f5bf"
ACCESSIONS = "7b421fb84bf10cd283924bbe3bb89c7599bde4e9414a0274d9f9484977c573f3"
PRODUCERS = "6711320be69ae91483ec6a2276f7d81e12840ee4598cfff00ba7adf844f23e63"
PILOT = 16836062
PILOT_SHA = "c242370d33ecf8d05200932ee3d20322b3e1e80a27d61f511b1967a065b8573c"
TABLES = {
    "infores:bacdive": ("bacdive",),
    "infores:assay-metadata": ("bacdive",),
    "infores:bactotraits": ("bactotraits",),
    "infores:metatraits": ("metatraits",),
    "infores:gtdb-metatraits": ("metatraits_gtdb",),
    "infores:madin_etal": ("madin_etal",),
    "infores:lpsn": ("lpsn", "lpsn_api"),
    "infores:rhea": ("rhea_mappings",),
    "infores:gtdb": ("gtdb",),
    "infores:microbedecoder": ("microbedecoder",),
    "infores:gold": ("gold",),
}
TRIPLE = ("subject", "predicate", "object")
CITATION = (
    "publications",
    "source_citation",
    "source_citation_base64",
    "go_reference_context",
    "prego_evidence",
    "prego_evidence_url",
)
CONTEXT = (
    "original_subject",
    "original_object",
    "source_column",
    "source_record",
    "source_assertion_id",
)
DOI = re.compile(r"\b10\.[0-9]{4,9}/[^\s<>\"|\\]+", re.I)
PMID = re.compile(r"(?:\bPMID\s*:\s*|https?://pubmed\.ncbi\.nlm\.nih\.gov/)([1-9][0-9]*)", re.I)


def residual(index_root):
    direct = json.loads(checked(index_root / "index-191.json", DIRECT))
    native = json.loads(checked(index_root / "microbedecoder-record-citations.json", NATIVE))
    rows = {}
    for item in direct["rows"]:
        n = item["ordinal"]
        detail = json.loads(checked(index_root / item["file"], item["report_sha256"]))
        require(
            [item[k] for k in ("ordinal", "occurrence_id", "row_sha256")]
            == [detail[k] for k in ("ordinal", "occurrence_id", "row_sha256")],
            "Direct original changed",
        )
        if not any(
            m.get("identity", {}).get("acquisition_doi")
            for s in detail["strains"]
            for r in s["records"]
            for m in r["doi_occurrences"]
        ):
            rows[n] = {
                "ordinal": n,
                "occurrence_id": item["occurrence_id"],
                "row_sha256": item["row_sha256"],
                "direct_report_sha256": item["report_sha256"],
                "native_route": "outside_earlier_43",
            }
    for nrow in native["rows"]:
        n = nrow["ordinal"]
        require(
            n in rows
            and nrow["occurrence_id"] == rows[n]["occurrence_id"]
            and nrow["row_sha256"] == rows[n]["row_sha256"],
            "Native original changed",
        )
        if any(
            m.get("identity", {}).get("acquisition_doi")
            for r in nrow["citation_records"]
            for m in r["doi_occurrences"]
        ):
            del rows[n]
        else:
            rows[n]["native_route"] = nrow["disposition"]
            rows[n]["historical_bacdive_candidate"] = {
                k: nrow[k]
                for k in (
                    "native_data_row",
                    "bacdive_id_cell",
                    "reported_raw_indices",
                    "evidence_ordinal",
                )
                if nrow.get(k) is not None
            }
    require(len(direct["rows"]) == 191 and len(rows) == 29, "Unexpected original population")
    return rows


def accession_crosswalk(path, rows):
    receipt = json.loads(gzip.decompress(checked(path, ACCESSIONS)))
    by_id = {r["ordinal"]: r for r in receipt["rows"]}
    require(len(by_id) == len(receipt["rows"]) == 167, "Unexpected accession comparison")
    for n, row in rows.items():
        prior = by_id.get(n)
        if prior is None:
            row["accession_route"] = {"accession_state": "outside_earlier_167"}
            continue
        require(
            prior["occurrence_id"] == row["occurrence_id"]
            and prior["row_sha256"] == row["row_sha256"],
            "Accession original changed",
        )
        row["accession_route"] = {
            k: prior[k]
            for k in (
                "accession_state",
                "reviewed_alias_matches",
                "unsupported_strain_endpoint_roles",
                "accepted_unique_accession_keys",
            )
        }


def citation_cells(fields):
    cells = {k: fields[k] for k in CITATION if fields.get(k)}
    ids = []
    for role in ("subject", "object", *CITATION):
        value = fields.get(role, "")
        if not value or role == "source_citation_base64":
            continue
        for kind, pattern in (("doi", DOI), ("pmid", PMID)):
            for m in pattern.finditer(value):
                token = m[1] if kind == "pmid" else m[0].rstrip(".,;").lower()
                ids.append(dict(role=role, kind=kind, key=token, literal=m[0]))
    return dict(
        cells=cells,
        identifiers=ids,
        source_locators={k: fields[k] for k in CONTEXT if fields.get(k)},
    )


def match_shared_columns(released, producer):
    return [k for k in producer if k in released and producer[k] != released[k]]


def decode(raw, header):
    values = raw.decode().removesuffix("\n").removesuffix("\r").split("\t")
    require(
        len(values) == len(header) and len(set(header)) == len(header),
        "Malformed table row or header",
    )
    return dict(zip(header, values, strict=True))


def release_rows(args, selection):
    census = json.loads(checked(args.census / "census-manifest.json", CENSUS))
    scope = json.loads(checked(args.scope / "selected-scope-manifest.json", SCOPE))
    reader = ReleaseLookup(args.census, args.scope, census, scope, None, {})
    require(
        scope["edge_member_sha256"] == MEMBER
        and census["source"]["manifest_sha256"] == RELEASE
        and scope["rule"] == "exclude_all_exact_admitted_ontology_tuples",
        "Wrong frozen release",
    )
    physical_fields = {}
    for n, row in sorted(selection.items()):
        part = bisect_left(reader.ends, n)
        table, bits = reader.shard(part)
        slot = n - census["partitions"][part]["first_row"]
        source = table.slice(slot, 1).to_pylist()[0]
        raw = source["source_row"]
        require(
            source["row_number"] == n
            and digest(raw) == source["row_sha256"] == row["row_sha256"]
            and source["occurrence_id"] == row["occurrence_id"]
            and bits[slot // 8] & (1 << (slot % 8)),
            "Wrong physical original",
        )
        fields = decode(raw, census["source"]["header"])
        physical_fields[n] = fields
        row.update(
            release=dict(
                triple=[fields[k] for k in TRIPLE],
                relation=fields["relation"],
                source=fields["primary_knowledge_source"],
                **citation_cells(fields),
            ),
            census_partition_sha256=census["partitions"][part]["sha256"],
            historical_producer_matches=[],
        )
    return physical_fields


def match_producer(path, expected, targets, table_name, physical_fields):
    table_hash = hashlib.sha256()
    with path.open("rb") as src:
        head = src.readline()
        table_hash.update(head)
        header = head.decode().rstrip("\r\n").split("\t")
        require(header[:3] == list(TRIPLE), "Unexpected producer triple columns")
        # The bytes of the first three literal KGX columns identify the selected
        # triples. Additional producers, relations and sources remain separate.
        for line_number, raw in enumerate(src, 2):
            table_hash.update(raw)
            key = tuple(raw.split(b"\t", 3)[:3])
            if key not in targets:
                continue
            fields = decode(raw, header)
            for row in targets[key]:
                row["historical_producer_matches"].append(
                    dict(
                        table=table_name,
                        physical_line=line_number,
                        row_sha256=digest(raw),
                        relation=fields.get("relation", ""),
                        source=fields.get("primary_knowledge_source", ""),
                        same_relation_and_source=(
                            fields.get("relation", "") == row["release"]["relation"]
                            and fields.get("primary_knowledge_source", "")
                            == row["release"]["source"]
                        ),
                        differing_shared_columns=match_shared_columns(
                            physical_fields[row["ordinal"]], fields
                        ),
                        **citation_cells(fields),
                    )
                )
    require(table_hash.hexdigest() == expected, "Historical producer member digest changed")


def run(args):
    members = residual(args.index)
    if args.phase == "full":
        pilot = json.loads(checked(args.pilot, PILOT_SHA))
    else:
        members = {PILOT: members[PILOT]}
    accession_crosswalk(args.accessions, members)
    physical_fields = release_rows(args, members)
    registry = json.loads(checked(args.producers, PRODUCERS))
    authority = {
        s["september_producer"]: s["september_member_sha256"] for s in registry["source_snapshots"]
    }
    requests = defaultdict(lambda: defaultdict(list))
    for row in members.values():
        rel = row["release"]
        for name in TABLES[rel["source"]]:
            requests[name][tuple(x.encode() for x in rel["triple"])].append(row)
    for name, targets in sorted(requests.items()):
        match_producer(
            args.transformed / name / "edges.tsv", authority[name], targets, name, physical_fields
        )
    rows = [members[n] for n in sorted(members)]
    if args.phase == "full":
        require(pilot["rows"] == [members[PILOT]], "Full run did not reproduce the canonical pilot")
    counts = Counter()
    for row in rows:
        release = row["release"]
        counts["release_with_identifier"] += bool(release["identifiers"])
        counts["release_with_citation_text"] += bool(release["cells"])
        counts["release_with_publication_endpoint"] += any(
            i["role"] in ("subject", "object") for i in release["identifiers"]
        )
        matches = [m for m in row["historical_producer_matches"] if m["same_relation_and_source"]]
        counts["matching_producer_originals"] += bool(matches)
        counts["producer_with_identifier"] += any(m["identifiers"] for m in matches)
        counts["producer_with_citation_text"] += any(m["cells"] for m in matches)
        counts["originals_with_exact_shared_column_match"] += any(
            not m["differing_shared_columns"] for m in matches
        )
        counts["originals_with_multiple_source_relation_matches"] += len(matches) > 1
        counts["source_relation_matching_producer_rows"] += len(matches)
    output = dict(
        phase=args.phase,
        rows=rows,
        total=len(rows),
        summary=dict(counts),
        direct_index_sha256=DIRECT,
        native_comparison_sha256=NATIVE,
        census_sha256=CENSUS,
        accession_comparison_sha256=ACCESSIONS,
        release_member_sha256=MEMBER,
        scope_sha256=SCOPE,
        producer_registry_sha256=PRODUCERS,
        inspected_producer_members={k: authority[k] for k in sorted(requests)},
        new_scientific_reviews=0,
    )
    data = encoded(output)
    publish(args.out, data, allow_identical=True)
    print(digest(data), len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("index", "census", "scope", "producers", "transformed", "accessions", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    parser.add_argument("--pilot", type=Path)
    args = parser.parse_args()
    if args.phase == "full" and args.pilot is None:
        parser.error("Full mode requires the verified pilot")
    run(args)
