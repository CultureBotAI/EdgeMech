"""December 10, 2026. Query and replay the remaining BacDive MED abstract pairs.

Uses the enrolled offline exclusion roster and original LITE response titles.
Save raw CORE responses privately. Each queried PMID has its own original DOI,
exact identity result, abstract extent and response digest.
"""

import argparse
import fcntl
import gzip
import json
import time
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import PAGE_SIZE, read_json, read_page, records
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

SELECTION = (
    "bacdive-residual-med-abstracts-20261210/selection-pmid.json.gz",
    "a893ad3ba57ed8cae0b2732e3e9740d2c669678d7365882382085f00a01c5a27",
)
TABLE = (
    "bacdive-pubmed-identity-20261210/full-after-671.json.gz",
    "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da",
)
PILOT = "26296351"
PILOT_DOI = "10.1099/ijsem.0.000386"
SCOPES = ("pilot", "page", "full")


class ArticleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def has_text(value):
    require(isinstance(value, str), "Abstract must be text")
    parsed = ArticleText()
    parsed.feed(value)
    parsed.close()
    return any(p.strip() for p in parsed.parts)


def select_groups(enrolled, scope):
    remainder = sorted(enrolled.keys() - {PILOT}, key=int)
    groups = [[PILOT]]
    if scope == "page":
        remainder = remainder[:PAGE_SIZE]
    elif scope == "pilot":
        remainder = []
    else:
        require(scope == "full", "Unknown cohort scope")
    groups.extend(remainder[i : i + PAGE_SIZE] for i in range(0, len(remainder), PAGE_SIZE))
    return groups


def old_titles(root, targets):
    directory = root / "bacdive-pubmed-identity-20261210/pages"
    titles = {}
    for page in read_json(root, TABLE)["pages"]:
        raw = checked_file(directory / (page["query_sha256"] + ".json"), page["response_sha256"])
        for item in json.loads(raw)["resultList"]["result"]:
            pmid = item.get("pmid")
            if pmid not in targets:
                continue
            require(
                pmid not in titles
                and item["id"] == pmid
                and item["source"] == "MED"
                and item["doi"].strip().lower() == targets[pmid],
                "Wrong historical pair",
            )
            titles[pmid] = (item["title"], page["response_sha256"])
    require(titles.keys() == targets.keys(), "Original MED title evidence missing")
    return titles


def measured(pmid, doi, old, item, proof):
    prev_title, prev_sha = old
    row = {
        "pmid": pmid,
        "doi": doi,
        "lite_title": prev_title,
        "lite_response_sha256": prev_sha,
        "core_response_sha256": proof,
        "indexed_doi": None,
        "indexed_title": None,
        "title_agrees_literally": None,
        "abstract_sha256": None,
        "abstract_characters": None,
    }
    if item is None:
        return {**row, "status": "PMID_NOT_RETURNED"}
    indexed = (item.get("doi") or "").strip().lower()
    title = item.get("title")
    require(isinstance(title, str) and title.strip(), "Returned MED title missing")
    row.update(
        indexed_doi=indexed or None, indexed_title=title, title_agrees_literally=prev_title == title
    )
    if doi != indexed:
        return {**row, "status": "DOI_DIFFERS" if indexed else "INDEXED_DOI_ABSENT"}
    abstract = item.get("abstractText")
    if abstract is None:
        abstract = ""
    present = has_text(abstract)
    return {
        **row,
        "status": "EXACT_ABSTRACT" if present else "EXACT_NO_ABSTRACT",
        "abstract_characters": len(abstract.strip()) if present else 0,
        "abstract_sha256": digest(abstract.encode()) if present else None,
    }


def run(root, out, scope, fetch):
    selection = read_json(root, SELECTION)
    target = {
        r["pmid"]: r["doi"]
        for r in selection["rows"]
        if r["selection"] == "unmeasured_for_this_enrollment"
    }
    require(
        len(target) == 31524 and len(set(target.values())) == 31523 and target[PILOT] == PILOT_DOI,
        "Wrong residual pair roster",
    )
    groups = select_groups(target, scope)
    titles = old_titles(root, {pmid: target[pmid] for group in groups for pmid in group})
    rows, pages = [], []
    directory = out / "responses"
    directory.mkdir(mode=0o700, exist_ok=True)
    for n, group in enumerate(groups):
        if fetch and n:
            time.sleep(1)
        _, proof = read_page(directory, group, fetch)
        raw = checked_file(directory / proof["response_file"], proof["sha256"])
        _, items = records(raw)
        indexed = {item["pmid"]: item for item in items}
        rows.extend(
            measured(p, target[p], titles[p], indexed.get(p), proof["sha256"]) for p in group
        )
        pages.append(proof)
    require(
        rows[0]["status"] == "EXACT_ABSTRACT" and rows[0]["title_agrees_literally"],
        "Pilot needs an exact DOI, PMID, title and nonempty abstract",
    )
    return {
        "selection_sha256": SELECTION[1],
        "historical_med_table_sha256": TABLE[1],
        "scope": scope,
        "pages": pages,
        "rows": rows,
        "pairs": len(rows),
        "keys": len({r["doi"] for r in rows}),
        "statuses": dict(Counter(r["status"] for r in rows)),
        "keys_with_exact_abstract": len(
            {r["doi"] for r in rows if r["status"] == "EXACT_ABSTRACT"}
        ),
        "new_scientific_assessments": 0,
    }


def blob(result):
    return gzip.compress(encoded(result), mtime=0)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scope", choices=SCOPES, required=True)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    with (args.out / "reader.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.scope != "pilot":
            require(
                (args.out / "pilot.json.gz").read_bytes()
                == blob(run(args.root, args.out, "pilot", False)),
                "Persisted pilot failed its offline replay",
            )
        if args.scope == "full":
            require(
                (args.out / "page.json.gz").read_bytes()
                == blob(run(args.root, args.out, "page", False)),
                "First saved multi-record response failed its offline replay",
            )
        report = run(args.root, args.out, args.scope, args.fetch)
        path = args.out / (args.scope + ".json.gz")
        publish(path, blob(report), allow_identical=True)
        print(path.name, digest(path.read_bytes()), report["pairs"], report["statuses"])


if __name__ == "__main__":
    main()
