"""Check derived BacDive JSON (#305, 2026-12-08). The worker CLI forwards checked stdin to stdout."""

import json
import sys


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key in citation artifact: {key}")
        result[key] = value
    return result


def load_artifact_json(data):
    return json.loads(data, object_pairs_hook=_unique_keys)


if __name__ == "__main__":
    json.dump(load_artifact_json(sys.stdin.buffer.read()), sys.stdout)
