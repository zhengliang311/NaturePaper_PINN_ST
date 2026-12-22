"""Static dedicated-R45 provider configuration with no transaction authority.

This module freezes one fail-closed RFC 3161 provider profile from an exact
provider-unconfigured validator identity and an exact, offline-replayed R45
material observation.  It performs no request construction, nonce generation,
transport, response parsing, CMS or PKI validation, report issuance, cadence-plan
binding, research execution, or scientific assessment.

``provider_configured`` means only that the candidate endpoint, protocol,
certificate-path, revocation, and resource predicates are completely selected.
Every operational, validation, authorization, and scientific state remains false.
The profile is therefore not an executable validator or an external time anchor.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, Final

from . import fh1_external_anchor_rfc3161_plan_v02 as plan_v02
from . import fh1_external_anchor_rfc3161_r45_provider_material_v01 as material_v01

R45_CONFIGURED_PROVIDER_PROFILE_V03_SCHEMA_VERSION: Final = (
    "FH1-RFC3161-R45-CONFIGURED-PROVIDER-PROFILE-v0.3"
)
R45_CONFIGURED_PROVIDER_PROFILE_ID: Final = "GLOBALSIGN-DEDICATED-R45-CODESIGN-STRICT-OFFLINE-v0.3"
R45_CONFIGURATION_STATE: Final = "PROVIDER_CONFIGURED_TRANSACTION_UNEXECUTED"

R45_TIMESTAMP_SERVICE_URI: Final = "http://timestamp.globalsign.com/tsa/r45standard"
R45_TSA_POLICY_OID: Final = "1.3.6.1.4.1.4146.2.3.2.2"

SHA256_OID: Final = "2.16.840.1.101.3.4.2.1"
SHA384_OID: Final = "2.16.840.1.101.3.4.2.2"
SHA384_WITH_RSA_OID: Final = "1.2.840.113549.1.1.12"
PKCS7_SIGNED_DATA_OID: Final = "1.2.840.113549.1.7.2"
TST_INFO_CONTENT_TYPE_OID: Final = "1.2.840.113549.1.9.16.1.4"
CMS_CONTENT_TYPE_ATTRIBUTE_OID: Final = "1.2.840.113549.1.9.3"
CMS_MESSAGE_DIGEST_ATTRIBUTE_OID: Final = "1.2.840.113549.1.9.4"
CMS_ALGORITHM_PROTECTION_ATTRIBUTE_OID: Final = "1.2.840.113549.1.9.52"
ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID: Final = "1.2.840.113549.1.9.16.2.47"
TIMESTAMPING_EKU_OID: Final = "1.3.6.1.5.5.7.3.8"

MAX_CONFIGURED_PROVIDER_PROFILE_BYTES: Final = 64 * 1024
MAX_DEPENDENCY_PROFILE_BYTES: Final = 512 * 1024
MAX_TIMESTAMP_REQUEST_DER_BYTES: Final = 16 * 1024
MAX_TIMESTAMP_RESPONSE_BYTES: Final = 256 * 1024
MAX_TST_INFO_DER_BYTES: Final = 16 * 1024
MAX_CERTIFICATE_COUNT: Final = 4
MAX_CERTIFICATE_DER_BYTES: Final = 64 * 1024
MAX_CERTIFICATE_AGGREGATE_DER_BYTES: Final = 256 * 1024
REQUIRED_CRL_COUNT: Final = 2
MAX_CRL_DER_BYTES: Final = 512 * 1024
MAX_CRL_AGGREGATE_DER_BYTES: Final = 1024 * 1024
MAX_TRANSACTION_EVIDENCE_BYTES: Final = 4 * 1024 * 1024
MIN_DYNAMIC_SIGNER_RSA_BITS: Final = 3072
MAX_DYNAMIC_SIGNER_RSA_BITS: Final = 4096
MAX_SIGNATURE_OCTETS: Final = 8 * 1024
MAX_SERIAL_NUMBER_OCTETS: Final = 32

_PROFILE_PROVENANCE = object()

_TRUE_STATE_FIELDS: Final = ("provider_configured",)
_FALSE_STATE_FIELDS: Final = (
    "provider_profile_authorized",
    "prospective_plan_bound",
    "transaction_artifact_schemas_bound",
    "network_submission_allowed",
    "network_acquisition_allowed",
    "crl_acquisition_allowed",
    "network_activity",
    "timestamp_request_generated",
    "timestamp_response_observed",
    "rfc3161_transaction_observed",
    "dynamic_signer_status_evaluated",
    "crl_currentness_evaluated",
    "timestamp_token_validated",
    "validation_performed",
    "report_issuance_allowed",
    "report_issued",
    "external_anchor_validated",
    "authorization_issued",
    "research_execution_allowed",
    "production_qualified",
    "dynamic_response_profile_empirically_confirmed",
    "scientific_claim_authorized",
    "cross_machine_pooling_allowed",
)

_MATERIAL_ARTIFACT_SPECS: Final = (
    ("retrieval_record_json_bytes", "NONPROJECT_RETRIEVAL_RECORD"),
    (
        "timestamping_root_r45_self_signed_der",
        material_v01.DEDICATED_TIMESTAMPING_ROOT_R45,
    ),
    (
        "offline_r45_timestamping_ca_2025_der",
        material_v01.OFFLINE_R45_TIMESTAMPING_CA_2025,
    ),
    ("dynamic_signer_issuer_crl_der", material_v01.DYNAMIC_SIGNER_STATUS_CRL),
    ("offline_ca_issuer_crl_der", material_v01.OFFLINE_CA_STATUS_CRL),
    (
        "timestamping_root_r45_by_r6_der",
        material_v01.INERT_R45_BY_R6_CROSS_CERTIFICATE,
    ),
    ("globalsign_root_r6_der", material_v01.INERT_R6_ROOT_CERTIFICATE),
)
_MATERIAL_ARTIFACT_KEYS: Final = tuple(spec[0] for spec in _MATERIAL_ARTIFACT_SPECS)

_PROFILE_KEYS: Final = {
    "schema_version",
    "provider_profile_id",
    "configuration_state",
    "base_validator_profile_schema_version",
    "base_validator_profile_file_sha256",
    "provider_material_observation_schema_version",
    "provider_material_observation_id",
    "provider_material_observation_file_sha256",
    "provider_material_observation_body_sha256",
    "provider_material_artifacts",
    "transport_profile",
    "crl_acquisition_profile",
    "timestamp_request_profile",
    "timestamp_response_profile",
    "cms_profile",
    "dynamic_signer_profile",
    "primary_certificate_path_profile",
    "embedded_certificate_set_profile",
    "revocation_profile",
    "temporal_profile",
    "future_validation_outcome_profile",
    "resource_limits",
    "execution_profile",
    *_TRUE_STATE_FIELDS,
    *_FALSE_STATE_FIELDS,
    "configured_provider_profile_body_sha256",
}


class FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error(ValueError):
    """Raised when the static configured profile cannot be reproduced."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code: str, message: str) -> None:
    raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error(code, message)


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object, *, name: str) -> bytes:
    try:
        raw = (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            + b"\n"
        )
    except (RecursionError, TypeError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error(
            "CANONICAL_JSON",
            f"{name} is not finite canonical JSON",
        ) from exc
    if not raw or len(raw) > MAX_CONFIGURED_PROVIDER_PROFILE_BYTES:
        _fail("RESOURCE_LIMIT", f"{name} exceeds its byte cap")
    return raw


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("CANONICAL_JSON", f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    _fail("CANONICAL_JSON", f"non-finite JSON constant {value!r}")


def _strict_json(raw: object, *, name: str) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_CONFIGURED_PROVIDER_PROFILE_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        _fail("CANONICAL_JSON", f"{name} must be one bounded LF-terminated JSON object")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error:
        raise
    except (UnicodeDecodeError, ValueError, OverflowError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error(
            "CANONICAL_JSON",
            f"{name} is invalid JSON",
        ) from exc
    if type(value) is not dict:
        _fail("CANONICAL_JSON", f"{name} is not a JSON object")
    if _canonical_json_bytes(value, name=name) != raw:
        _fail("CANONICAL_JSON", f"{name} is not canonical")
    return value


def _exact_dependency_bytes(value: object, *, name: str) -> bytes:
    if type(value) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if not value or len(value) > MAX_DEPENDENCY_PROFILE_BYTES:
        _fail("RESOURCE_LIMIT", f"{name} is empty or oversized")
    return bytes(value)


def _freeze_json_value(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType(
            {str(key): _freeze_json_value(child) for key, child in value.items()}
        )
    if type(value) is list:
        return tuple(_freeze_json_value(child) for child in value)
    return value


def _state_body() -> dict[str, bool]:
    return {
        **{field: True for field in _TRUE_STATE_FIELDS},
        **{field: False for field in _FALSE_STATE_FIELDS},
    }


def _transport_profile() -> dict[str, object]:
    return {
        "timestamp_service_uri": R45_TIMESTAMP_SERVICE_URI,
        "method": "POST",
        "request_media_type": "application/timestamp-query",
        "response_media_type": "application/timestamp-reply",
        "required_http_status": 200,
        "maximum_submission_attempts": 1,
        "connect_timeout_microseconds": 10_000_000,
        "total_timeout_microseconds": 30_000_000,
        "redirect_allowed": False,
        "content_coding_allowed": False,
        "environment_proxy_discovery_allowed": False,
        "credential_submission_allowed": False,
        "caller_header_override_allowed": False,
        "cache_reuse_allowed": False,
        "request_uri_is_trust_anchor": False,
        "http_transport_is_authenticity_evidence": False,
        "http_date_is_authoritative_time": False,
    }


def _crl_acquisition_profile() -> dict[str, object]:
    return {
        "phase": "BOUNDED-EVIDENCE-ACQUISITION-BEFORE-OFFLINE-VALIDATION",
        "method": "GET",
        "response_media_type": "application/pkix-crl",
        "required_http_status": 200,
        "maximum_acquisition_attempts_per_role": 1,
        "connect_timeout_microseconds": 10_000_000,
        "total_timeout_microseconds_per_role": 30_000_000,
        "redirect_allowed": False,
        "content_coding_allowed": False,
        "environment_proxy_discovery_allowed": False,
        "credential_submission_allowed": False,
        "caller_header_override_allowed": False,
        "cache_reuse_allowed": False,
        "exact_response_body_retention_required": True,
        "response_body_sha256_retention_required": True,
        "request_uri_and_transport_diagnostics_retention_required": True,
        "uri_or_http_metadata_confers_authenticity": False,
        "http_date_is_authoritative_time": False,
        "cryptographic_origin_requires_fixed_issuer_signature": True,
        "ordered_roles": [
            {
                "role": material_v01.DYNAMIC_SIGNER_STATUS_CRL,
                "uri": material_v01.R45_DYNAMIC_SIGNER_CRL_URI,
            },
            {
                "role": material_v01.OFFLINE_CA_STATUS_CRL,
                "uri": material_v01.R45_OFFLINE_CA_CRL_URI,
            },
        ],
    }


def _timestamp_request_profile() -> dict[str, object]:
    return {
        "protocol_profile": "RFC3161-RFC5816",
        "request_encoding": "STRICT-DER",
        "request_version": 1,
        "message_imprint_algorithm_oid": SHA256_OID,
        "message_imprint_algorithm_parameters": "EXPLICIT-DER-NULL",
        "message_imprint_preimage": "COMPLETE-CONFIGURED-REQUEST-ENVELOPE-CANONICAL-FILE",
        "tsa_policy_oid": R45_TSA_POLICY_OID,
        "nonce_required": True,
        "nonce_generation": "CSPRNG-CALLER-INACCESSIBLE",
        "nonce_unsigned_magnitude_octets": 16,
        "nonce_first_magnitude_octet_nonzero": True,
        "nonce_positive": True,
        "nonce_reuse_allowed": False,
        "cross_role_nonce_reuse_allowed": False,
        "cert_req": True,
        "extensions_present": False,
    }


def _timestamp_response_profile() -> dict[str, object]:
    return {
        "accepted_pki_statuses": [0],
        "pki_status_string_present": False,
        "pki_fail_info_present": False,
        "timestamp_token_count": 1,
        "outer_response_encoding": "BOUNDED-BER",
        "tst_info_encoding": "STRICT-DER",
        "tst_info_version": 1,
        "tst_info_policy_must_match_request": True,
        "message_imprint_must_match_request": True,
        "nonce_must_match_request": True,
        "accuracy_required": True,
        "minimum_accuracy_microseconds": 1,
        "maximum_accuracy_microseconds": 1_000_000,
        "maximum_gen_time_fractional_digits": 6,
        "ordering_value": False,
        "ordering_field_present": False,
        "tsa_directory_name_required": True,
        "tsa_name_must_match_selected_signer_subject": True,
        "extensions_present": False,
        "local_receive_time_is_authoritative": False,
    }


def _cms_profile() -> dict[str, object]:
    return {
        "content_type_oid": PKCS7_SIGNED_DATA_OID,
        "signed_data_version": 3,
        "encapsulated_content_type_oid": TST_INFO_CONTENT_TYPE_OID,
        "digest_algorithm_oid": SHA384_OID,
        "digest_algorithm_count": 1,
        "digest_algorithm_parameters": "ABSENT",
        "signature_algorithm_oid": SHA384_WITH_RSA_OID,
        "signature_algorithm_parameters": "DER-NULL",
        "signer_info_count": 1,
        "signer_info_version": 1,
        "signer_info_identifier": "ISSUER-AND-SERIAL-NUMBER",
        "signed_attributes_encoding": "STRICT-DER-SET-OF-SORTED-BY-COMPLETE-ATTRIBUTE-DER",
        "exact_signed_attribute_oid_set": [
            CMS_CONTENT_TYPE_ATTRIBUTE_OID,
            CMS_MESSAGE_DIGEST_ATTRIBUTE_OID,
            CMS_ALGORITHM_PROTECTION_ATTRIBUTE_OID,
            ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID,
        ],
        "oid_set_array_order_has_wire_semantics": False,
        "signed_attribute_value_count_each": 1,
        "duplicate_signed_attributes_allowed": False,
        "unsigned_attributes_present": False,
        "embedded_crls_present": False,
        "cms_algorithm_protection_required": True,
        "ess_cert_id_v2_required": True,
        "ess_cert_id_v2_count": 1,
        "ess_cert_id_v2_hash_algorithm": "DEFAULT-SHA256-OMITTED",
        "ess_cert_id_v2_issuer_serial_required": True,
        "sid_ess_hash_ess_issuer_serial_leaf_must_agree": True,
        "content_type_attribute_must_equal_encapsulated_content_type": True,
        "message_digest_attribute_must_equal_sha384_of_exact_tst_info_der": True,
        "cms_algorithm_protection_must_equal_signer_info_algorithms": True,
        "signature_input": "COMPLETE-STRICT-DER-SIGNEDATTRIBUTES-SET-OF-ENCODING",
        "cms_signature_verification_with_selected_leaf_required": True,
    }


def _dynamic_signer_profile() -> dict[str, object]:
    return {
        "certificate_encoding": "STRICT-DER",
        "complete_der_permanently_pinned": False,
        "selected_leaf_embedded_exactly_once": True,
        "selected_leaf_complete_der_retention_required": True,
        "selected_leaf_semantic_fields_retention_required": [
            "serial_number",
            "subject_name_der_sha256",
            "issuer_name_der_sha256",
            "subject_key_identifier",
            "authority_key_identifier",
            "not_before",
            "not_after",
            "extension_profile",
        ],
        "selection_rule": "UNIQUE-SID-AND-ESSCERTIDV2-CONTENT-MATCH",
        "certificate_set_order_used_for_selection": False,
        "issuer_certificate_der_sha256": material_v01.R45_OFFLINE_CA_DER_SHA256,
        "issuer_name_der_must_match": True,
        "aki_must_equal_issuer_ski": True,
        "direct_certificate_signature_required": True,
        "public_key_algorithm": "RSA",
        "minimum_rsa_modulus_bits": MIN_DYNAMIC_SIGNER_RSA_BITS,
        "maximum_rsa_modulus_bits": MAX_DYNAMIC_SIGNER_RSA_BITS,
        "rsa_public_exponent": 65537,
        "serial_number_positive": True,
        "maximum_serial_number_octets": MAX_SERIAL_NUMBER_OCTETS,
        "certificate_signature_algorithm_oid": SHA384_WITH_RSA_OID,
        "certificate_signature_algorithm_parameters": "DER-NULL",
        "subject_rdn_profile": [
            {"oid": "2.5.4.6", "string_type": "PrintableString", "exact_value": "BE"},
            {
                "oid": "2.5.4.10",
                "string_type": "PrintableString",
                "exact_value": "GlobalSign nv-sa",
            },
            {
                "oid": "2.5.4.3",
                "string_type": "PrintableString",
                "ascii_fullmatch": "Globalsign R45 TSA for CodeSign [0-9]{6}",
            },
        ],
        "basic_constraints": {"critical": True, "ca": False},
        "extended_key_usage": {"critical": True, "exact_oid_set": [TIMESTAMPING_EKU_OID]},
        "key_usage": {"critical": True, "exact_true_bits": ["digital_signature"]},
        "certificate_policy_oid_set": ["1.3.6.1.4.1.4146.1.30", "2.23.140.1.4.2"],
        "subject_key_identifier_profile": {
            "required": True,
            "critical": False,
            "octets": 20,
        },
        "authority_key_identifier_profile": {
            "required": True,
            "critical": False,
            "key_identifier_required": True,
            "authority_cert_issuer_present": False,
            "authority_cert_serial_number_present": False,
        },
        "aia_profile": {
            "required": True,
            "critical": False,
            "access_description_count": 2,
            "general_name_type": "uniformResourceIdentifier",
            "ca_issuers_uri": material_v01.R45_OFFLINE_CA_CERTIFICATE_URI.replace(
                "https://", "http://"
            ),
            "ocsp_uri": "http://ocsp.globalsign.com/gsoffliner45timestampca2025",
            "used_for_path_building": False,
        },
        "crl_distribution_point_profile": {
            "required": True,
            "critical": False,
            "distribution_point_count": 1,
            "full_name_uri_count": 1,
            "general_name_type": "uniformResourceIdentifier",
            "uri": material_v01.R45_DYNAMIC_SIGNER_CRL_URI,
            "relative_name_present": False,
            "reasons_present": False,
            "crl_issuer_present": False,
        },
        "exact_extension_oid_set": [
            "1.3.6.1.5.5.7.1.1",
            "2.5.29.14",
            "2.5.29.15",
            "2.5.29.19",
            "2.5.29.31",
            "2.5.29.32",
            "2.5.29.35",
            "2.5.29.37",
        ],
        "critical_extension_oid_set": ["2.5.29.15", "2.5.29.19", "2.5.29.37"],
        "unknown_critical_extensions_allowed": False,
    }


def _primary_path_profile() -> dict[str, object]:
    return {
        "path_id": "DYNAMIC-SIGNER_TO_OFFLINE-R45-CA-2025_TO_DEDICATED-R45-ROOT",
        "ordered_roles": [
            "DYNAMIC_TIMESTAMP_TOKEN_SIGNER",
            material_v01.OFFLINE_R45_TIMESTAMPING_CA_2025,
            material_v01.DEDICATED_TIMESTAMPING_ROOT_R45,
        ],
        "path_certificate_count": 3,
        "fixed_offline_ca_der_sha256": material_v01.R45_OFFLINE_CA_DER_SHA256,
        "fixed_dedicated_root_der_sha256": material_v01.R45_DEDICATED_ROOT_DER_SHA256,
        "fixed_certificate_semantics_revalidation_required": True,
        "dedicated_root_self_signature_revalidation_required": True,
        "system_trust_store_allowed": False,
        "aia_path_building_allowed": False,
        "alternate_path_building_allowed": False,
        "cross_path_fallback_allowed": False,
        "auxiliary_pair_path_building_allowed": False,
    }


def _embedded_certificate_set_profile() -> dict[str, object]:
    return {
        "encoding_semantics": "UNORDERED-CERTIFICATE-SET",
        "duplicate_certificates_allowed": False,
        "unknown_extra_certificates_allowed": False,
        "accepted_role_sets": [
            [
                "DYNAMIC_TIMESTAMP_TOKEN_SIGNER",
                material_v01.OFFLINE_R45_TIMESTAMPING_CA_2025,
            ],
            [
                "DYNAMIC_TIMESTAMP_TOKEN_SIGNER",
                material_v01.OFFLINE_R45_TIMESTAMPING_CA_2025,
                material_v01.INERT_R45_BY_R6_CROSS_CERTIFICATE,
                material_v01.INERT_R6_ROOT_CERTIFICATE,
            ],
        ],
        "auxiliary_pair_all_or_none": True,
        "auxiliary_pair_inert": True,
        "auxiliary_cross_der_sha256": material_v01.R45_BY_R6_CROSS_CERTIFICATE_DER_SHA256,
        "auxiliary_r6_root_der_sha256": material_v01.GLOBALSIGN_R6_ROOT_DER_SHA256,
        "auxiliary_pair_may_change_primary_result": False,
    }


def _revocation_profile() -> dict[str, object]:
    shared = {
        "strict_der_required": True,
        "complete_direct_base_crl_required": True,
        "crl_number_required": True,
        "next_update_required": True,
        "issuer_name_der_must_match": True,
        "aki_must_equal_issuer_ski": True,
        "signature_algorithm_oid": SHA384_WITH_RSA_OID,
        "signature_algorithm_parameters": "DER-NULL",
        "delta_crl_allowed": False,
        "indirect_crl_allowed": False,
        "issuing_distribution_point_allowed": False,
        "incomplete_reason_scope_allowed": False,
        "unknown_critical_extensions_allowed": False,
        "target_serial_must_be_absent": True,
        "crl_signature_verification_required": True,
    }
    return {
        "profile": "TWO-ROLE-STRICT-OFFLINE-CRL-AT-TOKEN-UNCERTAINTY-INTERVAL",
        "required_crl_count": REQUIRED_CRL_COUNT,
        "seed_crl_complete_hashes_are_provider_identity": False,
        "higher_future_crl_number_admissible": True,
        "network_retrieval_during_validation": False,
        "roles": [
            {
                **shared,
                "role": material_v01.DYNAMIC_SIGNER_STATUS_CRL,
                "target_role": "DYNAMIC_TIMESTAMP_TOKEN_SIGNER",
                "issuer_certificate_der_sha256": material_v01.R45_OFFLINE_CA_DER_SHA256,
                "distribution_uri": material_v01.R45_DYNAMIC_SIGNER_CRL_URI,
                "minimum_crl_number": material_v01.R45_DYNAMIC_SIGNER_CRL_NUMBER_FLOOR,
            },
            {
                **shared,
                "role": material_v01.OFFLINE_CA_STATUS_CRL,
                "target_role": material_v01.OFFLINE_R45_TIMESTAMPING_CA_2025,
                "issuer_certificate_der_sha256": material_v01.R45_DEDICATED_ROOT_DER_SHA256,
                "distribution_uri": material_v01.R45_OFFLINE_CA_CRL_URI,
                "minimum_crl_number": material_v01.R45_OFFLINE_CA_CRL_NUMBER_FLOOR,
            },
        ],
        "explicit_applicable_revocation_maps_to": "REJECTED",
        "missing_stale_or_unsupported_evidence_maps_to": "INDETERMINATE",
        "retained_historical_check_may_claim_current_freshness": False,
    }


def _temporal_profile() -> dict[str, object]:
    return {
        "token_time_uncertainty_interval": "CLOSED-[GENTIME-ACCURACY,GENTIME+ACCURACY]",
        "comparison_resolution": "INTEGER-MICROSECONDS",
        "full_interval_within_signer_validity_required": True,
        "full_interval_within_offline_ca_validity_required": True,
        "full_interval_within_dedicated_root_validity_required": True,
        "crl_this_update_at_or_before_interval_lower_required": True,
        "crl_next_update_at_or_after_interval_upper_required": True,
        "initial_validation_at_or_before_crl_next_update_required": True,
        "plan_role_predicate": "G.upper<=required_plan_anchor_at_or_before",
        "corpus_cut_role_predicate": "G.lower>=required_corpus_cut_at_or_after",
        "collector_clock_is_authoritative": False,
        "http_date_is_authoritative": False,
    }


def _future_validation_outcome_profile() -> dict[str, object]:
    return {
        "outcomes": ["VALID", "INDETERMINATE", "REJECTED"],
        "configuration_state_is_validation_outcome": False,
        "valid_requires_every_registered_predicate": True,
        "rejected_requires_authenticated_applicable_negative_fact": True,
        "malformed_or_missing_evidence_maps_to": "INDETERMINATE",
        "runtime_identity_mismatch_maps_to": "INDETERMINATE",
        "report_schema_bound": False,
        "report_issuance_implemented": False,
        "scientific_validity_inferred_from_timestamp": False,
    }


def _resource_limits() -> dict[str, object]:
    return {
        "maximum_configured_provider_profile_bytes": MAX_CONFIGURED_PROVIDER_PROFILE_BYTES,
        "maximum_timestamp_request_der_bytes": MAX_TIMESTAMP_REQUEST_DER_BYTES,
        "maximum_timestamp_response_bytes": MAX_TIMESTAMP_RESPONSE_BYTES,
        "maximum_tst_info_der_bytes": MAX_TST_INFO_DER_BYTES,
        "outer_ber_maximum_depth": 32,
        "outer_ber_maximum_nodes": 4096,
        "required_signed_attribute_count": 4,
        "maximum_signature_octets": MAX_SIGNATURE_OCTETS,
        "maximum_serial_number_octets": MAX_SERIAL_NUMBER_OCTETS,
        "maximum_certificate_count": MAX_CERTIFICATE_COUNT,
        "maximum_certificate_der_bytes_each": MAX_CERTIFICATE_DER_BYTES,
        "maximum_certificate_der_bytes_aggregate": MAX_CERTIFICATE_AGGREGATE_DER_BYTES,
        "required_crl_count": REQUIRED_CRL_COUNT,
        "maximum_crl_der_bytes_each": MAX_CRL_DER_BYTES,
        "maximum_crl_der_bytes_aggregate": MAX_CRL_AGGREGATE_DER_BYTES,
        "maximum_complete_transaction_evidence_bytes": MAX_TRANSACTION_EVIDENCE_BYTES,
    }


def _execution_profile() -> dict[str, object]:
    return {
        "base_validator_source_and_runtime_complete_files_bound": True,
        "dependency_replay_before_and_after_derivation_required": True,
        "runtime_identity_recomputation_before_and_after_validation_required": True,
        "validation_uses_retained_bytes_only": True,
        "network_retrieval_during_validation": False,
        "system_trust_store_allowed": False,
        "machine_profile_bound_results_required": True,
        "cross_machine_result_pooling_allowed": False,
        "same_privilege_process_mutation_excluded_from_claim": True,
    }


def _base_profile_raw(value: object) -> bytes:
    if type(value) is not plan_v02.ValidatorProfileV02:
        raise TypeError("base profile must have exact type ValidatorProfileV02")
    try:
        raw = value.canonical_json_bytes()
    except (plan_v02.FH1ExternalAnchorRFC3161PlanV02Error, TypeError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error(
            "DEPENDENCY",
            "base validator profile replay failed",
        ) from exc
    if type(raw) is not bytes or not raw or len(raw) > MAX_DEPENDENCY_PROFILE_BYTES:
        _fail("DEPENDENCY", "base validator profile bytes are absent or oversized")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error(
            "DEPENDENCY",
            "base validator profile is not replayable JSON",
        ) from exc
    if payload.get("schema_version") != plan_v02.RFC3161_VALIDATOR_PROFILE_V02_SCHEMA_VERSION:
        _fail("DEPENDENCY", "base validator profile schema differs")
    for field in plan_v02._DENIAL_FIELDS:
        if payload.get(field) is not False or getattr(value, field) is not False:
            _fail("DEPENDENCY", "base validator profile grants authority")
    return bytes(raw)


def _material_parts(
    value: object,
) -> tuple[bytes, tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes]]:
    if type(value) is not material_v01.FH1RFC3161R45ProviderMaterialObservationV01:
        raise TypeError(
            "provider material must have exact type FH1RFC3161R45ProviderMaterialObservationV01"
        )
    try:
        raw = value.canonical_json_bytes()
        artifacts = value.artifact_file_bytes
    except (
        material_v01.FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error,
        TypeError,
        ValueError,
    ) as exc:
        raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error(
            "DEPENDENCY",
            "provider-material observation replay failed",
        ) from exc
    if type(raw) is not bytes or not raw or len(raw) > MAX_DEPENDENCY_PROFILE_BYTES:
        _fail("DEPENDENCY", "provider-material observation bytes are absent or oversized")
    if set(artifacts) != set(_MATERIAL_ARTIFACT_KEYS):
        _fail("DEPENDENCY", "provider-material artifact key set differs")
    checked: list[bytes] = []
    for key in _MATERIAL_ARTIFACT_KEYS:
        part = artifacts[key]
        if type(part) is not bytes or not part:
            _fail("DEPENDENCY", f"provider-material artifact {key} is invalid")
        checked.append(bytes(part))
    return (
        bytes(raw),
        (
            checked[0],
            checked[1],
            checked[2],
            checked[3],
            checked[4],
            checked[5],
            checked[6],
        ),
    )


def _provider_material_artifact_records(
    parts: tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes],
) -> list[dict[str, object]]:
    return [
        {
            "artifact_key": key,
            "role": role,
            "octets": len(raw),
            "sha256": _sha256(raw),
        }
        for (key, role), raw in zip(_MATERIAL_ARTIFACT_SPECS, parts, strict=True)
    ]


def _checked_material_snapshot(
    value: object,
) -> tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes]:
    if type(value) is not tuple or len(value) != len(_MATERIAL_ARTIFACT_KEYS):
        _fail("SNAPSHOT", "provider-material source-file snapshot is absent")
    checked: list[bytes] = []
    for key, raw in zip(_MATERIAL_ARTIFACT_KEYS, value, strict=True):
        if type(raw) is not bytes or not raw:
            _fail("SNAPSHOT", f"provider-material source-file snapshot {key} is invalid")
        checked.append(bytes(raw))
    return (
        checked[0],
        checked[1],
        checked[2],
        checked[3],
        checked[4],
        checked[5],
        checked[6],
    )


def _expected_body(
    *,
    base_profile_raw: bytes,
    material_observation_raw: bytes,
    material_parts: tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes],
) -> dict[str, object]:
    try:
        material_payload = json.loads(material_observation_raw)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error(
            "DEPENDENCY",
            "provider-material observation is not replayable JSON",
        ) from exc
    if (
        material_payload.get("schema_version")
        != material_v01.R45_PROVIDER_MATERIAL_OBSERVATION_V01_SCHEMA_VERSION
        or material_payload.get("observation_id")
        != material_v01.R45_PROVIDER_MATERIAL_OBSERVATION_ID
    ):
        _fail("DEPENDENCY", "provider-material observation identity differs")
    material_body_digest = material_payload.get("provider_material_body_sha256")
    if type(material_body_digest) is not str:
        _fail("DEPENDENCY", "provider-material body digest is absent")
    return {
        "schema_version": R45_CONFIGURED_PROVIDER_PROFILE_V03_SCHEMA_VERSION,
        "provider_profile_id": R45_CONFIGURED_PROVIDER_PROFILE_ID,
        "configuration_state": R45_CONFIGURATION_STATE,
        "base_validator_profile_schema_version": (
            plan_v02.RFC3161_VALIDATOR_PROFILE_V02_SCHEMA_VERSION
        ),
        "base_validator_profile_file_sha256": _sha256(base_profile_raw),
        "provider_material_observation_schema_version": (
            material_v01.R45_PROVIDER_MATERIAL_OBSERVATION_V01_SCHEMA_VERSION
        ),
        "provider_material_observation_id": material_v01.R45_PROVIDER_MATERIAL_OBSERVATION_ID,
        "provider_material_observation_file_sha256": _sha256(material_observation_raw),
        "provider_material_observation_body_sha256": material_body_digest,
        "provider_material_artifacts": _provider_material_artifact_records(material_parts),
        "transport_profile": _transport_profile(),
        "crl_acquisition_profile": _crl_acquisition_profile(),
        "timestamp_request_profile": _timestamp_request_profile(),
        "timestamp_response_profile": _timestamp_response_profile(),
        "cms_profile": _cms_profile(),
        "dynamic_signer_profile": _dynamic_signer_profile(),
        "primary_certificate_path_profile": _primary_path_profile(),
        "embedded_certificate_set_profile": _embedded_certificate_set_profile(),
        "revocation_profile": _revocation_profile(),
        "temporal_profile": _temporal_profile(),
        "future_validation_outcome_profile": _future_validation_outcome_profile(),
        "resource_limits": _resource_limits(),
        "execution_profile": _execution_profile(),
        **_state_body(),
    }


def _seal_profile(body: dict[str, object]) -> bytes:
    result = dict(body)
    result["configured_provider_profile_body_sha256"] = _sha256(
        _canonical_json_bytes(body, name="configured provider-profile body")
    )
    return _canonical_json_bytes(result, name="configured provider profile")


def _validate_profile_raw(raw: object) -> dict[str, Any]:
    payload = _strict_json(raw, name="configured provider profile")
    if set(payload) != _PROFILE_KEYS:
        _fail("PROFILE", "configured provider profile has an unexpected key set")
    if payload.get("schema_version") != R45_CONFIGURED_PROVIDER_PROFILE_V03_SCHEMA_VERSION:
        _fail("PROFILE", "configured provider profile schema differs")
    observed = payload.get("configured_provider_profile_body_sha256")
    if type(observed) is not str:
        _fail("PROFILE", "configured provider-profile body digest is absent")
    body = dict(payload)
    del body["configured_provider_profile_body_sha256"]
    if observed != _sha256(_canonical_json_bytes(body, name="configured provider-profile body")):
        _fail("PROFILE", "configured provider-profile body self-hash differs")
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class _CheckedState:
    __slots__ = ("_field", "_expected")

    def __init__(self, field: str, expected: bool) -> None:
        self._field = field
        self._expected = expected

    def __get__(self, instance: object, _owner: object) -> bool | _CheckedState:
        if instance is None:
            return self
        payload, _, _, _ = _profile_parts(instance)
        if payload[self._field] is not self._expected:
            _fail("STATE", f"configured profile state {self._field} differs")
        return self._expected


class R45ConfiguredProviderProfileV03(_FactoryArtifact):
    """Factory-issued static configuration; never a transaction or validation."""

    __slots__ = (
        "_raw",
        "_base_profile",
        "_base_profile_raw",
        "_material_observation",
        "_material_observation_raw",
        "_material_parts",
        "_provenance",
    )

    def canonical_json_bytes(self) -> bytes:
        _, raw, _, _ = _profile_parts(self)
        return raw

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> Mapping[str, object]:
        payload, _, _, _ = _profile_parts(self)
        return MappingProxyType({key: _freeze_json_value(value) for key, value in payload.items()})

    @property
    def base_validator_profile_file_bytes(self) -> bytes:
        _, _, base_raw, _ = _profile_parts(self)
        return base_raw

    @property
    def provider_material_observation_file_bytes(self) -> bytes:
        _, _, _, (material_raw, _) = _profile_parts(self)
        return material_raw

    @property
    def provider_material_artifact_file_bytes(self) -> Mapping[str, bytes]:
        _, _, _, (_, parts) = _profile_parts(self)
        return MappingProxyType(dict(zip(_MATERIAL_ARTIFACT_KEYS, parts, strict=True)))

    provider_configured = _CheckedState("provider_configured", True)
    provider_profile_authorized = _CheckedState("provider_profile_authorized", False)
    prospective_plan_bound = _CheckedState("prospective_plan_bound", False)
    transaction_artifact_schemas_bound = _CheckedState("transaction_artifact_schemas_bound", False)
    network_submission_allowed = _CheckedState("network_submission_allowed", False)
    network_acquisition_allowed = _CheckedState("network_acquisition_allowed", False)
    crl_acquisition_allowed = _CheckedState("crl_acquisition_allowed", False)
    network_activity = _CheckedState("network_activity", False)
    timestamp_request_generated = _CheckedState("timestamp_request_generated", False)
    timestamp_response_observed = _CheckedState("timestamp_response_observed", False)
    rfc3161_transaction_observed = _CheckedState("rfc3161_transaction_observed", False)
    dynamic_signer_status_evaluated = _CheckedState("dynamic_signer_status_evaluated", False)
    crl_currentness_evaluated = _CheckedState("crl_currentness_evaluated", False)
    timestamp_token_validated = _CheckedState("timestamp_token_validated", False)
    validation_performed = _CheckedState("validation_performed", False)
    report_issuance_allowed = _CheckedState("report_issuance_allowed", False)
    report_issued = _CheckedState("report_issued", False)
    external_anchor_validated = _CheckedState("external_anchor_validated", False)
    authorization_issued = _CheckedState("authorization_issued", False)
    research_execution_allowed = _CheckedState("research_execution_allowed", False)
    production_qualified = _CheckedState("production_qualified", False)
    dynamic_response_profile_empirically_confirmed = _CheckedState(
        "dynamic_response_profile_empirically_confirmed", False
    )
    scientific_claim_authorized = _CheckedState("scientific_claim_authorized", False)
    cross_machine_pooling_allowed = _CheckedState("cross_machine_pooling_allowed", False)


def _profile_parts(
    value: object,
) -> tuple[
    dict[str, Any],
    bytes,
    bytes,
    tuple[bytes, tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes]],
]:
    if type(value) is not R45ConfiguredProviderProfileV03:
        raise TypeError("profile must have exact type R45ConfiguredProviderProfileV03")
    if getattr(value, "_provenance", None) is not _PROFILE_PROVENANCE:
        _fail("PROVENANCE", "configured provider profile was not factory-issued")

    raw = getattr(value, "_raw", None)
    if type(raw) is not bytes:
        _fail("SNAPSHOT", "configured provider-profile byte snapshot is absent")
    payload = _validate_profile_raw(raw)

    current_base_raw = _base_profile_raw(getattr(value, "_base_profile", None))
    sealed_base_raw = getattr(value, "_base_profile_raw", None)
    if type(sealed_base_raw) is not bytes or current_base_raw != sealed_base_raw:
        _fail("SNAPSHOT", "base validator profile changed after configuration")

    current_material_raw, current_material_parts = _material_parts(
        getattr(value, "_material_observation", None)
    )
    sealed_material_raw = getattr(value, "_material_observation_raw", None)
    sealed_material_parts = _checked_material_snapshot(getattr(value, "_material_parts", None))
    if type(sealed_material_raw) is not bytes or current_material_raw != sealed_material_raw:
        _fail("SNAPSHOT", "provider-material observation changed after configuration")
    if current_material_parts != sealed_material_parts:
        _fail("SNAPSHOT", "provider-material source files changed after configuration")

    expected_body = _expected_body(
        base_profile_raw=current_base_raw,
        material_observation_raw=current_material_raw,
        material_parts=current_material_parts,
    )
    expected_raw = _seal_profile(expected_body)
    if raw != expected_raw:
        _fail("SNAPSHOT", "configured provider profile differs from exact dependency replay")
    return (
        payload,
        bytes(raw),
        bytes(current_base_raw),
        (bytes(current_material_raw), current_material_parts),
    )


