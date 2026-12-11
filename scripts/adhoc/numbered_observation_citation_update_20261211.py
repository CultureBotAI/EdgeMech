"""Verify one uniquely owned BacDive observation DOI and append its literal-work ledger row.

2026-12-11. Companion to the manifest-driven bibliographic census appender.
Consumes only frozen private inputs. The output carries administrative identifiers,
citation positions and previously disclosed reader extent.
"""

import gzip
import hashlib
import json
import re
from collections import Counter

from append_task104_citation_indexes_20261211 import read_tsv, require
from append_task107_citation_indexes_20261211 import line
from join_task103_citation_reports_727_20261211 import digest, encoded, raw_mentions, triple
from verify_bacdive_citation_sidecars_20261208 import same_json


def pointer(parts):
    return "/" + "/".join(str(part).replace("~", "~0").replace("/", "~1") for part in parts)


def panel_evidence(
    report, ident, native, selected, roles_bytes, producer_bytes, panel, article, release
):
    """Check retained panel-wide ownership without exporting the selected scalar or value."""
    original = native["original"]
    (candidate,) = original["candidates"]
    (binding,) = candidate["reference_bindings"]
    (item_path,) = binding["candidate_items"]
    ((doi_pointer, raw_doi, doi),) = native["immediate_reference"]["dois"]
    ((number, sha),) = original["producer"]
    (strain,) = report["strains"]
    (record,) = strain["records"]
    base = record["record_pointer"]
    require(
        triple(original) == ident
        and original["source_class"] == "unique_panel"
        and candidate["source"] == "panel"
        and release["object"]
        == ("kgmicrobe.assay:" + panel["panel"] + "_" + panel["raw_key"]).replace(" ", "_")
        and release["primary_knowledge_source"] == "infores:bacdive"
        and base == f"/{native['record_index']}"
        and digest(producer_bytes) == sha
        and native["immediate_reference"]["role"] == "reference_doi"
        and candidate["doi"] == [doi] == [article["doi"]]
        and article["source"] == "MED"
        and re.fullmatch(r"[1-9][0-9]*", article["id"])
        and candidate["pmid"] == []
        and native["immediate_reference"]["pmids"] == {},
        "Panel provenance or separate indexed article differs",
    )
    parent = [native["record_index"], "Physiology and metabolism", panel["panel"]]
    values = {pointer(row["path"]): row["value"] for row in selected}
    require(
        len(values) == len(selected)
        and same_json(values[base + "/General/BacDive-ID"], strain["bacdive_id"])
        and item_path.startswith(base + "/Reference/")
        and doi_pointer == item_path + "/doi~1url",
        "Selected panel record or DOI source differs",
    )
    owner = pointer(parent)
    evidence = numbered_evidence(
        report,
        record,
        pointer([*parent, panel["raw_key"]]),
        owner,
        item_path,
        binding["reference_id"],
        values[item_path + "/@id"],
        dict(pointer=doi_pointer, raw_token=raw_doi, normalized_doi=doi),
        values,
        roles_bytes,
        dict(row_number=number, sha256=sha),
    )
    return {
        **evidence,
        "binding_scope": "panel",
        "immediate_item_pmids": [],
        "indexed_article_pmid": article["id"],
    }


def observation_evidence(report, ident, native_bytes, selected_bytes, roles_bytes, producer_bytes):
    native = json.loads(native_bytes)
    (observation,) = native["matching_field_observations"]
    (link,) = observation["reference_links"]
    (item,) = link["entries"]
    (mention,) = item["doi_occurrences"]
    (strain,) = report["strains"]
    (record,) = strain["records"]
    item_path, item_id = item["reference_pointer"], item["reference_id"]
    (raw_index,) = native["raw_record_indices"]
    (producer,) = native["producer_rows"]
    require(
        (native["row_number"], native["occurrence_id"], native["row_sha256"]) == ident
        and same_json(native["bacdive_id"], strain["bacdive_id"])
        and record["record_pointer"] == f"/{raw_index}"
        and producer["sha256"] == digest(producer_bytes),
        "Native field or producer identity differs",
    )
    field, owner = observation["field_pointer"], observation["owner_pointer"]
    require(
        field.rsplit("/", 1)[0] == owner
        and item_path.startswith(record["record_pointer"] + "/Reference/")
        and link["ref_pointer"] == owner + "/@ref"
        and link["resolution"] == "unique"
        and link["reference_id"] == item_id
        and same_json(item["raw_reference_id"], link["raw_reference_id"])
        and str(item["raw_reference_id"]) == item_id
        and mention["pointer"] == item_path + "/doi~1url"
        and mention["role"] == "reference_doi",
        "Expected an immediate, unique numbered-reference DOI",
    )
    selected = [json.loads(row) for row in selected_bytes.splitlines()]
    values = {pointer(row["path"]): row["value"] for row in selected}
    require(len(values) == len(selected), "Duplicate selected native pointer")
    return numbered_evidence(
        report,
        record,
        field,
        owner,
        item_path,
        item_id,
        item["raw_reference_id"],
        mention,
        values,
        roles_bytes,
        producer,
    )


