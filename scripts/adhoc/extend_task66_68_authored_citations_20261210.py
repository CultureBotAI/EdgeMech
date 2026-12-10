"""Extend #724's 191 citation attachments with the ten public #831 originals.

Reopen the September occurrence/eligibility records and the maintained local DOI
catalogue; verify each replay against the earlier 14-case handoff. No article
access or scientific assessment is performed. December 10, 2026.
"""

import argparse
import json
import os
import stat
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_occurrence_doi_identities_20261210 import attach_identities, load_identities
from bacdive_private_report_20261210 import publish
from extend_authored_citation_index_20261210 import add_keys, compare_keys, require
from extend_task65_authored_citations_20261210 import (
    NATIVE,
    direct_owner,
    identity,
    native_comparison,
    publish_bytes,
)
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup
from replay_authored_bacdive_citations_20261210 import encoded, prepare_output_directory

BASE = "a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de"
BASE_MANIFEST = "e22374e6d9e3084274872172ca24ad31afa34122143897cb6611fb7166e6e070"
PUBLIC = "26780d907a50a9c691a1745c10b60cb8ab5005a5c91fc71c4ec7241e92bab24d"
ATTACHMENTS = "40430be2638ec5123dfb8ad7d161b223c94e261b92ab8d02a5718d36a91a8e55"
PILOT = 5924051
PILOT_SHA = "24ca0480bb74cd7697c25846e0cdf4b8c3f2c4d82ff2d96c93630baf62490913"
LPSN = {16836090, 16837279, 16837326, 16837357}
GROUPS = ("CENSUS-TASK66-AND-TASK67-PILOT", "CENSUS-TASK68-EIGHT")


def manifest_entries(blob):
    entries = {}
    for line in blob.decode().splitlines():
        sha, filename = line.split("  ")
        require(Path(filename).name == filename and filename not in {".", "..", ""}
                and filename not in entries, "Unsafe or duplicate member")
        entries[filename] = sha
    return entries


def check_new(n, row):
    require(row["release_ordinal"] == n and row["eligible"] is True
            and all(row[k] is False for k in ("already_observed", "historical_overlap", "frozen_overlap")),
            "New occurrence is ineligible or overlaps the existing cohort")


def selection(previous, census, enrolled):
    old = previous["rows"]
    require(previous["total"] == len(old) == 191 and census["previous_complete_index_sha256"] == BASE
            and census["previous_census_sha256"] == previous["census_sha256"]
            and census["observed_authored_across_hosts"] == 201
            and census["new_publicly_attested_originals"] == 10, "Unexpected census baseline")
    new = {r["ordinal"]: r for r in census["added_rows"]}
    require(len(new) == len(census["added_rows"]) == 10 and PILOT in new and not LPSN.intersection(new),
            "Unexpected public cohort or inventory-only LPSN row")
    require(set(enrolled) == {f"original-{n}.json" for n in new.keys() | LPSN},
            "Public selection and the 14-source inventory differ")
    all_rows = old + list(new.values())
    require(all(len({r[k] for r in all_rows}) == 201 for k in ("ordinal", "occurrence_id")),
            "Duplicate occurrence between cohorts")
    for n, r in new.items():
        check_new(n, r)
    return new


def verify_public_group(directory, new, *, single=False):
    seen = set()
    for group in (GROUPS[:1] if single else GROUPS):
        source = (directory / f"{group}-PUBLIC-PROJECTION-01.json").read_bytes()
        sha = digest(source)
        ids = {n for n, row in new.items() if row["projection_sha256"] == sha}
        actual = [r["release_ordinal"] for r in json.loads(source)["cases"]]
        if single:
            require(ids == {PILOT} and actual.count(PILOT) == 1, "Pilot missing or repeated in its public projection")
        else:
            require(ids and len(ids) == len(actual) and ids == set(actual) and not (seen & ids),
                    "Public projection membership differs from the census")
        pins = {new[n]["public_readback_sha256"] for n in ids}
        require(len(pins) == 1, "Inconsistent public readback binding")
        checked(directory / f"{group}-PUBLIC-READBACK-01.json", pins.pop())
        seen.update(ids)
    require(seen == new.keys(), "Incomplete public projection")


def count_mentions(report):
    return Counter(m["role"] for s in report["strains"] for r in s["records"] for m in r["doi_occurrences"])


def verify_pilot(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_uid == os.getuid(), "Expected an owned private regular pilot")
        require(digest(stream.read()) == PILOT_SHA, "Saved pilot differs")
        final = path.lstat()
        require(os.path.samestat(info, final) and final.st_mode == info.st_mode and final.st_uid == info.st_uid,
                "Pilot identity or access changed during readback")


