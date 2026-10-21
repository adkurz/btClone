"""Verify the actual HTTP client's trust store after the emSign incident."""

import hashlib
import ssl

import httpx


def test_download_tls_trust_excludes_compromised_emsign_root():
    # GHSA-6q48-6c7w-9gw2: emSign ECC Root CA - G3. Inspect the real
    # DER certificates loaded by httpx, rather than trusting a version label.
    context = httpx.create_ssl_context(trust_env=False)
    trusted = {
        hashlib.sha256(certificate).hexdigest()
        for certificate in context.get_ca_certs(binary_form=True)
    }
    assert trusted
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    assert (
        "86a1ecba089c4a8d3bbe2734c612ba341d813e043cf9e8a862cd5c57a36bbe6b"
        not in trusted
    )
