"""Measure exact DOI/title and indexed-abstract availability for the dated residual roster.

Read the #825 title map and a literal DOI roster, authenticate the prior positive,
then use sparse anonymous OpenAlex singleton responses. Retain private per-work
source receipts and a hash-only abstract inventory. December 11, 2026.
"""
import argparse
import json
import os
import re
import stat
import time
from collections import Counter
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from bacdive_exception_article_inventory_20261210 import abstract_digest, encoded, title_key
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ROSTER = "e56392facc4c61812d7f5168aeb667605f63530bdbf1ec9f73117638c4270be3"
TITLE_MAP = "3e6b1470c970e6791c99e85732a49dca8abf9cda3bdb4e95647c12afc868d6a8"
INDEX_TITLES = "34f3c760b36e412d32d4a8bf70abc00ddf65ea1831b2b9365061bc8201dec9e4"
BOOK_RECORD = "de81d372a042714d45d8cb52fbc7ad586db21252f7b4317c70f7370485ae9d1a"
CONTROL = "10.1099/00207713-34-1-31"
IN_COHORT = "10.1099/00207713-31-3-285"
PREVIOUS = "d97e83ddf155b48da343f5df18f5f6154631b19f3319d89e72e691bd6448854f"
CONTROL_TEXT = "01971fa5e76ab6caaffa7ed9be2d60afeb0be54ca6d9a69f9b2c55f5c686108e"
FIELDS = "id,doi,title,type,updated_date,abstract_inverted_index"
LIMIT = 1024 * 1024


def words(index):
    """Reassemble the exact contiguous, zero-based token positions, rejecting ambiguity."""
    if index is None or index == {}:
        return None
    require(isinstance(index, dict), "Unexpected abstract index")
    positions = {}
    for token, indices in index.items():
        require(isinstance(token, str) and token.strip() and isinstance(indices, list) and indices,
                "Malformed token or positions")
        for pos in indices:
            require(type(pos) is int and pos >= 0 and pos not in positions, "Duplicate or invalid position")
            positions[pos] = token
    require(positions and max(positions) + 1 == len(positions), "Gapped positions")
    return " ".join(positions[i] for i in range(len(positions)))


def literal_rows(root):
    literals = checked_file(root / "stella-publisher-abstract-20261211/remaining-38.txt", ROSTER).decode().splitlines()
    source = json.loads(checked_file(root / "bacdive-publisher-abstract-46-20261210/full.json", TITLE_MAP))["rows"]
    require(len(literals) == len(set(literals)) == 38 and CONTROL in literals and IN_COHORT in literals,
            "Residual enrollment differs")
    require(all(k == source[k]["literal_doi"] and source[k]["registry_titles"] for k in literals),
            "Missing literal DOI/title authority")
    previous = json.loads(checked_file(root / "bacdive-residual-47-doi-index-20261210/full.json", INDEX_TITLES))
    book = json.loads(checked_file(root / "bacdive-unlabeled-reference-43350-20261209/crossref.json", BOOK_RECORD))["message"]
    require(book["type"] == "book" and book["DOI"] in literals and len(book["title"]) == len(book["subtitle"]) == 1
            and book["title"] == source[book["DOI"]]["registry_titles"], "Book frontmatter differs")
    rows = {}
    for key in literals:
        earlier = previous["rows"][key]["source"]
        secondary_title = None
        if earlier.get("exact_doi") and earlier["doi"].lower() == key:
            secondary_title = earlier["title"]
        rows[key] = dict(source[key], secondary_title=secondary_title)
    rows[book["DOI"]]["book_full_title"] = book["title"][0] + ": " + book["subtitle"][0]
    return rows


def title_match(title, row):
    key = title_key(title)
    if not key:
        return None
    if any(key == title_key(t) for t in row["registry_titles"]):
        return "registry_title"
    if key == title_key(row.get("book_full_title")):
        return "registry_book_title_and_subtitle"
    if key == title_key(row.get("secondary_title")):
        for literal in row["registry_titles"]:
            try:
                repaired = literal.encode("latin-1").decode("utf-8")
            except UnicodeError:
                continue
            if repaired != literal and key == title_key(repaired):
                return "reversible_registry_encoding_and_exact_secondary_title"
    return None


def endpoint(key):
    return "https://api.openalex.org/works/https://doi.org/" + quote(key, safe="/") + "?select=" + FIELDS


def capture(key):
    url = endpoint(key)
    receipt = {"request": url, "observed_utc": datetime.now(timezone.utc).isoformat(), "error": None}
    try:
        req = Request(url, headers={"Accept": "application/json", "User-Agent": "EdgeMech-bibliography/1.0"})
        try:
            stream = urlopen(req, timeout=25)
        except HTTPError as exc:
            stream = exc
        with stream:
            body = stream.read(LIMIT + 1)
            require(len(body) <= LIMIT, "Unexpected response size")
            receipt.update(status=stream.status, body_utf8=body.decode(), body_sha256=digest(body))
        if receipt["status"] == 200:
            value = json.loads(receipt["body_utf8"])
            require(isinstance(value, dict) and "id" in value, "Malformed success response")
    except (HTTPException, OSError, URLError, ValueError) as exc:
        receipt["error"] = type(exc).__name__
    return receipt


