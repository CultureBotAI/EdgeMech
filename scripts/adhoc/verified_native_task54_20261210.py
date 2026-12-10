"""Project the five Task54 operator finals to bounded native-local metadata, 2026-12-10.

Inputs stay on the native host. The observable public pins cover the exact release
row, assessment, native final, case-specific observer and the shared outer index.
"""

import re
from dataclasses import dataclass

import nonblind_six_axis_coverage_20261209 as core
from verified_native_local_profile_20261210 import project_original
from verified_native_table_20261210 import checked_value
from verify_native_local_assessment_delta_20261210 import ENUMS, F, P

INDEX = F / "INDEPENDENT-TASK54-FIVE-ACTUAL-FINAL-INDEX-AND-OUTER-ADDENDUM-01.md"
INDEX_SHA = "ce3ae2f2ca87ce74db5815990c7378e597b621360e7f3c7a6b8745ed0fedc97b"


@dataclass(frozen=True)
class Profile:
    row: str
    assessment: str
    native: str
    final: str
    clock: str
    process: str


# A targeted passage or type/group phrase in the independent check alone does
# not establish that the author read the article or justify an individual result.
PROFILES = {
    5847545: Profile(
        "20130fcbeadf9fb8db362275ea35d56b8242417aca2ed329832e9352bcf535a0",
        "aee5cbfb2ede6e74b6315edc72be049aa24ce88daa835e7a54841842339c6440",
        "33d5064da3f7e47fbff94a5679f6fcc9fee55552b35e3a5e2f92821391654e24",
        "6b79007831bc3c274352d2eb3d7ba36988c20583bf92d6998bcd3ecbab424955",
        "10:53:17.307Z", "PASS"),
    5851390: Profile(
        "a8b722bf7abd78576cd9877504392cc39fcf3da4c40018b7f80e87e4d10a16a6",
        "a04edbbdec53a88d4c837de89baff12006db19abc4fbb83493ededf4557cc302",
        "044fe413a03bcbbd8625834a63d1af6a8346085ae6218e9c812ff16a16526f08",
        "3632d67c395c3e7d3cafe54d589db4103bb47bcc43912cbab85aab6f18dd0abe",
        "10:58:29.494Z", "PASS"),
    5857535: Profile(
        "6e7f95756a48ff499b61f115992be9a0532cf3a280fbe6f3a4aba2b181945951",
        "11a185627cc433af3710c000d55a73851192d63616bac0cdb76f59a4f4e9b0c1",
        "6ce04bb9cd46d9cffcde905c53db8bba6f47b17656d3e90561908b12113cee1d",
        "cd5384ba3d5bd6a77ab3d64d354342ce2f7f3cdaff4d0ef388f97976601a5bd8",
        "10:57:39.198Z", "PASS"),
    5856178: Profile(
        "cc08e1e4a3d2b1b7f223850387921ef58319f60fa5a88842a04c7966942c3475",
        "24080b0a7b688073bb6ae3c7e94e465e5a60091972b03ee53091887b4ea3f26c",
        "170f478d0f4078a457378db6698d159dd497cca438c41f52947d6051581a05c9",
        "e7f892aaf2a5a39b6e53d393529c4878d2151d0324c6374b668c263b00a6186b",
        "10:57:14.001Z", "PASS"),
    5845507: Profile(
        "2592f9d331692514609e13b30fe0f4819f4bd0cda45b6b368200cec0c4b5c984",
        "310b6b2d2db500170b88c22a2aaff064310d6c083be1d3342b77729286028c6f",
        "c962246faa9a40a7e62ee2d7e583e681b294aa899488848dfa3689b930a54c55",
        "02e3ac3120f8e0df4d0b00347088e7c089cfdb4be850a58198d2e08170e66ec7",
        "10:58:02.453Z", "HOLD"),
}


