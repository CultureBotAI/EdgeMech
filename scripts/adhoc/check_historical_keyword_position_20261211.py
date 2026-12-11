"""Check one historical release-to-native keyword position using frozen local files, 2026-12-11.

Inputs are a pinned private single-original contract, physical census, catalogue report,
September release/producer, raw source and mapping authorities. Emit only locator,
checksum and source-role metadata. A reconstructed source position is not an execution trace.
"""

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

from check_residual_bacdive_record_versions_20261211 import EDGES, pinned
from count_catalogue_classification_owners_20261211 import (
    GIT_PINS,
    PREFIX,
    PRODUCER,
    REVISION,
    SHEET,
)
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

CONTROL_CONTRACT = "5167f77ea94e7a4e7b6c08e6885ffe2c0e4c93e7a4099fc06f2f6d422e697ac4"


def raw_position(record, idx, aliases):
    """Find matching native scalar positions without emitting their text."""
    def walk(value, path):
        if isinstance(value, dict):
            for key, child in value.items():
                yield from walk(child, [*path, key.replace("~", "~0").replace("/", "~1")])
        elif isinstance(value, list):
            for index, child in enumerate(value):
                yield from walk(child, [*path, str(index)])
        elif isinstance(value, str) and value.strip().casefold() in aliases:
            yield "/".join(path)

    found = list(walk(record, ["", str(idx)]))
    prefix = f"/{idx}/General/keywords/"
    require(len(found) == 1 and found[0].startswith(prefix)
            and re.fullmatch(r"[0-9]+", found[0][len(prefix):]), "Different or competing native scalar position")
    general = record["General"]
    # The gated historical keyword branch uses exact source spelling, with a
    # separate route for normalized spellings. Only accept its direct literal.
    require(isinstance(general["keywords"], list) and general["keywords"][int(found[0][len(prefix):])] in aliases,
            "Keyword needs an unverified transformation")
    ref = general.get("@ref")
    require(type(ref) is int and ref > 0, "Expected one enclosing section reference")
    items = record["Reference"]
    require(isinstance(items, list), "Expected numbered reference array")
    matches = [(i, item) for i, item in enumerate(items) if str(item["@id"]).strip().lstrip("0") == str(ref)]
    require(len(matches) == 1, "Ambiguous numbered reference")
    i, item = matches[0]
    require(type(item["@id"]) is int and item["@id"] == ref
            and isinstance(item.get("doi/url"), str) and item["doi/url"].startswith("https://www.dsmz.de/collection/")
            and not item.get("pubmed"), "Different enclosing catalogue source")
    return {"native_field": found[0], "item_level_reference": None, "section_reference_pointer": f"/{idx}/General/@ref",
            "section_numbered_id": ref, "numbered_item_pointer": f"/{idx}/Reference/{i}",
            "section_locator_role": "catalogue_url", "section_locator_sha256": digest(item["doi/url"].encode()),
            "direct_article_identifiers": []}


def mapped_aliases(repo, target):
    git = {}
    for path, sha in GIT_PINS.items():
        value = subprocess.check_output(["git", "-C", str(repo), "show", REVISION + ":" + path])
        require(digest(value) == sha, "Historical mapping authority differs")
        git[path] = value.decode()
    sheet = list(csv.DictReader(io.StringIO(pinned(repo / "data/raw/metpo_sheet.tsv", SHEET).decode()), delimiter="\t"))
    term, = (r for r in sheet if r["ID"] == target)
    alias = term["bacdive keyword synonym"]
    require(re.fullmatch(r"[a-z]+", alias) and term["label"] == alias, "Expected one unambiguous literal synonym")
    alias_rows = [r for r in sheet if any(s.strip().casefold().rsplit(".", 1)[-1] == alias
                  for s in r["bacdive keyword synonym"].split("|"))]
    require(alias_rows == [term], "Overlapping sheet synonyms")
    override = git["mappings/canonical/metpo_alias_mappings.tsv"]
    require(all(target not in line and alias not in line.casefold() for line in override.splitlines()),
            "Local override requires separate investigation")
    routing = list(csv.DictReader(io.StringIO(git["mappings/bacdive_phenotype_routing.tsv"]), delimiter="\t"))
    routed = {r["metpo_parent_id"] for r in routing}
    require(any(r["ID"] in routed and "General.keywords" in r["bacdive keyword synonym"].split("|") for r in sheet),
            "No routed parent reads the keyword path")
    return {alias}


