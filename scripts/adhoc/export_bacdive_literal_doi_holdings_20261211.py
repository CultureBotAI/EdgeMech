"""Export the 11 UTC M1/M5 holdings and Task106 literal DOI ledger, 2026-12-11.

Inputs are the frozen September literal roster, citation evidence, ledger overlays,
Task106 census and host receipts. Outputs are private bibliographic TSVs only.
Run the same command twice. Pass the saved one-key gzip digest to enable the batch.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

BARBERAN = "10.1128/msphere.00237-17"
ROW_HASH = "886897d1bdae7c887190e9eb181a6bd227bece93b43481f1677626d22816b427"
HOUR = "library-bacdive-availability-1100-20261211"
PINS = {
    "roster": ("all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz",
               "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"),
    "base": ("bacdive-literal-field-2000003-20261211/reviewed/full.json.gz",
             "27771c5385d7e282272984538419a6b0f4db9e1eca96e873911bd214f9297d44"),
    "grouped": ("literal-grouped-16-20261211/overlay.json",
                "e95e3494340f4f3d4c007641dcb9c12502e3c53e74abefbf8a9c32fa20080a37"),
    "direct": ("literal-direct-730-20261211/overlay.json",
               "7b1397f7ec7be299fbc527e6cda5beac7ae7541937947abacefbc4cc65ca413f"),
    "evidence": ("bacdive-citation-source-index-20261210/all-final.json.gz",
                 "f255e8b2f05a49797a3facbd02cf64e489446c1cad2ef346f300b0f09e9794d8"),
    "census": ("task106-citation-attachment-240-20261211/index-731.json",
               "2d116b095c89f2d6cbf37da9938f5762b0828318872b7880c32ef3a898a681ae"),
    "m1": (f"{HOUR}/m1-full.json", "72b682127e25717c68f1671105d7062968be424ff59bc3ff31162102ddccfd72"),
    "m5": (f"{HOUR}/m5-full.json", "3af285d24b6ad4a52744812047e857910eebba78e0b88729b2f1a5f655e6adaa"),
    "m1_pilot": (f"{HOUR}/m1-canary.json", "b3637c72abc0bd077ec719be3e30a01cef990bea4b67cdecd7329502beba0674"),
    "m5_pilot": (f"{HOUR}/m5-canary.json", "c21e3587c9d8fbc283764ca5c1bda70ff5c1425f6181535a87cda93c26f4e8e6"),
    "union": (f"{HOUR}/host-union.json", "d70aab959c45f55d6cf7bd949eae53bbd7ce021f6812c97c6084109066336566"),
}
COLUMNS = (
    "literal_doi", "numbered_reference_mentions", "bibliography_mentions",
    "unique_field_link_mentions", "unlinked_reference_mentions", "source_category",
    "work_evidence_group", "evidence_work_doi", "work_key_basis", "text_evidence_status",
    "m1_held", "m1_abstract", "m1_body", "m5_held", "m5_abstract", "m5_body",
)


def read(root, name):
    path, sha = PINS[name]
    data = checked_file(root / path, sha)
    return gzip.decompress(data) if path.endswith(".gz") else data


def host_holdings(root, host, keys):
    full = json.loads(read(root, host))
    pilot = json.loads(read(root, host + "_pilot"))
    require(full["host"] == pilot["host"] == host and full["selected_roster_keys"] == len(keys)
            and full["roster_sha256"] == pilot["roster_sha256"] == PINS["roster"][1]
            and pilot["only_doi"] == BARBERAN and full["only_doi"] is None, "Wrong audit scope")
    matching = [obj for obj in full["objects"] if BARBERAN in obj["matching_dois"]]
    require(matching == pilot["objects"] and len(matching) == 1
            and matching[0]["size_bytes"] == 141076 and matching[0]["kind"] == "fulltext"
            and matching[0]["state"] == "verified_local_bytes", "Host pilot differs in full audit")
    held = defaultdict(set)
    for obj in full["objects"]:
        require(set(obj["matching_dois"]) <= keys, "Host key outside literal roster")
        if obj["state"] == "verified_local_bytes":
            for doi in obj["matching_dois"]:
                held[doi].add(obj["kind"])
    return held


def flags(kinds):
    return int(bool(kinds)), int("abstract" in kinds), int(bool({"pdf", "fulltext"} & kinds))


def project(row, source, m1, m5):
    key = row["doi"]
    typed, raw = row["typed_mentions"], row["raw_mentions"]
    require(raw == source["raw_mention_counts"] and sum(raw.values()) == sum(typed.values())
            and set(raw) <= {"unique_field_link", "unlinked_reference", "bibliography"}
            and set(typed) <= {"reference_doi", "bibliography_doi"}, "Unknown or mismatched role")
    reference, bibliography = typed.get("reference_doi", 0), typed.get("bibliography_doi", 0)
    linked, unlinked = raw.get("unique_field_link", 0), raw.get("unlinked_reference", 0)
    require(linked + unlinked == reference and bibliography == raw.get("bibliography", 0),
            "Role counts do not reconcile on literal DOI")
    work = source["work_doi"]
    require(isinstance(work, str) and work, "Missing work key in baseline evidence")
    return (key, reference, bibliography, linked, unlinked, row["partition"], source["group"], work,
            "literal_key" if work == key else "documented_alias", row["source_availability"],
            *flags(m1.get(key, set())), *flags(m5.get(key, set())))


def tsv(rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    return out.getvalue().encode()


def run(root, out, pilot_sha):
    saved_control = None
    if pilot_sha is not None:
        saved_control = gzip.decompress(checked_file(out / "barberan.tsv.gz", pilot_sha))
    roster = read(root, "roster").decode().splitlines()
    keys = set(roster)
    source = json.loads(read(root, "evidence"))["rows"]
    base = json.loads(read(root, "base"))["rows"]
    grouped, direct = (json.loads(read(root, name)) for name in ("grouped", "direct"))
    require(len(keys) == len(roster) == 84671 and set(source) == keys
            and [r["doi"] for r in base] == roster, "Literal roster coverage differs")
    require(grouped["replayed_canonical_jsonl_sha256"] == direct["previous_canonical_jsonl_sha256"]
            and direct["replayed_canonical_jsonl_sha256"] == ROW_HASH, "Incorrect overlay lineage")
    census = json.loads(read(root, "census"))
    require(len(census["originals"]) == 731
            and census["direct_field_counts"] == {"acquisition_works": "38", "direct_originals": "136",
                                                  "field_bindings": "138", "literal_doi_keys": "38"},
            "Task106 direct-binding totals differ")
    groups, directs = grouped["replacement_rows"], direct["replacement_rows"]
    require(len(groups) == 16 and len(directs) == 1 and set(groups) | set(directs) <= keys,
            "Unexpected replacement key set")
    m1, m5 = (host_holdings(root, host, keys) for host in ("m1", "m5"))
    original_control = base[roster.index(BARBERAN)]
    current_control = directs.get(BARBERAN, groups.get(BARBERAN, original_control))
    control = project(current_control, source[BARBERAN], m1, m5)
    require(control[0] == BARBERAN and control[1:5] == (4095, 0, 4095, 0)
            and control[5] == "mapped_or_case_linked" and control[10:] == (1, 0, 1, 1, 0, 1),
            "Barberán canary content differs")
    if saved_control is not None:
        require(saved_control == tsv([control]), "Persisted pilot differs before population projection")
    old_hash, new_hash = hashlib.sha256(), hashlib.sha256()
    rows = []
    for original in base:
        key = original["doi"]
        if saved_control is None and key != BARBERAN:
            continue
        before = groups.get(key, original)
        current = directs.get(key, before)
        require(current["doi"] == before["doi"] == key, "Replacement changed a literal key")
        old_hash.update(encode(before))
        new_hash.update(encode(current))
        rows.append(project(current, source[key], m1, m5))
    if saved_control is not None:
        require(saved_control == tsv([r for r in rows if r[0] == BARBERAN]),
                "Full export disagrees with persisted pilot")
        require(old_hash.hexdigest() == direct["previous_canonical_jsonl_sha256"]
                and new_hash.hexdigest() == ROW_HASH, "Canonical ordered private row stream differs")
        counts, mentions = Counter(), Counter()
        for r in rows:
            counts[r[5]] += 1
            mentions[r[5]] += r[1] + r[2]
        partition = {k: {"keys": v, "raw_mentions": mentions[k]} for k, v in counts.items()}
        held = json.loads(read(root, "union"))
        require(partition == direct["partition"] and counts["mapped_or_case_linked"] == 3390
                and sum(r[1] for r in rows) == 173899 and sum(r[2] for r in rows) == 57456
                and sum(bool(r[10] or r[13]) for r in rows) == held["held_keys"] == 86
                and sum(bool(r[12] or r[15]) for r in rows) == held["with_body"] == 62
                and sum(r[13] for r in rows) == 51 and sum(r[15] for r in rows) == 35
                and sum(r[1] + r[2] for r in rows if r[10] or r[13]) == held["raw_mentions"],
                "Population totals do not reproduce prior evidence")
    name = "barberan.tsv.gz" if saved_control is None else "literal-doi-holdings.tsv.gz"
    data = tsv(rows)
    out.mkdir(exist_ok=True, parents=True, mode=0o700)
    publish(out / name, gzip.compress(data, mtime=0), allow_identical=True)
    saved = protected(out / name)
    require(gzip.decompress(saved) == data, "Compressed TSV did not reopen")
    print(f"{len(rows)} rows, gzip SHA-256 {digest(saved)}, TSV SHA-256 {digest(data)}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--verified-pilot-sha256")
    arguments = cli.parse_args()
    os.umask(0o077)
    run(arguments.root, arguments.out, arguments.verified_pilot_sha256)
