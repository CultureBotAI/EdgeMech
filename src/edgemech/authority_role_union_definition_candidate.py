"""Explicit opt-in union role binder candidate; issues220/228/267,2026-12-02.
All old binder gates are retained; no default dispatch, trust or native admission.
"""
from . import authority_role_definition_candidate as legacy

PROFILE = "edgemech-role-definition-union-binding-result/v1-candidate"
BINDING_PROFILE = "edgemech-role-definition-union-binding/v1-candidate"
POLICY_PROFILE = "edgemech-role-definition-union-policy/v1-candidate"
RoleDefinitionError = legacy.RoleDefinitionError
document = legacy.document
closed = legacy.closed
text = legacy.text
canonical = legacy.canonical
digest = legacy.digest

def bind_role_definition_candidate(*, packet_raw, packet_path, packet_sha256, input_bytes, source_raw, bridge_raw, binding_raw, binding_sha256, policy_raw, policy_sha256, explanation) -> dict:
    """Bind actual replay to independently caller-pinned candidate review/policy.

    A synthetic namespace witness exercises this interface only. Hash equality
    does not establish registry authority, origin, authorship or registration.
    No original-role identifier is rewritten to its distinct source entity.
    """
    binding = legacy.document(binding_raw, binding_sha256)
    policy = legacy.document(policy_raw, policy_sha256)
    legacy.closed(binding, {'profile', 'status', 'binding_id', 'evidence_id', 'packet_binding', 'original_field', 'original_role', 'original_id', 'source_entity', 'source', 'bridge', 'definition_replay', 'capabilities', 'explanation', 'version_role', 'original_generating_version'}, 'reviewed candidate binding')
    legacy.closed(policy, {'profile', 'status', 'binding_sha256', 'original_field', 'original_role', 'bridge', 'source_identity', 'ontology_iri', 'capabilities'}, 'caller policy')
    legacy.require(binding['profile'] == BINDING_PROFILE and policy['profile'] == POLICY_PROFILE and (binding['status'] == policy['status'] == 'PROPOSED_UNREGISTERED'), 'Unregistered candidate profiles required')
    legacy.require(policy['binding_sha256'] == binding_sha256, 'Policy does not bind this reviewed candidate')
    legacy.require(binding['original_field'] == policy['original_field'] == 'relation' and binding['original_role'] == policy['original_role'] == 'predicate', 'Original relation field/role required')
    for name in ('binding_id', 'evidence_id', 'original_id'):
        legacy.text(binding[name], name)
    try:
        actual_packet = legacy.original.derive_source_binding(packet_raw, packet_path=packet_path, packet_sha256=packet_sha256, input_bytes=input_bytes)
    except legacy.CurationError as error:
        raise legacy.RoleDefinitionError(str(error)) from error
    legacy.require(legacy.canonical(actual_packet) == legacy.canonical(binding['packet_binding']), 'Actual original packet closure differs')
    legacy.require(binding['original_id'] == actual_packet['original_fields']['relation'], 'Original relation identifier differs')
    source, bridge = (binding['source'], binding['bridge'])
    legacy.closed(source, {'identity', 'reference', 'sha256', 'ontology_iri', 'version_iri'}, 'retained source')
    legacy.closed(bridge, {'identity', 'reference', 'sha256', 'version', 'namespace'}, 'retained bridge')
    legacy.closed(policy['bridge'], {'identity', 'reference', 'sha256', 'version', 'namespace'}, 'policy bridge')
    legacy.require(bridge == policy['bridge'] and source['identity'] == policy['source_identity'] and (source['ontology_iri'] == policy['ontology_iri']), 'Reviewed source/bridge authority binding differs')
    for item in (source, bridge):
        legacy.text(item['identity'], 'source identity')
        legacy.identifier(item['reference'])
    legacy.require(legacy.digest(legacy.bounded(source_raw)) == legacy.hash_value(source['sha256']), 'Reviewed authority source bytes changed')
    copied = {item['sha256'] for item in actual_packet['source_instances']}
    legacy.require(source['sha256'] not in copied and legacy.digest(legacy.bounded(bridge_raw)) not in copied, 'Source or bridge is a retained original-source copy')
    legacy.require(source['sha256'] != bridge['sha256'], 'Bridge witness cannot be the definition document')
    bridge_replay = legacy.replay_bridge(bridge_raw, bridge['sha256'], binding['original_id'], binding['source_entity'])
    legacy.require(all((bridge_replay[name] == bridge[name] for name in ('identity', 'version', 'namespace'))), 'Actual bridge identity/version differs')
    definition_replay = legacy.replay_definition_context_union_candidate(source_raw, binding['source_entity'])
    legacy.require(definition_replay.get('profile') == legacy.UNION_CONTEXT_PROFILE and definition_replay.get('extent') == legacy.UNION_CONTEXT_EXTENT, 'Explicit union replay profile and extent required')
    legacy.require(definition_replay['ontology_iri'] == source['ontology_iri'] and definition_replay['version_iri'] == source['version_iri'], 'Retained ontology/version differs')
    legacy.require(legacy.canonical(binding['definition_replay']) == legacy.canonical(definition_replay), 'Reviewed definition/context replay differs')
    capabilities = binding['capabilities']
    legacy.require(type(capabilities) is list and capabilities and all((type(v) is str and v in legacy.CAPABILITIES for v in capabilities)) and (len(capabilities) == len(set(capabilities))) and (capabilities == policy['capabilities']), 'Unsupported or unreviewed capability')
    legacy.require(binding['version_role'] == 'inspected_retained_release' and binding['original_generating_version'] == 'NOT_ESTABLISHED', 'Generating version is not established')
    legacy.closed(explanation, {'author_id', 'authorship', 'text'}, 'authored explanation')
    legacy.closed(binding['explanation'], {'author_id', 'authorship', 'text_sha256'}, 'reviewed explanation')
    legacy.text(explanation['text'], 'authored explanation')
    legacy.text(explanation['author_id'], 'declared author')
    legacy.require(explanation['authorship'] == binding['explanation']['authorship'] == 'independently_authored_declared' and explanation['author_id'] == binding['explanation']['author_id'] and (legacy.digest(explanation['text'].encode()) == legacy.hash_value(binding['explanation']['text_sha256'])), 'Reviewed explanation differs')
    return {'profile': PROFILE, 'status': 'UNQUALIFIED_ROLE_DEFINITION_REPLAY_CANDIDATE', 'binding_id': binding['binding_id'], 'evidence_id': binding['evidence_id'], 'occurrence_id': actual_packet['occurrence_id'], 'packet_binding': actual_packet, 'original_field': 'relation', 'original_role': 'predicate', 'original_id': binding['original_id'], 'source_entity': binding['source_entity'], 'bridge_replay': bridge_replay, 'definition_replay': definition_replay, 'definition_replay_sha256': legacy.digest(legacy.canonical(definition_replay)), 'binding_sha256': binding_sha256, 'policy_sha256': policy_sha256, 'declared_explanation': dict(explanation), 'replayed_capabilities': list(capabilities), 'qualified_capabilities': [], 'bridge_authority_authenticated': False, 'independent_origin': 'NOT_ESTABLISHED', 'original_generating_version': 'NOT_ESTABLISHED', 'complete_definition_coverage': False, 'registered_protocol': False, 'runtime_admitted': False, 'native_capability_enabled': False, 'native_admission': False, 'scientific_approval': False, 'calibration_credit': 0, 'production_credit': 0, 'literal_quote_credit': 0}
