"""Compare the nine released shape classes with missing definitions to official METPO sources.

Inputs are the scoped #349 model report, historical KG snapshot, official
release and main JSON files, committed TSV and per-term public sheet CSVs.
Outputs contain exact term IDs, synonyms, definition fields and source pins.
The first term can be run independently before the complete nine, 2026-12-09.
"""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

from prepare_bacdive_citation_20261208 import encoded, save_once

RELEASE_TAG = "2026-06-12"
RELEASE_COMMIT = "930639b983ec36735e92bd923c5f3858d093a037"
MAIN_COMMIT = "38e5b4ad79be1021e3833d518d3862dddd89e51b"
LIVE_SHEET = (
    "https://docs.google.com/spreadsheets/d/1_Lr-9_5QHi8QLvRyTZFSciUhzGKD4DbUObyTpJ16_RU/gviz/tq"
)
PINS = {
    "historical": "fbef7ad9b436b28c59d142876eac3d98ffcf1777edab33a67e35fabd841d391a",
    "release": "dd15510cc5113e605080b08a01437dc239f404d3cfc5e58280b2aa13b37749c2",
    "main": "24fbb07b0e3e4594155750add1e15c77faeadc24e909cdfc8632105687b59946",
    "tsv": "942930ccf12757c3eb11f4cd0c7151cf64622a212178e607ddd579197418d816",
    "pato": "b129f5f5e968e4a8675bb9d6cb3a40668f1c5a2783bef81b30c86c563ce5d46d",
}
COUNTS = {
    1000669: 1,
    1000670: 45,
    1000672: 2,
    1000674: 106,
    1000675: 51,
    1000676: 13,
    1000682: 7,
    1000683: 23,
    1000684: 75,
}
SHEET_FIELDS = [
    "ID",
    "label",
    "TYPE",
    "parent classes (one strongly preferred)",
    "definition",
    "definition source",
    "term editor",
    "confirmed exact synonym",
    "literature mining related synonyms",
    "madin synonym or field",
    "Madin synonym source",
    "bacdive keyword synonym",
    "Bacdive synonym source",
    "bactotraits related synonym",
    "Bactotraits synonym source",
    "metatraits synonym",
    "MetaTraits synonym source",
]
COHORT_SHA = "67dc410eb11f4d1d3455230e2573cc211195930681b7a1f40c51f3bcd352f74c"
SHEET_SHA = {
    1000669: "4a5c0ab0b2393a09f1d051fb7d9be448742fb0ecd6827fdbfa62978cc4a558c3",
    1000670: "8f9704c73786e95ba74781f2b41668c6141c7a7625dfaf41efb2b3335d1a216e",
    1000672: "2ec7389eb5348feccded66faa698e32f36c6f41f8f05e56ea347b385bb54ae7d",
    1000674: "3da5d68225faffe628a2ce3312b3694035795abe3b05bcf3d3105b99bb3b9cfd",
    1000675: "868f413cdfd1d41dbb5d9d9d00c74a598926a5d2644d3111cfeb7cec5a14a255",
    1000676: "ddc6b97c4970eee1a032457a564ce2685dfd96ea6b3bea7fdd6806c8267c3b9f",
    1000682: "fbbe427cb20f97d580438de21905b0325e7e73a8075eabba4fe25e83d277c502",
    1000683: "54762c5cf4eae096b55cdf203abfa58c3cbaaadcd16fc6e271896f00dedc8591",
    1000684: "945ebe155b25043075ab5686a1497d2daf6ca0acb44dafb9d4046225e9387100",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, source):
    data = path.read_bytes()
    if sha(data) != PINS[source]:
        raise ValueError(f"Changed {source} bytes")
    return data


def graph(data):
    (ontology,) = json.loads(data)["graphs"]
    return ontology["meta"]["version"], {n["id"]: n for n in ontology["nodes"]}