def physical(repo, ordinal, expected_sha, strain_id):
    producer = repo / "data/transformed/bacdive/edges.tsv"
    with producer.open("rb") as f:
        ph = f.readline().rstrip(b"\r\n").split(b"\t")
    h = hashlib.sha256()
    raw = None
    with (repo / "data/merged/20260929/merged-kg_edges.tsv").open("rb") as f:
        head = f.readline()
        h.update(head)
        cols = head.rstrip(b"\r\n").split(b"\t")
        for n, line in enumerate(f, 1):
            h.update(line)
            if n == ordinal:
                raw = line
    require(h.hexdigest() == EDGES and raw and digest(raw) == expected_sha, "Release or physical row differs")
    fields = dict(zip(cols, raw.rstrip(b"\r\n").split(b"\t"), strict=True))
    strain = str(strain_id).encode()
    require(fields[b"subject"] == PREFIX + strain and fields[b"predicate"] == b"biolink:has_phenotype"
            and fields[b"primary_knowledge_source"] == b"infores:bacdive"
            and fields[b"publications"] == b"https://bacdive.dsmz.de/strain/" + strain,
            "Different release source, locator or predicate")
    signature = b"\t".join(fields[name] for name in ph)
    matches = []
    h = hashlib.sha256()
    with producer.open("rb") as f:
        head = f.readline()
        h.update(head)
        require(head.rstrip(b"\r\n").split(b"\t") == ph, "Producer schema differs")
        for n, line in enumerate(f, 2):
            h.update(line)
            if line.rstrip(b"\r\n") == signature:
                matches.append((n, digest(line)))
    require(h.hexdigest() == PRODUCER and len(matches) == 1, "Different or nonunique admitted producer row")
    return fields[b"object"].decode(), matches[0]


def run(cfg, root, repo):
    n, urn, row_sha = cfg["identity"]
    require(type(n) is int and n > 0, "Expected a physical ordinal")
    triple = f"{n}\t{urn}\t{row_sha}"
    for name, suffix in (("gap", ""), ("census", "\thistorical_only")):
        rows = pinned(root / cfg[name][0], cfg[name][1]).decode().splitlines()
        require(rows.count(triple + suffix) == 1, "Different historical identity")
    lookup = json.loads(pinned(root / cfg["lookup"][0], cfg["lookup"][1]))
    require((lookup["ordinal"], lookup["occurrence_id"], lookup["row_sha256"]) == (n, urn, row_sha)
            and lookup["edge_member_sha256"] == EDGES and lookup["raw_bacdive_sha256"] == RAW_SHA, "Different ordinary lookup")
    strain, = lookup["strains"]
    native, = strain["records"]
    target, (producer_line, producer_sha) = physical(repo, n, row_sha, strain["bacdive_id"])
    aliases = mapped_aliases(repo, target)
    selected = []
    for idx, record in iter_records(repo / "data/raw/bacdive_strains.json"):
        if record["General"]["BacDive-ID"] == strain["bacdive_id"]:
            require(native["record_pointer"] == f"/{idx}", "Different native record")
            selected.append(raw_position(record, idx, aliases))
    require(len(selected) == 1, "Nonunique native record identity")
    return {"identity": cfg["identity"], "physical_release_line": n + 1, "admitted_producer_line": producer_line,
            "admitted_producer_row_sha256": producer_sha, "source": selected[0], "source_sha256": {
                "release": EDGES, "producer": PRODUCER, "raw": RAW_SHA, "sheet": SHEET, "git_members": GIT_PINS},
            "historical_revision": REVISION, "single_historical_writer_invocation_witnessed": False,
            "scientific_reviews_added": 0}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("contract", "root", "repo", "out"):
        cli.add_argument("--" + arg, type=Path, required=True)
    cli.add_argument("--contract-sha256", required=True)
    args = cli.parse_args()
    require(args.contract_sha256 == CONTROL_CONTRACT, "Different historical one-original contract")
    cfg = json.loads(pinned(args.contract, args.contract_sha256))
    save_once(args.out, encoded(run(cfg, args.root, args.repo)))
