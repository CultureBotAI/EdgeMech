"""Locate retained MED abstracts for Task197 Madin compendium references, 2026-12-12.

Inputs are the verified context crosswalk, Madin compendium and retained CORE
page inventory. Output private, per-context source coordinates for EdgeMech #321.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import stat
from collections import defaultdict
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once

BASE = "task197-madin-37-work-identities-20261212"
GROUPS = f"{BASE}/eight-case-groups.tsv"
ALIASES = f"{BASE}/article-identity-comparison.tsv"
PAGES = "field-citation-seven-map-reader-index-782-20261212/response-pages.tsv"
PINS = {GROUPS: "0be6b468a2e01ddcb0d3b7f37a39b541399798f6cbd702a3822abdca6ea78859",
        ALIASES: "f3343d1cb220db87fae8a30cb9b9b96445d4f609042d39c83dd75c1bd230baf0",
        PAGES: "daa8004055353ce9e3aacbe0e5f56a5a3f0092eaced38e310bf1e1b7707f9b0d"}
COMPENDIUM = "6100fc11679cd9facae65cad37a2969978bc64c3e57984d896f8147f78db6440"
CONTROL = "4925"
CONTROL_PAGE = "f7acede31adf2cb7b9771db8e276b9ffec5dfc43295bf8ea768646e1a7088060"
CONTROL_ABSTRACT = "e3a63b8cb461843e398628b3a4060ee150ca0d49e25f4718b4fab1051de57c86"
PILOT_SHA = "268d155900d7b75cc6dd3a58c4dd48dae159dcd2f4bc5d37e127ab500d83076e"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, pin):
    data = path.read_bytes()
    if digest(data) != pin:
        raise ValueError(f"Changed input {path}")
    return data


def private_bytes(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or stat.S_IMODE(before.st_mode) != 0o600
                or before.st_uid != os.geteuid()):
            raise ValueError(f"Expected an owned private regular file: {path}")
        data = stream.read()
        after = path.lstat()
        if (not os.path.samestat(before, after) or after.st_mode != before.st_mode
                or after.st_uid != before.st_uid):
            raise ValueError(f"File changed during read: {path}")
        return data


def grouped_references(root, pilot):
    def rows(name):
        data = checked(root / name, PINS[name])
        return csv.DictReader(io.StringIO(data.decode()), delimiter="\t")

    aliases = {(r["madin_reference_id"], r["literal_madin_doi"]): r["identified_doi"] for r in rows(ALIASES)}
    result = []
    for r in rows(GROUPS):
        if r["ref_type"] != "doi" or (pilot and r["ref_id"] != CONTROL):
            continue
        result.append(dict(r, identified_doi=aliases.get((r["ref_id"], r["doi_key"]), r["doi_key"])))
    if len(result) != (1 if pilot else 41):
        raise ValueError("Unexpected DOI-bearing group count")
    return result


def records_by_source(path, groups):
    sources = {(r["habitat_token"], r["data_source"], r["ref_id"]): [] for r in groups}
    reader = csv.DictReader(io.StringIO(checked(path, COMPENDIUM).decode("utf-8-sig"), newline=""))
    for row in reader:
        key = row["isolation_source"], row["data_source"], row["ref_id"]
        if key in sources:
            sources[key].append({"csv_end_line": reader.line_num, "tax_id": row["tax_id"],
                                 "species": row["species"], "organism": row["org_name"]})
    return sources


def source_hits(page, targets, filename, pin):
    if page["request"]["resultType"].casefold() != "core":
        raise ValueError("Expected a retained CORE page")
    for index, item in enumerate(page["resultList"]["result"]):
        doi = (item.get("doi") or "").casefold()
        pmid = item.get("pmid")
        if doi not in targets or item.get("source") != "MED" or not pmid:
            continue
        if pmid != item.get("id") or not pmid.isascii() or not pmid.isdigit() or int(pmid) <= 0:
            raise ValueError("Inconsistent MED identifiers")
        abstract = item.get("abstractText") or ""
        yield doi, dict(page=filename, page_sha256=pin, result_index=index, pmid=pmid,
                        title=item["title"], deposited_doi=item["doi"], abstract_chars=len(abstract),
                        abstract_sha256=digest(abstract.encode()) if abstract.strip() else None)


def archive_hits(root, groups, pilot):
    targets = {r["identified_doi"] for r in groups}
    pages = checked(root / PAGES, PINS[PAGES]).decode().splitlines()
    hits = defaultdict(list)
    for line in pages:
        pin, filename, _ = line.split("\t")
        if pilot and pin != CONTROL_PAGE:
            continue
        page = json.loads(checked(root / filename, pin))
        for doi, hit in source_hits(page, targets, filename, pin):
            hits[doi].append(hit)
    return hits


def measure(root, compendium, pilot):
    groups = grouped_references(root, pilot)
    sources = records_by_source(compendium, groups)
    hits = archive_hits(root, groups, pilot)
    output = []
    for r in groups:
        records = sources[r["habitat_token"], r["data_source"], r["ref_id"]]
        if len(records) != int(r["matching_records"]):
            raise ValueError("Compendium record count differs from the case context")
        matches = hits[r["identified_doi"]]
        pmids = {hit["pmid"] for hit in matches}
        text_pins = {hit["abstract_sha256"] for hit in matches if hit["abstract_sha256"]}
        state = "no_matching_MED_work"
        if len(pmids) > 1 or len(text_pins) > 1:
            state = "conflicting_MED_records"
        elif matches:
            state = "verified_abstract" if text_pins else "metadata_only"
        output.append(dict(r, records=records, med_hits=matches, state=state))
    return output


def positive(row):
    return (row["ordinal"] == "14060284" and row["ref_id"] == CONTROL
            and [r["csv_end_line"] for r in row["records"]] == [28996]
            and row["state"] == "verified_abstract" and any(
                h["pmid"] == "22039006" and h["abstract_sha256"] == CONTROL_ABSTRACT
                and h["page_sha256"] == CONTROL_PAGE for h in row["med_hits"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "compendium", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    pilot = args.phase == "pilot"
    control = None
    if not pilot:
        pilot_bytes = private_bytes(args.out / "pilot.json")
        if digest(pilot_bytes) != PILOT_SHA:
            raise ValueError("Unexpected pilot bytes")
        control, = json.loads(pilot_bytes)
        if not positive(control):
            raise ValueError("Verified single-work control required before full comparison")
    rows = measure(args.root, args.compendium, pilot)
    repeated, = [row for row in rows if row["ref_id"] == CONTROL]
    if not positive(repeated):
        raise ValueError("Primary publication control differs")
    if control is not None:
        # Extra response copies may enter the wider archive search.
        check = dict(repeated, med_hits=[h for h in repeated["med_hits"] if h["page_sha256"] == CONTROL_PAGE])
        if check != control:
            raise ValueError("Control did not reproduce in the population")
    data = encoded(rows)
    target = args.out / (args.phase + ".json")
    save_once(target, data, read_existing=private_bytes)
    if private_bytes(target) != data:
        raise ValueError("Output readback differs")
    print(digest(data))


if __name__ == "__main__":
    main()
