"""Append the two Task105 citation reports to the dated 237/728 census (2026-12-11).

Read pinned M1 ordinary lookup reports, field evidence and the public return.
Persist one enzyme-reference pilot, then the private bibliographic indexes.
"""

import argparse
import json
import os
import re
from pathlib import Path

from append_task104_citation_indexes_20261211 import indexed, read_tsv, require
from join_task103_citation_reports_727_20261211 import (
    PMID,
    checked,
    compact_tsv,
    digest,
    doi_literals,
    encoded,
    publish,
    raw_mentions,
    role_summary,
    triple,
)

OLD = "task104-citation-attachment-237-20261211"
NEW = "task105-citation-attachment-239-20261211"
PHYS = "task105-census-239-20261211"
FINAL = PHYS + "/handoff/PUBLIC-TASK105-RETURN.json"
EC = "bacdive-ec-input-16-20261211/neutral-7603"
JUNG = "jung-deposit-4442559-20261211"
HOLD = "task103-field-work-holdings-20261211/full.json"
DATE = "ec-7603-oginsky-reading-20261211"
ARTICLE = "10.1099/ijsem.0.002327"
PINS = {
    FINAL: "02d334f2ad7cd3d86d415a722f5e063092f9c402cf4cc90847d5860e6da813c9",
    PHYS + "/physical-two.json": "d7cd0b9ea46af72e29f2d556de986d37950ef4c550347ddd594ac6fc3ab55b61",
    PHYS
    + "/handoff/exact-730.tsv": "da3481381bef35fe46a95a293ea4e8498af6b428bcf73ef8c08148d67b8fb3d7",
    PHYS
    + "/handoff/authored-239.tsv": "ffd7d191bd9cbc777abe022555cffe3022d866eb28eaf3dd0377fdc9ec42a85e",
    NEW + "/case-7603.json": "bbef0c03c61e195f8eafcc9fad24d87e1480086878b6d2db536ba5a91ae04457",
    NEW + "/case-4442559.json": "5d53c5b3d7c35ba699ce377a7999f5b8d8322be3a03ba79527c97d6d3696ca20",
    EC
    + "/RHEA-NATIVE-LOCATORS.txt": "f2d96b5dc15016dd3d4e34907d89d5df5703a5fd9b21446ab0a389e0df76f770",
    DATE
    + "/M1-SOURCE-READBACK.md": "f9f4302fc76faecf390b21d36f998c44a4412fef89f2e71f6f6ecec052111bdd",
    DATE
    + "/PDF-ACCESS-UPDATE.md": "34494114d7efd8f71d9900a81d8f661ba89340326554b6c0a2cd4627e769d2f7",
    JUNG
    + "/operator/FIELD-IDENTITY.json": "c55eb22e23038b28c99d39eb6dcdb4546ba8a5a2f5e0e581a57345d346ed30b9",
    JUNG
    + "/neutral/COLLECTION-REFERENCE.json": "5112cda7a454f7336d1f07fd291533f62d9774486b41781aee27a4e1f7da189d",
    JUNG
    + "/operator/two-release-lines.tsv": "aa15025a68c678919164863838ce949a2d423be55fc9bcad9051c85a30436df4",
    JUNG
    + "/operator/CITATIONS-4442559.json": "e6a3387f4922ee93ee0eada1735189f4428edb842587bd3ea15037127c6cd4ab",
    HOLD: "389af979d7bcd47610291b9b7162b8ab747a8409530de2f5fce002e36549e20c",
    OLD + "/HANDOFF.sha256": "a1dbf5768bf0712b2c1ea6d826d494bca9d8a2ad7e9615e1687fe58daf308df7",
}


def pinned(root, name):
    return checked(root / name, PINS[name])


