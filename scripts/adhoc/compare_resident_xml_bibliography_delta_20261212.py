"""Screen new local catalogue XML citations using the existing v10 target and coordinate rules.

EdgeMech #321, 2026-12-12. Inputs are the two frozen M1 catalogues, prior XML roster,
canonical records, resident payloads and the retained v10 PubMed target configuration.
Run pilot then full with --root, --library and --out. Outputs contain bibliographic
identifiers, named coordinates, provenance and counts. Matches are candidates only.
"""

import argparse
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_cited_article_coordinates_20261212 import coordinates, norm, targets
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

OLD = (
    "v10-external-work-holdings-20261212/m1/catalog.json",
    "53af7d4edf1d4857b51daed5dd3b7a76d50be9a9fdc42f7c8ecb43dabfea8ccc",
)
NEW = (
    "library-bacdive-availability-0800-20261212/external-469/catalog.json",
    "8bf1be89f9fc569eb951b9daaf6e77ea1188e6a35a32c36e0a9f02afc7ed8c67",
)
ROSTER = (
    "retained-cited-reference-identifiers-20261212/verified-v2/SOURCES.json",
    "2d51b5b2024c55ef23f3f18fb47c3956c97286d7bfc3bb3372118c46f42341a5",
)
CFG = (
    "retained-crossref-cited-article-coordinates-20261212/verified/config.json",
    "f24974547f13123278fa77da30317ec8da900757f2b124af91bd18d159e5ecdc",
)
PMC = (
    "pmc-front-identifiers-64-20261212/verified/full.json",
    "2a854d57405b3fd5fda23eca360945d0b6ec199f43d1d1937457bb332a8bd641",
)
PILOT = "062d69c0185c8d07a59ccaccaf661570d7936adf9e0f45f0e23e221c1567ffdc"
CITATION = {"citation", "element-citation", "mixed-citation", "nlm-citation"}
XLINK = "{http://www.w3.org/1999/xlink}href"


def read_json(root, pin):
    return json.loads(checked_file(root / pin[0], pin[1]))


def delta(root):
    old, new = read_json(root, OLD), read_json(root, NEW)
    require(
        len(old) == 703
        and len(new) == 847
        and all(key in new and encoded(new[key]) == encoded(row) for key, row in old.items()),
        "Catalogue continuity differs",
    )
    prior_objects = {
        r["object_sha256"]
        for r in old.values()
        if r["kind"] == "fulltext" and r["media_type"] == "application/xml"
    }
    prior_objects.update(r["sha256"] for r in read_json(root, ROSTER)["jats"])
    objects, kinds = {}, Counter()
    for key in sorted(new.keys() - old.keys()):
        record = new[key]
        shape = record["kind"], record["media_type"]
        kinds[" / ".join(shape)] += 1
        obj = record["object_sha256"]
        if shape == ("fulltext", "application/xml") and obj not in prior_objects:
            objects.setdefault(obj, {})[key] = record
    return objects, kinds


def local_name(el):
    return el.tag.rsplit("}", 1)[-1]


def text(el):
    return "".join(el.itertext()).strip()


def citation_fields(el):
    ids = {"pmid": set(), "pmcid": set(), "doi": set()}
    titles, triples = set(), set()
    fields = {}
    for node in el:
        tag, value = local_name(node), text(node)
        if tag == "article-title" and value:
            titles.add(norm(value))
        elif tag in {"year", "volume", "fpage"}:
            fields.setdefault(tag, set()).add(value)
        elif tag in {"pub-id", "ext-link", "uri"}:
            kind = (node.get("pub-id-type") or node.get("ext-link-type") or "").casefold()
            if kind == "pubmed":
                kind = "pmid"
            elif kind == "pmc":
                kind = "pmcid"
            if kind in ids:
                ids[kind].add(value)
            for url in {node.get(XLINK, ""), value}:
                if not url.startswith(("https://", "http://")):
                    continue
                parsed = urlsplit(url)
                path = unquote(parsed.path).strip("/")
                if parsed.hostname in {"doi.org", "dx.doi.org"}:
                    ids["doi"].add(path)
                elif parsed.hostname == "pubmed.ncbi.nlm.nih.gov":
                    ids["pmid"].add(path)
                elif parsed.hostname in {
                    "www.ncbi.nlm.nih.gov",
                    "ncbi.nlm.nih.gov",
                } and path.startswith("pubmed/"):
                    ids["pmid"].add(path.removeprefix("pubmed/"))
                elif parsed.hostname == "pmc.ncbi.nlm.nih.gov" and path.startswith("articles/"):
                    ids["pmcid"].add(path.removeprefix("articles/"))
                elif parsed.hostname in {
                    "www.ncbi.nlm.nih.gov",
                    "ncbi.nlm.nih.gov",
                } and path.startswith("pmc/articles/"):
                    ids["pmcid"].add(path.removeprefix("pmc/articles/"))
                elif parsed.hostname == "scholar.google.com" and path == "scholar_lookup":
                    q = parse_qs(parsed.query)
                    titles.update(norm(t) for t in q.get("title", []) if t)
                    keys = ("publication_year", "volume", "pages")
                    if all(len(q.get(k, [])) == 1 for k in keys):
                        triples.add(coordinates(*(q[k][0] for k in keys)))
    keys = ("year", "volume", "fpage")
    if all(len(fields.get(k, ())) == 1 for k in keys):
        triples.add(coordinates(*(next(iter(fields[k])) for k in keys)))
    triples.discard(None)
    return (
        {s for s in ids["pmid"] if re.fullmatch(r"[1-9][0-9]*", s)},
        {s.upper() for s in ids["pmcid"] if re.fullmatch(r"PMC[1-9][0-9]*", s, re.I)},
        {s.lower() for s in ids["doi"] if re.fullmatch(r"10\.[0-9]{4,9}/\S+", s, re.I)},
        titles - {""},
        triples,
    )


