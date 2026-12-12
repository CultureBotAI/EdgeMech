"""Check primary PubMed XML access for a finite bibliography complement, 2026-12-12 (#321).

Read hash-pinned local source manifests, an earlier XML catalogue inventory, native positions,
and ESummary metadata. Persist one real work before the full comparison. No acquisition.
"""
import argparse
import csv
import gzip
import io
import json
import tarfile
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from check_pubmed_primary_identifiers_20261211 import encoded, project, save
from plan_residual_pubmed_xml_20261211 import checked, digest, records


def source(root, rel, sha):
    path = (root / rel).resolve()
    path.relative_to(root.resolve())
    return checked(path, sha)


def members(name, data):
    if name.lower().endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for member in archive.infolist():
                if member.filename.lower().endswith((".xml", ".xml.gz", ".response")) and not member.is_dir():
                    yield member.filename, archive.read(member)
    elif name.lower().endswith((".tar.gz", ".tgz")):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for member in archive:
                if member.isfile():
                    yield member.name, archive.extractfile(member).read()
    else:
        yield "", data


def primary_records(raw):
    """Recognize PubMed article documents and inspect only their own identifier fields."""
    if b"PubmedArticle" not in raw[:8192]:
        return None
    node = ET.fromstring(raw)
    if node.tag.rsplit("}", 1)[-1] in {"PubmedArticle", "PubmedArticleSet"} and "}" in node.tag:
        raise ValueError("Unsupported primary PubMed XML namespace")
    if node.tag == "PubmedArticle":
        wrapper = ET.Element("PubmedArticleSet")
        wrapper.append(node)
        raw = ET.tostring(wrapper)
    elif node.tag != "PubmedArticleSet":
        return None
    return project(raw, records(raw).keys())


def inspect(root, public_root, cfg, targets):
    archived_pages = json.loads(source(root, *cfg["existing_batch"]))["pages"]
    excluded = {p["sha256"] for p in archived_pages}
    counts = Counter()
    found, witnessed = defaultdict(list), []
    for name, location in (("work_files", root), ("public_files", public_root)):
        listing = source(root, *cfg[name]).decode().splitlines()
        for line in listing:
            sha, path = line.split("  ", 1)
            blob = source(location, path, sha)
            counts[name] += 1
            for member, raw in members(path, blob):
                counts["classified_units"] += 1
                if (member or path).lower().endswith(".gz") and not (member or path).lower().endswith(".tar.gz"):
                    raw = gzip.decompress(raw)
                pin = digest(raw)
                if pin in excluded:
                    counts["existing_batch_copies"] += 1
                    continue
                result = primary_records(raw)
                if result is None:
                    continue
                loc = dict(root=name, file=path, member=member or None, xml_sha256=pin)
                witnessed.append({**loc, "primary_pmids": sorted(result, key=int)})
                for uid in targets.keys() & result.keys():
                    found[uid].append({**loc, **result[uid]})
    return found, witnessed, dict(counts)


def measure(root, public_root, cfg, one):
    rows = csv.DictReader(io.StringIO(source(root, *cfg["positions"]).decode()), delimiter="\t")
    targets = defaultdict(list)
    for row in rows:
        if all(row[k + "_state"] == "outside_retained_scope" for k in ("pubmed", "pmc", "pii", "recurrent")):
            targets[row["pmid"]].append(row["item_pointer"])
    positions = [pointer for items in targets.values() for pointer in items]
    if len(targets) != 12 or len(positions) != len(set(positions)) or len(positions) != 13 or cfg["first"] not in targets:
        raise ValueError("Different complement")
    if one:
        targets = {cfg["first"]: targets[cfg["first"]]}
    known = json.loads(source(root, *cfg["earlier_inventory"]))["pubmed_xml"]
    found, witnesses, sizes = inspect(root, public_root, cfg, targets)
    control = cfg["positive"]
    doc = source(root, *control["file"])
    selected = primary_records(doc)
    ident = selected[control["pmid"]]
    if (not any(w["xml_sha256"] == digest(doc) for w in witnesses)
            or ident["normalized_keys"] != [control["doi"]]
            or not all(ident[k] and all(n["usable"] and n["doi"] == control["doi"] for n in ident[k])
                       for k in ("article_elocation", "article_id_list"))):
        raise ValueError("Primary XML field control differs")
    summary = {}
    with zipfile.ZipFile(io.BytesIO(source(root, *cfg["esummary"]))) as archive:
        for receipt in json.loads(archive.read("manifest.json"))["pages"]:
            raw = archive.read(receipt["member"])
            if digest(raw) != receipt["sha256"] or len(raw) != receipt["bytes"]:
                raise ValueError("ESummary member differs")
            records_by_id = json.loads(raw)["result"]
            for uid in targets.keys() & records_by_id.keys():
                r = records_by_id[uid]
                if (r["uid"] != uid or records_by_id["uids"].count(uid) != 1 or uid in summary
                        or [i["value"] for i in r["articleids"] if i["idtype"] == "pubmed"] != [uid]):
                    raise ValueError("ESummary identity differs")
                summary[uid] = {"member": receipt["member"], "sha256": receipt["sha256"], "typed_doi":
                                [i["value"] for i in r["articleids"] if i["idtype"] == "doi"]}
    result = {}
    for uid, items in targets.items():
        prior = [r["locator"] for r in known if uid in r["primary_pmids"]]
        result[uid] = {"bibliography_items": sorted(items), "retained_primary_xml": found[uid],
                       "earlier_inventory_primary_locators": prior, "esummary": summary[uid]}
    return dict(by_pmid=result, primary_xml=witnesses, counts=sizes, positive_control=ident,
                earlier_distinct_primary_pmids=len({u for r in known for u in r["primary_pmids"]}))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "public-root", "config", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--config-sha", required=True)
    args = cli.parse_args()
    cfg = json.loads(checked(args.config, args.config_sha))
    first = measure(args.root, args.public_root, cfg, True)
    pilot = encoded({"config_sha256": args.config_sha, **first})
    if args.phase == "pilot":
        save(args.out / "pilot.json", pilot)
        return
    if (args.out / "pilot.json").read_bytes() != pilot:
        raise ValueError("Saved single-work inventory differs")
    full = measure(args.root, args.public_root, cfg, False)
    uid = cfg["first"]
    if full["by_pmid"][uid] != first["by_pmid"][uid] or full["primary_xml"] != first["primary_xml"]:
        raise ValueError("Primary records or control differ on full pass")
    save(args.out / "full.json", encoded({"config_sha256": args.config_sha, "pilot_sha256": digest(pilot), **full}))


if __name__ == "__main__":
    main()
