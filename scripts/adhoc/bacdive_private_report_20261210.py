"""Publish and reopen private BacDive reports, including exact lookup retries (#705, 2026-12-10)."""

import os
import stat
import tempfile


def publish(path, data, *, allow_identical=False):
    """Install complete bytes exclusively and verify the private file at its final path."""
    with tempfile.NamedTemporaryFile(dir=path.parent) as stage:
        stage.write(data)
        stage.flush()
        os.fsync(stage.fileno())
        expected = os.fstat(stage.fileno())
        try:
            os.link(stage.name, path)
        except FileExistsError:
            if not allow_identical:
                raise
            expected = path.lstat()
        if not stat.S_ISREG(expected.st_mode) or stat.S_IMODE(expected.st_mode) != 0o600:
            raise ValueError("Expected a private mode-0600 regular output")
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(path, flags), "rb") as stream:
            held = os.fstat(stream.fileno())
            if not os.path.samestat(expected, held) or held.st_mode != expected.st_mode or stream.read() != data:
                raise ValueError("Persisted private output differs")
            final = path.lstat()
            if not os.path.samestat(held, final) or final.st_mode != held.st_mode:
                raise ValueError("Final private output identity or mode differs")
