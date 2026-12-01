#!/usr/bin/env python3
"""Prepare one synthetic role/definition reviewed-context contrast.

Issues220/228/267;2026-12-01. Inputs: owned current module/tests and absent private
output. Outputs: exact beforeimages, one guard mutant and import-adapted tests.
No original edit, source acquisition, execution, canonical write or admission.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from pathlib import Path


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    before = path.lstat()
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError('Expected exact regular source')
        with os.fdopen(descriptor, 'rb', closefd=False) as handle:
            raw = handle.read(2 * 1024 * 1024 + 1)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    current = path.lstat()
    identities = [(v.st_dev, v.st_ino, v.st_size, v.st_mtime_ns) for v in (before, after, current)]
    if not identities[0] == identities[1] == identities[2] or not 0 < len(raw) <= 2 * 1024 * 1024:
        raise ValueError('Source changed or exceeds bound')
    return raw


def exclusive(path, raw):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'wb') as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    if read(path) != raw:
        raise ValueError('Contrast readback differs')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root, output = args.root.absolute(), args.output.absolute()
    if '..' in root.parts or '..' in output.parts or not root.is_dir():
        raise ValueError('Expected exact owned root')
    if any(path.is_symlink() for path in (root, *root.parents, output, *output.parents)):
        raise ValueError('Symlink contrast path refused')
    if not output.is_relative_to(root / 'scripts/adhoc/.temp'):
        raise ValueError('Contrast must stay in owned private source subtree')
    module = root / 'src/edgemech/authority_role_definition_candidate.py'
    tests = root / 'tests/test_authority_role_definition_candidate.py'
    source, test_source = read(module), read(tests)
    guard = '    require(canonical(binding["definition_replay"]) == canonical(definition_replay), "Reviewed definition/context replay differs")'
    if source.decode().count(guard) != 1:
        raise ValueError('Expected one reviewed definition/context equality boundary')
    mutant = source.decode().replace(guard, '    pass  # MUTANT: reviewed definition/context equality omitted')
    import_line = 'from edgemech import authority_role_definition_candidate as module'
    if test_source.decode().count(import_line) != 1:
        raise ValueError('Expected one exact candidate import')
    replacement = ('import importlib.util\nimport sys\nfrom pathlib import Path\n'
                   "_spec = importlib.util.spec_from_file_location('edgemech.authority_role_definition_mutant', "
                   "Path(__file__).with_name('mutant.py'))\nmodule = importlib.util.module_from_spec(_spec)\n"
                   'sys.modules[_spec.name] = module\n_spec.loader.exec_module(module)')
    output.mkdir(parents=True)
    artifacts = {'source.before.py': source, 'tests.before.py': test_source, 'mutant.py': mutant.encode(),
                 'test_mutant.py': test_source.decode().replace(import_line, replacement).encode()}
    pins = {}
    for name, raw in artifacts.items():
        exclusive(output / name, raw)
        pins[name] = {'bytes': len(raw), 'sha256': sha(raw)}
    if read(module) != source or read(tests) != test_source:
        raise ValueError('Original source changed during preparation')
    record = {'date': '2026-12-01', 'scope': 'Offline synthetic reviewed-context contrast',
              'expected': 'Four stale definition/context tests fail DID NOT RAISE; two actual positive controls pass',
              'selection': 'changed_definition_or_restrictive_context_cannot_rebind_old_review or positive_actual_dual_identifier_replay_preserves_original_and_false_flags or positive_complete_context_contains_comments_annotations_and_named_restrictions',
              'files': pins, 'originals_unchanged': True, 'producer_sha256': sha(read(Path(__file__)))}
    exclusive(output / 'MANIFEST.json', (json.dumps(record, indent=2, sort_keys=True) + '\n').encode())
    print(json.dumps(record, sort_keys=True))


if __name__ == '__main__':
    main()