def measure(key, row, observation):
    item = {"role": "book" if row["publisher_status"].startswith("book_") else
            "correction" if any(t.lower().startswith(("corrigendum", "erratum")) for t in row["registry_titles"])
            else "article", "registry_titles": row["registry_titles"], "typed_mentions": row["typed_mentions"],
            "record_local_field_mentions": row["record_local_field_mentions"], "publisher_concordance": False,
            "returned_title": None, "indexed_text_sha256": None, "scientific_reading_by_this_lookup": False}
    if observation is None:
        return dict(item, state="unqueried_after_stop")
    item.update(source_receipt_sha256=digest(encoded(observation)), source_body_sha256=observation.get("body_sha256"),
                source_status=observation.get("status"), observed_utc=observation.get("observed_utc"))
    body = observation.get("body_utf8")
    if body is not None:
        require(digest(body.encode()) == observation["body_sha256"], "Raw receipt digest differs")
    if observation.get("error") or observation["status"] not in (200, 404):
        return dict(item, state="provider_stop")
    if observation["status"] == 404:
        return dict(item, state="work_not_found")
    record = json.loads(body)
    title = record.get("title") or ""
    item.update(work_id=record.get("id"), returned_doi=record.get("doi"), returned_title=title,
                work_type=record.get("type"), updated_date=record.get("updated_date"))
    if (str(record.get("doi")).lower() != "https://doi.org/" + key
            or not re.fullmatch(r"https://openalex.org/W[0-9]+", str(record.get("id")))):
        return dict(item, state="work_identity_unresolved")
    item["title_evidence"] = title_match(title, row)
    if not item["title_evidence"]:
        return dict(item, state="title_unresolved")
    if "abstract_inverted_index" not in record:
        return dict(item, state="index_field_missing")
    try:
        abstract = words(record["abstract_inverted_index"])
    except ValueError:
        return dict(item, state="invalid_index_positions")
    if not abstract:
        return dict(item, state="no_indexed_abstract")
    if not abstract_digest(abstract) or title_key(abstract) == title_key(title):
        return dict(item, state="non_substantive_index")
    return dict(item, state="indexed_abstract", indexed_text_sha256=digest(abstract.encode()),
                indexed_characters=len(abstract), indexed_utf8_bytes=len(abstract.encode()),
                token_positions=sum(map(len, record["abstract_inverted_index"].values())),
                distinct_tokens=len(record["abstract_inverted_index"]))


def run(root, directory, phase, online):
    selected = literal_rows(root)
    directory.mkdir(exist_ok=True, parents=True, mode=0o700)
    cache = directory / "responses"
    cache.mkdir(exist_ok=True, mode=0o700)
    source = root / "enterococcus-publisher-abstract-20261211"
    control_body = checked_file(source / "openalex-work.json", PREVIOUS)
    receipt = {"request": "retained_exact_openalex_work", "body_utf8": control_body.decode(),
               "body_sha256": PREVIOUS, "status": 200, "error": None}
    control = measure(CONTROL, selected[CONTROL], receipt)
    authority = checked_file(source / "indexed-abstract.txt", CONTROL_TEXT)
    abstract = words(json.loads(control_body)["abstract_inverted_index"])
    require(control["state"] == "indexed_abstract" and control["token_positions"] == 107
            and control["distinct_tokens"] == 64 and (abstract + "\n").encode() == authority,
            "Retained positive abstract differs")
    control["publisher_concordance"] = True
    control.update(prior_publisher_concordance_sha256=CONTROL_TEXT, already_counted_control=True)
    checked = {CONTROL: control}
    def product(rows):
        return {"roster_sha256": ROSTER, "title_map_sha256": TITLE_MAP, "secondary_title_source_sha256": INDEX_TITLES,
                "book_frontmatter_sha256": BOOK_RECORD, "rows": rows,
                "residual_counts": dict(Counter(r["state"] for k, r in rows.items() if k != CONTROL))}
    pilot = directory / "pilot.json"
    pilot_bytes = encoded(product(checked))
    if phase == "pilot":
        publish(pilot, pilot_bytes, allow_identical=True)
        return
    verify_existing(pilot, pilot_bytes)
    paused = False
    for key in [IN_COHORT] + sorted(selected.keys() - {CONTROL, IN_COHORT}):
        path = cache / (digest(key.encode()) + ".json")
        if path.exists():
            raw = path.read_bytes()
            observation = json.loads(raw)
            require(raw == encoded(observation) and observation["request"] == endpoint(key), "Receipt differs")
        elif paused:
            observation = None
        else:
            require(online and (key != IN_COHORT or phase == "first"), "Missing enrolled offline receipt")
            time.sleep(1.2)
            observation = capture(key)
            publish(path, encoded(observation))
        result = measure(key, selected[key], observation)
        checked[key] = result
        if result["state"] == "provider_stop":
            paused = True
        if key == IN_COHORT:
            first = encoded(product(checked))
            if phase == "first":
                publish(directory / "first.json", first, allow_identical=True)
                return
            verify_existing(directory / "first.json", first)
            require(result["state"] in {"indexed_abstract", "no_indexed_abstract"}, "First live control failed")
    require(len(checked) == 38, "Residual population differs")
    publish(directory / "full.json", encoded(product(checked)), allow_identical=True)


def verify_existing(path, data):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        first = os.fstat(stream.fileno())
        require(stat.S_ISREG(first.st_mode) and stat.S_IMODE(first.st_mode) == 0o600
                and first.st_uid == os.getuid(), "Expected an owned private control")
        require(stream.read() == data, "Saved control digest differs")
        last = path.lstat()
        require(os.path.samestat(first, last) and first.st_mode == last.st_mode and first.st_uid == last.st_uid,
                "Saved control changed during verification")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--phase", required=True, choices=("pilot", "first", "full"))
    parser.add_argument("--online", action="store_true")
    args = parser.parse_args()
    run(args.root, args.directory, args.phase, args.online)


if __name__ == "__main__":
    main()
