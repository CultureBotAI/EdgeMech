"""Reproduce the dated signed-field DOI comparisons from locally retained source operands.

Input is a JSON map from SQL input names to {"path": "...", "sha256": "..."}.
Relative paths are resolved beside the manifest. The reports use the field,
membership, citation and holdings schemas of the original December 2026 comparison.
The supplied independent work tally and pair overlap table must concern the same cutoff.
Outputs are TSV files in a new local directory. EdgeMech, 2026-12-14.
"""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

HERE = Path(__file__).resolve().parent
PAIR_INPUTS = "signed_field_pair_inputs.sql"
REPORTS = {
    "gap": (PAIR_INPUTS, "signed_field_article_gap.sql"),
    "append": ("append_structured_product_doi_layers.sql",),
    "verify": ("verify_structured_product_doi_cells.sql",),
    "fold": (PAIR_INPUTS, "verify_structured_product_alias_folds.sql"),
    "oxygen-holdings": ("report_oxygen_citation_holdings.sql",),
}
PLACEHOLDER = re.compile(r"\{\{([a-z_]+)\}\}")


def checked_paths(manifest_path, names, directory):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    paths = {}
    for name in sorted(names):
        entry = manifest[name]
        path = (manifest_path.parent / entry["path"]).resolve(strict=True)
        snapshot = directory / name / path.name
        snapshot.parent.mkdir(parents=True)
        digest = hashlib.sha256()
        # DuckDB must reopen the measured bytes without inheriting a sibling database WAL.
        with path.open("rb") as source, snapshot.open("xb") as target:
            while block := source.read(1024 * 1024):
                target.write(block)
                digest.update(block)
        if digest.hexdigest() != entry["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {name}")
        paths[name] = str(snapshot.resolve())
    return paths


def run(report, manifest, output, work=None):
    """Execute the requested projection on the authenticated inputs and publish its complete files."""
    if work is not None and report not in {"gap", "append", "oxygen-holdings"}:
        raise ValueError("This report does not support single-work selection")
    sql = "\n".join((HERE / name).read_text(encoding="utf-8") for name in REPORTS[report])
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as staging:
        names = set(PLACEHOLDER.findall(sql)) - {"outdir"}
        inputs = checked_paths(manifest, names, Path(staging) / "inputs")
        payload = Path(staging) / "result"
        payload.mkdir()
        values = {**inputs, "outdir": str(payload.resolve())}
        # The placeholders occur in quoted SQL string literals, including filenames in COPY.
        sql = PLACEHOLDER.sub(lambda match: values[match[1]].replace("'", "''"), sql)
        with duckdb.connect() as db:
            db.execute("CREATE TEMP TABLE requested_work(doi VARCHAR)")
            db.execute("INSERT INTO requested_work VALUES (?)", [work or ""])
            db.execute("CREATE MACRO selected_work() AS (SELECT doi FROM requested_work)")
            db.execute(sql)
        os.rename(payload, output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", choices=REPORTS)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="New result directory")
    parser.add_argument(
        "--work",
        help="Select one indexed DOI for gap or oxygen-holdings, or one literal DOI for append",
    )
    args = parser.parse_args(argv)
    run(args.report, args.manifest, args.out, args.work)


if __name__ == "__main__":
    main()