def run(root, census_dir, out, phase):
    prepare_output_directory(out)
    if phase == "full":
        verify_pilot(out / f"case-{PILOT}.json")
    predecessor = root / "authored-task65-citations-191-20261210/final-724"
    sources = root / "task66-68-bacdive-citations-20261210"
    witness = checked(root / "public-task66-68-census-20261210/ten.json", PUBLIC)
    census = json.loads(witness)
    inventory = checked(sources / "SHA256SUMS", ATTACHMENTS)
    enrolled = manifest_entries(inventory)
    require(enrolled[f"original-{PILOT}.json"] == PILOT_SHA, "Pilot differs from the prepared inventory")
    if phase == "canary":
        matches = [r for r in census["added_rows"] if r["ordinal"] == PILOT]
        require(len(matches) == 1, "Pilot missing or repeated in census")
        check_new(PILOT, matches[0])
        new = {PILOT: matches[0]}
    else:
        prior = json.loads(checked(predecessor / "index-191.json", BASE))
        new = selection(prior, census, enrolled)
    verify_public_group(root / "native-task66-68-identity-preflight-20261210/public-return-816", new, single=phase == "canary")
    additions, headers = [], {}
    old_keys, add_keys_set = defaultdict(set), defaultdict(set)
    old_owners, new_owners = Counter(), Counter()
    old_mentions, new_mentions = Counter(), Counter()
    identifiers = load_identities(root / "bacdive-99-reuse-check-20261210/integrated-full.json.gz",
                                  root / "bacdive-nlm-deleted-pmids-20261210/full-700.json")
    ordinals = [PILOT]
    if phase == "full":
        ordinals.extend(sorted(new.keys() - {PILOT}))
    with open_lookup(census_dir, root / "selected-review-scope-v1", root / "doi-full.sqlite",
                     root / "doi-full-readback-v2.json") as reader:
        for n in ordinals:
            row = new[n]
            actual = reader.lookup(n, row["occurrence_id"])
            require(identity(actual) == identity(row) and actual["scope_disposition"] == "eligible",
                    "Physical release or eligibility differs from public case")
            attach_identities(actual, *identifiers)
            original = f"original-{n}.json"
            source = checked(sources / original, enrolled[original])
            require(encoded(actual) == source, "Current lookup and prepared source report differ")
            filename = f"case-{n}.json"
            publish_bytes(out, filename, source, headers)
            additions.append(dict(ordinal=n, occurrence_id=row["occurrence_id"], row_sha256=row["row_sha256"],
                                  file=filename, report_sha256=enrolled[original],
                                  record_resolution=actual["record_resolution"]))
            direct_owner(new_owners, actual)
            new_mentions.update(count_mentions(actual))
            add_keys(add_keys_set, actual)
    if phase == "canary":
        return headers[f"case-{PILOT}.json"]

    previous_manifest = checked(predecessor / "SHA256SUMS", BASE_MANIFEST)
    predecessors = manifest_entries(previous_manifest)
    for filename, sha in predecessors.items():
        require(filename not in headers, "Overlapping predecessor member")
        publish_bytes(out, filename, checked(predecessor / filename, sha), headers)
    for row in prior["rows"]:
        require(predecessors[row["file"]] == row["report_sha256"], "Unbound prior row")
        report = json.loads(checked(out / row["file"], row["report_sha256"]))
        require(identity(report) == identity(row), "Prior attachment has the wrong identity")
        direct_owner(old_owners, report)
        old_mentions.update(count_mentions(report))
        add_keys(old_keys, report)
    require(dict(old_owners) == prior["direct_original_counts"]["combined"], "Prior owner counts changed")
    for name, blob in (("SHA256SUMS-191", previous_manifest), ("enrollment-ten.json", witness),
                       ("prepared-fourteen.sha256", inventory)):
        publish_bytes(out, name, blob, headers)
    rows = prior["rows"] + sorted(additions, key=lambda r: r["ordinal"])
    all_owners = old_owners + new_owners
    native = json.loads(checked(out / "microbedecoder-record-citations.json", NATIVE))
    extra = native_comparison(native, rows, old_keys["acquisition_doi"] | add_keys_set["acquisition_doi"], all_owners)
    publish_bytes(out, "comparison-201-to-microbedecoder.json", encoded(extra), headers)
    index = {"format": "edgemech-authored-direct-citations-201/v1", "total": len(rows), "rows": rows,
             "predecessor_file": "index-191.json", "predecessor_sha256": BASE, "predecessor_manifest_sha256": BASE_MANIFEST,
             "census_sha256": PUBLIC, "prepared_citation_manifest_sha256": ATTACHMENTS,
             "direct_resolution_counts": dict(Counter(r["record_resolution"] for r in rows)),
             "direct_original_counts": {"previous": dict(old_owners), "addition": dict(new_owners), "combined": dict(all_owners)},
             "mention_occurrences_by_role": {"previous": dict(old_mentions), "addition": dict(new_mentions),
                                      "combined": dict(old_mentions + new_mentions)},
             "key_counts": compare_keys(old_keys, add_keys_set), "separate_route_file": "comparison-201-to-microbedecoder.json",
             "scientific_review_credit": 0}
    publish_bytes(out, "index-201.json", encoded(index), headers)
    checks = "".join(f"{sha}  {name}\n" for name, sha in sorted(headers.items())).encode()
    publish(out / "SHA256SUMS", checks, allow_identical=True)
    return headers["index-201.json"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    args = parser.parse_args()
    print(run(args.root, args.census, args.out, args.phase))
