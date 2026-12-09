"""Prepare #511 successor manifests from retained native wave receipts (2026-12-09).

Use one original first. The append verifier authenticates case documents and
the physical release before accepting a generated manifest at its reviewed SHA.
"""

import argparse
import gzip
import json
from pathlib import Path

import append_nonblind_assessments_20261209 as append
import nonblind_six_axis_coverage_20261209 as core
import wave_nonblind_decisions_20261209 as wave

MODEL = "m5-shape-model-and-paper-20261209/model-full.json.gz"
MODEL_SHA = "8b9789d886f0ae14f92fbf5c48a67b6a6e1934326deaaebdad1f2d48ecc1dd52"
FIRST = 6746600
FOLLOW = (6559515, 4391476, 3401987, 5826708)
PREVIOUS = "3039f15c237c77204c4c7df10fd98b96dad4dcbc861c9a0d5ffd3e5f007e0327"
ROW_PINS = {
    6746600: "/source_sha256/RELEASE-ROW.tsv",
    4391476: "/release/row_sha256_direct",
    6559515: "/local_source_sha256/RELEASE-ROW.tsv",
    5826708: "/source_files_sha256/RELEASE-ROW.tsv",
    3401987: "/retained_files_sha256/RELEASE-ROW.tsv",
}


def reference(root, path):
    return {"path": str(path), "sha256": core.sha((root / path).read_bytes())}


def native(root, n, model):
    directory = Path("nonblind-native-five-20261209") / f"case-{n}"
    source = reference(root, directory / "ASSESSMENT.json")
    original = json.loads(append.checked_file(root, source))
    ordinal, identifier = core.identify(original)
    matches = [
        (i, r) for i, r in enumerate(model["rows"]) if core.identify(r) == (ordinal, identifier)
    ]
    core.require(ordinal == n and len(matches) == 1, "Wrong or duplicate occurrence")
    i, result = matches[0]
    return {
        "ordinal": n,
        "occurrence_id": identifier,
        "role": "M5 independently accepted nonblind",
        "case_pointer": "",
        "supersedes_sha256": None,
        "source": source,
        "native": {
            "format": wave.FORMAT,
            "independent_review": reference(
                root, directory / f"INDEPENDENT-ACTUAL-ASSESSMENT-{n}-01.md"
            ),
            "registration": reference(root, directory / f"REGISTRATION-{n}-01.json"),
            "row_pin_pointer": ROW_PINS[n],
            "model": {"path": MODEL, "sha256": MODEL_SHA},
            "model_row": f"/rows/{i}",
            "model_outcomes": {
                k: result[k] for k in ("strict_domain", "strict_range", "project_outcome")
            },
        },
    }


def m1(root):
    directory = Path("musae-313-deposit-4442630-20261209")
    src = {
        "path": str(directory / "ASSESSMENT.json"),
        "sha256": "8c330c9372ce248e13f3f1141fe0ef83ce95e2c2c2757785d0d3b1db622c4ea2",
    }
    accepted = {
        "path": str(directory / "INDEPENDENT-PASS.json"),
        "sha256": "207572268b94c223f1bd010f8537ce9787d46a1788d1958a7ddf7204ce0c60c1",
    }
    n, identifier = core.identify(json.loads(append.checked_file(root, src)))
    core.require(n == 4442630, "Wrong M1 original")
    return {
        "ordinal": n,
        "occurrence_id": identifier,
        "role": "M1 independently accepted nonblind",
        "case_pointer": "",
        "supersedes_sha256": None,
        "source": src,
        "independent_readback": accepted,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    parser.add_argument("--previous-manifest", type=Path, required=True)
    parser.add_argument("--previous-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    before = core.pinned(args.previous_manifest, args.previous_sha256)
    model = json.loads(gzip.decompress(core.pinned(args.root / MODEL, MODEL_SHA)))
    if args.phase == "canary":
        core.require(core.sha(before) == PREVIOUS, "Pilot must start at the accepted 48")
        entries = [native(args.root, FIRST, model)]
    else:
        doc = json.loads(before)
        core.require(
            doc["previous"]["sha256"] == PREVIOUS
            and len(doc["entries"]) == 1
            and doc["entries"][0] == native(args.root, FIRST, model),
            "Missing authentic first original",
        )
        entries = [native(args.root, n, model) for n in FOLLOW] + [m1(args.root)]
    doc = {
        "format": append.FORMAT,
        "anchor_sha256": append.ANCHOR_SHA,
        "previous": {"path": args.previous_manifest.name, "sha256": args.previous_sha256},
        "entries": entries,
    }
    data = (json.dumps(doc, indent=2) + "\n").encode()
    with args.out.open("xb") as out:
        out.write(data)
    core.require(args.out.read_bytes() == data, "Manifest readback differs")
    print(core.sha(data))


if __name__ == "__main__":
    main()
