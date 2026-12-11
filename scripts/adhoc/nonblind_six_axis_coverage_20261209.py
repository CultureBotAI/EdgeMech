"""Count named December six-axis decisions on physical September release rows, 2026-12-09.

Inputs are the release, selected scope, private source receipts and a public predecessor.
Output is one private, version-preserving occurrence ledger with aggregate coverage.
"""

import argparse
import hashlib
import json
import os
import re
import stat
import zlib
from collections import Counter
from pathlib import Path

import yaml
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import save_once

from edgemech.occurrence_review import CATEGORIES

MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER = "merged-kg_edges.tsv"
MEMBER_SHA = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
INVENTORY = "food-cell-shape-wave-20261209/history-six.json"
INVENTORY_SHA = "ad53d7b7688061a7d9f599693815635de9c985e02c9b9096f9a32adfa95745c4"
FROZEN = "m5-prospective-calibration-213-readonly/package215-02-identity-only.txt"
FROZEN_SHA = "874fe809111c44fa6cb69b696b0c699bceba1f9b259571f235a4d5cfb9fc74d2"
HISTORY = {
    "historical-source-time-224/full.json": "261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9",
    "taxonomy-cache-review/named-full.json": "9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a",
    "alpha-glucosidase-7526/history-alone/two-case-historical.json": "dc2f299477cc46180d6c845db3c59365d92ff669f9c798b72d91f57b68781ed5",
    "assembly-crosswalk-8143194/history-only.json": "5aa2b18e65eb4c16a36a5ce58db1bb9e68d168620346db458f1c0226d7f19abb",
}
PILOT = 3451217
DETACHED = "shape-3451217-evidence/authored-assessments-3451217.json"
COMPANION = "shape-3451217-evidence/six-axis-preparation-v2.json"
COMPONENT = "shape-3451217-evidence/source-fidelity-successor.json"
PLANT_PRIOR = "9e78ac1c914b5da22f74fd445b1b35b110733a63a77130b06dfc87257a3b1495"
FILAMENT_READBACK = "chloroflexus-3442723/assessment-readback.json"
EXTRA = {
    COMPANION: "cbc2037c46707c6785ce7b9fe0914f4200c55f475b6e5e73b57b37b1c8525321",
    COMPONENT: "8923993f76ca8288df5caa8c26d3ed93ce16c994b789c935284fe1022673fbe7",
    "food-cell-shape-wave-20261209/M1-KIMCHII-SIX-AXIS.json": "9660d51cd6aac109c7864db316d9a335c233e4fbc49cd932b76394d007424b4b",
    "metatraits-taxonomy-14593921-20261209/assessment.json": "f179e79359a59a78330b346c576b9eb040b8afce1b5e0c909cbc6d89e4a86e23",
    "plantarum-source-bound-20261209/readback-final.json": "49dd0bccfc60a9e26e577c1a9a2a7d6692dca544673afb21fffbc2717e68bea5",
    "succiniclasticum-3065840-full-paper/provisional-six-axis-v1.json": "db9e687a70e995c3125a42fad5580907bfe996f1508798493bfe77b6bc098f02",
    "acidobacterium-3341761-primary/provisional-six-axis.json": "b5bcbacecae56715268ccd57d205bb3fcc4163b0a38afa73354d96feb9e96a82",
    "acidobacterium-3341761-primary/provisional-six-axis-v2.json": "2a2b3507c6a4ea893091d8aced997b833dd67a8eb7c7642b28cacda6057bf949",
    "halogranum-3474350-primary/six-axis-source-record.json": "75cd94465b016ee844d53e80d09e381354f7aa7a2faf81188b42c502c7036098",
    "halogranum-3474350-primary/six-axis-source-record-v2.json": "9642e292df536d579783ba319b6207f44942ff797e94c709bd0868c0bb51e2ae",
    "halogranum-3474350-primary/source-fidelity-successor.json": "60bf6cdb210d4a9dd0fe397d88b7de8d3147d08019c9de5a17292e5e658262ec",
    "acetobacter-cerevisiae-3225222/provisional-six-axis-v2.json": "63994b73c2598294d18fa4dfdeee491df1699033c4112f63585f0ad419ee5517",
}
HISTORICAL_ONLY = {
    "historical-projections-full-v3.json",
    "historical-quote-release-full.json",
    "historical-round02-membership-224/full-403.json",
    "historical-transforms-full-v2.json",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(path, expected):
    data = path.read_bytes()
    require(sha(data) == expected, f"Changed input: {path.name}")
    return data


def categories(axes):
    require(isinstance(axes, dict) and axes.keys() == CATEGORIES.keys(), "Missing or extra axes")
    result = {}
    for axis, item in axes.items():
        if isinstance(item, dict):
            category = item.get("category")
        elif isinstance(item, list):
            require(
                len(item) == 2 and isinstance(item[1], str) and item[1].strip(),
                "Incomplete category/reason pair",
            )
            category = item[0]
        else:
            category = item
        require(
            isinstance(category, str) and category in CATEGORIES[axis] and category != "UNASSESSED",
            f"Unperformed or invalid {axis} category",
        )
        result[axis] = category
    return result


def identify(row):
    nested = row.get("occurrence", {})
    ordinal = row.get("ordinal", row.get("release_ordinal", row.get("release_row")))
    identifier = row.get("occurrence_id", row.get("release_occurrence_id"))
    if isinstance(nested, dict):
        ordinal = ordinal if ordinal is not None else nested.get("ordinal")
        identifier = identifier if identifier is not None else nested.get("occurrence_id")
    require(
        type(ordinal) is int
        and ordinal > 0
        and isinstance(identifier, str)
        and re.fullmatch(r"urn:kg-microbe:occurrence:v1:[a-f0-9]{64}", identifier),
        "No bound original occurrence",
    )
    return ordinal, identifier


def add(ledger, row, axes, source, digest, pointer, predecessor=None):
    add_version(ledger, row, categories(axes), source, digest, pointer, predecessor)


def add_version(ledger, row, vector, source, digest, pointer, predecessor=None):
    """Store one previously validated six-axis vector, preserving revisions by original."""
    ordinal, identifier = identify(row)
    case = ledger.setdefault(
        ordinal, {"ordinal": ordinal, "occurrence_id": identifier, "versions": []}
    )
    require(case["occurrence_id"] == identifier, "One ordinal has competing occurrence IDs")
    versions = case["versions"]
    if predecessor is not None:
        require(
            any(v["sha256"] == predecessor for v in versions), "Missing authenticated predecessor"
        )
    if versions and versions[-1]["categories"] != vector:
        require(predecessor is not None, "Conflicting decisions with no successor authority")
        require(
            any(
                v["sha256"] == predecessor and v["categories"] == versions[-1]["categories"]
                for v in versions
            ),
            "Successor does not extend current decisions",
        )
    versions.append(
        {
            "source": source,
            "sha256": digest,
            "axis_pointer": pointer,
            "categories": vector,
            "predecessor_sha256": predecessor,
        }
    )


def collect_decisions(root, plant_prior, filament_packet, pilot):
    sources = json.loads(pinned(root / INVENTORY, INVENTORY_SHA))["other_m1_checks"]
    require(len(sources) == len({s["file"] for s in sources}) == 58, "Unexpected inventory")
    ledger, source_types = {}, Counter()
    detached = None
    for item in sources:
        name, digest = item["file"], item["sha256"]
        if pilot and name != DETACHED:
            continue
        data = pinned(root / name, digest)
        if name.endswith(".md"):
            source_types["administrative_markdown"] += 1
            continue
        row = json.loads(data)
        if name == DETACHED:
            detached = row
            source_types["detached_six_axes"] += 1
        elif name in HISTORICAL_ONLY:
            source_types["historical_projection"] += 1
        elif name == "parundibacterium-7779195/assessment.json":
            source_types["bibliography_decision_only"] += 1
        elif "axis_categories" in row or "categories" in row:
            # Category summaries of already admitted input files, lacking their own occurrence ID.
            source_types["supporting_readback"] += 1
        else:
            source_types["direct_decision_file"] += 1
            if isinstance(row.get("assessments"), list) or "cases" in row:
                group = "cases" if "cases" in row else "assessments"
                for i, case in enumerate(row[group]):
                    add(ledger, case, case["axes"], name, digest, f"/{group}/{i}/axes")
            else:
                [key] = [k for k in ("assessments", "axes", "six_axes") if k in row]
                add(ledger, row, row[key], name, digest, "/" + key)
                if name == FILAMENT_READBACK:
                    # The readback carries six category strings. Verify its authored packet as well.
                    packet_digest = row["packet_sha256"]
                    packet = yaml.safe_load(pinned(filament_packet, packet_digest))
                    require(
                        identify(packet["release"]) == identify(row)
                        and categories(packet["assessments"]) == categories(row[key]),
                        "The authored six-axis assessments differ from their readback",
                    )
                    add(
                        ledger,
                        packet["release"],
                        packet["assessments"],
                        "published filament assessment",
                        packet_digest,
                        "/assessments",
                    )

    if not pilot:
        prior = yaml.safe_load(pinned(plant_prior, PLANT_PRIOR))
        add(
            ledger,
            prior["occurrence"],
            prior["preparation_assessments"],
            "published Plantarum predecessor",
            PLANT_PRIOR,
            "/preparation_assessments",
        )
    for name, digest in EXTRA.items():
        if pilot and name not in {COMPANION, COMPONENT}:
            continue
        doc = json.loads(pinned(root / name, digest))
        if name.endswith("source-fidelity-successor.json"):
            ordinal, identifier = identify(doc)
            case = ledger[ordinal]
            prev = case["versions"][-1]
            require(
                prev["sha256"] == doc["predecessor_sha256"]
                and case["occurrence_id"] == identifier
                and set(doc["inherit_from_predecessor_verbatim"])
                == set(CATEGORIES) - {"source_fidelity"}
                and prev["categories"]["source_fidelity"]
                == doc["source_fidelity"]["previous_category"],
                "Component cannot inherit these decisions",
            )
            new = {**prev["categories"], "source_fidelity": doc["source_fidelity"]["category"]}
            add(ledger, doc, new, name, digest, "/source_fidelity", prev["sha256"])
            continue
        row = doc.get("packet", doc.get("assessment", doc))
        predecessor = (
            doc.get("previous_readback_sha256")
            or doc.get("supersedes_private_source_record_sha256")
            or row.get("supersedes_private_record", {}).get("sha256")
            or row.get("supersedes_packet_sha256")
        )
        [key] = [k for k in ("assessments", "axes") if k in row]
        prefix = "/packet" if "packet" in doc else "/assessment" if "assessment" in doc else ""
        if name == COMPANION:
            require(
                detached is not None and row[key] == detached, "Detached axes differ from companion"
            )
            add(
                ledger,
                row,
                detached,
                DETACHED,
                next(s["sha256"] for s in sources if s["file"] == DETACHED),
                "",
            )
        add(ledger, row, row[key], name, digest, f"{prefix}/{key}", predecessor)
    require(
        len({case["occurrence_id"] for case in ledger.values()}) == len(ledger),
        "One occurrence ID has multiple ordinals",
    )
    return ledger, dict(source_types)


def at_pointer(document, pointer):
    if pointer == "":
        return document
    require(pointer.startswith("/"), "Invalid JSON pointer")
    for token in pointer[1:].split("/"):
        require(not re.search(r"~(?![01])", token), "Invalid JSON pointer escape")
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(document, list):
            require(re.fullmatch(r"0|[1-9][0-9]*", token), "Invalid JSON pointer array index")
            document = document[int(token)]
        else:
            document = document[token]
    return document


def verify_version_sources(ledger, root, plant_prior, filament_packet):
    """Resolve every stored pointer against the same authenticated document it names."""
    published = {
        "published Plantarum predecessor": plant_prior,
        "published filament assessment": filament_packet,
    }
    documents = {}
    for case in ledger.values():
        by_digest = {}
        for version in case["versions"]:
            name, digest = version["source"], version["sha256"]
            if (name, digest) not in documents:
                data = pinned(published.get(name, root / name), digest)
                documents[name, digest] = (
                    yaml.safe_load(data) if name in published else json.loads(data)
                )
            target = at_pointer(documents[name, digest], version["axis_pointer"])
            if version["axis_pointer"] == "/source_fidelity":
                previous = by_digest[version["predecessor_sha256"]]
                require(
                    target["previous_category"] == previous["source_fidelity"],
                    "Wrong prior fidelity",
                )
                target = {**previous, "source_fidelity": target["category"]}
            require(
                categories(target) == version["categories"],
                "Stored axis pointer differs from source",
            )
            by_digest[digest] = version["categories"]


def historical_pairs(root):
    four, ten, two, one = [
        json.loads(pinned(root / path, digest)) for path, digest in HISTORY.items()
    ]
    pairs = [(r["ordinal"], r["occurrence_id"]) for r in four["rows"] if r["eligible"]]
    pairs += [
        (r["release_ordinal"], r["occurrence_id"])
        for r in ten["rows"]
        if r["individual_producer_review"] is not None
    ]
    pairs += [(r["release_ordinal"], r["release_occurrence_id"]) for r in two["rows"]]
    pairs.append((one["original"]["ordinal"], one["original"]["occurrence_id"]))
    require(
        len(pairs) == len(dict(pairs)) == len({v for _, v in pairs}) == 488, "Historical IDs differ"
    )
    return dict(pairs)


def physical_rows(path, ordinals, expected_digest, expected_count):
    """Hash precisely the stream whose physical, one-based data rows are selected."""
    result = {}
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        digest.update(next(handle))
        count = 0
        for count, row in enumerate(handle, 1):
            digest.update(row)
            if count in ordinals:
                result[count] = sha(row)
    require(
        count == expected_count
        and digest.hexdigest() == expected_digest
        and set(result) == set(ordinals),
        "Physical release identity or selection differs",
    )
    return result


def eligible(scope_root, scope, n):
    p = scope["partitions"][(n - 1) // 20000]
    require(p["first"] <= n <= p["last"], "Ordinal lies outside selected bitmap")
    bits = zlib.decompress(pinned(scope_root / p["file"], p["sha256"]))
    require(sha(bits) == p["bitmap_sha256"], "Wrong decompressed scope bitmap")
    offset = n - p["first"]
    return bool(bits[offset // 8] & (1 << (offset % 8)))


def run(args):
    ledger, source_types = collect_decisions(
        args.root, args.plantarum_predecessor, args.filament_packet, args.canary
    )
    verify_version_sources(ledger, args.root, args.plantarum_predecessor, args.filament_packet)
    return census(args.root, args.release, ledger, source_types, args.canary)


def census(root, release, ledger, source_types, canary):
    """Check original identity, eligibility and dated overlaps for a named decision ledger."""
    hist = historical_pairs(root)
    prior_ids = set(hist.values())
    frozen = set(pinned(root / FROZEN, FROZEN_SHA).decode().splitlines())
    require(
        len(frozen) == 10
        and all(re.fullmatch(r"urn:kg-microbe:occurrence:v1:[0-9a-f]{64}", i) for i in frozen),
        "Wrong identity-only calibration roster",
    )
    scope_dir = root / "selected-review-scope-v1"
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    manifest = json.loads(pinned(release / "manifest.json", MANIFEST))
    member = manifest["members"][MEMBER]
    require(
        scope["edge_member_sha256"] == member["sha256"] == MEMBER_SHA
        and scope["release_manifest_sha256"] == MANIFEST
        and member["rows"] == scope["occurrences"] == 17637435,
        "Release and scope disagree",
    )
    physical = physical_rows(release / MEMBER, set(ledger), MEMBER_SHA, member["rows"])
    hist_count = frozen_count = changed_count = 0
    tallies = {axis: Counter() for axis in CATEGORIES}
    for n, case in ledger.items():
        identifier = occurrence_id(
            manifest_sha256=MANIFEST,
            member=MEMBER,
            member_sha256=MEMBER_SHA,
            row_number=n,
            row_sha256=physical[n],
        )
        require(
            identifier == case["occurrence_id"] and eligible(scope_dir, scope, n),
            "Original row, occurrence ID or eligibility differs",
        )
        case["row_sha256"] = physical[n]
        require(
            (n in hist) == (identifier in prior_ids) and (n not in hist or hist[n] == identifier),
            "Conflicting historical occurrence identity",
        )
        case["historical_488_overlap"] = n in hist
        case["frozen_ten_identity_overlap"] = identifier in frozen
        hist_count += int(n in hist)
        frozen_count += int(identifier in frozen)
        versions = case["versions"]
        changes = []
        for prior, new in zip(versions, versions[1:]):
            for axis in CATEGORIES:
                old, current = prior["categories"][axis], new["categories"][axis]
                if old != current:
                    changes.append(
                        {"axis": axis, "from": old, "to": current, "source_sha256": new["sha256"]}
                    )
        case["category_changes"] = changes
        changed_count += bool(changes)
        for axis, value in versions[-1]["categories"].items():
            tallies[axis][value] += 1
    return {
        "format": "edgemech-named-nonblind-six-axis-census/v1",
        "phase": "one_original" if canary else "named_full",
        "input_sha256": {
            "original_manifest": MANIFEST,
            "physical_edge_member": MEMBER_SHA,
            "selected_scope": SCOPE,
            "named_inventory": INVENTORY_SHA,
            "frozen_ten_identities": FROZEN_SHA,
            "historical_sources": HISTORY,
        },
        "summary": {
            "direct_and_supplemental_distinct_originals": len(ledger),
            "eligible_total": scope["eligible"],
            "historical_minimum": len(hist),
            "historical_overlap": hist_count,
            "union_with_historical_minimum": len(hist) + len(ledger) - hist_count,
            "frozen_ten_identity_overlap": frozen_count,
            "named_originals_with_changed_categories": changed_count,
            "current_categories": tallies,
            "named_inventory_file_types": source_types,
            "new_formal_scientific_credit": 0,
            "new_calibration_credit": 0,
            "new_production_credit": 0,
        },
        "rows": [ledger[n] for n in sorted(ledger)],
    }


def private_readback(path, expected, *, owner_uid=None):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as handle:
        st = os.fstat(handle.fileno())
        require(
            stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o600, "Output must be private"
        )
        require(owner_uid is None or st.st_uid == owner_uid, "Unexpected output owner")
        require(handle.read() == expected, "Output bytes differ")
        after = path.lstat()
        require(owner_uid is None or after.st_uid == owner_uid, "Output owner changed during readback")
        require(
            (st.st_dev, st.st_ino, st.st_mode) == (after.st_dev, after.st_ino, after.st_mode),
            "Output changed during readback",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "release", "plantarum-predecessor", "filament-packet", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--canary", action="store_true")
    args = parser.parse_args()
    report = run(args)
    data = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    save_once(args.out, data)
    private_readback(args.out, data)
    print(
        json.dumps(
            {"sha256": sha(data), "phase": report["phase"], "summary": report["summary"]},
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
