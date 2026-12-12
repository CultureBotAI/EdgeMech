"""Count native citation owners for the fixed September level-one catalogue subset, 2026-12-11.

Inputs are the verified residual, release and producer, native JSON, mapping authorities and
prior one-case receipt. Outputs contain aggregate bibliographic roles and a membership hash.
Only the prior single physical control is reported separately. No new scientific review.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from check_residual_bacdive_record_versions_20261211 import EDGES, RESIDUAL, pinned
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

CONTROL = 3059063
PILOT_SHA = "1e95e4e9850aac323cb7024421f2d811c81589fee2f98a5dd8bb5965b8edf22b"
SIZE = 24229
SETTLED = {"unique_source_field", "alternative_fields_same_numbered_source"}
COHORT = (b"biolink:has_attribute", b"METPO:1001102", b"RO:0002200", b"infores:bacdive")
PREFIX = b"kgmicrobe.strain:bacdive_"
PRODUCER = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
REVISION = "1408e7099d039026d7611c240938d8e177753406"
SHEET = "ec9700569bf5e83d39fe4c29f525c06d3c396adfad2ce0bf33072b8b1a1b1409"
GIT_PINS = {
    "kg_microbe/transform_utils/bacdive/bacdive.py": "a29ccaf97fad660b51299d53a11b76e0f867ee9b91b8a7cdf5f45c616e7aaa4e",
    "kg_microbe/utils/mapping_file_utils.py": "c96298af2f9edf7f74be5f50a142039e5b9ac98cf54946d1280930feefe2f122",
    "mappings/bacdive_phenotype_routing.tsv": "5bdca4c7c3fb3022ab69bea2ad003c2ce05cfc2bba72d7b7e0067dc5ca331442",
    "mappings/canonical/metpo_alias_mappings.tsv": "15c4aa67644fd0aac233dbc909cda0b8bbfcbc50bb998fc8bf3e06a7b19ace06",
    "kg_microbe/transform_utils/custom_curies.yaml": "5000e55712898d21a4a4c12cec8b1d98a087cf69569827d3135dd9f7c5811696",
}
CENSUS = "8a7d442f8afcf1bde548157117c8a506fc6fc030f7cadf4075b00990cf204031"
PORTABLE = "b3aaec9e2cc1eaace5fb0aa16726308f7d6f0ea5b4de495e716a3d00ea408832"
CONTROL_LOOKUP = "e5e0233c7a802852d50cd65abe1b69be6bec98c60a5d68dc8643a2a988584a15"
CONTROL_OWNER = "d99a766d80075079a298b1de28ea751728b635e0d6be18e195f24f148052f2c4"
DOI = re.compile(r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/\S+)", re.I)


def mapping_inputs(repo):
    for name, sha in GIT_PINS.items():
        data = subprocess.check_output(["git", "-C", str(repo), "show", REVISION + ":" + name])
        require(digest(data) == sha, "Native mapping source differs")
    sheet = pinned(repo / "data/raw/metpo_sheet.tsv", SHEET).decode().splitlines()
    members = [r for r in csv.DictReader(sheet, delimiter="\t") if r["ID"] == "METPO:1001102"]
    (term,) = members
    require(term["bacdive keyword synonym"] == "1", "Level-one synonym differs")


def physical(root, repo, pilot):
    residual = pinned(
        root / "bacdive-residual-record-role-depth-20261211/physical-record-roles.tsv.gz", RESIDUAL
    )
    rows = csv.DictReader(io.StringIO(gzip.decompress(residual).decode()), delimiter="\t")
    selected = {int(r["row_number"]): (r["occurrence_id"], r["row_sha256"]) for r in rows}
    require(len(selected) == 272818 and CONTROL in selected, "Residual scope differs")
    if pilot:
        selected = {CONTROL: selected[CONTROL]}
    producer = repo / "data/transformed/bacdive/edges.tsv"
    edges = repo / "data/merged/20260929/merged-kg_edges.tsv"
    wanted = {}
    with producer.open("rb") as stream:
        producer_header = stream.readline().rstrip(b"\r\n").split(b"\t")
    signature = hashlib.sha256()
    with edges.open("rb") as stream:
        header = stream.readline()
        signature.update(header)
        names = header.rstrip(b"\r\n").split(b"\t")
        projection = [names.index(key) for key in producer_header]
        publications = names.index(b"publications")
        for n, line in enumerate(stream, 1):
            signature.update(line)
            if n not in selected:
                continue
            values = line.rstrip(b"\r\n").split(b"\t")
            if tuple(values[1:5]) != COHORT:
                continue
            number = values[0].removeprefix(PREFIX)
            require(
                values[0].startswith(PREFIX)
                and re.fullmatch(rb"[1-9][0-9]*", number)
                and values[publications] == b"https://bacdive.dsmz.de/strain/" + number,
                "Physical catalogue identity differs",
            )
            urn, sha = selected[n]
            require(digest(line) == sha, "Residual and release identity differ")
            projected = b"\t".join(values[i] for i in projection)
            wanted[n] = (urn, sha, int(number), projected)
    require(
        signature.hexdigest() == EDGES and len(wanted) == (1 if pilot else SIZE),
        "Selected release population or full member differs",
    )
    signatures = defaultdict(list)
    for _, _, _, key in wanted.values():
        signatures[key] = []
    signature = hashlib.sha256()
    with producer.open("rb") as stream:
        header = stream.readline()
        signature.update(header)
        require(header.rstrip(b"\r\n").split(b"\t") == producer_header, "Producer header drift")
        for n, line in enumerate(stream, 1):
            signature.update(line)
            key = line.rstrip(b"\r\n")
            if key in signatures:
                signatures[key].append((n, digest(line)))
    require(signature.hexdigest() == PRODUCER, "Producer member differs")
    return wanted, signatures


def elements(value, parent):
    if isinstance(value, dict):
        return [(parent, value)]
    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
        return [(f"{parent}/{i}", item) for i, item in enumerate(value)]
    return [] if value is None else None


def owner_evidence(record, index):
    """Examine only the fixed administrative scalar and its immediate numbered source."""
    keywords = record["General"].get("keywords", [])
    # The frozen base sheet supplies '1', the override adds BSL-1, and the
    # parent-qualified mapping can supply 'biosafety level.1'. Hold any
    # keyword spelling that could independently emit the same class.
    if not isinstance(keywords, (list, str)) or any(
        not isinstance(k, str)
        or re.sub(r"[\s_.-]", "", k).casefold() in {"1", "bsl1", "biosafetylevel1"}
        for k in keywords
    ):
        return "possible_keyword_writer", [], []
    sections = elements(record.get("Safety information"), f"/{index}/Safety information")
    if sections is None:
        return "unresolved_container", [], []
    matches = []
    for parent, section in sections:
        items = elements(section.get("risk assessment"), parent + "/risk assessment")
        if items is None:
            return "unresolved_container", [], []
        for path, item in items:
            value = item.get("biosafety level")
            if isinstance(value, (list, dict)):
                return "unresolved_non_scalar_field", [], []
            if type(value) in (str, int) and str(value).strip() == "1":
                matches.append((path, item))
            elif isinstance(value, str) and re.sub(r"[\s_.-]", "", value).casefold() in {
                "bsl1",
                "biosafetylevel1",
            }:
                return "possible_alternate_field_spelling", [], []
    if not matches:
        return "no_exact_field", [], []
    refs = elements(record.get("Reference"), f"/{index}/Reference")
    if refs is None:
        return "unresolved_reference_collection", [], []
    evidence = [numbered_owner(path, item, refs) for path, item in matches]
    if len(evidence) == 1:
        return evidence[0]
    if any(state != "unique_source_field" for state, _, _ in evidence):
        return "unresolved_alternative_reference", [p for p, _ in matches], []
    positions = [p for _, p, _ in evidence]
    owners = {tuple(sorted((path, ident) for path, ident in p[2:])) for p in positions}
    state = (
        "alternative_fields_same_numbered_source"
        if len(owners) == 1
        else "alternative_fields_different_numbered_sources"
    )
    return state, positions, sorted({r for _, _, roles in evidence for r in roles})


def numbered_owner(path, item, refs):
    ids = item.get("@ref")
    ids = ids if isinstance(ids, list) else [ids]
    if not ids or any(type(i) is not int or i <= 0 for i in ids) or len(ids) != len(set(ids)):
        return "missing_or_unresolved_immediate_reference", [], []
    positions = [path + "/biosafety level", path + "/@ref"]
    keys, roles = set(), set()
    for item_id in ids:
        targets = [(p, r) for p, r in refs if type(r.get("@id")) is int and r["@id"] == item_id]
        if len(targets) != 1:
            return "absent_or_ambiguous_numbered_item", [], []
        refpath, ref = targets[0]
        positions.append([refpath, item_id])
        link = ref.get("doi/url", "")
        if not isinstance(link, str):
            return "unresolved_reference_value", [], []
        doi = DOI.fullmatch(link.strip())
        if doi:
            keys.add(doi[1].lower())
            roles.add("doi")
        elif link:
            roles.add(
                "catalogue_url"
                if link.startswith(
                    ("https://www.dsmz.de/collection/", "http://www.dsmz.de/collection/")
                )
                else "other_locator"
            )
        if ref.get("pubmed"):
            roles.add("pmid")
    return (
        "unique_source_field",
        positions,
        sorted(roles or {"numbered_without_identifier"}) + sorted(keys),
    )


def run(root, repo, pilot, *, settled_rows=None):
    mapping_inputs(repo)
    wanted, signatures = physical(root, repo, pilot)
    records = {rid: [] for _, _, rid, _ in wanted.values()}
    for index, record in iter_records(repo / "data/raw/bacdive_strains.json"):
        rid = record["General"]["BacDive-ID"]
        if type(rid) is int and rid in records:
            records[rid].append(owner_evidence(record, index))
    census = {
        int(line.split(b"\t", 1)[0])
        for line in pinned(
            root / "task116-census-249-20261211/handoff/exact-740.tsv", CENSUS
        ).splitlines()
    }
    baseline = root / "bacdive-level-one-source-pilot-20261211"
    control = json.loads(pinned(baseline / "one-original-lookup.json", CONTROL_LOOKUP))
    old = json.loads(pinned(baseline / "field-and-reference.json", CONTROL_OWNER))
    counts, role_counts, census_counts = Counter(), defaultdict(Counter), Counter()
    group_hashes, keys_by_status = {}, defaultdict(set)
    witness = None
    for n, (urn, sha, rid, key) in wanted.items():
        sources = signatures[key]
        if len(sources) != 1:
            state, positions, roles = "ambiguous_or_absent_producer", [], []
        elif len(records[rid]) != 1:
            state, positions, roles = "ambiguous_or_absent_native_record", [], []
        else:
            [(state, positions, roles)] = records[rid]
        counts[state] += 1
        if n in census:
            census_counts[state] += 1
        doi_keys = [x for x in roles if x.startswith("10.")]
        roles = [x for x in roles if not x.startswith("10.")]
        role_counts[state].update(roles)
        keys_by_status[state].update(doi_keys)
        group_hashes.setdefault(state, hashlib.sha256()).update(
            encoded([n, urn, sha, sources, positions, roles, doi_keys])
        )
        if settled_rows is not None and state in SETTLED:
            settled_rows[n] = (urn, sha, rid)
        if n == CONTROL:
            require(
                (urn, sha) == (control["occurrence_id"], control["row_sha256"])
                and state == "unique_source_field"
                and sources
                == [(371828, "fd6cefd4c8c76640de908279ef14e81ce02fd5de41a3c50aeb132a7ceea93bdf")],
                "Old physical or producer control differs",
            )
            old_values = {"/" + "/".join(map(str, p)): v for p, v in old}
            require(
                old_values[positions[0]] == "1"
                and old_values[positions[1]]
                == positions[2][1]
                == old_values[positions[2][0] + "/@id"]
                and roles == ["catalogue_url"],
                "Old native control differs",
            )
            witness = dict(
                ordinal=n,
                occurrence_id=urn,
                row_sha256=sha,
                producer=sources[0],
                positions=positions,
                source_roles=roles,
            )
    settled = SETTLED
    mapped = sum(counts[state] for state in settled)
    doi_keys = set().union(*(keys_by_status[state] for state in settled))
    all_keys = set().union(*keys_by_status.values())
    table = root / "portable-bacdive-doi-731-1100-20261211/literal-doi-holdings.tsv.gz"
    portable = csv.DictReader(
        io.StringIO(gzip.decompress(pinned(table, PORTABLE)).decode()), delimiter="\t"
    )
    prior_keys = {
        r["literal_doi"] for r in portable if r["source_category"] == "mapped_or_case_linked"
    }
    require(len(prior_keys) == 3390, "Previous DOI union differs")
    return dict(
        input_sha256=dict(
            release=EDGES,
            producer=PRODUCER,
            native=RAW_SHA,
            residual=RESIDUAL,
            census=CENSUS,
            template=SHEET,
            portable=PORTABLE,
            mapping_files=GIT_PINS,
        ),
        control=witness,
        original_count=len(wanted),
        status=counts,
        roles=role_counts,
        distinct_settled_doi_keys=len(doi_keys),
        distinct_candidate_doi_keys=len(all_keys),
        settled_doi_overlap_with_prior=len(doi_keys & prior_keys),
        candidate_doi_overlap_with_prior=len(all_keys & prior_keys),
        settled_doi_set_sha256=digest(encoded(sorted(doi_keys))),
        candidate_doi_set_sha256=digest(encoded(sorted(all_keys))),
        membership_sha256={s: h.hexdigest() for s, h in group_hashes.items()},
        census740_by_status=census_counts,
        newly_mapped_in_predecessor_residual=mapped,
        after_mapped=4245968 + mapped,
        after_residual=272818 - mapped,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "repo", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    os.umask(0o077)
    saved = None
    if args.verified_pilot:
        saved = json.loads(pinned(args.verified_pilot, PILOT_SHA))
    report = run(args.root, args.repo, args.pilot)
    if saved:
        require(encoded(report["control"]) == encoded(saved["control"]), "Control differs in full")
    save_once(args.out, encoded(report))
