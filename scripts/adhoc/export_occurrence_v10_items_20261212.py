"""Run the frozen occurrence-item SQL and publish its verified TSVs (EdgeMech #1381)."""

import argparse
import fcntl
import hashlib
import os
import stat
import tempfile
from pathlib import Path

import duckdb

OUTPUT = Path("occurrence-citation-item-lookup-774-20261212")
PINS = {
    "prepare": {
        "portable-items.tsv": "c2d534781dd2c93cd33e6bda79d2dab2240400555da65a2dd420c08fcce7c421",
    },
    "verify": {
        "independent-pilot.tsv": "ea81827f143510e93aa7c893de0c3321a8f4a55ae5d3ee3beb400ec72ee99b37",
        "independent-case-items.tsv": "7ccc1ff9037c015a76e8c86b1662242d760f5953b000a32c49dde1653158582c",
        "independent-case-counts.tsv": "0f2518b4b9de23235069db21b3c7a0bd432fddf34663aa61f8dec280c4afc177",
        "independent-population.tsv": "6e38ed63ac185cfe6f02eaa7bc7d8653b99859213b061a3ad41a263e2ae47510",
    },
}


def check_digest(path, expected, *, require_private=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        mode = os.fstat(stream.fileno()).st_mode
        if not stat.S_ISREG(mode):
            raise ValueError(f"Expected a regular file: {path}")
        if require_private and stat.S_IMODE(mode) != 0o600:
            raise ValueError(f"Expected private mode 0600: {path}")
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Output SHA-256 differs: {path.name}")


def install_verified(stage, out, pins):
    if {path.name for path in stage.iterdir()} != pins.keys():
        raise ValueError("Unexpected staged output set")
    for name, expected in pins.items():
        check_digest(stage / name, expected)
        (stage / name).chmod(0o600)

    # Serialize the preflight and install across concurrent runs for this directory.
    directory = os.open(out, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        missing = []
        for name, expected in pins.items():
            try:
                check_digest(out / name, expected, require_private=True)
            except FileNotFoundError:
                missing.append(name)
        installed = []
        try:
            for name in missing:
                os.link(stage / name, out / name)
                installed.append(name)
        except BaseException:
            # Undo only the links this invocation installed.
            for name in installed:
                try:
                    if os.path.samestat((out / name).lstat(), (stage / name).lstat()):
                        (out / name).unlink()
                except FileNotFoundError:
                    continue
            raise
    finally:
        os.close(directory)


def export(phase):
    out = Path.cwd() / OUTPUT
    out.mkdir(mode=0o700, exist_ok=True)
    if not stat.S_ISDIR(out.lstat().st_mode):
        raise ValueError("Expected a non-symlink output directory")
    sql = Path(__file__).with_name(f"{phase}_occurrence_v10_items_20261212.sql")
    with tempfile.TemporaryDirectory(prefix=".v10-stage-", dir=out) as temporary:
        stage = Path(temporary)
        with duckdb.connect(":memory:") as db:
            db.execute("SET VARIABLE export_stage = ?", [str(stage)])
            db.execute(sql.read_text(encoding="utf-8"))
        install_verified(stage, out, PINS[phase])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=PINS)
    export(parser.parse_args().phase)