def derive_fh1_rfc3161_r45_configured_provider_profile_v03(
    *,
    base_validator_profile: plan_v02.ValidatorProfileV02,
    exact_base_validator_profile_file_bytes: object,
    provider_material_observation: (material_v01.FH1RFC3161R45ProviderMaterialObservationV01),
    exact_provider_material_observation_file_bytes: object,
) -> R45ConfiguredProviderProfileV03:
    """Freeze the exact candidate provider configuration without enabling action."""

    declared_base_raw = _exact_dependency_bytes(
        exact_base_validator_profile_file_bytes,
        name="exact base validator-profile file bytes",
    )
    declared_material_raw = _exact_dependency_bytes(
        exact_provider_material_observation_file_bytes,
        name="exact provider-material observation file bytes",
    )

    base_before = _base_profile_raw(base_validator_profile)
    material_before, material_parts_before = _material_parts(provider_material_observation)
    if declared_base_raw != base_before:
        _fail("BINDING", "declared base validator-profile bytes differ from the factory object")
    if declared_material_raw != material_before:
        _fail("BINDING", "declared provider-material bytes differ from the factory object")

    profile_raw = _seal_profile(
        _expected_body(
            base_profile_raw=base_before,
            material_observation_raw=material_before,
            material_parts=material_parts_before,
        )
    )

    base_after = _base_profile_raw(base_validator_profile)
    material_after, material_parts_after = _material_parts(provider_material_observation)
    if base_after != base_before:
        _fail("TOCTOU", "base validator profile changed during configuration")
    if material_after != material_before or material_parts_after != material_parts_before:
        _fail("TOCTOU", "provider-material observation changed during configuration")

    result = object.__new__(R45ConfiguredProviderProfileV03)
    object.__setattr__(result, "_raw", bytes(profile_raw))
    object.__setattr__(result, "_base_profile", base_validator_profile)
    object.__setattr__(result, "_base_profile_raw", bytes(base_before))
    object.__setattr__(result, "_material_observation", provider_material_observation)
    object.__setattr__(result, "_material_observation_raw", bytes(material_before))
    object.__setattr__(result, "_material_parts", material_parts_before)
    object.__setattr__(result, "_provenance", _PROFILE_PROVENANCE)
    _profile_parts(result)
    return result