def index_rows(index, ordinal):
    # Ignore every prose line. Yield only strict, named Markdown table cells on
    # the requested original's row within the jointly enrolled operator index.
    headers, confirmed = [], False
    for raw in index.splitlines():
        line = raw.strip()
        if b"|" not in line:
            headers, confirmed = [], False
            continue
        cells = [cell.strip().strip(b"`*").decode("utf-8").strip() for cell in line.strip(b"|").split(b"|")]
        if not headers:
            headers = [re.sub(r"[^a-z]", "", key.lower()) for key in cells]
        elif not confirmed:
            confirmed = len(cells) == len(headers) and all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells)
            if not confirmed:
                headers = []
        elif cells[0].replace(",", "") == str(ordinal):
            checked_value(len(cells), len(headers), "index row matches its named columns")
            checked_value(len(headers), len(set(headers)), "unambiguous index columns")
            yield dict(zip(headers, cells, strict=True))


def disposition_code(cell):
    # The enrolled operator puts its decision first, followed by its scope.
    match = re.match(r"^(PASS|HOLD)(?=$|[\s:;,(/–—-])", cell)
    decisions = re.findall(r"\b(?:PASS|HOLD|FAIL|REFUSE|REFUSED)\b", cell, flags=re.I)
    core.require(match is not None and decisions == [match[1]], "Expected one leading operator decision")
    return match[1]


def read_scope(ordinal, digests, index):
    profile = PROFILES[ordinal]
    rows = list(index_rows(index, ordinal))
    disposition = [row for row in rows if
                   {"case", "exactfinalreviewfilename", "sha", "sourceartifactnative", "process"} <= row.keys()]
    terminal = [row for row in rows if
                {"case", "nativetaskstartedutc", "nativetaskcompleteutc", "completionartifactsha"} <= row.keys()]
    checked_value((len(disposition), len(terminal)), (1, 1), "single disposition and terminal table row")
    record = disposition[0]
    checked_value(disposition_code(record["sourceartifactnative"]), "PASS", "case-specific combined disposition")
    checked_value(disposition_code(record["process"]), profile.process, "case-specific process disposition")
    checked_value(record["exactfinalreviewfilename"], f"INDEPENDENT-TASK54-{ordinal}-ACTUAL-FINAL-01.md",
                  "individual final name in original index row")
    checked_value(record["sha"], profile.final, "individual final digest in original index row")
    stamp = terminal[0]["nativetaskcompleteutc"]
    checked_value(stamp.removeprefix("2026-12-10T"), profile.clock, "case-specific native terminal")
    # Operator reading and assessor reading are different facts. A missing
    # assessor-specific field stays unknown, regardless of narrative elsewhere.
    depth = record.get("assessorreadingdepth", "UNKNOWN")
    core.require(depth in ENUMS["source_extent"], "Unrecognized finite assessor reading depth")
    return {
        "artifact_status": "PASS", "process_status": profile.process, "source_status": "UNKNOWN",
        "outer_status": "UNKNOWN", "source_extent": depth, "scope_level": "UNRESOLVED",
        "native_task_complete_utc": "2026-12-10T" + profile.clock,
    }, 0


def verify_native_local(campaign_root, ordinal, locator=None):
    core.require(ordinal in PROFILES and locator is None, "Unenrolled Task54 source")
    profile = PROFILES[ordinal]
    case = P / f"case-{ordinal}"
    writer = case / f"reviewer-output-{ordinal}-01"
    final = F / f"INDEPENDENT-TASK54-{ordinal}-ACTUAL-FINAL-01.md"
    sources = {
        case / "reviewer-input/RELEASE-ROW.tsv": profile.row,
        writer / "ASSESSMENT.json": profile.assessment,
        writer / "NATIVE-FINAL.md": profile.native,
        final: profile.final,
    }
    manifest = "".join(f"{digest}  {path.as_posix()}\n" for path, digest in sources.items())
    return project_original(campaign_root, ordinal, sources,
                            independent_final=final, independent_sha256=profile.final,
                            closure=INDEX, closure_sha256=INDEX_SHA, bundle_sha256=core.sha(manifest.encode()),
                            read_scope=read_scope)
