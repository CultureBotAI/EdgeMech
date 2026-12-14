"""Compare retained JATS references with unresolved BacDive bibliography positions.

EdgeMech citation coverage, 2026-12-14. Inputs are a stock catalogue snapshot,
its local store, a native-position TSV, and retained PubMed coordinate/PMC JSON.
The JSON output records source pins, reference locations and candidate identities.
"""

import argparse
import csv
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_cited_article_coordinates_20261212 import coordinates, norm
from compare_resident_xml_bibliography_delta_20261212 import (
    CITATION,
    XLINK,
    citation_fields,
    local_name,
    text,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require


def citation_observations(child):
    """Keep each deposited Scholar link distinct from the structured citation."""
    structured = ET.Element("citation")
    bare = {"pmid": set(), "pmcid": set(), "doi": set()}
    for index, node in enumerate(child):
        href = node.get(XLINK, "").strip()
        label = text(node)
        query_strings = set()
        link_type = (node.get("ext-link-type") or "").lower()
        if local_name(node) in {"ext-link", "uri"}:
            for url in {href, label}:
                if not url.startswith(("http://", "https://")):
                    if link_type == "google-scholar" and "=" in url:
                        query_strings.add(url)
                    continue
                parsed = urlsplit(url)
                if (
                    parsed.hostname == "scholar.google.com"
                    and parsed.path.rstrip("/") == "/scholar_lookup"
                ):
                    query_strings.add(parsed.query)
        for part, query_string in enumerate(sorted(query_strings)):
            query = parse_qs(query_string)
            pmids = {v for v in query.get("pmid", []) if re.fullmatch(r"[1-9]\d*", v)}
            pmcs = {
                v.upper() for v in query.get("pmcid", []) if re.fullmatch(r"PMC[1-9]\d*", v, re.I)
            }
            dois = {
                v.lower() for v in query.get("doi", []) if re.fullmatch(r"10\.\d{4,9}/\S+", v, re.I)
            }
            fields = [query.get(k, []) for k in ("publication_year", "volume", "pages")]
            triple = (
                coordinates(*(f[0] for f in fields)) if all(len(f) == 1 for f in fields) else None
            )
            yield (
                f"link-{index}-{part}",
                (
                    pmids,
                    pmcs,
                    dois,
                    {norm(v) for v in query.get("title", [])} - {""},
                    {triple} if triple else set(),
                ),
            )
        if not query_strings:
            structured.append(node)
            if link_type in {"pmid", "pubmed"} and re.fullmatch(r"[1-9]\d*", href):
                bare["pmid"].add(href)
            elif link_type in {"pmc", "pmcid"} and re.fullmatch(r"PMC[1-9]\d*", href, re.I):
                bare["pmcid"].add(href.upper())
            elif link_type == "doi" and re.fullmatch(r"10\.\d{4,9}/\S+", href, re.I):
                bare["doi"].add(href.lower())
    pmids, pmcs, dois, titles, triples = citation_fields(structured)
    yield (
        "structured",
        (pmids | bare["pmid"], pmcs | bare["pmcid"], dois | bare["doi"], titles, triples),
    )


def target_indexes(rows, bibliography, pmc, only_pmid):
    positions = defaultdict(list)
    seen = set()
    for row in rows:
        uid = row["pmid"]
        if only_pmid is not None and only_pmid != uid:
            continue
        line, pointer = int(row["native_data_line"]), row["item_pointer"]
        require(line not in seen, "Duplicate physical native position")
        seen.add(line)
        positions[uid].append([line, pointer])
    require(positions, "Empty target population")
    indexes = {key: defaultdict(set) for key in ("pmid", "pmcid", "title", "coordinates")}
    for uid, pointers in positions.items():
        source = bibliography[uid]
        require(
            {p for _, p in pointers} <= set(source["items"]), "Different native item identities"
        )
        indexes["pmid"][uid].add(uid)
        if uid in pmc:
            indexes["pmcid"][pmc[uid]["pmcid"]].add(uid)
        fields = source["pubmed"]
        for key in ("title", "vernaculartitle"):
            title = norm(fields.get(key))
            if title:
                indexes["title"][title].add(uid)
        triple = coordinates((fields.get("pubdate") or "")[:4], fields["volume"], fields["pages"])
        if triple:
            indexes["coordinates"][triple].add(uid)
    return positions, indexes


def inspect_xml(raw, indexes, control_pmid):
    counts, matches, controls = Counter(), [], []
    for li, listing in enumerate(ET.fromstring(raw).iterfind(".//{*}ref-list")):
        for ri, ref in enumerate(listing.findall("./{*}ref")):
            counts["references"] += 1
            citations = [
                node
                for child in ref
                for node in (
                    list(child) if local_name(child) == "citation-alternatives" else [child]
                )
            ]
            for ci, child in enumerate(citations):
                if local_name(child) not in CITATION:
                    continue
                counts["citation_elements"] += 1
                for kind, fields in citation_observations(child):
                    pmids, pmcs, dois, titles, triples = fields
                    counts["structured" if kind == "structured" else "query_links"] += 1
                    counts["observations_with_doi"] += bool(dois)
                    reasons = defaultdict(set)
                    for name, values in (
                        ("pmid", pmids),
                        ("pmcid", pmcs),
                        ("title", titles),
                        ("coordinates", triples),
                    ):
                        for value in values:
                            for uid in indexes[name].get(value, ()):
                                reasons[uid].add(name)
                    control = control_pmid in pmids
                    if reasons or control:
                        observation = dict(
                            ref_list=li,
                            ref=ri,
                            element=ci,
                            ref_id=ref.get("id"),
                            source=kind,
                            pmids=sorted(pmids),
                            pmcids=sorted(pmcs),
                            dois=sorted(dois),
                            titles=sorted(titles),
                            coordinates=sorted(triples),
                        )
                        if control:
                            controls.append(observation)
                        matches.extend(
                            dict(observation, target=uid, matched=sorted(why))
                            for uid, why in sorted(reasons.items())
                        )
    return dict(counts=counts, matches=matches, positive_control=controls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("catalogue", "library", "positions", "coordinates", "pmc", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--object", help="Examine just this catalogued XML payload")
    parser.add_argument("--pmid", help="Examine just this native target")
    parser.add_argument(
        "--control-pmid", help="Also return any cited observations with this exact PMID"
    )
    args = parser.parse_args()
    inputs = {
        name: getattr(args, name).read_bytes()
        for name in ("catalogue", "positions", "coordinates", "pmc")
    }
    positions, indexes = target_indexes(
        csv.DictReader(io.StringIO(inputs["positions"].decode()), delimiter="\t"),
        json.loads(inputs["coordinates"])["by_pmid"],
        json.loads(inputs["pmc"])["results"],
        args.pmid,
    )
    objects = defaultdict(list)
    sizes = {}
    catalogue = json.loads(inputs["catalogue"])
    for key, record in catalogue.items():
        if record["kind"] != "fulltext" or record["media_type"].split(";")[
            0
        ].strip().lower() not in {
            "application/xml",
            "text/xml",
            "application/jats+xml",
        }:
            continue
        obj = record["object_sha256"]
        if args.object and obj != args.object:
            continue
        require(
            all(re.fullmatch(r"[0-9a-f]{64}", h) for h in (key, obj)), "Malformed catalogue key"
        )
        canonical = json.loads(checked_file(args.library / "records" / (key + ".json"), key))
        require(encoded(canonical) == encoded(record), "Catalogue differs from canonical bytes")
        objects[obj].append(key)
        size = record["size_bytes"]
        require(
            type(size) is int and sizes.setdefault(obj, size) == size, "Inconsistent object size"
        )
    require(objects, "No matching XML objects")
    hosts = []
    for obj, keys in sorted(objects.items()):
        raw = checked_file(args.library / "objects/sha256" / obj[:2] / obj, obj)
        require(len(raw) == sizes[obj], "XML size differs from canonical record")
        hosts.append(
            dict(
                object_sha256=obj,
                canonical=sorted(keys),
                size=len(raw),
                **inspect_xml(raw, indexes, args.control_pmid),
            )
        )
    output = dict(
        inputs={k: digest(v) for k, v in inputs.items()},
        catalogue_records=len(catalogue),
        target_pmids=len(positions),
        target_positions=sum(map(len, positions.values())),
        target_pointers={
            uid: positions[uid]
            for uid in sorted({m["target"] for h in hosts for m in h["matches"]})
        },
        hosts=hosts,
        control_pmid=args.control_pmid,
        selected_object=args.object,
        selected_pmid=args.pmid,
    )
    publish(args.output, encoded(output), allow_identical=True)


if __name__ == "__main__":
    main()
