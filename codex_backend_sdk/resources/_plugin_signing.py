"""Verify Plugin Service detached archive signatures."""

import base64
import binascii
from hashlib import sha256

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa, utils

_ALGORITHM = "RSA_PKCS1_SHA256"


def archive_digest(content, signing):
    if not isinstance(signing, dict) or signing.get("algorithm") != _ALGORITHM:
        raise RuntimeError("Unsupported or malformed plugin archive signing metadata.")
    key_id, signature = signing.get("key_id"), signing.get("signature")
    if (
        not isinstance(key_id, str) or not 1 <= len(key_id.encode()) <= 512
        or not isinstance(signature, str) or not 1 <= len(signature) <= 2048
    ):
        raise RuntimeError("Malformed plugin archive signing metadata.")
    digest = sha256(content).digest()
    if signing.get("sha256") != digest.hex():
        raise RuntimeError("Plugin archive digest does not match its signing metadata.")
    return digest


def verify_archive_signature(digest, signing, response):
    if not isinstance(response, dict):
        raise RuntimeError("Invalid plugin archive signing keys response.")
    keys, eval_keys = response.get("keys"), response.get("eval_keys", [])
    if not isinstance(keys, list) or not isinstance(eval_keys, list) or len(keys) + len(eval_keys) > 64:
        raise RuntimeError("Invalid plugin archive signing keys response.")
    matches = [
        (key, purpose)
        for group, purpose in (
            (keys, "PLUGIN_RELEASE_ARCHIVE_SIGNING"),
            (eval_keys, "EVAL_PLUGIN_RELEASE_ARCHIVE_SIGNING"),
        )
        for key in group
        if isinstance(key, dict) and key.get("key_id") == signing["key_id"]
    ]
    if len(matches) != 1:
        raise RuntimeError("Plugin archive signing key is missing or ambiguous.")
    key, purpose = matches[0]
    encoded_key = key.get("public_key_spki_der_base64")
    if (
        key.get("purpose") != purpose or key.get("algorithm") != _ALGORITHM
        or not isinstance(encoded_key, str) or not 1 <= len(encoded_key) <= 16384
    ):
        raise RuntimeError("Unsupported or invalid plugin archive signing key.")
    try:
        public_key = serialization.load_der_public_key(base64.b64decode(encoded_key, validate=True))
        signature = base64.b64decode(signing["signature"], validate=True)
    except (ValueError, binascii.Error, UnsupportedAlgorithm):
        raise RuntimeError("Invalid plugin archive signature or signing public key.") from None
    if not isinstance(public_key, rsa.RSAPublicKey) or not 2048 <= public_key.key_size <= 8192:
        raise RuntimeError("Invalid plugin archive signing public key.")
    try:
        public_key.verify(signature, digest, padding.PKCS1v15(), utils.Prehashed(hashes.SHA256()))
    except InvalidSignature:
        raise RuntimeError("Plugin archive signature does not verify.") from None
