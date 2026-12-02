"""Synthetic-only union parser controls; issues220/228/267; 2026-12-02.
No real source bodies, qualification, worker roots or native operations.
The runner supplies the proposed module as subject; baseline stays unchanged.
"""

import copy
import unittest

from edgemech import authority_role_definition_candidate as subject

E = "https://example.invalid/selected"
P = "https://example.invalid/parent"
D1 = "https://example.invalid/domain-one"
D2 = "https://example.invalid/domain-two"
D3 = "https://example.invalid/domain-three"
R = "https://example.invalid/range"
EXTERNAL = "https://example.invalid/uninspected"
VERSION = "https://example.invalid/release-one"
MEMBER = '<rdf:Description rdf:about="{}"/>'


def union(field="domain", members=(D1, D2, D3)):
    return (
        "<rdfs:"
        + field
        + '><owl:Class><owl:unionOf rdf:parseType="Collection">'
        + "".join(MEMBER.format(x) for x in members)
        + "</owl:unionOf></owl:Class></rdfs:"
        + field
        + ">"
    )


def named(field, entity):
    return "<rdfs:" + field + ' rdf:resource="' + entity + '"/>'


def fixture(domain=None, range_value=None, extra="", members=None, selected_extra=""):
    if domain is None:
        domain = named("domain", D1)
    if range_value is None:
        range_value = named("range", R)
    if members is None:
        members = "".join(
            '<owl:Class rdf:about="'
            + x
            + '"><rdfs:label>Fixture class '
            + str(i)
            + '</rdfs:label><rdfs:seeAlso rdf:resource="'
            + EXTERNAL
            + '"/></owl:Class>'
            for i, x in enumerate((D1, D2, D3, R))
        )
    return (
        '<rdf:RDF xmlns:rdf="'
        + subject.RDF
        + '" xmlns:rdfs="'
        + subject.RDFS
        + '" xmlns:owl="'
        + subject.OWL
        + '" xmlns:obo="http://purl.obolibrary.org/obo/" xmlns:ex="https://example.invalid/annotation/">'
        '<owl:Ontology rdf:about="https://example.invalid/ontology"><owl:versionIRI rdf:resource="'
        + VERSION
        + '"/></owl:Ontology>'
        '<owl:ObjectProperty rdf:about="'
        + E
        + '"><rdfs:label>Fixture property</rdfs:label><rdfs:subPropertyOf rdf:resource="'
        + P
        + '"/>'
        + domain
        + range_value
        + "<obo:IAO_0000115>Fixture definition.</obo:IAO_0000115>"
        + selected_extra
        + "</owl:ObjectProperty>"
        '<owl:ObjectProperty rdf:about="'
        + P
        + '"><rdfs:label>Fixture parent</rdfs:label></owl:ObjectProperty>'
        + members
        + '<owl:Axiom><owl:annotatedSource rdf:resource="'
        + E
        + '"/><owl:annotatedProperty rdf:resource="'
        + subject.DEFINITION
        + '"/><owl:annotatedTarget>Fixture definition.</owl:annotatedTarget></owl:Axiom>'
        + extra
        + "</rdf:RDF>"
    ).encode()


def replay(raw):
    return subject.replay_definition_context_union_candidate(raw, E)


