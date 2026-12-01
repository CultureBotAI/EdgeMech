"""Invoke one explicitly bound local action; no inputs or authority are created.

Issues220/228/267. Supply the same required arguments as
``python -m edgemech.occurrence_profile``. An actual canary requires a separately
reviewed input/persistence root, runtime, action binding and result inspection.
This caller does not adopt a native profile or select a scientific case.
"""

from edgemech.occurrence_profile import main

if __name__ == "__main__":
    raise SystemExit(main())
