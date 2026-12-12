"""Attach one released BacDive field citation to an enrolled physical original, #321, 2026-12-12.

Run pilot and full with the same private JSON profile and SHA-256, evidence root,
physical census and citation reader repository. Outputs are local dated citation indexes.
"""

import argparse
import csv
import gzip
import io
import json
from pathlib import Path

from enroll_madin_public_projection_20261212 import check_pilot, citation_readers, manifest_members
from enroll_qualified_catalogue_return_20261212 import (
    require_output_parents,
    require_separate_output,
)
from extend_task105_physical_census_20261211 import save_packet
from nonblind_six_axis_coverage_20261209 import pinned, require, sha
from prepare_bacdive_citation_20261208 import encoded


def owned_citation(report, field, owner, release, producer, release_row):
    """Match one unique field candidate to its own numbered item and the released DOI."""
    identity = {k: report[k] for k in ("ordinal", "occurrence_id", "row_sha256")}
    original = owner["original"]
    require(all(original[k] == v for k, v in identity.items()), "Owner belongs to another original")
    (candidate,) = original["candidates"]
    (binding,) = candidate["reference_bindings"]
    (strain,) = report["strains"]
    (record,) = strain["records"]
    ref = field["reference"]
    key = ref["doi/url"].lower()
    rid = str(ref["@id"])
    parent, item = field["entry_pointer"], field["reference_pointer"]
    selected_item = owner["citation_items"][item]
    subject, _, chemical, _ = release_row.decode().split("\t", 3)
    require(
        field["bacdive_id"] == strain["bacdive_id"]
        and subject == f"kgmicrobe.strain:bacdive_{strain['bacdive_id']}"
        and chemical == f"CHEBI:{field['entry']['Chebi-ID']}"
        and producer.split(b"\t", 3)[:3] == release_row.split(b"\t", 3)[:3]
        and selected_item["role"] == "reference_doi"
        and selected_item["dois"] == [[item + "/doi~1url", ref["doi/url"], key]]
        and selected_item["pmids"] == {item + "/pubmed": [ref["pubmed"], str(ref["pubmed"])]}
        and record["record_pointer"]
        == f"/{field['record_index']}"
        == f"/{owner['raw_record_index']}"
        and original["source_class"] == "unique_entry"
        and candidate["source"] == "entry"
        and candidate["doi"] == [key]
        and candidate["pmid"] == [str(ref["pubmed"])]
        and binding == {"reference_id": rid, "candidate_items": [item]}
        and parent
        == f"{record['record_pointer']}/Physiology and metabolism/metabolite utilization/{candidate['position'][1]}"
        and item.startswith(record["record_pointer"] + "/Reference/")
        and field["entry"]["@ref"] == ref["@id"]
        and original["producer"][0][1] == sha(producer)
        and len(original["producer"]) == 1,
        "Generating field, producer or numbered item differs",
    )
    linked = [
        r for r in record["record_internal_field_reference_links"] if r["owner_pointer"] == parent
    ]
    require(
        linked == [{"owner_pointer": parent, "ref_pointer": parent + "/@ref", "reference_id": rid}]
        and any(
            r["role"] == "reference_doi"
            and r["pointer"] == item + "/doi~1url"
            and r["reference_id"] == rid
            and r["normalized_doi"] == key
            for r in record["doi_occurrences"]
        )
        and len(release) == 1
        and (release[0]["field"], release[0]["kind"], release[0]["key"])
        == ("publications", "doi", key),
        "The release, numbered DOI and native owner do not agree",
    )
    return dict(
        field_pointer=parent,
        reference_pointer=item,
        reference_id=rid,
        literal_doi=key,
        native_pmid=str(ref["pubmed"]),
    )


def directory(root, name):
    value = (root / name).resolve()
    require(value != root and value.is_relative_to(root), "Directory outside evidence root")
    return value


def previous_bindings(workmap, prior_rows):
    bindings = [tuple(line.split("\t")) for line in workmap.decode().splitlines()]
    authored = {
        str(r["ordinal"])
        for r in prior_rows
        if r["census_role"] in {"authored", "authored_and_historical"}
    }
    require(
        workmap.endswith(b"\n")
        and len(bindings) == len(set(bindings))
        and all(len(b) == 3 and b[0] in authored and b[1] and b[2] for b in bindings),
        "Direct binding outside the predecessor authored ledger or duplicate binding",
    )
    return bindings


