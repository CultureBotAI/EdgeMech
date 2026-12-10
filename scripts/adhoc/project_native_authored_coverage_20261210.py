"""Project metadata from existing M5 native case and coordinator files, 2026-12-10.

Inputs are the two dated operator roots. Output is a private JSON projection on stdout.
The projector authenticates and parses the same bytes without reading new papers.
Each roster entry specifies the case or locator, worker readback and, when applicable,
the separate coordinator checkpoint. Each path is immediately followed by its SHA-256.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

AXES = {"claim", "literature", "subject_node", "object_node", "relation", "source_fidelity"}
ROSTER = {
    7529: (
        "bacdive-enzyme-evidence-20261209-208-01/CASE-7529-NONBLIND.json",
        "f4f130a7113745cde2eae619821b6687a07aa8b734e8c5b0265d0e9deb6e2f5a",
        "bacdive-enzyme-evidence-20261209-208-01/READBACK.json",
        "55599e72df4d29a4d7662229b1b9c23108b128988a5ed8457d61145e1d13e2ea",
        "coordinator-publication-20261206-01/ROOT205-TASK208-COMPLETE-AND-OWNER-READBACK-311.md",
        "07fd406b2f842fb49235570d448c9471f2c5f9e1d1873366bcf56273f662543d",
    ),
    7536: (
        "bacdive-enzyme-evidence-20261209-209-01/CASE-7536-NONBLIND.json",
        "83cec6eedf8814ddad75a2db64977fc65480c54e071beb673913ba5c0fd9dd27",
        "bacdive-enzyme-evidence-20261209-209-01/READBACK.json",
        "7ca954f9a8ff298f623a310014998ea7fe77185754e1965e63d2d771ba9c523c",
        "coordinator-publication-20261206-01/ROOT209-HANDOFF-OWNER-RESULT-AND-INPUT-PLAN-316.md",
        "9b9b943e785a2d4d283d1055bdd518e33a16ab16fb16436832b45a2870bb127d",
    ),
    7594: (
        "bacdive-enzyme-evidence-20261209-210-01/CASE-7594-NONBLIND.json",
        "0abb14dc706cc15381fabf81c9d16ba1a2af818b459b5de1490e69143e133886",
        "bacdive-enzyme-evidence-20261209-210-01/READBACK.json",
        "1539c6b0ce740efc981e794445a9d8be96e57aa1e6acc84daba0b19e50a62fc8",
        "coordinator-publication-20261206-01/ROOT210-CORRECTION-OWNER-UPTAKE-AND-CANARY-FAILURE-319.md",
        "c630531e5919d979a63b2ac034407c60c96bb806e4ca51d148a4c44f926f86e2",
    ),
    7599: (
        "bacdive-enzyme-evidence-20261209-211-01/CASE-7599-NONBLIND.json",
        "aebd68432fb18da1407f7b129439759d44e2b1fe97df40aaa2d903c551f4718c",
        "bacdive-enzyme-evidence-20261209-211-01/READBACK.json",
        "c008159f9f90851729d8e4ca3dfbba615de4b0e7a311e7539ccc797541730190",
        "coordinator-publication-20261206-01/ROOT210-VALIDATED-SUCCESSOR-AND-ASSEMBLY-OWNER-UPTAKE-321.md",
        "b27ecd64e9596ec033ab17e7de876ad29d180f941c74de4b3884f614758571f1",
    ),
    7600: (
        "bacdive-enzyme-evidence-20261209-212-01/CASE-7600-NONBLIND.json",
        "44ad5a5001efc6216b266bae6c144887b8d9d25b7fe6c18f486a8bf4cdadc3cc",
        "bacdive-enzyme-evidence-20261209-212-01/READBACK.json",
        "d73b6a5b744eb8e518c66302e843c2c7efd2093af74c8ed1283498cc824e9486",
        "coordinator-publication-20261206-01/ROOT211-NONBLIND-UPTAKE-AND-OPERATIONAL-START-322.md",
        "7da2efddec0530b0aaa66775103d588aa7535c00559ed99a571a35da1883887b",
    ),
    3065840: (
        "bacdive-cell-shape-evidence-20261209-193-01/NEUTRAL-SOURCE-LOCATOR.json",
        "0e598c49540acb9d15479bc48df146040d4f77b1ef86d0358464124d9842f530",
        "bacdive-cell-shape-evidence-20261209-193-01/READBACK-HANDOFF.json",
        "99c349605d59fe7e08324443db2d29c63f996829a89984ce2b1e406f86266314",
    ),
    3076343: (
        "bacdive-cell-shape-wave-20261209-194-01/canary-3076343/NEUTRAL-SOURCE-LOCATOR.json",
        "60013380179429b94e46bf49bda277d114b3ab4cfacdfdbd2d28c36956c73061",
        "bacdive-cell-shape-wave-20261209-194-01/canary-3076343/READBACK.json",
        "546f20cfe2a60eccdc4713e05dc885948305d4201c35d3ce83197d3e6f708f1d",
    ),
    3076496: (
        "bacdive-cell-shape-evidence-20261209-193-01/silvimonas-and-source-updates-20261209-202-01/CASE-3076496-NONBLIND.json",
        "433d723f457bfa5a35bcca2f9b8a4684ab9c81488eea69a1f5bb04f421caa693",
        "bacdive-cell-shape-evidence-20261209-193-01/silvimonas-and-source-updates-20261209-202-01/READBACK.json",
        "50beffc657b1f2e51ce69744dccd654047163edd998dc71ad2cef31c153c0abf",
        "coordinator-publication-20261206-01/ROOT201-RESERVE-CORRECTION-TASK202-READBACK-300.md",
        "766a9380a4103b04ae50dada1d47392e51824d154af2a86b334ef00293a6ee7a",
    ),
    3076630: (
        "bacdive-cell-shape-evidence-20261209-193-01/next-cell-shape-20261209-203-01/CASE-3076630-NONBLIND.json",
        "8e6ebc56c41c364e09ee4f2dcd18c07b7dccbfa8828c0522956bac6ca627846c",
        "bacdive-cell-shape-evidence-20261209-193-01/next-cell-shape-20261209-203-01/READBACK.json",
        "d9be8a8d757f1d3e0ffa56bff6bfee9561e7b21b68f3cb813c19a575955d8b4d",
        "coordinator-publication-20261206-01/ROOT201-LOW-WRITE-RUNTIME-DELTA-TASK203-301.md",
        "43b8e1cc4aad5667685e569ab3d025a794a516be14ca4487eab80219df3469aa",
    ),
    3076998: (
        "bacdive-cell-shape-evidence-20261209-193-01/vogesella-perlucida-20261209-204-01/CASE-3076998-NONBLIND.json",
        "9496ae7ec30d2c6ee450a422faf9fb3eec309ac5babbacdf277b8969e375a27a",
        "bacdive-cell-shape-evidence-20261209-193-01/vogesella-perlucida-20261209-204-01/READBACK.json",
        "da3f19e0f5a47a456f1be84d1aba0c19e03e996c08e47b064888aa0a7fa8707b",
        "coordinator-publication-20261206-01/ROOT202-TASK204-READBACK-AND-RESERVE-SCOPE-303.md",
        "ef56012a926a0f16e16adac2fc25c88b00cb622dd91bed50eb9904b5870d2b12",
    ),
    3077186: (
        "bacdive-cell-shape-evidence-20261209-193-01/vogesella-mureinivorans-20261209-205-01/CASE-3077186-NONBLIND.json",
        "94f83ab64ba26b8dae1d2005a364e864ca8377e55bce50d6d4ecf011d2ffa1e9",
        "bacdive-cell-shape-evidence-20261209-193-01/vogesella-mureinivorans-20261209-205-01/READBACK.json",
        "21ec1588bf095b69793da5d92bc01432ac4de0d78fcd6f9b3f71ab3c66a803fa",
        "coordinator-publication-20261206-01/ROOT202-PRIVATE-SOURCE-COMMIT-TASK205-COMPLETION-304.md",
        "477bc1f3e7363ae01ee90740278121541a82ad61a653022f34d59a0908542983",
    ),
    3077222: (
        "bacdive-cell-shape-evidence-20261209-193-01/aquitalea-magnusonii-20261209-206-01/CASE-3077222-NONBLIND.json",
        "174a02ea0d47d3032e5bc9f8e962dfc44c639ed0ef3757ef07ee9958f398060c",
        "bacdive-cell-shape-evidence-20261209-193-01/aquitalea-magnusonii-20261209-206-01/READBACK.json",
        "e593beac2847cdf8257e4ba0a1697488c01a5b76a4d96eb18fa7d2507383f4ec",
        "coordinator-publication-20261206-01/ROOT203-HISTORICAL-TEN-UPTAKE-AND-FINITE-INPUTS-305.md",
        "e27a07c90eccaeccd5267776b50cf89d09d24963067f929733acadbb4a0cce10",
    ),
    3077260: (
        "bacdive-cell-shape-evidence-20261209-193-01/aquitalea-denitrificans-20261209-207-01/CASE-3077260-NONBLIND.json",
        "35f82c7879013e3da2b25df8a75c68209e973e7665d0dc3fc89c78d732545462",
        "bacdive-cell-shape-evidence-20261209-193-01/aquitalea-denitrificans-20261209-207-01/READBACK.json",
        "18c7bc721fa7a3ec0bb9a4291ac4197d1d654b9d7f69e8d72ba747b1f878f88c",
        "coordinator-publication-20261206-01/ROOT204-FINITE347-ACTUAL-INTAKE-AND-TASK207-COMPLETE-307.md",
        "10af67e726ef3420f6ac06465edd8756ddc484b0997d9d0de5df46039f0ac50e",
    ),
    3087054: (
        "bacdive-cell-shape-wave-20261209-194-01/case-3087054/NEUTRAL-SOURCE-LOCATOR.json",
        "8d39634996795ad7297a7bdfbd4d84ff6c1cc38fc1a08d12b8c65090cd8ff8a9",
        "bacdive-cell-shape-wave-20261209-194-01/case-3087054/READBACK.json",
        "148836cc274ee04e6f28fa4f5e65ae512bd0e06a9475b3c626e4b2c0c0e52655",
    ),
    3109989: (
        "bacdive-cell-shape-wave-20261209-194-01/case-3109989/NEUTRAL-SOURCE-LOCATOR.json",
        "a75192f835ff76ab4aa2d63b806db3d4b957d91e39616fc8c5810eb73092f3c6",
        "bacdive-cell-shape-wave-20261209-194-01/case-3109989/READBACK.json",
        "0ddffd0fa5228184d4fe32d011383b4b750955a76c221782d3fda62926eb0869",
    ),
    3225222: (
        "bacdive-cell-shape-evidence-20261209-193-01/historical-index-and-cerevisiae-201-01/CASE-3225222-NONBLIND.json",
        "4f322b81e9217c4b7513629ba3625a910d57148488bb228b2d2256be9f112d58",
        "bacdive-cell-shape-evidence-20261209-193-01/historical-index-and-cerevisiae-201-01/READBACK.json",
        "b568f870ca09492eec7ab45921a16a5ca033256dc9f3e62e1ebf5267d352f215",
        "coordinator-publication-20261206-01/ROOT201-HISTORICAL-INDEX-AND-CEREVISIAE-298.md",
        "e68249d31e9205b5db80ad22a57438fa7ddf6b993d608e4bd3373ab0798323ce",
    ),
    3296293: (
        "bacdive-cell-shape-evidence-20261209-193-01/acetobacter-malorum-followup-196-01/NEUTRAL-SOURCE-LOCATOR.json",
        "7f05240e409309f7ac6de6dd4656e166315bc2956d58207f9969e33b08884eee",
        "bacdive-cell-shape-evidence-20261209-193-01/acetobacter-malorum-followup-196-01/READBACK.json",
        "39e9387bc61420fc62f356b79823555426a8717bd3905e7ac87b10f64678d8ff",
    ),
    3341761: (
        "bacdive-cell-shape-wave-20261209-194-01/case-3341761/NEUTRAL-SOURCE-LOCATOR.json",
        "bafd7a6e41cee76d69ee188754c67f0fede56c0277419788ab3263aa15b66e16",
        "bacdive-cell-shape-wave-20261209-194-01/case-3341761/READBACK.json",
        "3c2d3de85105cbc98c496fdcbc06cc1e9d4e8bcae8d7485b5ec4ba054007022a",
    ),
    3436109: (
        "bacdive-cell-shape-wave-20261209-194-01/case-3436109/NEUTRAL-SOURCE-LOCATOR.json",
        "b79b1cc29c976d075790a1ac6ab4949072f5e2e0a7c912f400c8deeef6fa3d3b",
        "bacdive-cell-shape-wave-20261209-194-01/case-3436109/READBACK.json",
        "d8e57c0b5d705addc22c268baf7283b76b8e7551ca781a58dbda62cfb19f13b6",
    ),
    3442723: (
        "bacdive-cell-shape-evidence-20261209-193-01/historical-source-and-filament-199-01/CASE-3442723.json",
        "9a36ce6a6f2bb386ea087ad910aa29c30a6be4a1d1670e7f1b2feb15b7cef3ee",
        "bacdive-cell-shape-evidence-20261209-193-01/historical-source-and-filament-199-01/READBACK.json",
        "ff55ccb17efa4aac52a59c8fad835a00b6681b2f113b0e34bde7912045d548b6",
    ),
    3474350: (
        "bacdive-cell-shape-evidence-20261209-193-01/ro2-11-followup-195-01/NEUTRAL-SOURCE-LOCATOR.json",
        "2003ca21a1d35a340ef266799ce8c661c60ebd851edb8319db34dc016814eb87",
        "bacdive-cell-shape-evidence-20261209-193-01/ro2-11-followup-195-01/READBACK-HANDOFF.json",
        "d1b67ac21abb577229975e02623e57473603615ce608f243d5ae6ad8e73233a1",
    ),
    7773545: (
        "nonblind-taxonomy-20261209-214-01/CASE-7773545-NONBLIND.json",
        "e25d67a8f0b8a8e4124cb6b65c8f39884dff514b1baa55b5e281723c207e1108",
        "nonblind-taxonomy-20261209-214-01/PERSISTENCE-READBACK-01.json",
        "88efeda64713c9fdafd34a93288d8298b0d70bb45a930590ffe1ddac05548d4f",
        "coordinator-publication-20261206-01/ROOT215-RECOVERY-CANARY-AND-NONBLIND-INTAKE-330.md",
        "1af22c10c0744750621e6bf7bc18459c4c01d98a03fca2b15927093d0712cbdc",
    ),
}


def checked(root, path, sha):
    raw = (root / path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(f"Original bytes changed: {path}")
    return raw


def find_ids(value):
    if isinstance(value, dict):
        value = value.values()
    elif isinstance(value, str):
        return {value} if re.fullmatch(r"urn:kg-microbe:occurrence:v1:[0-9a-f]{64}", value) else set()
    elif not isinstance(value, list):
        return set()
    return {oid for item in value for oid in find_ids(item)}


def classify(doc):
    fields = [name for name in ("axes", "assessments", "six_axes") if name in doc]
    if not fields:
        return "source_or_model_preparation", None, {}
    if len(fields) != 1:
        raise ValueError("More than one authored axis block")
    field = fields[0]
    axes = doc[field]
    if not isinstance(axes, dict) or axes.keys() != AXES:
        raise ValueError("Missing authored axis")
    if all(item is None for item in axes.values()):
        return "refused_unperformed", "/" + field, {}
    if not all(isinstance(item, dict) for item in axes.values()):
        raise ValueError("Incomplete six-axis case")
    if all(isinstance(item.get("category"), str) and item["category"].strip() for item in axes.values()):
        return "authored_categories", "/" + field, {axis: item["category"] for axis, item in axes.items()}
    if all("category" not in item and isinstance(item.get("finding"), str) and item["finding"].strip()
           for item in axes.values()):
        return "authored_narrative", "/" + field, {}
    raise ValueError("Mixed or incomplete native axis evidence")


def project(science, operator, phase):
    rows = []
    for number in ([7594] if phase == "canary" else sorted(ROSTER)):
        case, case_sha, terminal, terminal_sha, *checkpoint = ROSTER[number]
        document = json.loads(checked(science, case, case_sha))
        checked(science, terminal, terminal_sha)
        identities = find_ids(document)
        if len(identities) != 1:
            raise ValueError(f"Ambiguous original identity for {number}")
        level, pointer, categories = classify(document)
        row = dict(ordinal=number, occurrence_id=identities.pop(), native_extent=level,
                   axis_pointer=pointer, authored_categories=categories,
                   native_source={"path": case, "sha256": case_sha},
                   native_terminal={"path": terminal, "sha256": terminal_sha})
        if checkpoint:
            path, sha = checkpoint
            checked(operator, path, sha)
            row["coordinator_checkpoint"] = {"path": path, "sha256": sha}
        rows.append(row)
    return {"format": "edgemech-native-authored-projection/v1", "phase": phase, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--science", type=Path, required=True)
    parser.add_argument("--operator", type=Path, required=True)
    parser.add_argument("--phase", choices=["canary", "full"], required=True)
    args = parser.parse_args()
    print(json.dumps(project(args.science, args.operator, args.phase), sort_keys=True, separators=(",", ":")))