def source_entry(root, ordinal):
    path = f"{NEW}/case-{ordinal}.json"
    report = json.loads(pinned(root, path))
    final = json.loads(pinned(root, FINAL))
    (case,) = (c for c in final["cases"] if c["identity"]["ordinal"] == ordinal)
    (physical,) = (
        r
        for r in json.loads(pinned(root, PHYS + "/physical-two.json"))["rows"]
        if r["ordinal"] == ordinal
    )
    ident = triple(report)
    require(
        ident == triple(case["identity"]) == triple(physical)
        and physical["eligible"]
        and not any(
            physical[k] for k in ("already_observed", "historical_overlap", "frozen_overlap")
        )
        and report["scope_disposition"] == "eligible"
        and case["state"].startswith("ACCEPTED_COMPLETED_")
        and final["counts"]["ordinary_unique_originals_completed_and_accepted"] == 2,
        "Public, physical and ordinary identities or scope differ",
    )
    raw = checked(root / PHYS / f"release-{ordinal}.tsv", ident[2])
    require(
        raw.split(b"\t")[4] == b"infores:bacdive"
        and not list(doi_literals(raw.decode()))
        and not PMID.search(raw.decode()),
        "Unexpected physical source or publication",
    )
    mentions = list(raw_mentions(report))
    entry = dict(
        ordinal=ordinal,
        occurrence_id=ident[1],
        row_sha256=ident[2],
        census_role="authored",
        primary_knowledge_source="infores:bacdive",
        report_group="task105_authored_addition",
        mode="verified_ordinary_lookup",
        record_resolution=report["record_resolution"],
        report_path=path,
        report_sha256=PINS[path],
        release_literal_identifiers=[],
        **role_summary(mentions),
    )
    depth = case["source_artifact_final"]["reading_depth"]
    if ordinal == 7603:
        require(
            checked(root / EC / "CITATION-LOOKUP.json", PINS[path]) == pinned(root, path)
            and report["record_resolution"] == "no_explicit_locator"
            and not mentions
            and not report["release_locators"]
            and not report["strains"],
            "Enzyme-level lookup or frozen pilot differs",
        )
        pmids = re.findall(
            r'<rh:citation rdf:resource="http://rdf.ncbi.nlm.nih.gov/pubmed/(\d+)"',
            pinned(root, EC + "/RHEA-NATIVE-LOCATORS.txt").decode(),
        )
        require(
            len(set(pmids)) == len(pmids) == 6 and "12999797" in pmids,
            "Unexpected Rhea citation set",
        )
        for name in ("M1-SOURCE-READBACK.md", "PDF-ACCESS-UPDATE.md"):
            require(
                b"10.1016/s0021-9258(18)55537-x" in pinned(root, DATE + "/" + name).lower(),
                "M1 retrospective work identity differs",
            )
        require(
            depth["personal_article_bodies"] == depth["personal_complete_abstracts"] == 0,
            "Unexpected personal reading",
        )
        roles = {
            "immediate_bacdive_field_binding": None,
            "rhea_reaction_reference_pmids": pmids,
            "m1_attributed_work": {
                "pmid": "12999797",
                "doi": "10.1016/s0021-9258(18)55537-x",
                "reading": "Transcribed opening and discussion/summary on printed p804. The later stock PDF lookup failed.",
            },
            "public_compiler_limit": final["later_M1_operator_attribution"],
        }
    else:
        require(ordinal == 4442559, "Outside Task105")
        witness = json.loads(pinned(root, JUNG + "/operator/FIELD-IDENTITY.json"))
        (pair,) = witness["field_witnesses"]
        field, ref = pair["field"], pair["reference_item"]
        linked = json.loads(pinned(root, JUNG + "/neutral/COLLECTION-REFERENCE.json"))
        (candidate,) = linked["fields"][field]["items"]
        (match,) = candidate["candidates"]
        require(
            triple(witness) == ident
            and witness["doi"] == ARTICLE
            and linked["bacdive_id"] == 141151
            and linked["token"] == [[field, "KCTC 21077"]]
            and candidate["id"] == "44072"
            and match["item"] == ref
            and match["supplied_pmid"]["pubmed"] == 29043955
            and match["typed_doi"] == [[ref + "/doi~1url", ARTICLE]],
            "KCTC field reference differs",
        )
        rows = pinned(root, JUNG + "/operator/two-release-lines.tsv").splitlines(keepends=True)
        require(
            len(rows) == 2
            and rows[0] == raw
            and digest(rows[1])
            == "805d469874d5d9135e5ad3c78be0507a7127fe59701ba445dbd2a2e2b0c41694",
            "Neighbor or selected release row differs",
        )
        old = json.loads(pinned(root, JUNG + "/operator/CITATIONS-4442559.json"))
        require(
            triple(old) == ident
            and [
                {k: v for k, v in mention.items() if k != "identity"}
                for mention in raw_mentions(old)
            ]
            == mentions
            and entry["raw_mention_incidences"]
            == {"bibliography_doi": 2, "record_doi": 1, "reference_doi": 4},
            "Retained ordinary DOI occurrences differ",
        )
        require(
            depth["personal_complete_abstracts"] == 1
            and depth["personal_article_bodies"] == 1
            and not depth["whole_paper_reading_established"],
            "Unexpected personal extent",
        )
        roles = {
            "immediate_bacdive_field_binding": [
                *map(str, ident),
                "collection_deposit",
                field,
                ref,
                candidate["id"],
                ARTICLE,
                ARTICLE,
            ],
            "reference_pmid": "29043955",
            "adjacent_comparator_only": 4442560,
        }
    return {"entry": entry, "citation_roles": roles, "public_reading_extent": depth}