class UnionCandidateTests(unittest.TestCase):
    def refuse(self, raw, match=None):
        with self.assertRaises(subject.RoleDefinitionError) as cm:
            replay(raw)
        if match:
            self.assertIn(match, str(cm.exception))

    def test_named_only_exact_old_result(self):
        raw = fixture()
        self.assertEqual(
            subject.canonical(replay(raw)),
            subject.canonical(subject.replay_definition_context(raw, E)),
        )
        self.assertNotIn("profile", replay(raw))

    def test_domain_and_range_positive_and_old_refusal(self):
        for field in ("domain", "range"):
            with self.subTest(field=field):
                raw = fixture(
                    domain=union() if field == "domain" else None,
                    range_value=union("range", (D3, D1)) if field == "range" else None,
                )
                got = replay(raw)
                self.assertEqual(got["profile"], subject.UNION_CONTEXT_PROFILE)
                self.assertEqual(got["extent"], subject.UNION_CONTEXT_EXTENT)
                self.assertNotIn("direct_restrictive_links", got)
                members = [D1, D2, D3] if field == "domain" else [D3, D1]
                self.assertEqual(
                    got["direct_restrictive_expressions"][field],
                    [{"kind": "anonymous_union", "members": members}],
                )
                contexts = [x for x in got["context"] if x["role"] == field + "_union_member"]
                self.assertEqual([x["entity"] for x in contexts], members)
                self.assertEqual([x["member_index"] for x in contexts], list(range(len(members))))
                self.assertTrue(all(x["node"]["children"] for x in contexts))
                self.assertEqual(got["source_sha256"], subject.digest(raw))
                self.assertEqual(got["version_iri"], VERSION)
                self.assertFalse(got["qualification_issued"])
                self.assertFalse(got["native_admission"])
                self.assertEqual(got["shared_schema_compatibility"], "NOT_ESTABLISHED")
                self.assertIn({"iri": EXTERNAL, "inspected": False}, got["external_references"])
                self.assertNotIn({"iri": D1, "inspected": False}, got["external_references"])
                with self.assertRaisesRegex(subject.RoleDefinitionError, "Expected direct named"):
                    subject.replay_definition_context(raw, E)

    def test_distinct_domain_and_range_occurrences_not_deduplicated(self):
        got = replay(fixture(union(), union("range", (D3, D1))))
        rows = [x for x in got["context"] if x["entity"] == D1]
        self.assertEqual([x["role"] for x in rows], ["domain_union_member", "range_union_member"])
        self.assertEqual([x["member_index"] for x in rows], [0, 1])

    def test_duplicate_member_and_duplicate_assertion_refuse(self):
        self.refuse(fixture(union(members=(D1, D1))), "Duplicate union member")
        self.refuse(fixture(union() + union()), "mixed")
        self.refuse(fixture(union() + named("domain", D1)), "mixed")
        self.refuse(fixture(union(), named("range", R) * 2), "Duplicate restrictive")

    def test_unsupported_union_shapes(self):
        good = union()
        changes = [
            good.replace("unionOf", "intersectionOf"),
            good.replace("unionOf", "complementOf"),
            good.replace("unionOf", "oneOf"),
            good.replace("unionOf", "Restriction"),
            good.replace('parseType="Collection"', 'parseType="Resource"'),
            good.replace('parseType="Collection"', 'parseType="Literal"'),
            good.replace('parseType="Collection"', ""),
            good.replace("<rdfs:domain>", '<rdfs:domain rdf:resource="' + D1 + '">'),
            good.replace("<owl:Class>", '<owl:Class rdf:nodeID="blank">'),
            good.replace("<owl:Class>", '<owl:Class rdf:about="' + D1 + '">'),
            good.replace("<owl:Class>", '<owl:Class xml:lang="en">'),
            good.replace("<owl:Class>", "<owl:Class>text"),
            good.replace("</owl:Class>", "</owl:Class>tail"),
            good.replace("<owl:unionOf", "<!-- structural comment --><owl:unionOf"),
            good.replace("</owl:unionOf>", "</owl:unionOf><owl:unionOf/>"),
            good.replace("</rdfs:domain>", "</rdfs:domain>tail"),
            good.replace("<rdf:Description", "mixed<rdf:Description", 1),
            good.replace(MEMBER.format(D1), MEMBER.format(D1) + "tail"),
            good.replace(
                MEMBER.format(D1),
                '<rdf:Description rdf:about="'
                + D1
                + '"><rdfs:label>inline</rdfs:label></rdf:Description>',
            ),
            good.replace(MEMBER.format(D1), '<rdf:Description rdf:nodeID="blank"/>'),
            good.replace(MEMBER.format(D1), '<rdf:Description rdf:about="relative"/>'),
            good.replace(MEMBER.format(D1), '<owl:Class rdf:about="' + D1 + '"/>'),
            good.replace(MEMBER.format(D1), '<rdf:first rdf:resource="' + D1 + '"/>'),
        ]
        for i, value in enumerate(changes):
            with self.subTest(shape=i):
                self.refuse(fixture(value))
        for count in (0, 1, 129):
            with self.subTest(count=count):
                self.refuse(
                    fixture(
                        union(
                            members=tuple(
                                "https://example.invalid/m" + str(i) for i in range(count)
                            )
                        )
                    )
                )

    def test_wrong_location_and_nested_union_refuse(self):
        self.refuse(fixture(union().replace("rdfs:domain", "rdfs:subPropertyOf")))
        self.refuse(
            fixture(union(), selected_extra="<ex:annotation>" + union() + "</ex:annotation>"),
            "outside",
        )
        raw = fixture(union()).replace(
            ("<rdfs:label>Fixture class 0</rdfs:label>").encode(),
            ("<rdfs:label>Fixture class 0</rdfs:label>" + union()).encode(),
        )
        self.refuse(raw, "outside")

    def test_member_closure_missing_wrong_kind_duplicate_and_cycle(self):
        raw = fixture(union())
        start = raw.index(('<owl:Class rdf:about="' + D2 + '">').encode())
        end = raw.index(b"</owl:Class>", start) + len(b"</owl:Class>")
        self.refuse(raw[:start] + raw[end:], "Missing")
        class_node = raw[start:end]
        self.refuse(
            raw.replace(class_node, class_node.replace(b"owl:Class", b"owl:ObjectProperty")),
            "kind differs",
        )
        self.refuse(raw.replace(class_node, class_node * 2), "Duplicate named")
        self.refuse(fixture(union(members=(D1, E))), "cyclic")

    def test_hidden_member_declarations_and_bare_reference(self):
        for entity in (D1, D2, D3):
            with self.subTest(entity=entity):
                self.refuse(
                    fixture(
                        union(),
                        extra='<ex:hidden><owl:Class rdf:about="'
                        + entity
                        + '"><rdfs:label>hidden</rdfs:label></owl:Class></ex:hidden>',
                    ),
                    "out-of-extent",
                )
                self.refuse(
                    fixture(
                        union(),
                        extra='<ex:hidden><owl:ObjectProperty rdf:about="'
                        + entity
                        + '"/></ex:hidden>',
                    ),
                    "out-of-extent",
                )
        got = replay(
            fixture(union(), extra="<ex:reference>" + MEMBER.format(D1) + "</ex:reference>")
        )
        self.assertEqual(got["profile"], subject.UNION_CONTEXT_PROFILE)

    def test_hidden_selected_parent_ontology_and_axiom(self):
        for entity, kind in (
            (E, "ObjectProperty"),
            (P, "ObjectProperty"),
            ("https://example.invalid/ontology", "Ontology"),
        ):
            with self.subTest(entity=entity):
                self.refuse(
                    fixture(
                        union(),
                        extra="<ex:hidden><owl:"
                        + kind
                        + ' rdf:about="'
                        + entity
                        + '"><rdfs:label>hidden</rdfs:label></owl:'
                        + kind
                        + "></ex:hidden>",
                    ),
                    "out-of-extent",
                )
        self.refuse(
            fixture(
                union(),
                extra='<ex:hidden><owl:Axiom><owl:annotatedSource rdf:resource="'
                + E
                + '"/></owl:Axiom></ex:hidden>',
            ),
            "out-of-extent",
        )

    def test_version_and_xml_guards(self):
        raw = fixture(union())
        for modified in (
            raw.replace(b"<owl:versionIRI ", b"<ex:outer><owl:versionIRI ").replace(
                (VERSION + '"/>').encode(), (VERSION + '"/></ex:outer>').encode()
            ),
            raw.replace(
                (VERSION + '"/>').encode(),
                (VERSION + '"/><owl:versionIRI rdf:resource="' + VERSION + '"/>').encode(),
            ),
            raw.replace(b"<rdf:RDF", b"<!DOCTYPE rdf:RDF><rdf:RDF", 1),
            raw.replace(b"<rdf:RDF", b"<?other value?><rdf:RDF", 1),
        ):
            with self.subTest(xml=modified[:35]):
                self.refuse(modified)

    def test_namespace_aliases_follow_expanded_names(self):
        raw = fixture(union())
        aliased = (
            raw.replace(b"xmlns:owl=", b"xmlns:alias=")
            .replace(b"<owl:", b"<alias:")
            .replace(b"</owl:", b"</alias:")
        )
        got = replay(aliased)
        self.assertEqual(
            got["direct_restrictive_expressions"], replay(raw)["direct_restrictive_expressions"]
        )
        self.assertEqual(got["context_sha256"], replay(raw)["context_sha256"])
        self.refuse(
            aliased.replace(b"<alias:unionOf", b"<alias:intersectionOf").replace(
                b"</alias:unionOf", b"</alias:intersectionOf"
            )
        )

    def test_property_chain_and_swrl_rules_unchanged(self):
        chain = (
            '<owl:propertyChainAxiom rdf:parseType="Collection">'
            + MEMBER.format(E)
            + MEMBER.format(EXTERNAL)
            + "</owl:propertyChainAxiom>"
        )
        variable = '<rdf:Description rdf:about="urn:swrl:var#fixture"><rdf:type rdf:resource="http://www.w3.org/2003/11/swrl#Variable"/></rdf:Description>'
        raw = fixture(union(), extra=variable).replace(
            b"<rdfs:label>Fixture parent</rdfs:label>",
            (chain + "<rdfs:label>Fixture parent</rdfs:label>").encode(),
        )
        got = replay(raw)
        self.assertIn({"iri": EXTERNAL, "inspected": False}, got["external_references"])
        self.refuse(raw.replace(b"swrl#Variable", b"swrl#Other"))

    def test_stale_inner_context_rejects_after_outer_hash_refresh(self):
        raw = fixture(union())
        old = replay(raw)
        changes = [
            raw.replace(b"Fixture class 0", b"Changed member annotation"),
            fixture(union(members=(D2, D1, D3))),
            raw.replace(b"<owl:Class><owl:unionOf", b"<owl:Class>  <owl:unionOf"),
            raw.replace(b"Fixture definition.", b"Changed definition."),
            raw.replace(b"Fixture property", b"Changed selected annotation"),
            raw.replace(b"</owl:Axiom>", b"<ex:note>New selected axiom text</ex:note></owl:Axiom>"),
            raw.replace(VERSION.encode(), b"https://example.invalid/release-two"),
        ]
        for i, changed in enumerate(changes):
            with self.subTest(change=i):
                expected = copy.deepcopy(old)
                expected["source_sha256"] = subject.digest(changed)
                with self.assertRaisesRegex(subject.RoleDefinitionError, "Reviewed prospective"):
                    subject.verify_definition_context_union_candidate(changed, E, expected)

    def test_omission_and_typed_inner_tampering_reject(self):
        raw = fixture(union())
        good = replay(raw)
        bad = []
        x = copy.deepcopy(good)
        del x["direct_restrictive_expressions"]
        bad.append(x)
        x = copy.deepcopy(good)
        x["context"] = [r for r in x["context"] if r["role"] != "domain_union_member"]
        bad.append(x)
        x = copy.deepcopy(good)
        x["external_references"] = []
        bad.append(x)
        x = copy.deepcopy(good)
        x["extent"] = (
            "full_selected_property_and_direct_named_parent_domain_range_nodes_and_selected_axioms"
        )
        bad.append(x)
        x = copy.deepcopy(good)
        x["profile"] = "edgemech-role-definition-candidate/v0"
        bad.append(x)
        for value in (0.0, False):
            x = copy.deepcopy(good)
            next(r for r in x["context"] if r["role"] == "domain_union_member")["member_index"] = (
                value
            )
            bad.append(x)
        for i, x in enumerate(bad):
            with self.subTest(tampering=i):
                with self.assertRaisesRegex(subject.RoleDefinitionError, "Reviewed prospective"):
                    subject.verify_definition_context_union_candidate(raw, E, x)
        self.assertEqual(subject.verify_definition_context_union_candidate(raw, E, good), good)

    def test_generic_collection_parser_is_not_widened(self):
        node = subject.ET.fromstring(
            (
                '<owl:unionOf xmlns:owl="'
                + subject.OWL
                + '" xmlns:rdf="'
                + subject.RDF
                + '" rdf:parseType="Collection">'
                + MEMBER.format(D1)
                + MEMBER.format(D2)
                + "</owl:unionOf>"
            ).encode()
        )
        with self.assertRaises(subject.RoleDefinitionError):
            subject.collection_shape(node)
        with self.assertRaises(subject.RoleDefinitionError):
            subject.node_value(node)