def inspect(library, obj, records, target, pmcs):
    blob = checked_file(library / "objects/sha256" / obj[:2] / obj, obj)
    for key, record in records.items():
        canonical = json.loads(checked_file(library / "records" / (key + ".json"), key))
        require(
            encoded(canonical) == encoded(record)
            and obj == record["object_sha256"]
            and type(record["size_bytes"]) is int
            and len(blob) == record["size_bytes"],
            "Canonical record or object size differs",
        )
    document = ET.fromstring(blob)
    counts, matches, control = Counter(), [], None
    for li, listing in enumerate(document.findall(".//{*}ref-list")):
        for ri, ref in enumerate(listing.findall("./{*}ref")):
            for ci, child in enumerate(ref):
                if local_name(child) not in CITATION:
                    continue
                pmids, pmcids, dois, titles, triples = citation_fields(child)
                locator = {"list": li, "ref": ri, "child": ci, "ref_id": ref.get("id")}
                counts["citation_children"] += 1
                for name, present in (
                    ("pmid", pmids),
                    ("pmcid", pmcids),
                    ("doi", dois),
                    ("pmid_and_doi", pmids and dois),
                    ("doi_with_title", dois and titles),
                    ("doi_with_coordinates", dois and triples),
                ):
                    counts[name] += bool(present)
                if (
                    obj == PILOT
                    and locator["ref_id"] == "bib1"
                    and pmids == {"34680156"}
                    and dois == {"10.3390/biom11101524"}
                ):
                    require(control is None, "Nonunique positive reference")
                    control = dict(locator, cited_pmid="34680156", cited_doi="10.3390/biom11101524")
                for uid in sorted(target):
                    native_titles, coords, _, _, positions = target[uid]
                    reasons = [
                        reason
                        for reason, hit in (
                            ("cited_pmid", uid in pmids),
                            ("cited_pmcid", pmcs.get(uid) in pmcids),
                            ("exact_title", dois and native_titles & titles),
                            ("coordinates", dois and coords in triples),
                        )
                        if hit
                    ]
                    if reasons:
                        matches.append(
                            dict(
                                locator,
                                pmid=uid,
                                native_items=positions,
                                reasons=reasons,
                                cited_dois=sorted(dois),
                                cited_pmids=sorted(pmids),
                                cited_pmcids=sorted(pmcids),
                            )
                        )
    return dict(
        object_sha256=obj,
        bytes=len(blob),
        record_sha256=sorted(records),
        xml_root=local_name(document),
        host_selectors=sorted({v for r in records.values() for v in r["identifiers"]}),
        counts=dict(counts),
        control=control,
        matches=matches,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "library", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    objects, kinds = delta(args.root)
    cfg = read_json(args.root, CFG)
    pmc = {uid: row["pmcid"] for uid, row in read_json(args.root, PMC)["results"].items()}
    require(len(pmc) == 64, "Different indexed PMC set")
    pilot_target = targets(args.root, cfg, only_uid="18646406")
    pilot = inspect(args.library, PILOT, objects[PILOT], pilot_target, pmc)
    require(
        pilot["control"] is not None and pilot["counts"]["citation_children"] > 0,
        "Absent positive reference",
    )
    pilot["native_control"] = {"pmid": "18646406", "native_items": pilot_target["18646406"][4]}
    control = encoded(pilot)
    path = args.out / "pilot.json"
    if args.phase == "pilot":
        publish(path, control, allow_identical=True)
        return
    require(path.read_bytes() == control, "Saved pilot differs")
    target = targets(args.root, cfg)
    reports = [
        inspect(args.library, obj, records, target, pmc) for obj, records in sorted(objects.items())
    ]
    counts = sum((Counter(report["counts"]) for report in reports), Counter())
    result = dict(
        old_catalogue_sha256=OLD[1],
        new_catalogue_sha256=NEW[1],
        previous_jats_roster_sha256=ROSTER[1],
        target_config_sha256=CFG[1],
        pmc_front_sha256=PMC[1],
        pilot_sha256=digest(control),
        new_records_by_kind_and_media=dict(kinds),
        target_pmids=len(target),
        native_positions=sum(len(r[4]) for r in target.values()),
        xml_objects=reports,
        counts=dict(counts),
        source_matches=sum(len(r["matches"]) for r in reports),
    )
    publish(args.out / "full.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