def class_record(node):
    meta = node.get("meta", {})
    synonyms = [
        {
            "predicate": s["pred"],
            "value": s["val"],
            "source": sorted(
                v["val"]
                for v in s.get("meta", {}).get("basicPropertyValues", [])
                if v["pred"] == "http://purl.obolibrary.org/obo/IAO_0000119"
            ),
        }
        for s in meta.get("synonyms", [])
    ]
    return {
        "label": node["lbl"],
        "kind": node["type"],
        "explicit_definition": meta.get("definition", {}).get("val"),
        "synonyms": sorted(synonyms, key=lambda s: (s["value"], s["predicate"], s["source"])),
    }


def main(args):
    kg = args.kg / "data/raw"
    directory = args.sources
    layers = {
        name: graph(checked(path, name))
        for name, path in (
            ("historical", kg / "metpo.json"),
            ("release", directory / "release-20260612.json"),
            ("main", directory / "current-public.json"),
        )
    }
    pato_version, patos = graph(checked(kg / "pato.json", "pato"))
    template = list(
        csv.DictReader(
            io.StringIO(checked(directory / "current-template.tsv", "tsv").decode()), delimiter="\t"
        )
    )
    audit = args.cohort.read_bytes()
    cohort = json.loads(audit)
    if (
        sha(audit) != COHORT_SHA
        or cohort["metpo_sha256"] != PINS["historical"]
        or cohort["occurrences"] != 15576
    ):
        raise ValueError("Different original model cohort")
    counts = Counter(r["object_curie"] for r in cohort["rows"])
    result = []
    for number in [min(COUNTS)] if args.first else sorted(COUNTS):
        key = f"METPO:{number}"
        iri = f"https://w3id.org/metpo/{number}"
        selected = {k: class_record(nodes[iri]) for k, (_, nodes) in layers.items()}
        if selected["historical"]["explicit_definition"] or counts[key] != COUNTS[number]:
            raise ValueError("Term or historic denominator changed")
        (row,) = (r for r in template if r["ID"] == key)
        data = (directory / f"sheet-v2-{number}.csv").read_bytes()
        if sha(data) != SHEET_SHA[number]:
            raise ValueError(f"Different December 9 curator sheet response for {key}")
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
        (live,) = list(reader)
        if reader.fieldnames != SHEET_FIELDS or live["ID"] != key:
            raise ValueError("Live sheet field selection differs")
        source = live["definition source"]
        external = None
        if source.startswith("PATO:") and source[5:].isdigit():
            term = patos["http://purl.obolibrary.org/obo/PATO_" + source[5:]]
            external = {
                "curie": source,
                "label": term["lbl"],
                "pato_snapshot_version": pato_version,
                "pato_has_explicit_definition": bool(
                    term.get("meta", {}).get("definition", {}).get("val")
                ),
            }
        query = f"select A,B,C,D,E,F,G,J,K,L,M,N,O,P,Q,R,S where A = '{key}'"
        result.append(
            {
                "id": key,
                "occurrences": counts[key],
                "ontology_nodes": selected,
                "committed_template": {k: row[k] for k in SHEET_FIELDS},
                "public_sheet": live,
                "public_sheet_sha256": sha(data),
                "public_sheet_query_url": LIVE_SHEET
                + "?"
                + urlencode({"gid": 0, "headers": 1, "tqx": "out:csv", "tq": query}),
                "definition_source_term": external,
            }
        )
    report = {
        "source_file_sha256": PINS,
        "cohort_sha256": sha(audit),
        "release_tag": RELEASE_TAG,
        "release_commit": RELEASE_COMMIT,
        "main_commit": MAIN_COMMIT,
        "ontology_version_iris": {name: version for name, (version, _) in layers.items()},
        "terms": result,
        "occurrences": sum(r["occurrences"] for r in result),
    }
    data = encoded(report)
    save_once(args.output, data)
    if args.output.read_bytes() != data:
        raise ValueError("Saved comparison differs")
    print(sha(data))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("kg", "sources", "cohort", "output"):
        cli.add_argument("--" + field, type=Path, required=True)
    cli.add_argument("--first", action="store_true", help="Select only METPO:1000669")
    main(cli.parse_args())