def run(args):
    root = args.root.resolve()
    profile_bytes = pinned(args.profile, args.sha256)
    p = json.loads(profile_bytes)
    physical_dir = directory(root, p["physical"])
    before_dir = directory(root, p["previous"])
    source = directory(root, p["source"])
    out = directory(root, p["out"])
    work_table = directory(root, p["work_table"])
    scope = root / "selected-review-scope-v1"
    catalog = root / "doi-full.sqlite"
    catalog_receipt = root / "doi-full-readback-v2.json"
    require_separate_output(
        root, out, physical_dir, before_dir, source, work_table, scope, catalog, catalog_receipt
    )
    require_output_parents(out, "lookups")
    for protected in (args.profile, args.census, args.citation_readers):
        resolved = protected.resolve()
        require(
            not resolved.is_relative_to(out) and not out.is_relative_to(resolved),
            "Output overlaps a profile, physical census or reader checkout",
        )
    physical = manifest_members(
        physical_dir, pinned(physical_dir / "HANDOFF.sha256", p["physical_sha"])
    )
    pilot = json.loads(physical["enrollment-pilot.json"])
    identity = pilot["physical_identity"]
    n, task = identity["ordinal"], pilot["task"]
    neutral = manifest_members(
        source, pinned(source / "NEUTRAL.sha256", pilot["neutral_manifest_sha256"])
    )
    field = json.loads(neutral["neutral/NATIVE-FIELD.json"])
    owner = json.loads(pinned(source / "operator/FIELD-LOOKUP.json", p["owner_sha"]))
    require(
        sha(neutral["neutral/RELEASE.tsv"]) == identity["row_sha256"], "Release identity differs"
    )
    lookup_name = f"lookups/case-{n}.json"
    lookup = pinned(out / lookup_name, p["lookup_sha"])
    with citation_readers(args.citation_readers) as (raw_mentions, role_summary, group_indexes):
        from join_task103_citation_reports_727_20261211 import open_lookup, release_evidence, triple
        from numbered_observation_citation_update_20261211 import projected_counts

        with open_lookup(args.census, scope, catalog, catalog_receipt) as reader:
            report = reader.lookup(n, identity["occurrence_id"])
            producer, literals = release_evidence(reader, triple(identity))
        require(
            encoded(report) == lookup
            and triple(report) == triple(identity)
            and report["scope_disposition"] == "eligible"
            and producer == "infores:bacdive",
            "Ordinary lookup or physical source differs",
        )
        roles = owned_citation(
            report,
            field,
            owner,
            literals,
            neutral["neutral/PRODUCER.tsv"],
            neutral["neutral/RELEASE.tsv"],
        )
        entry = dict(
            **identity,
            census_role="authored",
            historical_task=task,
            primary_knowledge_source=producer,
            report_group=f"task{task}_authored_addition",
            mode="verified_ordinary_lookup",
            report_path=str((out / lookup_name).relative_to(root)),
            report_sha256=sha(lookup),
            record_resolution=report["record_resolution"],
            release_literal_identifiers=literals,
            **role_summary(list(raw_mentions(report))),
        )
        case = pilot["public_case"]
        addition = dict(
            entry=entry,
            citation_roles=roles,
            new_field_bindings=1,
            public_final_sha256=pilot["public_final_sha256"],
            source_extent_by_reader=case["reading_extent"],
            source_limits=case["source_limits"],
            runtime_limits=case["runtime_limits"],
            independent_dispositions=[case["source_disposition"], case["runtime_disposition"]],
            scientific_reviews_added_by_index=0,
        )
        control = check_pilot(out, "pilot.json", addition, args.phase == "full")
        if args.phase == "pilot":
            return
        before = manifest_members(
            before_dir, pinned(before_dir / "HANDOFF.sha256", p["previous_sha"])
        )
        count, authored = p["previous_count"], p["previous_authored"]
        old = json.loads(before[f"index-{count}.json"])
        outputs, whole, subset = group_indexes(
            root,
            out,
            before_dir,
            before,
            [entry],
            physical[f"handoff/exact-{count + 1}.tsv"],
            physical[f"handoff/authored-{authored + 1}.tsv"],
            count,
            authored,
        )
        workmap = before["case-to-work.tsv"]
        bindings = previous_bindings(workmap, old["originals"])
        require(
            projected_counts(bindings) == old["direct_field_counts"]
            and str(n) not in {r[0] for r in bindings},
            "Predecessor bindings differ",
        )
        data = pinned(work_table, p["work_table_sha"])
        registry = list(csv.DictReader(io.StringIO(gzip.decompress(data).decode()), delimiter="\t"))
        identities = {row["literal_doi"]: row["evidence_work_doi"] for row in registry}
        require(
            len(identities) == len(registry)
            and all(identities[k] == work for _, k, work in bindings),
            "Prior acquisition-work mappings differ",
        )
        key = roles["literal_doi"]
        work = identities[key]
        require(work, "Direct literal has no acquisition-work mapping")
        binding = (str(n), key, work)
        stats = projected_counts([*bindings, binding])
        index = dict(
            originals=old["originals"] + [entry],
            additions=[addition],
            direct_field_counts=stats,
            input_manifest_sha256=args.sha256,
            scientific_reviews_added=0,
            **{f"all_{count + 1}": whole, f"authored_{authored + 1}": subset},
        )
    outputs.update(
        {
            lookup_name: lookup,
            "pilot.json": control,
            "SOURCE-ROLES.json": control,
            "ENTRIES.json": encoded([entry]),
            "INPUT-MANIFEST.json": profile_bytes,
            f"index-{count + 1}.json": encoded(index),
            "READBACK.md": p["readback"].encode(),
            "case-to-work.tsv": workmap + ("\t".join(binding) + "\n").encode(),
            "direct-counts.tsv": (
                "\t".join(stats) + "\n" + "\t".join(stats.values()) + "\n"
            ).encode(),
        }
    )
    save_packet(out, outputs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for arg in ("root", "profile", "census", "citation-readers"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    run(parser.parse_args())
