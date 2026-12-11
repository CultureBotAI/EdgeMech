"""Archive the newly queried Europe PMC LITE pages from a verified identity report (#1065).

Inputs are a SHA-256-pinned report and its response directory. The output is a
deterministic ZIP of the exact response bytes and a public request manifest.
The report itself and citations from earlier caches remain local. 2026-12-11.
"""

import argparse
import io
import json
import re
from pathlib import Path
from urllib.parse import urlencode
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from check_bacdive_pubmed_identities_20261210 import ENDPOINT, parse, search_query
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require


def archive(report_path, report_sha256, responses, output):
    pages = json.loads(checked_file(report_path, report_sha256))["pages"]
    require(isinstance(pages, list) and pages, "Expected newly queried pages")
    members = {}
    manifest = []
    seen_pmids = set()
    for page in pages:
        ids = page["requested"]
        require(isinstance(ids, list) and 1 <= len(ids) <= 100
                and all(isinstance(p, str) and re.fullmatch(r"[1-9][0-9]*", p) for p in ids),
                "Unexpected requested PMIDs")
        require(len(set(ids)) == len(ids) and seen_pmids.isdisjoint(ids), "Overlapping requests")
        seen_pmids.update(ids)
        url = ENDPOINT + "?" + urlencode({"query": search_query(ids), "resultType": "lite",
                                          "format": "json", "pageSize": len(ids)})
        filename = digest(url.encode()) + ".json"
        require(page["url"] == url and page["file"] == filename, "Unexpected request or filename")
        data = checked_file(responses / filename, page["sha256"])
        payload = json.loads(data)
        request = payload["request"]
        require(request["resultType"].lower() == "lite" and type(request["pageSize"]) is int
                and request["pageSize"] == len(ids), "Unexpected result type or page size")
        returned = sorted(parse(payload, ids), key=int)
        require(page["returned"] == returned, "Returned identity list differs from response")
        member = "responses/" + filename
        members[member] = data
        manifest.append({"url": url, "member": member, "sha256": digest(data), "bytes": len(data),
                         "requested": ids, "returned": returned})
    manifest_data = encoded({"pages": sorted(manifest, key=lambda page: page["member"])})
    members["manifest.json"] = manifest_data
    return {**save_response_zip(members, output), "pages": len(pages),
            "manifest_sha256": digest(manifest_data)}


def save_response_zip(members, output):
    """Persist a deterministic collection of caller-selected request/response members."""
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_STORED) as bundle:
        for name in sorted(members):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, members[name])
    archive_data = buffer.getvalue()
    publish(output, archive_data, allow_identical=True)
    archive_sha = digest(archive_data)
    with ZipFile(io.BytesIO(checked_file(output, archive_sha))) as saved:
        require(saved.namelist() == sorted(members), "Saved member set or order differs")
        for name, expected in members.items():
            require(saved.read(name) == expected, "Saved member bytes differ")
    return {"sha256": archive_sha, "bytes": len(archive_data)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--report-sha256", required=True)
    parser.add_argument("--responses", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(archive(args.report, args.report_sha256, args.responses, args.output),
                     sort_keys=True))


if __name__ == "__main__":
    main()
