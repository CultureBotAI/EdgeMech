"""Compare native PMID-only bibliography items with IDs on single XML references, 2026-12-12.

Input: a pinned export, exclusion inventory and finite selected XML roster. Output: metadata only.
The saved one-reference pilot must reproduce before the full comparison.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(root, pin):
    path = (root / pin["path"]).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("input outside designated root")
    data = path.read_bytes()
    if digest(data) != pin["sha256"]:
        raise ValueError("input digest differs")
    return data


def encode(obj):
    return (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode()


def tag(element):
    return element.tag.rsplit("}", 1)[-1]


def identity(nodes, attribute, kind):
    return sorted({(n.text or "").strip() for n in nodes if n.get(attribute) == kind})


def jats(data):
    tree = ET.fromstring(data)
    articles = [el for el in tree.iter() if tag(el) in ("article", "sub-article")]
    if not articles:
        raise ValueError("expected JATS article")
    parents = {child: parent for parent in tree.iter() for child in parent}
    lists = defaultdict(list)
    for ref_list in tree.iterfind(".//{*}ref-list"):
        ancestor = parents.get(ref_list)
        while ancestor is not None and tag(ancestor) not in ("article", "sub-article"):
            ancestor = parents.get(ancestor)
        if ancestor is not None:
            lists[ancestor].append(ref_list)
    for i, article in enumerate(articles):
        article_ids = article.findall("./{*}front/{*}article-meta/{*}article-id")
        owner = identity(article_ids, "pub-id-type", "pmid")
        for j, ref_list in enumerate(lists[article]):
            for k, ref in enumerate(ref_list.findall("./{*}ref")):
                for c, cit in enumerate(ref):
                    if tag(cit) not in ("element-citation", "mixed-citation", "nlm-citation", "citation"):
                        continue
                    ids = cit.findall("./{*}pub-id")
                    yield {
                        "citation_container": tag(cit),
                        "host_pmids": owner, "ref_id": ref.get("id"), "locator": [i, j, k, c],
                        "pmids": identity(ids, "pub-id-type", "pmid"),
                        "dois": identity(ids, "pub-id-type", "doi"),
                        "citation_doi_strings": standalone_dois(" ".join(cit.itertext())),
                    }


def standalone_dois(text):
    # Text strings are reported as literal leads only; punctuation and spelling are preserved.
    return sorted(set(re.findall(r"\b10\.[0-9]{4,9}/[^\s<>]+", text, flags=re.IGNORECASE)))


def pubmed(data):
    collection = ET.fromstring(data)
    if collection.tag != "PubmedArticleSet":
        raise ValueError("expected PubMed article set")
    for i, article in enumerate(collection.findall("PubmedArticle")):
        owner = article.findtext("MedlineCitation/PMID")
        for j, group in enumerate(article.findall("./PubmedData//ReferenceList")):
            for k, ref in enumerate(group.findall("Reference")):
                ids = ref.findall("./ArticleIdList/ArticleId")
                yield {
                    "citation_container": ref.tag,
                    "host_pmids": [owner], "locator": [i, j, k], "ref_id": None,
                    "pmids": identity(ids, "IdType", "pubmed"), "dois": identity(ids, "IdType", "doi"),
                    "citation_doi_strings": standalone_dois(ref.findtext("Citation") or ""),
                }


def population(raw, exclusions):
    rows = csv.DictReader(io.StringIO(gzip.decompress(raw).decode()), delimiter="\t")
    columns = [f"v{n}_confirmed_doi" for n in range(4, 11)]
    targets = defaultdict(list)
    known = set()
    excluded = {r["pmid"] for r in exclusions["inventory"]}
    if len(excluded) != len(exclusions["inventory"]) or len(excluded) != 43:
        raise ValueError("unexpected exclusion population")
    for r in rows:
        ptr = r["item_pointer"]
        if ptr in known or not ptr.startswith(r["record_pointer"] + "/"):
            raise ValueError("invalid native item identity")
        known.add(ptr)
        if not any(r[col] for col in columns):
            if r["native_role"] != "bibliography" or not r["pmid"].isdigit():
                raise ValueError("unexpected unresolved item")
            targets[r["pmid"]].append(ptr)
    if len(known) != 1321 or sum(map(len, targets.values())) != 1223 or not excluded <= targets.keys():
        raise ValueError("unresolved scope differs")
    return targets, {key: value for key, value in targets.items() if key not in excluded}


def pilot(root, spec):
    ctl = spec["control"]
    raw = checked(root, spec["jats"][ctl["source_index"]])
    selected = [r for r in jats(raw) if r["locator"] == ctl["locator"]]
    if len(selected) != 1:
        raise ValueError("pilot reference absent or ambiguous")
    record = selected[0]
    if (record["pmids"] != [ctl["pmid"]] or record["dois"] != [ctl["doi"]]
            or record["ref_id"] != ctl["ref_id"] or record["host_pmids"] != [ctl["host_pmid"]]
            or ctl["host_pmid"] == ctl["pmid"]):
        raise ValueError("cited reference control differs")
    return {"source_sha256": digest(raw), **record}


def full(root, spec):
    population_all, targets = population(
        checked(root, spec["v10"]), json.loads(checked(root, spec["exclusions"]))
    )
    stats = []
    hits = []
    reached = set()

    def compare(source, name, data, reader):
        n = Counter()
        for r in reader(data):
            n["examined_citation_containers"] += 1
            if r["pmids"]:
                n["with_typed_pmid"] += 1
            if r["pmids"] and r["dois"]:
                n["with_typed_pmid_and_doi"] += 1
            matching = sorted(set(r["pmids"]) & targets.keys())
            if matching:
                reached.update(matching)
                n["matching_pmid_containers"] += 1
                hits.append({"source": source, "member": name, "sha256": digest(data), **r,
                             "unresolved_native_items": {p: targets[p] for p in matching}})
        stats.append({"source": source, "member": name, "sha256": digest(data), **n})

    for entry in spec["jats"]:
        compare(entry["path"], None, checked(root, entry), jats)
    archive = spec["pubmed"]
    with zipfile.ZipFile(io.BytesIO(checked(root, archive))) as z:
        manifest = json.loads(z.read("manifest.json"))["responses"]
        names = [f"responses/page-{i:02}.xml" for i in range(len(manifest))]
        if sorted(z.namelist()) != sorted([*names, "manifest.json"]):
            raise ValueError("unexpected PubMed archive members")
        for name, pin in zip(names, manifest, strict=True):
            data = z.read(name)
            if digest(data) != pin["sha256"] or len(data) != pin["bytes"]:
                raise ValueError("PubMed member differs")
            compare(archive["path"], name, data, pubmed)
    return {"unresolved_pmids": len(population_all), "unresolved_items": sum(map(len, population_all.values())),
            "eligible_pmids": len(targets), "eligible_items": sum(map(len, targets.values())),
            "matching_pmids": len(reached), "matching_items": sum(len(targets[p]) for p in reached),
            "sources": stats, "matches": hits}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["pilot", "full"])
    for arg in ("root", "spec", "out", "pilot"):
        p.add_argument("--" + arg, type=Path, required=arg != "pilot")
    p.add_argument("--spec-sha", required=True)
    args = p.parse_args()
    raw = args.spec.read_bytes()
    if digest(raw) != args.spec_sha:
        p.error("source specification differs")
    spec = json.loads(raw)
    control = {"spec_sha256": digest(raw), "control": pilot(args.root, spec)}
    if args.phase == "full":
        if args.pilot is None or args.pilot.read_bytes() != encode(control):
            p.error("persisted real pilot differs")
        output = {"spec_sha256": digest(raw), "pilot_sha256": digest(encode(control)),
                  **full(args.root, spec)}
    else:
        output = control
    data = encode(output)
    if args.out.exists():
        if args.out.read_bytes() != data:
            p.error("existing output differs")
    else:
        with args.out.open("xb") as f:
            f.write(data)


if __name__ == "__main__":
    main()
