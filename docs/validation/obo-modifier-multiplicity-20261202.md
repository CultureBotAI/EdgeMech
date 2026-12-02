# Ordered OBO trailing modifiers — proposed validation

The definition reader previously rejected repeated trailing-modifier keys after constructing an ordered list. This change removes only that uniqueness assertion, preserving every key/value occurrence and fingerprint. Duplicate xrefs, malformed literals or suffixes, identity/version checks and required context remain guarded. The OBO1.2 trailing-modifier syntax and the1.4 working-draft qualifier grammar describe lists; this does not establish the semantics of every combination.

A retained diagnostic returned matching identifier/direct-parent facts, then refused the definition at the uniqueness check. The original source and partial attempt remain unchanged. The candidate has not been replayed on that retained source.

Focused synthetic tests preserve distinct values, identical repeated pairs, order and multiplicity. The exact old source failed the three new positive distinctions and passed19 controls; the candidate passed22. The existing distinct-key complete result stayed byte-identical. Final lint passed. Initial import-style and test-origin setup refusals are recorded in the companion JSON. No completed full-suite result is claimed for this candidate.

The change alters implementation fingerprints. Subsequent runtime, preparation, qualification-policy and package bindings require actual observation and independent selection; historical bindings are not restamped. No source normalization, new quotation permission, scientific approval, native admission or calibration/production credit follows from these engineering results.

Refs: #220, #228, #267.