def archived_shape_evidence(
    report, ident, envelope_bytes, projection_bytes, roles_bytes, producer_bytes
):
    """Read the early shape inventory and its separate one-record native field excerpt."""
    envelope = json.loads(envelope_bytes)
    native = envelope["inventory_row"]
    trace = envelope["source_context"]
    require(
        digest(line(native)) == envelope["inventory_row_sha256"]
        and trace["release_edge_member_sha256"] == report["edge_member_sha256"]
        and trace["raw_sha256"] == report["raw_bacdive_sha256"]
        and trace["catalog_sha256"] == report["catalog_sha256"],
        "Earlier shape inventory is not bound to the same source",
    )
    projected = json.loads(projection_bytes)
    (index,) = native["raw_record_indices"]
    (observation,) = native["matching_field_observations"]
    (link,) = observation["reference_links"]
    (item,) = link["entries"]
    (field,) = projected["morphology"]
    parent = [index, "Morphology", "cell morphology", field["index"]]
    numbered_path = re.fullmatch(r"/([0-9]+)/Reference/(0|[1-9][0-9]*)", item["reference_pointer"])
    require(
        numbered_path
        and str(index) == numbered_path[1]
        and type(field["index"]) is int
        and field["index"] >= 0
        and same_json(native["bacdive_id"], projected["bacdive_id"])
        and pointer([*parent, "cell shape"]) == observation["field_pointer"]
        and same_json(observation["raw_shape"], field["shape"]),
        "Compact field projection differs from the archived source position",
    )
    item_prefix = [index, "Reference", int(numbered_path[2])]
    reference = projected["field_reference"]
    selected = [
        dict(path=[*parent, "cell shape"], value=field["shape"]),
        dict(path=[*parent, "@ref"], value=field["ref"]),
        dict(path=[*item_prefix, "@id"], value=reference["@id"]),
        dict(path=[*item_prefix, "doi/url"], value=reference["doi/url"]),
    ]
    evidence = observation_evidence(
        report,
        ident,
        encoded(native),
        b"".join(line(row) for row in selected),
        roles_bytes,
        producer_bytes,
    )
    biblio = projected["bibliography"]
    biblio_mentions = [
        m
        for m in raw_mentions(report)
        if m["role"] == "bibliography_doi" and m["raw_doi"] == biblio["DOI"]
    ]
    require(
        reference["doi/url"] == biblio["DOI"]
        and type(reference["pubmed"]) is int
        and reference["pubmed"] > 0
        and str(reference["pubmed"]) == biblio["Pubmed-ID"]
        and len(biblio_mentions) == 1,
        "Separate numbered and bibliography identifiers differ",
    )
    return {
        **evidence,
        "immediate_item_pmid": reference["pubmed"],
        "separate_bibliography_doi_pointer": biblio_mentions[0]["pointer"],
    }


def numbered_evidence(
    report, record, field, owner, item_path, item_id, raw_id, mention, values, roles_bytes, producer
):
    ref_pointer = owner + "/@ref"
    require(
        field in values
        and same_json(values[ref_pointer], raw_id)
        and same_json(values[item_path + "/@id"], raw_id)
        and str(raw_id) == item_id
        and values[mention["pointer"]] == mention["raw_token"],
        "Selected native scalar or numbered item differs",
    )
    owners = record["record_internal_field_reference_links"]
    require(
        [k for k in owners if k["ref_pointer"] == ref_pointer]
        == [dict(owner_pointer=owner, ref_pointer=ref_pointer, reference_id=item_id)]
        and [
            k["pointer"]
            for k in record["doi_related_reference_entries"]
            if k["reference_id"] == item_id
        ]
        == [item_path],
        "Ordinary lookup does not confirm a unique native reference",
    )
    mentions = list(raw_mentions(report))
    require(
        sorted(
            (
                m["role"],
                m["raw_doi"],
                m.get("normalized_doi") or "",
                m["pointer"],
                m.get("reference_id") or "",
                m.get("reference_pointer") or "",
            )
            for m in mentions
        )
        == sorted(
            (
                r["role"],
                r["raw_token"],
                r["normalized_doi"],
                r["pointer"],
                r["reference_id"],
                r["reference_pointer"],
            )
            for r in read_tsv(roles_bytes)
        ),
        "Ordinary DOI roles disagree with the sealed source ledger",
    )
    item_mentions = [
        m
        for m in mentions
        if m["role"] == "reference_doi"
        and (m["reference_pointer"] == item_path or m["reference_id"] == item_id)
    ]
    require(len(item_mentions) == 1, "Expected one ordinary DOI on the immediate item")
    observed = item_mentions[0]
    require(
        observed["pointer"] == mention["pointer"]
        and observed["reference_pointer"] == item_path
        and observed["raw_doi"] == mention["raw_token"]
        and observed["normalized_doi"] == mention["normalized_doi"]
        and observed["reference_id"] == item_id,
        "Field DOI differs from the ordinary lookup",
    )
    return dict(
        field_pointer=field,
        owner_reference_pointer=ref_pointer,
        immediate_reference_item=item_path,
        immediate_reference_id=item_id,
        raw_item_doi=mention["raw_token"],
        direct_article_dois=[mention["normalized_doi"]],
        shared_parent_ref_positions=sum(k["reference_id"] == item_id for k in owners),
        retained_producer_position=producer,
    )


