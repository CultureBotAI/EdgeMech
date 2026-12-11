"""Project PubMed citation metadata for 27 agency-identified OpenAlex candidates.

EdgeMech #321, 2026-12-11. All inputs are retained local files. Writes a private
single-record control and a finite DOI-to-PubMed projection after its readback.
"""

import argparse
import csv
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from resolve_registry_publication_roles_20261211 import native_summary
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FILES = {
    "medra-27-registration-metadata-20261211/dois.txt":
        "847def855110b313d5d8dac33880872c9b889a6bb01e97581cb93f3b4cb8fd55",
    "doi-42-ra-source-20261211/full.json":
        "1f93faf0850413dff5f5a0d008c9daaa9b66dd902bfc7baa34222325f4a61738",
    "registry-pubmed-publication-roles-20261211/reconciled/full.json":
        "2abbc5942234015dc3b43dffa6245b3d218ea5e1d9cbe09de5b1f2f52d7deb89",
    "residual-openalex-esummary-comparison-20261211/doi-candidates.tsv":
        "9da384ade4acf979a336956a14c494b74c92163c0b2b3e12aa19518a7246bb5e",
    "bacdive-med-1085-pubmed-esummary-20261211/ncbi-pubmed-esummary-responses.zip":
        "d68c94fb5f26c27277e65490fc308132a17f91be0c09973c08eb10cdcb4d7a24",
}
FIELDS = (
    "uid", "title", "vernaculartitle", "authors", "fulljournalname", "source",
    "pubdate", "volume", "issue", "pages", "issn", "essn",
)


def project(doi, candidates, prior, archive, pages):
    candidate, = [row for row in candidates if row["openalex_doi"] == doi]
    uid = candidate["pmid"]
    earlier = prior[uid]
    require(earlier["pmid"] == uid and earlier["openalex_doi"] == doi
            and earlier["disposition"] == "outside_checked_registry", "Prior join differs")
    item, sha = native_summary(archive, pages, uid)
    page, = [p for p in pages if uid in p["requested"]]
    require(sha == earlier["pubmed_response_sha256"], "Prior PubMed response differs")
    year = re.match(r"^(\d{4})\b", item["pubdate"])
    require(year is not None, "PubMed date lacks a leading year")
    return {
        "openalex_doi": doi, "openalex_work": candidate["openalex_work"],
        "openalex_response_sha256": candidate["source_response_sha256"],
        "openalex_result_index": int(candidate["result_index"]),
        "pmid": uid, "pubmed_response_sha256": sha, "pubmed_archive_member": page["member"],
        "pubmed_response_pointer": "/result/" + uid, "pubmed_retrieved_utc": page["retrieved_utc"],
        "pubmed_year": year[1], "pubmed": {key: item[key] for key in FIELDS},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    names, agencies, prior, candidate_bytes, raw_archive = [
        checked_file(args.root / path, pin) for path, pin in FILES.items()
    ]
    selected = names.decode().splitlines()
    agency = json.loads(agencies)["by_doi"]
    wanted = sorted(k for k, v in agency.items() if v["state"] == "agency_returned" and v["agency"] == "mEDRA")
    require(selected == wanted and len(selected) == 27, "Agency cohort differs")
    prior = json.loads(prior)["by_pmid"]
    candidates = list(csv.DictReader(io.StringIO(candidate_bytes.decode()), delimiter="\t"))
    context = {"source_sha256": FILES, "scope": "OpenAlex candidate association and PubMed ESummary fields. "
               "A registration agency does not establish article identity."}
    with ZipFile(io.BytesIO(raw_archive)) as archive:
        pages = json.loads(archive.read("manifest.json"))["pages"]
        control = project(selected[0], candidates, prior, archive, pages)
        require(control["pmid"] == "24363725" and control["openalex_doi"] == "10.22037/ijpr.2010.854",
                "Different control")
        pilot = encoded({**context, "rows": [control]})
        args.out.mkdir(parents=True, exist_ok=True, mode=0o700)
        if args.phase == "pilot":
            publish(args.out / "pilot.json", pilot, allow_identical=True)
            return
        require((args.out / "pilot.json").read_bytes() == pilot, "Earlier control differs")
        rows = [project(doi, candidates, prior, archive, pages) for doi in selected]
        require(len({r["pmid"] for r in rows}) == 27 and rows[0] == control, "PMID count or control differs")
        publish(args.out / "full.json", encoded({**context, "pilot_sha256": digest(pilot), "rows": rows}),
                allow_identical=True)


if __name__ == "__main__":
    main()
