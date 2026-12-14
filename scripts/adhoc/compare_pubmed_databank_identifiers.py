"""Compare PubMed data-bank identifiers to the raw records citing each publication.

Inputs are a caller-supplied manifest, BacDive records and retained PubMed/MED metadata.
Outputs are native bibliography positions, accession witnesses and PMID counts. December 2026.
"""

import argparse
import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import ijson

NATIVE_TYPES = {"16S sequences": {"nuccore"}}


def check(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def native_citation_item(record, raw_index, pointer, role, pmid):
    routes = {
        "bibliography": (("External links", "literature"), "Pubmed-ID"),
        "reference": (("Reference",), "pubmed"),
    }
    check(role in routes, "Unknown native citation role")
    route, key = routes[role]
    parts = pointer.split("/")
    prefix = ["", str(raw_index), *route]
    check(parts[: len(prefix)] == prefix, "Citation role differs from native path")
    item = record
    for name in route:
        item = item[name]
    suffix = parts[len(prefix) :]
    if isinstance(item, list):
        check(
            len(suffix) == 1 and re.fullmatch(r"0|[1-9][0-9]*", suffix[0]),
            "Citation array requires one canonical index",
        )
        item = indexed_witness(item, int(suffix[0]))
    else:
        check(not suffix, "Citation path extends beyond singleton")
    check(isinstance(item, dict) and str(item.get(key)) == pmid, "Native PMID mismatch")
    return item


def nodes(group):
    if isinstance(group, list):
        return [(f"/{i}", x) for i, x in enumerate(group)]
    return [("", group)] if group else []


def native_accessions(record, number):
    entries = []
    for field, databases in NATIVE_TYPES.items():
        group = record.get("Sequence information", {}).get(field)
        for suffix, row in nodes(group):
            if row.get("database") in databases and row.get("accession"):
                path = f"/{number}/Sequence information/{field}{suffix}/accession"
                entries.append((str(row["accession"]), path, row.get("@ref")))
    return entries


def crosswalk_rows(lookup, observations_tsv, pmid):
    query = """SELECT n.bacdive_id,n.raw_index,n.pointer,n.native_role,n.pmid,n.data_line,n.doi
        FROM unresolved_source_reports s LEFT JOIN native_positions n
          ON n.data_line=CAST(s.native_data_line AS BIGINT) AND n.bacdive_id=CAST(s.bacdive_id AS BIGINT)
          AND n.pmid=s.pmid AND n.pointer=s.item_pointer AND n.native_role=s.native_role"""
    args = []
    if pmid:
        query += " WHERE s.pmid=?"
        args.append(pmid)
    with duckdb.connect(str(lookup), read_only=True) as db:
        physical = db.execute(query, args).fetchall()
    observations = {}
    with observations_tsv.open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if not pmid or row["pmid"] == pmid:
                k = int(row["native_data_line"])
                check(k not in observations, "Repeated source data line")
                observations[k] = row
    check(len(physical) == len(observations) > 0, "Source population mismatch")
    check({row[5] for row in physical} == observations.keys(), "Source data lines differ")
    check(all(row[5] is not None for row in physical), "Missing native item")
    records = defaultdict(list)
    for record, raw_index, pointer, role, pubmed, line, doi in sorted(physical):
        obs = observations[line]
        check(
            doi is None
            and (record, pointer, role, pubmed)
            == (int(obs["bacdive_id"]), obs["item_pointer"], obs["native_role"], obs["pmid"]),
            "Unresolved native position differs from source observation",
        )
        records[raw_index].append((record, pointer, role, pubmed, line, obs))
    return records


def article_metadata(pmid, obs, base, bundle, cache):
    citations, ids, xml_sources = set(), set(), []
    xml_coordinates = set()
    for witness in json.loads(obs["pubmed_xml_observations"]):
        member = witness["member"]
        if member not in cache:
            raw = (
                bundle.read(member)
                if member.startswith("responses/")
                else retained_member(base, member).read_bytes()
            )
            cache[member] = (
                hashlib.sha256(raw).hexdigest(),
                ET.fromstring(raw).findall("PubmedArticle"),
            )
        sha, articles = cache[member]
        pos = witness["article_index"]
        article = indexed_witness(articles, pos)
        location = (
            ("zip", member)
            if member.startswith("responses/")
            else ("file", retained_member(base, member))
        )
        check((location, pos) not in xml_coordinates, "Repeated XML witness coordinate")
        xml_coordinates.add((location, pos))
        check(
            sha == witness["sha256"] and article.findtext("MedlineCitation/PMID") == pmid,
            "Mismatched primary article",
        )
        coordinate = f"{member}#{pos}@{sha}"
        xml_sources.append(coordinate)
        own = article.findall("PubmedData/ArticleIdList/ArticleId[@IdType='doi']")
        loc = article.findall("MedlineCitation/Article/ELocationID[@EIdType='doi']")
        check(not any(x.text for x in own + loc), "Unexpected own article DOI")
        for i, bank in enumerate(article.findall("MedlineCitation/Article/DataBankList/DataBank")):
            name = bank.findtext("DataBankName")
            check(name, "Unnamed PubMed data bank")
            citations.add(name)
            for j, value in enumerate(bank.findall("AccessionNumberList/AccessionNumber")):
                check(value.text and value.text.strip() == value.text, "Empty or padded accession")
                ids.add((name, value.text, i, j, coordinate))

    med_sources, med_banks = [], set()
    med_coordinates = set()
    for witness in json.loads(obs["med_observations"]):
        member = witness["member"]
        if member not in cache:
            raw = retained_member(base, member).read_bytes()
            cache[member] = hashlib.sha256(raw).hexdigest(), json.loads(raw)["resultList"]["result"]
        sha, results = cache[member]
        pos = witness["result_index"]
        row = indexed_witness(results, pos)
        location = retained_member(base, member)
        check((location, pos) not in med_coordinates, "Repeated MED witness coordinate")
        med_coordinates.add((location, pos))
        check(
            sha == witness["sha256"]
            and row["source"] == "MED"
            and row["pmid"] == row["id"] == pmid
            and not row.get("doi"),
            "Mismatched MED article",
        )
        med_sources.append(f"{member}#{pos}@{sha}")
        names = row.get("dbCrossReferenceList", {}).get("dbName", [])
        check(
            isinstance(names, list) and all(isinstance(x, str) and x for x in names),
            "Invalid MED cross-reference database names",
        )
        med_banks.update(names)
    check(med_sources, "Missing MED work")
    return citations, ids, sorted(xml_sources), sorted(med_sources), sorted(med_banks)


def retained_member(base, member):
    path = (base / member).resolve()
    check(
        not Path(member).is_absolute() and path.is_relative_to(base.resolve()),
        "Witness path is outside the evidence directory",
    )
    return path


def indexed_witness(rows, index):
    check(type(index) is int and 0 <= index < len(rows), "Invalid source array coordinate")
    return rows[index]


def version_parts(value):
    m = re.fullmatch(r"([A-Z]+[0-9]+)(?:\.([0-9]+))?", value)
    return m.groups() if m else (value, None)


def match_ids(accessions, paper_ids):
    matches = []
    for native, pointer, ref in accessions:
        nbase, nversion = version_parts(native)
        for bank, aid, bank_idx, aid_idx, coordinate in sorted(paper_ids):
            if bank != "GENBANK":
                continue
            abase, aversion = version_parts(aid)
            if native == aid:
                status = "exact"
            elif nbase == abase and (nversion is None) != (aversion is None):
                status = "one_version_unspecified"
            else:
                continue
            matches.append((status, pointer, bank_idx, aid_idx, native, aid, ref, coordinate))
    return matches


def write_tsv(path, fields, rows):
    with path.open("x") as f:
        w = csv.DictWriter(f, fields, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def run(base, manifest, pmid, out):
    roles = ("lookup", "observations", "pubmed_archive", "native")
    paths, pins = {}, {}
    for role in roles:
        spec = manifest["files"][role]
        paths[role] = base / spec["path"]
        check(file_hash(paths[role]) == spec["sha256"], f"Unexpected {role} input")
        pins["native_bacdive_json" if role == "native" else spec["path"]] = spec["sha256"]
    requested = crosswalk_rows(paths["lookup"], paths["observations"], pmid)
    works, cache, items, controls = {}, {}, [], []
    with zipfile.ZipFile(paths["pubmed_archive"]) as bundle, paths["native"].open("rb") as stream:
        for index, record in enumerate(ijson.items(stream, "item")):
            if index not in requested:
                continue
            accs = native_accessions(record, index)
            for rid, pointer, role, pid, line, obs in requested.pop(index):
                check(
                    record["General"]["BacDive-ID"] == rid,
                    "Native record mismatch",
                )
                item = native_citation_item(record, index, pointer, role, pid)
                metadata = article_metadata(pid, obs, base, bundle, cache)
                if pid in works:
                    check(works[pid] == metadata, "Conflicting source witnesses for same PMID")
                works[pid] = metadata
                banks, ids, xml_sources, med_sources, med_banks = metadata
                matches = match_ids(accs, ids)
                status = (
                    "exact"
                    if any(m[0] == "exact" for m in matches)
                    else "one_version_unspecified"
                    if matches
                    else "no_shared_accession"
                    if ids
                    else "no_accession_in_checked_xml"
                    if xml_sources
                    else "outside_xml"
                )
                items.append(
                    dict(
                        bacdive_id=rid,
                        raw_index=index,
                        item_pointer=pointer,
                        native_role=role,
                        pmid=pid,
                        native_data_line=line,
                        native_16s_nuccore_accessions=len(accs),
                        xml_accessions=len(set((x[0], x[1]) for x in ids)),
                        xml_data_banks="|".join(sorted(banks)),
                        med_crossref_banks="|".join(med_banks),
                        shared_accessions=len(set((x[4], x[5]) for x in matches)),
                        accession_comparison=status,
                        source_article_doi="",
                        native_item_doi_cell=item.get("DOI", ""),
                        native_item_doi_url_cell=item.get("doi/url", ""),
                        pubmed_own_doi_status="checked_empty" if xml_sources else "outside_xml",
                        med_own_doi_status="checked_empty",
                        pubmed_xml_source="|".join(xml_sources),
                        europe_pmc_source="|".join(med_sources),
                    )
                )
                if matches:
                    for state, path, bi, ai, n, a, ref, coordinate in matches:
                        refs = {
                            str(value)
                            for value in (ref if isinstance(ref, list) else [ref])
                            if value is not None
                        }
                        owner_sources = [
                            {
                                "pointer": f"/{index}/Reference{suffix}",
                                "id": entry.get("@id"),
                                "doi_url": entry.get("doi/url"),
                                "pubmed": entry.get("pubmed"),
                            }
                            for suffix, entry in nodes(record.get("Reference"))
                            if entry.get("@id") is not None and str(entry["@id"]) in refs
                        ]
                        controls.append(
                            dict(
                                pmid=pid,
                                bacdive_id=rid,
                                native_data_line=line,
                                native_pointer=path,
                                native_ref=json.dumps(ref),
                                numbered_owners=json.dumps(owner_sources, sort_keys=True),
                                pubmed_xml_source=coordinate,
                                bank_index=bi,
                                accession_index=ai,
                                native_accession=n,
                                pubmed_accession=a,
                                comparison=state,
                            )
                        )
            if not requested:
                break
    check(not requested, "Not all raw records were read")
    items.sort(key=lambda x: x["native_data_line"])
    if not pmid:
        check(
            len(items) == manifest["expected_positions"]
            and len(works) == manifest["expected_pmids"],
            "Wrong complete population",
        )
    write_tsv(out / "native-positions.tsv", items[0].keys(), items)
    cf = (
        "pmid bacdive_id native_data_line native_pointer native_ref numbered_owners pubmed_xml_source "
        "bank_index accession_index native_accession pubmed_accession comparison"
    ).split()
    write_tsv(out / "matched-accessions.tsv", cf, controls)
    work_rows = []
    for pid, (banks, ids, xmls, meds, med_banks) in sorted(works.items(), key=lambda q: int(q[0])):
        irows = [r for r in items if r["pmid"] == pid]
        work_rows.append(
            dict(
                pmid=pid,
                positions=len(irows),
                citing_records=len({r["bacdive_id"] for r in irows}),
                primary_xml_witnesses=len(xmls),
                xml_data_banks="|".join(sorted(banks)),
                xml_distinct_accessions=len(set((x[0], x[1]) for x in ids)),
                med_crossref_banks="|".join(med_banks),
                exact_positions=sum(r["accession_comparison"] == "exact" for r in irows),
                version_unspecified_positions=sum(
                    r["accession_comparison"] == "one_version_unspecified" for r in irows
                ),
            )
        )
    write_tsv(out / "works.tsv", work_rows[0].keys(), work_rows)
    summary = dict(
        positions=len(items),
        works=len(works),
        records=len({r["bacdive_id"] for r in items}),
        position_status=dict(Counter(x["accession_comparison"] for x in items)),
        work_status={
            k: len({r["pmid"] for r in items if r["accession_comparison"] == k})
            for k in sorted({r["accession_comparison"] for r in items})
        },
        works_with_xml_accessions=sum(bool(r["xml_distinct_accessions"]) for r in work_rows),
        works_with_med_database=sum(bool(r["med_crossref_banks"]) for r in work_rows),
        positions_with_med_database=sum(bool(r["med_crossref_banks"]) for r in items),
        works_med_crossref_without_xml_accession=sum(
            bool(r["med_crossref_banks"]) and not r["xml_distinct_accessions"] for r in work_rows
        ),
        native_inputs=pins,
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--evidence",
        required=True,
        type=Path,
        help="Directory containing retained metadata and manifest-relative input files",
    )
    cli.add_argument(
        "--manifest",
        required=True,
        type=Path,
        help="JSON with expected_positions, expected_pmids and files; roles lookup, observations, "
        "pubmed_archive, native each have path and sha256. Use trusted checksums.",
    )
    cli.add_argument("--pmid", help="Run on one cited PMID; omit for the full manifest population")
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    check(not args.out.exists(), "Output already exists")
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        run(args.evidence, json.loads(args.manifest.read_text()), args.pmid, stage)
        stage.rename(args.out)


if __name__ == "__main__":
    main()
