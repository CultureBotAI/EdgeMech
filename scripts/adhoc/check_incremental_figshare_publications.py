"""Reconcile newly located Figshare cells to archived publication identities, December 2026.

Inputs are the original TSV deposit, dated row and occurrence crosswalks, the
publisher-equivalence table and frozen LPSN cache. Output is a JSON report of
the disjoint increment. The source DOI remains separate from field ownership.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

PINS = {
    "dataset": "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26",
    "prior": "1562e9f7548ebd89d791cac20f876c84adf0839ab8afd0f444baae77b0ce7169",
    "links": "89e8652abb4f92dc4367da2cb8372751e1adfbaf95852a74920b03f34f9bf92e",
    "aliases": "b64bf385922df95e024985dd61329630fabe21534b5313e41675afc038a1267e",
    "archive": "0b7251fcf178192392502d40edfdef8a07d6f71e8134a1cd9ffc15c6193a3674",
    "examined": "fe20b36fb737348b84e4e6741fda3ca94d2804d33318c80f1f4877302d8f93c5",
}
MED = {
    "compiler-med": "db7df0d3c8d1745c10e1000392fe1286e24ce981395712907bc72a38eda839ae",
    "residual-med": "a9d9a4483f8e90bec23a05e73ecbf9d79639ca9c8d747e4c584b8ec7baa8404f",
    "field-med": "c76698e08d7e30f87e0981237a9bef4ba612c91e048754b290fb3f509b74ea8f",
}
COORD = re.compile(r"\b(\d{4})\s*;\s*\d+(?:\([^)]*\))?\s*:\s*(\d+)(?:\s*[-–]\s*\d+)?\.?\s*$")
DOI = re.compile(r"10\.\d{4,9}/[-A-Za-z0-9._():;/]+", re.I)


def source_rows(path, name):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PINS[name]:
        raise ValueError(f"Unexpected {name} input")
    with io.StringIO(raw.decode("latin-1" if name == "dataset" else "utf-8"), newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def values(raw):
    return [str(v) for v in (raw if isinstance(raw, list) else [raw]) if v]


def token(value):
    return re.sub(r"[=\s]+", "", re.sub("^strain +", "", value.strip(), flags=re.I)).upper()


def spelling_matches(value, valid):
    v = token(value)
    return bool(v and (v in valid or (len(v) > 1 and v.endswith("T") and v[:-1] in valid)))


def reported(cell):
    """Read a complete DOI, optionally decorated with a bibliographic label or URL."""
    s = cell.strip()
    key = re.sub(r"^(?:doi\s*:\s*|https?://(?:dx\.)?doi\.org/)", "", s, flags=re.I)
    if DOI.fullmatch(key) and key.lower().count("10.") == 1 and key[-1] not in ".:;/":
        return key.lower()
    return ""


def load_authorities(path):
    by_name = defaultdict(list)
    by_doi = defaultdict(list)
    by_id = {}
    h = hashlib.sha256()
    for f in sorted(path.glob("*.json")):
        data = f.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        h.update(f"{digest}  {f.name}\n".encode())
        obj = json.loads(data)
        if not isinstance(obj, dict):
            continue
        item = {
            "id": str(obj["id"]), "name": obj.get("full_name") or "",
            "doi": [v.strip().lower() for v in values(obj.get("publication_doi")) if v.strip()],
            "pmid": str(obj.get("publication_pmid") or ""),
            "citation": obj.get("publication_text") or "", "types": values(obj.get("type_strain_names")),
            "sha256": digest, "category": obj.get("category") or "",
        }
        by_id[item["id"]] = item
        if item["category"] in {"species", "subspecies"}:
            by_name[item["name"].strip().casefold()].append(item)
        for doi in item["doi"]:
            by_doi[doi].append(item)
    if h.hexdigest() != PINS["archive"]:
        raise ValueError("Different LPSN archive")
    return by_name, by_doi, by_id


def compare(row, by_name, by_doi, by_id, aliases, linked):
    name = (row["Genus name"].strip() + " " + row["species name"].strip()).strip()
    row_types = [s for s in re.split(r"[|;]", row["culture collection codes"]) if s.strip()]
    cell = row["article doi"]
    key = reported(cell)
    pool = {obj["id"]: obj for obj in by_name.get(name.casefold(), [])}
    for link in linked:
        for oid in link["lpsn_witnesses"].split("|"):
            if oid:
                pool[oid] = by_id[oid]
    for obj in by_doi.get(key, []):
        if obj["category"] in {"species", "subspecies"}:
            pool[obj["id"]] = obj
    candidates = []
    for obj in pool.values():
        valid = {token(s) for s in obj["types"] if token(s)}
        des = spelling_matches(row["strain name"], valid)
        deposits = [s for s in row_types if spelling_matches(s, valid)]
        coords = COORD.search(obj["citation"])
        year = bool(coords and coords[1] == row["IJSEM year"].strip())
        page = bool(coords and coords[2] == row["article first page"].strip())
        named = obj["name"].strip().casefold() == name.casefold()
        exact = named and (des or deposits) and year and page
        # A fallback may corroborate only the article DOI already present in the cell.
        # This prevents incomplete type or page evidence from assigning a different work.
        fallback = key in obj["doi"] and des and deposits and (named or (year and page))
        if obj["doi"] and (exact or fallback):
            candidates.append(dict(authority_id=obj["id"], doi=obj["doi"], pmid=obj["pmid"],
                                   exact=bool(exact), same_name=named, same_designation=des,
                                   shared_deposits=deposits, year_matches=year, first_page_matches=page))
    exact = [x for x in candidates if x["exact"]]
    accepted = exact or candidates
    keys = sorted({v for r in accepted for v in r["doi"]})
    source_records = by_doi.get(key, [])
    if not keys:
        result = "insufficient_type_publication_evidence"
    elif len(keys) != 1:
        result = "multiple_type_publication_dois"
    elif key == keys[0]:
        result = "same_doi_strict" if exact else "same_doi_types_with_discrepant_metadata"
    elif aliases.get(key, key) == aliases.get(keys[0], keys[0]):
        result = "verified_publisher_equivalence"
    elif not key:
        result = "identified_type_publication_unparsed_source_cell"
    elif source_records:
        result = "distinct_archived_publication_keys"
    else:
        result = "identified_type_publication_source_key_unverified"
    return dict(species=name, designation=row["strain name"], collection=row["culture collection codes"],
                year=row["IJSEM year"], first_page=row["article first page"], raw_cell=cell,
                reported_doi=key, reported_authorities=sorted({x["id"] for x in source_records}),
                type_publication_dois=keys, qualification="strict" if exact else "supplemental" if candidates else "",
                result=result, witnesses=sorted(candidates, key=lambda x: x["authority_id"]))


def own_med_records(args, keys):
    """Keep only own-article identifiers in the three authenticated MED response collections."""
    records = defaultdict(list)
    for label, expected in MED.items():
        directory = getattr(args, label.replace("-", "_"))
        manifest = hashlib.sha256()
        for path in sorted(directory.glob("*.json")):
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            manifest.update(f"{digest}  {path.name}\n".encode())
            for i, member in enumerate(json.loads(raw).get("resultList", {}).get("result", [])):
                doi = (member.get("doi") or "").lower()
                if doi in keys and member.get("source") == "MED":
                    records[doi].append({
                        "doi": doi, "pmid": member["id"], "title": member["title"],
                        "year": member.get("pubYear"), "pages": member.get("pageInfo"),
                        "collection": label, "response": path.name, "sha256": digest,
                        "result_index": i,
                    })
        if manifest.hexdigest() != expected:
            raise ValueError(f"Different {label} source collection")
    return records


def exact_med(records, doi, pmid, name):
    matches = [m for m in records[doi] if m["pmid"] == pmid and name.casefold() in m["title"].casefold()]
    if not matches:
        raise ValueError("Expected indexed DOI, PMID and taxon title were not found together")
    return matches[0]


def source_relationship(row, type_doi, raw_med):
    key = row["reported_doi"]
    if key == type_doi:
        return "same_reported_doi"
    if row["result"] == "verified_publisher_equivalence":
        return "publisher_equivalent_doi"
    if key:
        return "different_article_requires_review" if raw_med else "different_literal_no_own_doi_in_three_med_collections"
    # An intact token may have non-DOI material before or after it in the source cell.
    if type_doi in [s.lower() for s in DOI.findall(row["raw_cell"])]:
        return "same_doi_token_in_decorated_cell"
    if row["raw_cell"].strip().lower() in {"na", "", "doi"}:
        return "no_article_identifier_in_cell"
    return "unparsed_spelling_without_exact_doi_token"


def adjudicate(number, row, witness, authorities, med):
    keys = row["type_publication_dois"]
    selected = []
    if witness:
        if row["result"] != "insufficient_type_publication_evidence":
            raise ValueError("Manual exception is outside the predeclared scope")
        obj = authorities[witness["authority_id"]]
        if obj["pmid"] != witness["type_pmid"] or len(obj["doi"]) != 1:
            raise ValueError("The archived species publication has a different PMID or DOI")
        name = obj["name"]
        genus = name.split()[0]
        if row["species"].casefold() not in {name.casefold(), (genus + " " + name).casefold()}:
            raise ValueError("Taxon name differs after checking the duplicated genus")
        types = {token(v) for v in obj["types"]}
        deposits = re.split(r"[|;]", row["collection"])
        if not spelling_matches(row["designation"], types) or not all(spelling_matches(d, types) for d in deposits):
            raise ValueError("Designated strain or collection identifiers differ")
        keys = obj["doi"]
        selected.append(exact_med(med, keys[0], witness["type_pmid"], name))
        if witness["reported_pmid"]:
            other = exact_med(med, row["reported_doi"], witness["reported_pmid"], name)
            if (other["year"], other["pages"].split("-")[0]) != (row["year"], row["first_page"]):
                raise ValueError("Reported paper and dataset coordinates differ")
            selected.append(other)
    if len(keys) != 1:
        raise ValueError(f"Expected one evidenced type publication at row {number}")
    relationship = source_relationship(row, keys[0], med.get(row["reported_doi"], []))
    if witness and witness["reported_pmid"]:
        if relationship != "different_article_requires_review":
            raise ValueError("Distinct bibliographic roles do not match the two verified works")
        relationship = witness["publication_role"]
    if relationship == "different_article_requires_review":
        raise ValueError(f"Unexamined independently indexed second article at row {number}")
    return dict(type_publication_doi=keys[0], relationship=relationship,
                examined_authority=witness["authority_id"] if witness else "", examined_med=selected)


def publication_fields(preliminary, examined):
    """Shared final and preliminary publication fields for dataset and physical rows."""
    final_doi = examined["type_publication_doi"]
    return dict(
        result=examined["relationship"],
        type_publication_dois=[final_doi],
        qualification="examined_type_and_med" if examined["examined_authority"] else preliminary["qualification"],
        preliminary_result=preliminary["result"],
        preliminary_type_publication_dois=preliminary["type_publication_dois"],
        preliminary_qualification=preliminary["qualification"],
    )


def run(args):
    raw = source_rows(args.dataset, "dataset")
    prior = {int(row["dataset_row"]) for row in source_rows(args.prior, "prior")}
    links = source_rows(args.links, "links")
    aliases = {row["standard_work"]: row["publication_work"] for row in source_rows(args.aliases, "aliases")}
    groups = defaultdict(list)
    for row in links:
        if row["dataset_row"] and (n := int(row["dataset_row"])) not in prior:
            if row["secondary_article_cell"] != raw[n - 1]["article doi"]:
                raise ValueError("Physical original and source DOI cell disagree")
            groups[n].append(row)
    if (len(raw), len(prior), len(groups), sum(map(len, groups.values()))) != (5128, 1449, 1332, 3721):
        raise ValueError("Predecessor complement does not reconcile")
    if args.row is not None:
        if args.row not in groups:
            raise ValueError("Pilot outside the incremental row set")
        groups = {args.row: groups[args.row]}
    by_name, by_doi, by_id = load_authorities(args.archive)
    examined = {int(r["dataset_row"]): r for r in source_rows(args.examined, "examined")}
    wanted = {reported(raw[n - 1]["article doi"]) for n in groups} - {""}
    for n in groups.keys() & examined.keys():
        wanted.update(by_id[examined[n]["authority_id"]]["doi"])
    med = own_med_records(args, wanted)
    return assemble_report(raw, groups, len(prior), by_name, by_doi, by_id, aliases, examined, med)


def assemble_report(raw, groups, prior_count, by_name, by_doi, by_id, aliases, examined, med):
    rows = []
    originals = []
    used = set()
    for n, members in sorted(groups.items()):
        row = compare(raw[n - 1], by_name, by_doi, by_id, aliases, members)
        observation = adjudicate(n, row, examined.get(n), by_id, med)
        roles = publication_fields(row, observation)
        row.update(roles)
        row.update(observation)
        used.update(row["reported_authorities"])
        used.update(item["authority_id"] for item in row["witnesses"])
        if row["examined_authority"]:
            used.add(row["examined_authority"])
        rows.append(dict(dataset_row=n, physical_originals=len(members), **row))
        for m in members:
            originals.append({k: m[k] for k in (
                "ordinal", "occurrence_id", "row_sha256", "family", "raw_index", "bacdive_id",
                "dataset_row", "field_pointers", "compiler_reference_items", "field_comparison",
                "secondary_article_cell",
            )} | roles | {"reported_doi": row["reported_doi"], "publication_result": row["result"],
                         "type_publication_doi": row["type_publication_doi"], "relationship": row["relationship"]})
    return dict(inputs=PINS | MED, previous_rows=prior_count, previous_row_matches=0,
                datasets=rows, originals=sorted(originals, key=lambda x: int(x["ordinal"])),
                authorities={k: by_id[k] for k in sorted(used)},
                preliminary_dataset_counts=dict(sorted(Counter(x["preliminary_result"] for x in rows).items())),
                preliminary_physical_counts=dict(sorted(Counter(x["preliminary_result"] for x in originals).items())),
                dataset_counts=dict(sorted(Counter(x["result"] for x in rows).items())),
                physical_counts=dict(sorted(Counter(x["publication_result"] for x in originals).items())))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "prior", "links", "archive", "aliases", "examined", *MED, "out"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--row", type=int)
    args = p.parse_args()
    result = run(args)
    with tempfile.NamedTemporaryFile("w", dir=args.out.parent) as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, args.out)


if __name__ == "__main__":
    main()
