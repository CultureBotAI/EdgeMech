
# Prospective parameterized successor; not historically executed.
import hashlib as _bootstrap_hashlib
import importlib.util as _bootstrap_importlib
from pathlib import Path as _BootstrapPath
_bootstrap_path=_BootstrapPath(__file__).absolute().parent/"ro_union_validation_inputs_20261202.py"
if _bootstrap_path.is_symlink() or _bootstrap_hashlib.sha256(_bootstrap_path.read_bytes()).hexdigest()!='1aaed3ec56453c344a4bfd32aba599a6f9e41d64569f3d4d3c7de1a7fba89135':raise ValueError("Input boundary source differs")
_bootstrap_spec=_bootstrap_importlib.spec_from_file_location("ro_union_input_boundary",_bootstrap_path)
_bootstrap_module=_bootstrap_importlib.module_from_spec(_bootstrap_spec)
_bootstrap_spec.loader.exec_module(_bootstrap_module)
_bound=_bootstrap_module.bind(__file__,'owned_cleanup_primitives',{})
import hashlib
import json
import os
import signal
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import base64
import configparser
import csv
import hashlib
import importlib
import importlib.metadata
import io
import json
import os
import stat
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

def require(value, message):
    if not value:
        raise ValueError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def digest(value):
    require(type(value) is str and len(value) == 64
            and all(c in '0123456789abcdef' for c in value), 'Explicit SHA256 required')
    return value

def exact_path(path):
    path = Path(path)
    require(path.is_absolute() and '..' not in path.parts, 'Expected absolute exact path')
    require(not any(p.is_symlink() for p in (path, *path.parents)), 'Symlink in source/output path')
    return path

def checked_bytes(path, expected):
    path = exact_path(path)
    before = path.lstat()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        require(stat.S_ISREG(opened.st_mode), 'Expected retained regular file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            raw = stream.read(16 * 1024 * 1024 + 1)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    def identity(value):
        return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns
    require(identity(before) == identity(opened) == identity(after) == identity(path.lstat()),
            'Retained file changed during read')
    require(len(raw) <= 16 * 1024 * 1024 and sha(raw) == digest(expected),
            'Frozen digest/size differs: ' + str(path))
    return raw

def group_present(pgid):
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    return True

def stop_owned_group(child):
    """Only the fresh process group created for this exact command is signalled."""
    if group_present(child.pid):
        os.killpg(child.pid, signal.SIGTERM)
        until = time.monotonic() + 10
        while group_present(child.pid) and time.monotonic() < until:
            child.poll()
            time.sleep(0.1)
        if group_present(child.pid):
            os.killpg(child.pid, signal.SIGKILL)
    if child.poll() is None:
        child.wait(timeout=10)
    until = time.monotonic() + 5
    while group_present(child.pid) and time.monotonic() < until:
        time.sleep(0.1)
    require(not group_present(child.pid), 'Owned process group remains; inspect exact group')

def raw_file(path):
    path = exact_path(path)
    before = path.lstat()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        require(stat.S_ISREG(opened.st_mode), 'Expected regular file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            raw = stream.read(16 * 1024 * 1024 + 1)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    def identity(value):
        return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_mode
    require(identity(before) == identity(opened) == identity(after) == identity(path.lstat()), 'File changed during read')
    require(len(raw) <= 16 * 1024 * 1024, 'File exceeds bound')
    return raw

def write_record(path, value):
    raw = (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()
    path = exact_path(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
    require(raw_file(path) == raw, 'Exclusive output readback differs')
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def guards():
    """The explicit selected-source bootstrap already authenticated these exact extracted functions."""
    return None
