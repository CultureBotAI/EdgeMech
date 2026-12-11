"""Append one ordinary bibliographic report to dated physical and authored case indexes.

2026-12-11. Supply a private JSON manifest plus its independently recorded SHA-256.
Run --pilot, reopen the case report and pilot, then --verified-pilot with that file.
The numbered-reference route accepts an authenticated native field and reference
excerpt. The direct-observation route additionally requires a unique field-owned DOI,
a predecessor case/work map, and the authenticated literal DOI ledger.
"""

import argparse
import json
import os
from pathlib import Path

from append_task104_citation_indexes_20261211 import indexed, read_tsv, require
from append_task105_citation_indexes_20261211 import physical_roles
from append_task106_citation_indexes_20261211 import source_table
from join_task103_citation_reports_727_20261211 import (
    checked,
    compact_tsv,
    digest,
    doi_literals,
    encoded,
    open_lookup,
    publish,
    raw_mentions,
    release_evidence,
    role_summary,
    triple,
)
from numbered_observation_citation_update_20261211 import (
    direct_successor,
    observation_evidence,
    panel_evidence,
)

DIRECT_SCHEMA = "direct-observation-census-append/v1"


def local(root, name):
    require(not Path(name).is_absolute(), "Relative path required")
    path = (root / name).resolve()
    path.relative_to(root)
    return path


def pinned(root, entry):
    return checked(local(root, entry["path"]), entry["sha256"])


def select(node, route):
    for key in route:
        node = node[key]
    return node


def authored_enrollment(data, size):
    lines = data.decode().splitlines()
    identities = {tuple(line.split("\t")) for line in lines}
    require(len(lines) == len(identities) == size, "Authored enrollment row count differs")
    return identities


def field_evidence(doc, root, report, ident):
    files = doc["files"]
    native = json.loads(pinned(root, files["native_field"]))
    mapping = json.loads(pinned(root, files["field_map"]))
    cfg = doc["native"]
    ((field, reference_item, field_doi),) = mapping["field_to_reference_item_and_doi"]
    (strain,) = report["strains"]
    (record,) = strain["records"]
    require(
        mapping["field_status"] == "unique_reference_items"
        and mapping["record_identity"] == "unique_record"
        and mapping["field_pointers"] == [field]
        and select(native, cfg["field_pointer"]) == field
        and triple(mapping) == ident
        and native["bacdive_id"] == strain["bacdive_id"] == mapping["bacdive_id"]
        and record["record_pointer"] == f"/{native['source_array_index']}",
        "Field projection or physical identity differs",
    )
    owner_id = select(native, cfg["owner_reference_id"])
    refs = select(native, cfg["numbered_items"])
    (owner,) = (ref for ref in refs if ref["id"] == owner_id)
    prefix = record["record_pointer"] + "/Reference/"
    require(reference_item == prefix + str(owner["index"]), "Immediate reference item differs")
    numbered_dois = [
        mention for mention in raw_mentions(report) if mention["role"] == "reference_doi"
    ]
    require(
        field_doi is None
        and mapping["direct_dois"] == []
        and not list(doi_literals(owner["literal"]))
        and not any(
            mention["reference_pointer"] == reference_item
            or str(mention["reference_id"]) == str(owner_id)
            for mention in numbered_dois
        ),
        "A direct DOI requires separate binding-ledger reconciliation",
    )
    outputs = {
        "field_pointer": field,
        "immediate_reference_item": reference_item,
        "immediate_reference_id": owner_id,
        "immediate_literal": owner["literal"],
        "direct_article_dois": [],
    }
    if "contextual_bibliography" in files:
        biblio = json.loads(pinned(root, files["contextual_bibliography"]))
        pointer = biblio["pointer"] + "/DOI"
        (context,) = (r for r in refs if r["id"] == cfg["contextual_reference_id"])
        context_item = prefix + str(context["index"])
        doi = biblio["doi"]
        require(
            context_item != reference_item
            and context["id"] != owner_id
            and doi == context["literal"]
            and doi in {v[3] for v in doi_literals(doi)}
            and any(
                mention["reference_pointer"] == context_item
                and str(mention["reference_id"]) == str(context["id"])
                and mention["pointer"] == context_item + "/doi~1url"
                and mention["normalized_doi"] == doi
                for mention in numbered_dois
            )
            and any(
                mention["role"] == "bibliography_doi"
                and mention["pointer"] == pointer
                and mention["normalized_doi"] == doi
                for mention in raw_mentions(report)
            ),
            "Separate reference and bibliography DOI evidence differs",
        )
        outputs["contextual_numbered_reference"] = dict(
            item=context_item, id=context["id"], doi=doi
        )
        outputs["contextual_bibliography"] = dict(pointer=pointer, doi=doi, pmid=biblio["pmid"])
    return outputs


