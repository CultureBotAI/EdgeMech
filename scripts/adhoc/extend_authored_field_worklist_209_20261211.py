"""Join eight retained citation attachments to the #841 field worklist (2026-12-11).

Reads the frozen local census, citation receipts, dated holdings and one JATS identifier header.
Writes private per-case additions and the cumulative field worklist. No acquisition.
"""
import argparse
import csv
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_field_publication_access_by_host_20261210 import compare, validate_holdings
from extend_authored_field_worklist_201_20261211 import (
    BOUND,
    H23,
    INDEX,
    INDEX_DIR,
    identities,
    read_pilot,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

OLD = ("authored-field-worklist-201-20261211/final.json", "9776ef2e3408f81f80289a1360bf92fe4f97a611e8b0e587d7036b26ce391bcf")
CENSUS = ("task92-census-209-20261211/full-209.json", "7aa871ad270b5d4f4b98cbf98bc1687cdd0f2fb63bab7e398f6a73356608c72c")
HALO = "halobacillus-3420714-citation-attachment-20261211"
TASK91 = "task91-six-citation-attachments-20261211"
HALO_MANIFEST = "ad8a16fc2adb1e8d764eba7b667cfc08840de43e7ef93805217e52070db374f3"
SIX_MANIFEST = "3f39819e87a2672fe27a35f18a6441abe0b0813674b39f8d36e6577c4e56c996"
SHAPE = ("gluco-frateurii-6895367-20261211/neutral/shape-field.json",
         "496caa324869c8cb33a29855d4d2e296e3d2f43d0145ca62e12a13d4d5441a94")
LEWIN = ("lewin-field-reference-20261210/full.json", "3b4719871122ceef024750e043de169b5b9620d1350485d0ae4c145fb75138f9")
MESO = ("prego-mesocarp-census-202-20261211/ADDENDUM.json",
        "d4e2efaf937a7fd948e26bd1b93e9d3b27cbd8c58db57bd95e0ab8d3d3dfe041")
PREGO = ("prego-occurrence-citation-lookup-20261211/case-17618346.json",
         "9e1a9274aecb5fd14eb67988a287340059073ab60af78be65208fdbcb20894fd")
JATS = "6a6c3f10c37314d264d67ac57b43c2c1a49a0e819c8a066e628897cb1dda19bb"
PILOT = 3420714
PILOT_SHA = "ca06cec55ad580803c823e3f5a49288581e59f74417a29184df1c3a7636032e4"
NON_BACDIVE = 17618346
ROLES = {"reference_doi", "bibliography_doi", "record_doi"}


def members(folder, manifest, pin):
    hashes = {name: sha for sha, name in (line.split(maxsplit=1) for line in
              checked_file(folder / manifest, pin).decode().splitlines())}
    return {name: checked_file(folder / name, sha) for name, sha in hashes.items()}


def bacdive(row, lookup, fields, field_dois, release, source_pins, other_links=()):
    require(row["primary_knowledge_source"] == "infores:bacdive" and identities(row) == identities(lookup),
            "Citation report and census identities differ")
    records = [rec for strain in lookup["strains"] for rec in strain["records"]]
    mentions = [item for rec in records for item in rec["doi_occurrences"]]
    links = {(r["owner_pointer"], r["ref_pointer"], str(r["reference_id"]))
             for rec in records for r in rec["record_internal_field_reference_links"]}
    links.update(other_links)
    require(all(m["role"] in ROLES for m in mentions), "Unknown raw DOI role")
    bindings = defaultdict(list)
    for f in fields:
        require((f["raw_observation_owner"], f["raw_ref_pointer"], f["reference_id"]) in links,
                "Raw field parent or reference differs")
        found = [m for m in mentions if m["role"] == "reference_doi" and
                 m["reference_pointer"] == f["reference_pointer"] and m["reference_id"] == f["reference_id"]]
        literal = f["typed_field_doi"]
        require({m["normalized_doi"] for m in found} == ({literal} if literal != "." else set()),
                "Field DOI is not on the resolved source item")
        for m in found:
            key = m["identity"]["acquisition_doi"]
            bindings[key].append(dict(ordinal=row["ordinal"], occurrence_id=row["occurrence_id"],
                source_row_sha256=row["row_sha256"], family=f["family"], field=f["field"],
                field_owner=f["raw_observation_owner"], reference_id=f["reference_id"], raw_item=f["reference_pointer"],
                literal=m["raw_doi"], mention_pointer=m["pointer"], identity_basis=m["identity"]["basis"]))
    require(set(bindings) == set(field_dois), "Field key set differs from frozen attachment")
    return {**{k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256")}, "source": "infores:bacdive",
            "field_parents": fields, "field_bindings": dict(bindings), "raw_mentions": mentions,
            "release_publication_dois": release, "source_extent": row["public_evidence"]["source_extent"],
            "receipt_sha256": source_pins}


def halo(root, row):
    files = members(root / HALO, "HANDOFF.sha256", HALO_MANIFEST)
    att = json.loads(files["ATTACHMENT.json"])
    require(identities(att) == identities(row), "Attachment and census differ")
    field, item, doi = att["field_bindings"][0]
    require(len(att["field_bindings"]) == 1, "Pilot field binding count differs")
    ref = att["field_parent_ref_pointer"]
    parent = dict(raw_observation_owner=ref.rsplit("/", 1)[0], raw_ref_pointer=ref,
                  reference_pointer=item, reference_id=str(att["field_parent_reference_id"]),
                  typed_field_doi=doi, field=field, family="shape")
    lookup = json.loads(files["OCCURRENCE.json"])
    source_index = {m["doi"]: m["work_doi"] for m in json.loads(files["DOI-LEVEL-SOURCE-INDEX.json"])["results"]}
    cited = {(m["pointer"], m["normalized_doi"]): m for m in att["source_items"]}
    for strain in lookup["strains"]:
        for record in strain["records"]:
            for mention in record["doi_occurrences"]:
                key = mention["normalized_doi"]
                mention["same_item_pmids"] = cited[mention["pointer"], key]["same_item_pmids"]
                if mention["role"] == "record_doi":
                    identity = dict(basis="record_version", dataset_doi=key)
                elif key in att["dataset_literals"]:
                    identity = dict(basis="registered_dataset", dataset_doi=key)
                else:
                    identity = dict(basis="frozen_source_index", acquisition_doi=source_index[key])
                mention["identity"] = identity
    return bacdive(row, lookup, [parent], [doi], att["release"]["citation_dois"],
                   dict(attachment=digest(files["ATTACHMENT.json"]), occurrence=digest(files["OCCURRENCE.json"]),
                        manifest=HALO_MANIFEST))


def utilization_field(row, source_row, source_reference):
    index = source_reference["record_index"]
    field = f"/{index}/Physiology and metabolism/metabolite utilization/{source_row['raw_field']['field_index']}"
    require(row["raw_observation_owner"] == field and row["raw_ref_pointer"] == f"{field}/@ref",
            "Observation field position differs from the retained raw index")
    return field


def six(root, cohort):
    files = members(root / TASK91, "SHA256SUMS", SIX_MANIFEST)
    fields = defaultdict(list)
    for f in csv.DictReader(files["field-and-release-citations.tsv"].decode().splitlines(), delimiter="\t"):
        n = int(f["ordinal"])
        fields[n].append(dict(f, family="shape" if n == 6895367 else "utilization"))
    require(len(fields) == 6 and fields.keys() == cohort.keys(), "Six-case attachment scope differs")
    shape = json.loads(checked_file(root / SHAPE[0], SHAPE[1]))["inventory_row"]
    require((shape["row_number"], shape["occurrence_id"], shape["row_sha256"]) == identities(cohort[6895367]),
            "Separate shape field original differs")
    shape_links = {(cell["owner_pointer"], ref["ref_pointer"], ref["reference_id"]): cell["field_pointer"]
                   for cell in shape["matching_field_observations"] for ref in cell["reference_links"]}
    lewin = json.loads(checked_file(root / LEWIN[0], LEWIN[1]))
    lewin_rows = {r["ordinal"]: r for r in lewin["rows"]}
    lewin_ref = lewin["strain_reference"]
    cases = {}
    for n, group in fields.items():
        data = files[f"lookups/{n}.json"]
        direct = {f["typed_field_doi"] for f in group} - {"."}
        released = {f["released_publications_doi"] for f in group} - {"."}
        if n == 6895367:
            for f in group:
                f["field"] = shape_links[f["raw_observation_owner"], f["raw_ref_pointer"], f["reference_id"]]
        else:
            lrow = lewin_rows[n]
            require(identities(lrow) == identities(cohort[n]) and len(group) == 1, "Physical field source differs")
            f = group[0]
            ri, r = lewin_ref["reference_index"], lewin_ref["reference"]
            require(f["reference_pointer"] == f"/{lewin_ref['record_index']}/Reference/{ri}"
                    and str(r["@id"]) == f["reference_id"] == str(lrow["raw_field"]["value"]["@ref"])
                    and f["typed_field_doi"] == r["doi/url"], "Source reference differs")
            f["field"] = utilization_field(f, lrow, lewin_ref)
            f["same_item_pmid"] = str(r["pubmed"])
        cases[n] = bacdive(cohort[n], json.loads(data), group, direct, sorted(released),
                           dict(manifest=SIX_MANIFEST, occurrence=digest(data),
                                field_table=digest(files["field-and-release-citations.tsv"]),
                                field_source=SHAPE[1] if n == 6895367 else LEWIN[1]),
                           shape_links if n == 6895367 else ())
    return cases


def prego(root, library, row):
    att = json.loads(checked_file(root / MESO[0], MESO[1]))
    lookup = json.loads(checked_file(root / PREGO[0], PREGO[1]))
    release = lookup["release"]
    require(row["primary_knowledge_source"] == "infores:prego"
            and identities(row) == identities(att["added_original"]) == identities(release),
            "PREGO citation or census identity differs")
    xml = checked_file(library / "objects" / "sha256" / JATS[:2] / JATS, JATS)
    ids = {node.attrib["pub-id-type"]: node.text for node in
           ElementTree.fromstring(xml).findall("./front/article-meta/article-id")}
    citation, = lookup["citations"]
    require(release["standard_publications_cell"] == "" and release["source_pmids"] == [ids["pmid"]]
            and citation["native_pmid"] == ids["pmid"] == att["source_access"]["pmid"]
            and not citation["bacdive_med_dois"] and att["source_access"]["reported_jats_sha256"] == JATS
            and ids["doi"].lower() == "10.1128/genomea.01225-14", "Unbound native publication or article")
    return {**{k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256")}, "source": "infores:prego",
            "native_pmid": ids["pmid"], "article_doi_from_front_matter": ids["doi"], "native_doi": None,
            "field_bindings": {}, "raw_mentions": [], "release_publication_dois": [],
            "source_extent": att["source_access"], "receipt_sha256": dict(occurrence=PREGO[1], attachment=MESO[1], jats=JATS)}


def case_index(old_index, cases):
    previous = [dict(ordinal=r["ordinal"], occurrence_id=r["occurrence_id"], row_sha256=r["row_sha256"],
                     path=f"{INDEX_DIR}/{r['file']}", location="prior_evidence_root", sha256=r["report_sha256"])
                for r in old_index["rows"]]
    added = [dict(ordinal=n, occurrence_id=c["occurrence_id"], row_sha256=c["row_sha256"],
                  path=f"case-{n}.json", location="current_packet", sha256=digest(encoded(c)))
             for n, c in sorted(cases.items())]
    return dict(predecessor_sha256=INDEX, census_sha256=CENSUS[1], rows=previous + added)


def union(old, cases, holdings, old_index, roster, index_sha):
    # Keep the #841 dated source-status evidence in the unmodified predecessor.
    dois = {k: {label: list(v[label]) for label in ("field_bindings", "record_citations")}
            for k, v in old["worklist"]["dois"].items()}
    raw_counts = Counter()
    for n, case in cases.items():
        for key, bindings in case["field_bindings"].items():
            dois.setdefault(key, {"field_bindings": [], "record_citations": []})["field_bindings"].extend(bindings)
        for m in case["raw_mentions"]:
            raw_counts[m["role"]] += 1
            if m["role"] == "record_doi" or "acquisition_doi" not in m["identity"]:
                continue
            identity = m["identity"]
            key = identity["acquisition_doi"]
            dois.setdefault(key, {"field_bindings": [], "record_citations": []})["record_citations"].append(
                dict(identity_basis=identity["basis"], ordinal=n, pointer=m["pointer"], raw_key=m["normalized_doi"],
                     record_route="release", role=m["role"]))
    worklist = dict(dois=dois, case_index_sha256=index_sha)
    availability = compare(worklist, holdings, None)
    require(all(availability["originals"][k] == v for k, v in old["availability"]["originals"].items()),
            "Predecessor holdings or field links changed")
    exact = old["exact_bacdive_field_originals"] + sum(bool(c["field_bindings"]) for c in cases.values())
    return dict(census_sha256=CENSUS[1], field_predecessor_sha256=OLD[1], case_index_predecessor_sha256=INDEX,
                holdings_sha256=BOUND, enrolled_originals=len(roster), exact_bacdive_field_originals=exact,
                exact_bacdive_field_without_qualifying_doi=exact - availability["distinct_originals"],
                without_exact_bacdive_field=len(roster) - exact, worklist=worklist, availability=availability,
                delta_raw_mentions=dict(raw_counts), cumulative_raw_mentions=dict(
                    Counter(old_index["mention_occurrences_by_role"]["combined"]) + raw_counts),
                predecessor_case_receipts=old_index["rows"], added_cases=cases,
                scientific_assessments_added=0, formal_credit_added=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "library", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--full", action="store_true")
    a = parser.parse_args()
    a.out.mkdir(mode=0o700, exist_ok=True)
    pilot_path = a.out / f"case-{PILOT}.json"
    saved = read_pilot(pilot_path, PILOT_SHA) if a.full else None
    census = json.loads(checked_file(a.root / CENSUS[0], CENSUS[1]))
    roster = {r["ordinal"]: r for r in census["rows"] if r["role"] in {"authored", "authored_and_historical"}}
    pilot = halo(a.root, roster[PILOT])
    if not a.full:
        publish(pilot_path, encoded(pilot), allow_identical=True)
        return
    require(saved == pilot, "Persisted control differs before eight-case expansion")
    old = json.loads(checked_file(a.root / OLD[0], OLD[1]))
    old_index = json.loads(checked_file(a.root / INDEX_DIR / "index-201.json", INDEX))
    require(len(roster) == 209 and len(old_index["rows"]) == old["enrolled_originals"] == 201 and
            all(identities(roster[r["ordinal"]]) == identities(r) for r in old_index["rows"]), "Predecessor enrollment differs")
    extra = roster.keys() - {r["ordinal"] for r in old_index["rows"]}
    require(len(extra) == 8 and {PILOT, NON_BACDIVE} <= extra, "Wrong eight-case enrollment")
    cases = six(a.root, {n: roster[n] for n in extra - {PILOT, NON_BACDIVE}})
    cases[PILOT] = pilot
    cases[NON_BACDIVE] = prego(a.root, a.library, roster[NON_BACDIVE])
    holdings = json.loads(checked_file(a.root / H23 / "bound-full.json", BOUND))
    validate_holdings(holdings)
    index = case_index(old_index, cases)
    result = union(old, cases, holdings, old_index, roster, digest(encoded(index)))
    for n, case in cases.items():
        publish(a.out / f"case-{n}.json", encoded(case), allow_identical=True)
    publish(a.out / "index-209.json", encoded(index), allow_identical=True)
    publish(a.out / "full-209.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    os.umask(0o077)
    main()
