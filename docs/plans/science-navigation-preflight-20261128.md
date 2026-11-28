# Science-package navigation preflight

Issue #253 records a mismatch between the initial package builder's read-only
plan and its later native invocation check. A nonempty subset of pinned evidence
can omit a case-linked ID, pass the plan, and fail after package reservation and
manifest writes. Related work remains governed by #220, #170 and #228.

Add the existing native case-evidence navigation invariant to the planning path,
before reservation. Keep the downstream check and all scientific requirements.
Retain the mechanical-packet exception and allow unassociated authority inputs
to remain coordinator-only. Do not silently drop IDs or expose private content.

Validate both plan and write refusal using synthetic case-linked authority and
paper inputs. Preserve four meaningful pre-fix failures in a fresh process, then
run focused and complete suites, contracts, lint, canonical append-only checks
against the actual base and offline builds on the final candidate. Retain exact
executed source/test hashes and obtain independent review before publication.

The actual base is fa79c6a8c7422998857e80814f621837fc7538d1. Preserve its complete
canonical set and the original evidence branches. The prior source-input freeze
and runtime remain immutable; this prospective repair does not restamp their
receipts. Any later use needs an explicit reviewed successor runtime/input
binding. No live package mutation, source-freeze replay, reviewer launch,
scientific SAVE/scoring, provider request, merge or release is part of this fix.