def projected_counts(bindings):
    return dict(
        direct_originals=str(len({r[0] for r in bindings})),
        field_bindings=str(len(bindings)),
        literal_doi_keys=str(len({r[1] for r in bindings})),
        acquisition_works=str(len({r[2] for r in bindings})),
    )


def direct_successor(pilot, prior_counts, input_bytes, overlay_names, size, authority):
    entry = pilot["entry"]
    role = pilot["citation_roles"]
    (key,) = role["direct_article_dois"]
    source_map = input_bytes("prior_work_map")
    require(source_map.endswith(b"\n"), "Previous binding stream lacks its line terminator")
    bindings = [tuple(row.split("\t")) for row in source_map.decode().splitlines()]
    require(
        all(len(row) == 3 for row in bindings)
        and {r[0] for r in bindings} <= {ident[0] for ident in authority}
        and projected_counts(bindings) == prior_counts
        and str(entry["ordinal"]) not in {r[0] for r in bindings},
        "Previous case/work map differs",
    )
    portable_rows = read_tsv(gzip.decompress(input_bytes("portable")))
    portable = {r["literal_doi"]: r for r in portable_rows}
    require(len(portable) == len(portable_rows), "Duplicate portable literal key")
    require(
        all(
            raw in portable and work and portable[raw]["evidence_work_doi"] == work
            for _, raw, work in bindings
        ),
        "Historical work identity differs from the portable evidence",
    )
    base = json.loads(gzip.decompress(input_bytes("literal_base")))
    ledger = {r["doi"]: r for r in base["rows"]}
    require(len(base["rows"]) == len(ledger), "Duplicate literal ledger key")
    previous = None
    for name in overlay_names:
        previous = json.loads(input_bytes(name))
        require(previous["replacement_rows"].keys() <= ledger.keys(), "Unknown overlay key")
        ledger.update(previous["replacement_rows"])
    require(
        previous
        and key in ledger
        and ledger.keys() == portable.keys()
        and len(ledger) == previous["literal_keys"]
        and previous["direct_bindings"] == {k: int(v) for k, v in prior_counts.items()},
        "Literal ledger or dated portable table scope differs",
    )
    old_row, dated = ledger[key], portable[key]
    require(
        old_row["partition"] == dated["source_category"] == "mapped_or_case_linked"
        and old_row["field_map_status"] == "qualified"
        and dated["evidence_work_doi"]
        and key == dated["evidence_work_doi"],
        "Separate acquisition identity or source-category reconciliation required",
    )
    new_binding = (str(entry["ordinal"]), key, dated["evidence_work_doi"])
    updated = {
        **old_row,
        "case_direct_ordinals": sorted([*old_row["case_direct_ordinals"], entry["ordinal"]]),
    }
    annotations = Counter()
    before, after = hashlib.sha256(), hashlib.sha256()
    for doi, row in ledger.items():
        before.update(line(row))
        current = updated if doi == key else row
        after.update(line(current))
        annotations.update((str(n), doi) for n in current["case_direct_ordinals"])
    require(
        before.hexdigest() == previous["replayed_canonical_jsonl_sha256"]
        and annotations == Counter((n, raw) for n, raw, _ in [*bindings, new_binding]),
        "Whole-ledger stream or case bindings differ",
    )
    stats = projected_counts([*bindings, new_binding])
    count_bytes = ("\t".join(stats) + "\n" + "\t".join(stats.values()) + "\n").encode()
    detailed = [
        *map(str, triple(entry)),
        role.get("binding_scope", "field_observation"),
        role["field_pointer"],
        role["immediate_reference_item"],
        role["immediate_reference_id"],
        key,
        new_binding[2],
    ]
    overlay = dict(
        format=previous["format"],
        physical_census=size,
        authored_originals=len(authority),
        literal_keys=len(ledger),
        unchanged_rows=len(ledger) - 1,
        unchanged_binding_triples=len(bindings),
        previous_overlay_sha256=digest(input_bytes(overlay_names[-1])),
        scientific_assessments_added=0,
        previous_canonical_jsonl_sha256=before.hexdigest(),
        replayed_canonical_jsonl_sha256=after.hexdigest(),
        new_binding=detailed,
        direct_bindings={k: int(v) for k, v in stats.items()},
        replacement_rows={key: updated},
        dated_portable_row=dated,
        verified_pilot_sha256=digest(encoded(pilot)),
        **{
            k: previous[k]
            for k in (
                "partition",
                "typed_mentions",
                "qualified_keys",
                "possible_keys",
                "mapped_typed_mentions",
            )
        },
    )
    return stats, {
        "direct-counts.tsv": count_bytes,
        "case-to-work.tsv": source_map + ("\t".join(new_binding) + "\n").encode(),
        "direct-additions.tsv": ("\t".join(detailed) + "\n").encode(),
        "literal-overlay.json": encoded(overlay),
    }
