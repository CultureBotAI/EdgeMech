"""Stage one conditional LPSN publication attachment from local retained evidence (2026-12-11).

Inputs: release files, frozen case and scheduling indexes, a saved publisher abstract,
its concordance receipt, and operator copies of the two existing case-local lookups.
Writes one private neutral packet and its separate conditional scheduling receipt.
"""

import argparse
import gzip
import json
from itertools import islice
from pathlib import Path

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest
from replay_authored_bacdive_citations_20261210 import encoded

ORD = 16814951
URN = (
    "urn:kg-microbe:occurrence:v1:90384e8e991afd71424c31a1bf012f14975fa00065588459326fa6f3726793b5"
)
ROW = "d2e3aaec1dcb181418522a78907727b51dd6d045fb017931fb6c2a19d1cdd607"
WORK = "10.1099/00207713-41-1-74"
TAXON = "lpsn:517015"
PUBLISHER = "ijsem-rendered-primary-20261211"
SCHED = "pr410-task106-scheduling-260-20261211/exclusions-735.txt"
CENSUS = "task106-census-240-20261211/handoff/exact-731.tsv"
HISTORY = "m1-recent-queued-ordinals-20261211"
FROZEN = "m5-prospective-calibration-213-readonly/package215-02-identity-only.txt"
INVENTORY = "lpsn-publication-verified-abstracts-35-20261211/doi-edge-matches.tsv"
COMPARE = "lpsn-release-native-mentions-20261210/full-portable.json.gz"
RESTRICTED = "wei-gu-publication-endpoints-20261210/endpoint-original-identities.json"
OTHER = "lpsn-publication-16864184-20261211/operator/SCOPE-PILOT-REFILL-COMPARATORS.json"
RETURN = "lpsn913-census721-four-packet-intake.json"
PINS = {
    SCHED: "6de3d58af69f05a3e752b4ba8790c0c65f86f29e99dc1d9894c5a6eb6b507b26",
    CENSUS: "fd157f0568685fa371d8661693f306f2c31a1d54d4b629e3b0092f43df3dc72a",
    HISTORY
    + "/queued-targets.tsv": "695a2ed06e164015162278e0800d456098856f034a428d69496d5d5e0c55b389",
    HISTORY
    + "/held-comparison.tsv": "f224537d63c790a46c0cdc2dd243e65d4efd24e124edf951167c760cb2a68629",
    FROZEN: "874fe809111c44fa6cb69b696b0c699bceba1f9b259571f235a4d5cfb9fc74d2",
    INVENTORY: "287c77b6d2f76bb7ca247679e7e66e67cb0c33d681013b7efa62512242868412",
    RESTRICTED: "4f647ab1fac288072cfef41a1f3d79bc71dfda8a4bb8b2fda19e4dd28948d345",
    OTHER: "1ad031dc719e4289e479073386241e1bdb3e00c0f4c4a306b01ea9d710094862",
    COMPARE: "36444c3bef43a98bd5984469917598aafc6ec8e6fa23e2b39834d6182adadaaf",
    PUBLISHER
    + "/private/00207713-41-1-74-source.json": "9c5f5cea0924f755273a9eec34f4ec999e86ab4ca29b8bf7f26e43457b9184f0",
    PUBLISHER
    + "/00207713-41-1-74-report.json": "d3d8034a014891da37c1842b26a1317bfa1ce26f208b0686439d9c1d0b9daf10",
}
CASE = "conditional-lpsn-publication-16814951-20261211"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_release_row(path, ordinal, row_sha256):
    with path.open("rb") as handle:
        header = handle.readline()
        require(
            digest(header) == "38e530c8a3e72dfbc088628b1270528467df55f010bac09dce9c854155b6b844",
            "September release header differs",
        )
        row = next(islice(handle, ordinal - 1, ordinal))
    require(digest(row) == row_sha256, "Physical release line differs")
    return header, row