def load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v03(
    exact_profile_file_bytes: object,
    *,
    base_validator_profile: plan_v02.ValidatorProfileV02,
    exact_base_validator_profile_file_bytes: object,
    provider_material_observation: (material_v01.FH1RFC3161R45ProviderMaterialObservationV01),
    exact_provider_material_observation_file_bytes: object,
) -> R45ConfiguredProviderProfileV03:
    """Rebuild a retained profile from both complete dependency domains."""

    retained = _exact_dependency_bytes(
        exact_profile_file_bytes,
        name="exact configured provider-profile file bytes",
    )
    _validate_profile_raw(retained)
    result = derive_fh1_rfc3161_r45_configured_provider_profile_v03(
        base_validator_profile=base_validator_profile,
        exact_base_validator_profile_file_bytes=exact_base_validator_profile_file_bytes,
        provider_material_observation=provider_material_observation,
        exact_provider_material_observation_file_bytes=(
            exact_provider_material_observation_file_bytes
        ),
    )
    if result.canonical_json_bytes() != retained:
        _fail("REPLAY", "retained configured provider profile differs from dependency replay")
    return result


__all__ = [
    "CMS_ALGORITHM_PROTECTION_ATTRIBUTE_OID",
    "CMS_CONTENT_TYPE_ATTRIBUTE_OID",
    "CMS_MESSAGE_DIGEST_ATTRIBUTE_OID",
    "ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID",
    "FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error",
    "MAX_CERTIFICATE_AGGREGATE_DER_BYTES",
    "MAX_CERTIFICATE_COUNT",
    "MAX_CERTIFICATE_DER_BYTES",
    "MAX_CONFIGURED_PROVIDER_PROFILE_BYTES",
    "MAX_CRL_AGGREGATE_DER_BYTES",
    "MAX_CRL_DER_BYTES",
    "MAX_DYNAMIC_SIGNER_RSA_BITS",
    "MAX_SERIAL_NUMBER_OCTETS",
    "MAX_SIGNATURE_OCTETS",
    "MAX_TIMESTAMP_REQUEST_DER_BYTES",
    "MAX_TIMESTAMP_RESPONSE_BYTES",
    "MAX_TRANSACTION_EVIDENCE_BYTES",
    "MAX_TST_INFO_DER_BYTES",
    "MIN_DYNAMIC_SIGNER_RSA_BITS",
    "PKCS7_SIGNED_DATA_OID",
    "R45_CONFIGURATION_STATE",
    "R45_CONFIGURED_PROVIDER_PROFILE_ID",
    "R45_CONFIGURED_PROVIDER_PROFILE_V03_SCHEMA_VERSION",
    "R45_TIMESTAMP_SERVICE_URI",
    "R45_TSA_POLICY_OID",
    "REQUIRED_CRL_COUNT",
    "R45ConfiguredProviderProfileV03",
    "SHA256_OID",
    "SHA384_OID",
    "SHA384_WITH_RSA_OID",
    "TIMESTAMPING_EKU_OID",
    "TST_INFO_CONTENT_TYPE_OID",
    "derive_fh1_rfc3161_r45_configured_provider_profile_v03",
    "load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v03",
]