def produce_pilot(root, census, doc, out):
    files = doc["files"]
    case = select(json.loads(pinned(root, files["public_final"])), doc["public_case_path"])
    require(type(case["task"]) is int and case["task"] == doc["task"], "Public task number differs")
    ident = triple(case["identity"])
    (physical,) = json.loads(pinned(root, files["physical_pilot"]))["rows"]
    require(
        ident == triple(physical)
        and physical["eligible"]
        and not any(
            physical[k] for k in ("already_observed", "historical_overlap", "frozen_overlap")
        ),
        "Public and physical identities or scope differ",
    )
    outer_exit = select(case, doc.get("outer_exit_path", ["outer_exit_code"]))
    require(
        case["completed_ordinary_originals_this_intake"] == 1
        and type(outer_exit) is int
        and outer_exit == 0
        and case["disposition"].startswith("ACCEPTED_COMPLETED_")
        and all(
            case[k].startswith("PASS_")
            for k in ("independent_source_disposition", "independent_runtime_disposition")
        ),
        "Public ordinary completion or independent final differs",
    )
    require(
        digest(pinned(root, files["release_line"])) == ident[2], "Raw physical release line differs"
    )
    with open_lookup(
        census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:
        report = reader.lookup(ident[0], ident[1])
        source, release_citations = release_evidence(reader, ident)
    data = encoded(report)
    require(
        triple(report) == ident
        and report["scope_disposition"] == "eligible"
        and pinned(root, files["prior_lookup"]) == data,
        "Ordinary report differs",
    )
    name = f"case-{ident[0]}.json"
    publish(out / name, data, allow_identical=True)
    entry = dict(
        ordinal=ident[0],
        occurrence_id=ident[1],
        row_sha256=ident[2],
        primary_knowledge_source=source,
        census_role="authored",
        report_group=f"task{doc['task']}_authored_addition",
        mode="verified_ordinary_lookup",
        report_path=str((out / name).relative_to(root)),
        report_sha256=digest(data),
        record_resolution=report["record_resolution"],
        release_literal_identifiers=release_citations,
        **role_summary(list(raw_mentions(report))),
    )
    if doc["schema"] == DIRECT_SCHEMA:
        native, selected, roles, producer = (
            pinned(root, files[name])
            for name in ("native_field", "selected_values", "citation_role_table", "producer_line")
        )
        if "panel_key" in files:
            (release,) = read_tsv(
                pinned(root, files["release_header"]) + pinned(root, files["release_line"])
            )
            evidence = panel_evidence(
                report,
                ident,
                json.loads(native),
                [json.loads(line) for line in selected.splitlines()],
                roles,
                producer,
                json.loads(pinned(root, files["panel_key"])),
                json.loads(pinned(root, files["indexed_article"])),
                release,
            )
            public_roles = {
                k: case["source_roles"][k]
                for k in (
                    "immediate_panel_reference",
                    "field_owned_paper_doi",
                    "record_bibliography_and_version",
                    "historical_generating_execution",
                )
            }
            require(
                public_roles["field_owned_paper_doi"].casefold()
                == evidence["direct_article_dois"][0]
                and public_roles["immediate_panel_reference"]
                == f"{evidence['immediate_reference_id']} at {evidence['immediate_reference_item']}"
                and case["source_roles"]["PMID"] == evidence["indexed_article_pmid"],
                "Public and reconstructed panel article differ",
            )
        else:
            evidence = observation_evidence(report, ident, native, selected, roles, producer)
            public_roles = case["source_roles"]
    else:
        evidence = field_evidence(doc, root, report, ident)
        public_roles = case["source_roles"]
    return dict(
        entry=entry,
        citation_roles=evidence,
        public_source_roles=public_roles,
        source_extent_by_reader=case["source_extent_by_reader"],
        public_final_sha256=files["public_final"]["sha256"],
        new_field_bindings=len(evidence["direct_article_dois"]),
        scientific_reviews_added_by_index=0,
    )


def run(args):
    root = args.root.resolve()
    spec = json.loads(checked(args.manifest, args.manifest_sha256))
    require(
        spec["schema"] in ("numbered-reference-census-append/v1", DIRECT_SCHEMA),
        "Unknown manifest format",
    )
    out = local(root, spec["output_directory"])
    files = spec["files"]
    prior_dir = local(root, files["previous_seal"]["path"]).parent
    physical_dir = local(root, files["physical_seal"]["path"]).parent
    require(out not in (root, prior_dir, physical_dir), "Output must be a separate directory")
    members = dict(
        reversed(line.split("  ", 1))
        for line in pinned(root, files["physical_seal"]).decode().splitlines()
    )
    for key in (
        "physical_pilot",
        "public_final",
        "release_line",
        "exact_enrollment",
        "authored_enrollment",
    ):
        relative = local(root, files[key]["path"]).relative_to(physical_dir)
        require(members.get(str(relative)) == files[key]["sha256"], "Physical manifest differs")
    out.mkdir(mode=0o700, exist_ok=True)
    pilot = produce_pilot(root, args.census, spec, out)
    if args.verified_pilot is None:
        publish(out / "pilot.json", encoded(pilot), allow_identical=True)
        return
    require(args.verified_pilot.read_bytes() == encoded(pilot), "Persisted pilot differs")
    previous = {}
    for line in pinned(root, files["previous_seal"]).decode().splitlines():
        sha, name = line.split("  ", 1)
        require(name not in previous, "Duplicate predecessor member")
        previous[name] = checked(local(prior_dir, name), sha)
    n, a = spec["previous_physical"], spec["previous_authored"]
    old = json.loads(previous[f"index-{n}.json"])
    rows = [*old["originals"], pilot["entry"]]
    size, authored_size = n + 1, a + 1
    physical = physical_roles(pinned(root, files["exact_enrollment"]), size=size)
    require(
        len(rows) == size
        and {triple(r): r["census_role"] for r in rows} == physical
        and compact_tsv(rows[:-1]) == previous[f"index-{n}.tsv"],
        "Physical cohort or prefix differs",
    )
    entry = rows[-1]
    sha, name = entry["report_sha256"], Path(entry["report_path"]).name
    reports = previous[f"reports-{n}.sha256"] + f"{sha}  {entry['report_path']}\n".encode()
    auth_table = (
        previous[f"case-index-{a}.tsv"]
        + ("\t".join(map(str, (*triple(entry), f"Task{spec['task']}", name, sha))) + "\n").encode()
    )
    auth_rows = read_tsv(auth_table)
    authority = authored_enrollment(pinned(root, files["authored_enrollment"]), authored_size)
    require(
        len(auth_rows) == authored_size
        and {tuple(map(str, triple(r))) for r in auth_rows}
        == authority
        == {
            tuple(map(str, t))
            for t, v in physical.items()
            if v in {"authored", "authored_and_historical"}
        },
        "Authored cohort differs",
    )
    relative = []
    for line in previous[f"resolved-{a}-relative.sha256"].decode().splitlines():
        pin, path = line.split("  ", 1)
        previous_report = (prior_dir / path).resolve()
        previous_report.relative_to(root)
        relative.append(f"{pin}  {os.path.relpath(previous_report, out)}\n")
    auth_pins = ("".join(relative) + f"{sha}  {name}\n").encode()
    whole = indexed(root, rows, reports, "report_path", "report_sha256")
    authored = indexed(out, auth_rows, auth_pins, None, "sha256")
    counts = previous["direct-counts.tsv"]
    stats = old["direct_field_counts"]
    require(read_tsv(counts) == [stats], "Direct accounting boundary differs")
    direct_outputs = {"direct-counts.tsv": counts}
    if spec["schema"] == DIRECT_SCHEMA:
        stats, direct_outputs = direct_successor(
            pilot,
            stats,
            lambda name: pinned(root, files[name]),
            spec["literal_overlay_order"],
            size,
            authority,
        )
    else:
        require(not pilot["citation_roles"]["direct_article_dois"], "Unexpected direct binding")
    index = dict(
        originals=rows,
        additions=[pilot],
        direct_field_counts=stats,
        input_manifest_sha256=args.manifest_sha256,
        scientific_reviews_added=0,
        **{f"all_{size}": whole, f"authored_{authored_size}": authored},
    )
    outputs = {
        f"index-{size}.json": encoded(index),
        f"index-{size}.tsv": compact_tsv(rows),
        f"reports-{size}.sha256": reports,
        f"case-index-{authored_size}.tsv": auth_table,
        f"resolved-{authored_size}-relative.sha256": auth_pins,
        **direct_outputs,
        f"sources-{size}.tsv": source_table(
            previous[f"sources-{n}.tsv"], rows, added_source=entry["primary_knowledge_source"]
        ),
    }
    for name, data in outputs.items():
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "manifest"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--manifest-sha256", required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    os.umask(0o077)
    run(cli.parse_args())
