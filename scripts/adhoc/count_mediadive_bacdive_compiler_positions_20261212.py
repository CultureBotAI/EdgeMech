"""Count retained producer and native positions for one frozen source/predicate cohort.

Run the pilot first, then provide its saved result with --verified-pilot. The
output carries physical occurrence identity and citation roles only.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import zlib
from collections import Counter
from pathlib import Path

from check_residual_bacdive_record_versions_20261211 import pinned
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import require

CONTROL = 282683
PREDICATE = "METPO:2000518"
SOURCE = "infores:bacdive"
COHORT = "source-predicate-coverage-765-20261212/full.json"
SCOPE = "selected-review-scope-v1/selected-scope-manifest.json"
CENSUS = "task155-census-274-20261212/handoff/exact-765.tsv"
RESIDUAL = "residual-record-version-projection-20261212/full/originals.tsv.gz"
ROLES = "bacdive-residual-record-role-depth-20261211/physical-record-roles.tsv.gz"
WITNESS = "historical-282683-citation-position-20261212/generating-position.json"
PINS = {
    COHORT: "662095ce5d11f127049dbd80940042da3c7bcfc3c248a13a2eea4fc7ede3d38d",
    SCOPE: "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8",
    CENSUS: "7d69bb0461936a797d66ad92a35cd13fe3bd3ea5ef2cc382a87e59106b816850",
    RESIDUAL: "a1891a813322f5778b978370f4971a5f767aeb9e968c8fb09c530c33e0686224",
    ROLES: "327e17158bf80fd9bcff4678abee506b819717b2d641019af4827f1b672988c7",
    WITNESS: "976ae317ccb7e1ac553ac8579b49532a3cdf97600207b82ad53722551dca90e9",
}
MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER = "merged-kg_edges.tsv"
MEMBER_PIN = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"


def physical(repo, scope_path, pilot):
    scope = json.loads(pinned(scope_path, PINS[SCOPE]))
    require(scope["edge_member_sha256"] == MEMBER_PIN, "Scope release differs")
    release = repo / "data/merged/20260929"
    meta = json.loads(pinned(release / "manifest.json", MANIFEST))["members"][MEMBER]
    require(meta["sha256"] == MEMBER_PIN, "Release member differs")
    wanted = {}
    whole = hashlib.sha256()
    sentinel = b"\t" + PREDICATE.encode() + b"\t"
    with (release / MEMBER).open("rb") as stream:
        head = next(stream)
        header = head.decode().rstrip("\n").split("\t")
        whole.update(head)
        for n, line in enumerate(stream, 1):
            whole.update(line)
            if (pilot and n != CONTROL) or sentinel not in line:
                continue
            fields = dict(zip(header, line.decode().rstrip("\n").split("\t"), strict=True))
            if (fields["primary_knowledge_source"], fields["predicate"]) != (SOURCE, PREDICATE):
                continue
            (part,) = (p for p in scope["partitions"] if p["first"] <= n <= p["last"])
            bits = zlib.decompress(pinned(scope_path.parent / part["file"], part["sha256"]))
            require(digest(bits) == part["bitmap_sha256"], "Decompressed scope shard differs")
            offset = n - part["first"]
            if bits[offset // 8] & (1 << (offset % 8)):
                row_hash = digest(line)
                ident = occurrence_id(
                    manifest_sha256=MANIFEST,
                    member=MEMBER,
                    member_sha256=MEMBER_PIN,
                    row_number=n,
                    row_sha256=row_hash,
                )
                wanted[n] = (fields, (str(n), ident, row_hash))
    require(whole.hexdigest() == MEMBER_PIN and n == meta["rows"], "Release stream differs")
    return wanted


def retained_rows(root, name, ordinal_field, wanted):
    raw = pinned(root / name, PINS[name])
    with gzip.open(io.BytesIO(raw), "rt", newline="") as stream:
        matches = {}
        for row in csv.DictReader(stream, delimiter="\t"):
            n = int(row[ordinal_field])
            if n in wanted:
                require(n not in matches, "Repeated occurrence in input")
                matches[n] = row
    require(matches.keys() == wanted.keys(), "Expected retained membership differs")
    return matches


def load_producer(repo, witness):
    base = repo / "data/transformed/mediadive"
    fin = json.loads(
        pinned(base / "source_finalization.json", witness["producer"]["finalization_sha256"])
    )
    require(
        fin["members"]["edges.tsv"]["sha256"] == witness["producer"]["member_sha256"],
        "Finalized producer differs",
    )
    data = pinned(base / "edges.tsv", fin["members"]["edges.tsv"]["sha256"])
    rows = data.splitlines(keepends=True)
    header = rows[0].decode().rstrip("\n").split("\t")
    require(len(header) == 14, "Unexpected producer schema")
    positions = {}
    for i, row in enumerate(rows[1:], 2):
        if row.split(b"\t", 2)[1] == PREDICATE.encode():
            positions.setdefault(row, []).append(i)

    def consumed(key):
        details = fin["consumed_inputs"][key]
        return pinned(Path(details["path"]), details["sha256"])

    native = json.loads(consumed("mediadive_media_strains"))
    listing = json.loads(consumed("mediadive_media_list"))["data"]
    listing_counts = Counter(str(item["id"]) for item in listing)
    lookup = csv.DictReader(io.StringIO(consumed("bacdive_taxon_lookup").decode()), delimiter="\t")
    taxa = {}
    for row in lookup:
        taxa.setdefault(row["bacdive_id"], []).append(row["ncbitaxon_id"])
    return header, positions, native, listing_counts, taxa


def reconstruct(fields, producer):
    header, positions, native, listing, taxa = producer
    expected = ("\t".join(fields[k] for k in header) + "\n").encode()
    rows = positions.get(expected, [])
    catalogue = fields["publications"].removeprefix("https://bacdive.dsmz.de/strain/")
    key = fields["object"].removeprefix("mediadive.medium:")
    hits = 0
    for item in native.get(key, []):
        if str(item.get("bacdive_id")) != catalogue or item.get("growth") != 0:
            continue
        require(
            type(item["growth"]) is int and type(item["bacdive_id"]) is int,
            "Unexpected native ID or branch representation",
        )
        require(
            set(item) == {"id", "species", "ccno", "growth", "bacdive_id", "domain"},
            "Unreviewed native item or citation fields",
        )
        record = "bacdive:" + str(item["bacdive_id"])
        values = taxa.get(record, [])
        # The admitted writer builds a dict from the ordered two-column lookup.
        taxon = values[-1] if values else "kgmicrobe.strain:" + record.replace(":", "_")
        generated = [
            taxon,
            PREDICATE,
            "mediadive.medium:" + key,
            PREDICATE,
            SOURCE,
            "observation",
            "manual_agent",
            "",
            "",
            "https://bacdive.dsmz.de/strain/" + str(item["bacdive_id"]),
            "",
            "",
            "",
            "",
        ]
        if ("\t".join(generated) + "\n").encode() == expected:
            require(len(set(values)) <= 1, "Conflicting taxon crosswalk")
            require(listing[key] == 1, "Nonunique source list entry")
            hits += 1
    return rows, hits, digest(expected)


def state(count):
    if count == 0:
        return "missing"
    return "unique" if count == 1 else "ambiguous"


def measure(root, repo, pilot):
    witness = json.loads(pinned(root / WITNESS, PINS[WITNESS]))
    profile = json.loads(pinned(root / COHORT, PINS[COHORT]))
    groups = {r["predicate"]: r for r in profile["groups"] if r["source"] == SOURCE}
    require(
        groups[PREDICATE]["eligible"] == 3 and groups["METPO:2000517"]["eligible"] == 91847,
        "Dated eligible populations differ",
    )
    selected = physical(repo, root / SCOPE, pilot)
    require(CONTROL in selected and len(selected) == (1 if pilot else 3), "Cohort differs")
    census_rows = [
        line.split("\t") for line in pinned(root / CENSUS, PINS[CENSUS]).decode().splitlines()
    ]
    census = {int(row[0]): row for row in census_rows}
    require(len(census) == len(census_rows) == 765, "Census identity is duplicated")
    residual = retained_rows(root, RESIDUAL, "ordinal", selected)
    roles = retained_rows(root, ROLES, "row_number", selected)
    producer = load_producer(repo, witness)
    results = []
    for n, (fields, identity) in selected.items():
        item = residual[n]
        role = roles[n]
        require(
            identity
            == (item["ordinal"], item["occurrence_id"], item["release_row_sha256"])
            == (role["row_number"], role["occurrence_id"], role["row_sha256"]),
            "Residual and record-role identities differ",
        )
        enrolled = census.get(n)
        require(enrolled is None or tuple(enrolled[:3]) == identity, "Census identity differs")
        require(item["disposition"] == "residual", "Earlier field removal detected")
        catalogue_version = bool(item["record_version_doi"])
        require(
            (role["record_resolution"], role["record_version_doi"])
            == (("unique", "1") if catalogue_version else ("missing_raw_record", "unknown")),
            "Catalogue-version status differs across retained tables",
        )
        matched, hits, row_hash = reconstruct(fields, producer)
        if n == CONTROL:
            require(
                identity[1:] == (witness["occurrence_id"], witness["row_sha256"])
                and matched == [witness["producer"]["physical_line"]]
                and row_hash == witness["producer"]["row_sha256"]
                and hits == 1,
                "Historical producer control differs",
            )
        results.append(
            dict(
                ordinal=n,
                occurrence_id=identity[1],
                release_row_sha256=identity[2],
                enrolled_role=enrolled[3] if enrolled else None,
                earlier_251883_residual=True,
                earlier_individual_position=n == CONTROL,
                producer_matches=len(matched),
                producer_status=state(len(matched)),
                source_matches=hits,
                source_status=state(hits),
                linked_position_status=state(hits * len(matched)),
                catalogue_url_only=fields["publications"].startswith(
                    "https://bacdive.dsmz.de/strain/"
                )
                and fields["publications"]
                .removeprefix("https://bacdive.dsmz.de/strain/")
                .isdigit(),
                earlier_record_scope_roles=role["typed_doi_roles"],
                earlier_record_version_present=catalogue_version,
                field_paper_doi_assignments=0,
            )
        )
    return dict(
        phase="pilot" if pilot else "full",
        predicate=PREDICATE,
        primary_source=SOURCE,
        eligible_exact_predicate=3,
        other_predicate_eligible=91847,
        census_size=765,
        residual_cutoff_size=251883,
        source_pins=PINS,
        cases=results,
        producer_statuses=dict(Counter(r["producer_status"] for r in results)),
        native_statuses=dict(Counter(r["source_status"] for r in results)),
        linked_statuses=dict(Counter(r["linked_position_status"] for r in results)),
        newly_resolved_after_control=sum(
            r["linked_position_status"] == "unique" and not r["earlier_individual_position"]
            for r in results
        ),
        new_assessments=0,
        new_article_assignments=0,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    control = measure(args.root, args.repo, True)
    result = control
    if args.verified_pilot:
        require(args.verified_pilot.read_bytes() == encoded(control), "Persisted pilot differs")
        result = measure(args.root, args.repo, False)
        require(
            control["cases"] == [r for r in result["cases"] if r["ordinal"] == CONTROL],
            "Full control differs",
        )
    save_once(args.out, encoded(result))


if __name__ == "__main__":
    main()