def stage(root, data, returns):
    folder = root / CASE
    fixed = {name: checked(root / name, pin) for name, pin in PINS.items()}
    excluded = set(map(int, fixed[SCHED].splitlines()))
    require(len(excluded) == 735 and ORD not in excluded, "Occupied scheduling identity")
    require(
        URN.encode() not in fixed[FROZEN] and len(fixed[FROZEN].splitlines()) == 10,
        "Frozen identity differs",
    )
    for name in (
        CENSUS,
        HISTORY + "/queued-targets.tsv",
        HISTORY + "/held-comparison.tsv",
        RESTRICTED,
        OTHER,
    ):
        require(
            all(key.encode() not in fixed[name] for key in (str(ORD), URN, ROW)),
            "Prior identity in " + name,
        )
    rows = [line.split("\t") for line in fixed[INVENTORY].decode().splitlines()]
    require(len(rows) == 58 and len({r[0] for r in rows}) == 29, "Inventory scope differs")
    (candidate,) = [r for r in rows if r[2] == str(ORD)]
    require(
        candidate == ["doi:" + WORK, "doi:" + WORK, str(ORD), URN, ROW, TAXON, "exact"],
        "Inventory identity differs",
    )
    sibling = [int(r[2]) for r in rows if r[0] == candidate[0] and r != candidate]
    require(sibling == [8256053], "Unexpected same-work siblings")
    condition = checked(
        returns / RETURN, "33e2c1da5cd6fbd05da60308928f484dfcf181ac4d462ff4b98e138506d22516"
    )
    text = json.loads(condition)["message"]
    require(
        "first require an actual independent scientific final for 16816599" in text
        and "at most one distinct eligible taxon-publication original from another already-read work"
        in text,
        "Scheduling condition differs",
    )

    lookup = json.loads(
        checked(
            folder / "operator/ORDINARY-LOOKUP.json",
            "05bdaf3ae41f887efe92dc4a763e1c27eb87d91c7ad7e55a9c5b76c52713e43e",
        )
    )
    require(
        (lookup["ordinal"], lookup["occurrence_id"], lookup["row_sha256"]) == (ORD, URN, ROW)
        and lookup["scope_disposition"] == "eligible"
        and lookup["record_resolution"] == "no_explicit_locator",
        "Physical lookup differs",
    )
    nodes = json.loads(
        checked(
            folder / "neutral/ENDPOINTS.json",
            "98c5e392c679cf39e2f48124ee5bedf983c10a1679550673c73e5ad640f70934",
        )
    )["matches_by_id"]
    (taxon,) = nodes[TAXON]
    (article,) = nodes["doi:" + WORK]
    require(
        taxon["fields"]["name"] == "Desulfohalobium"
        and taxon["fields"]["category"] == "biolink:OrganismTaxon"
        and article["fields"]["category"] == "biolink:Publication",
        "Node identities differ",
    )
    release_header, released = read_release_row(
        data / "merged/20260929/merged-kg_edges.tsv", ORD, ROW
    )
    producer = checked(
        data / "transformed/lpsn_api/edges.tsv",
        "a632b41cd360b31e2104496d249ba872426e27b406c79e528823a620f85ad339",
    ).splitlines(keepends=True)
    columns = producer[0].decode().strip().split("\t")
    release_values = dict(
        zip(
            release_header.decode().strip().split("\t"),
            released.decode().rstrip("\r\n").split("\t"),
            strict=True,
        )
    )
    expected = ("\t".join(release_values[k] for k in columns) + "\n").encode()
    [(line_number, original)] = [
        (i, line) for i, line in enumerate(producer, 1) if line == expected
    ]
    require(line_number == 39772, "Producer line number differs")
    native = json.loads(
        checked(
            data / "raw/lpsn/api_cache/517015.json",
            "7c8888569ae5ca82a0f8401359a195c66d9c1c78b507ac6f3054acc49117342b",
        )
    )
    require(
        native["id"] == 517015
        and native["full_name"] == "Desulfohalobium"
        and native["category"] == "genus"
        and native["publication_doi"] == WORK,
        "Bibliographic source differs",
    )
    source = json.loads(fixed[PUBLISHER + "/private/00207713-41-1-74-source.json"])
    report = json.loads(fixed[PUBLISHER + "/00207713-41-1-74-report.json"])
    abstract = checked(root / PUBLISHER / "private/00207713-41-1-74.txt", source["sha256"])
    require(
        source["doi"] == report["doi"] == WORK
        and report["concordant"]
        and source["capture_kind"] == "complete_rendered_publisher_abstract"
        and len(abstract) == 991
        and report["publisher"]["transcription"]["sha256"] == digest(abstract)
        and report["normalized_publisher"] == report["normalized_index"],
        "Publisher abstract evidence differs",
    )
    later = json.loads(gzip.decompress(fixed[COMPARE]))["originals"]
    (match,) = [row for row in later if row["ordinal"] == ORD]
    require(
        match["occurrence_id"] == URN
        and match["row_sha256"] == ROW
        and match["status"] == "exact"
        and match["exact_mentions"] == 1,
        "Later producer comparison differs",
    )
    keys = (
        "id",
        "full_name",
        "category",
        "authority",
        "lpsn_address",
        "publication_text",
        "publication_doi",
        "publication_kind",
        "publication_pmid",
        "ijsem_list_doi",
    )
    identity_keys = (
        "ordinal",
        "occurrence_id",
        "row_sha256",
        "scope_disposition",
        "scope_manifest_sha256",
        "release_manifest_sha256",
        "edge_member_sha256",
    )
    neutral = {
        "RELEASE-HEADER.tsv": release_header,
        "RELEASE-ROW.tsv": released,
        "PRODUCER-HEADER.tsv": producer[0],
        "PRODUCER-ROW.tsv": original,
        "OCCURRENCE.json": encoded({k: lookup[k] for k in identity_keys}),
        "LPSN-BIBLIOGRAPHY.json": encoded({k: native.get(k) for k in keys}),
        "PUBLISHER.json": encoded(
            {
                k: source[k]
                for k in (
                    "doi",
                    "title",
                    "publisher_url",
                    "observed_no_later_than_utc",
                    "capture_kind",
                    "extent",
                    "size_bytes",
                    "sha256",
                )
            }
        ),
    }
    operator = {
        "LATER-PRODUCER.json": encoded(match),
        "PUBLISHER-COMPARISON.json": encoded(report),
        "VERIFIED-SCOPE.json": encoded(
            {
                "candidate": ORD,
                "sibling_excluded": sibling,
                "previous_pilot": 16816599,
                "previous_pilot_sibling_excluded": 8259014,
                "scheduling_exclusions": len(excluded),
                "restricted_inventory_matches": 0,
                "producer_physical_line": line_number,
                "case_status": "CONDITIONAL_M1_STAGING_ONLY",
                "release_condition": "One candidate for the existing single slot, only after an independent final for 16816599 and current coordinator checks.",
                "original_condition_sha256": digest(condition),
                "inputs": PINS,
            }
        ),
    }
    for section, files in (("neutral", neutral), ("operator", operator)):
        for name, value in files.items():
            publish(folder / section / name, value, allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "data", "public-returns"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    stage(args.root, args.data, args.public_returns)