def physical_roles(data, size=730):
    items = [line.split("\t") for line in data.decode().splitlines()]
    rows = {(int(n), u, sha): role for n, u, sha, role in items}
    require(
        len(rows) == len(items) == size
        and all(len({t[i] for t in rows}) == size for i in range(3)),
        "Physical census uniqueness differs",
    )
    return rows


def run(root, verified):
    out = root / NEW
    pilot = source_entry(root, 7603)
    if verified is None:
        publish(out / "pilot.json", encoded(pilot), allow_identical=True)
        return
    require(verified.read_bytes() == encoded(pilot), "Saved pilot differs")
    new = [pilot, source_entry(root, 4442559)]
    added = [item["entry"] for item in new]
    old = {}
    for line in pinned(root, OLD + "/HANDOFF.sha256").decode().splitlines():
        sha, name = line.split("  ", 1)
        old[name] = checked(root / OLD / name, sha)
    prior = json.loads(old["index-728.json"])["originals"]
    require(len(prior) == 728 and compact_tsv(prior) == old["index-728.tsv"], "Previous 728 differ")
    rows = prior + added
    physical = physical_roles(pinned(root, PHYS + "/handoff/exact-730.tsv"))
    require(physical == {triple(r): r["census_role"] for r in rows}, "730 scope differs")
    allt = compact_tsv(rows)
    require(allt.startswith(old["index-728.tsv"]), "Changed previous full prefix")
    all_manifest = (
        old["reports-728.sha256"]
        + "".join(f"{r['report_sha256']}  {r['report_path']}\n" for r in added).encode()
    )
    all_summary = indexed(root, rows, all_manifest, "report_path", "report_sha256")
    authored = (
        old["case-index-237.tsv"]
        + "".join(
            "\t".join(
                map(str, (*triple(r), "Task105", Path(r["report_path"]).name, r["report_sha256"]))
            )
            + "\n"
            for r in added
        ).encode()
    )
    expected_auth = {
        (int(a), b, c)
        for a, b, c in (
            line.split("\t")
            for line in pinned(root, PHYS + "/handoff/authored-239.tsv").decode().splitlines()
        )
    }
    require(
        len(read_tsv(authored)) == len(expected_auth) == 239
        and expected_auth
        == {triple(r) for r in read_tsv(authored)}
        == {t for t, role in physical.items() if role in {"authored", "authored_and_historical"}},
        "Authored scope differs",
    )
    auth_pins = []
    for line in old["resolved-237-relative.sha256"].decode().splitlines():
        sha, source = line.split("  ", 1)
        auth_pins.append(f"{sha}  {os.path.relpath(root / OLD / source, out)}\n")
    auth_manifest = (
        "".join(auth_pins)
        + "".join(f"{r['report_sha256']}  {Path(r['report_path']).name}\n" for r in added)
    ).encode()
    auth_summary = indexed(out, read_tsv(authored), auth_manifest, None, "sha256")
    bound = json.loads(pinned(root, HOLD))
    addition = new[1]["citation_roles"]["immediate_bacdive_field_binding"]
    bindings = bound["bindings"] + [addition]
    counts = (
        len({r[0] for r in bindings}),
        len(bindings),
        len({r[-2] for r in bindings}),
        len({r[-1] for r in bindings}),
    )
    require(
        counts == (136, 138, 38, 38) and len({tuple(r) for r in bindings}) == 138,
        "Direct-field counts differ",
    )
    direct = (
        old["direct-counts.tsv"].splitlines()[0]
        + b"\n"
        + "\t".join(map(str, counts)).encode()
        + b"\n"
    )
    result = {
        "originals": rows,
        "all_730": all_summary,
        "authored_239": auth_summary,
        "direct_field_counts": read_tsv(direct)[0],
        "inputs": PINS,
        "additions": new,
        "scientific_reviews_added": 0,
    }
    for name, data in (
        ("index-730.json", encoded(result)),
        ("index-730.tsv", allt),
        ("reports-730.sha256", all_manifest),
        ("case-index-239.tsv", authored),
        ("resolved-239-relative.sha256", auth_manifest),
        ("direct-counts.tsv", direct),
        ("direct-additions.tsv", ("\t".join(addition) + "\n").encode()),
    ):
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    run(args.root, args.verified_pilot)
