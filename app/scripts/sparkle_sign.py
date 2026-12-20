#!/usr/bin/env python3
"""Sparkle EdDSA helpers for CI. The private key comes from the SPARKLE_ED_PRIVATE_KEY secret (base64 Ed25519 seed,
32 bytes; a 64-byte export is cut to its seed) and is never written to disk.

  sparkle_sign.py pubkey            -> prints the base64 public key (goes into the app's Info.plist)
  sparkle_sign.py sign FILE         -> prints the base64 signature of FILE (goes into appcast.xml)"""
import base64, os, sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as s


def key():
    raw = base64.b64decode(os.environ["SPARKLE_ED_PRIVATE_KEY"].strip())
    return Ed25519PrivateKey.from_private_bytes(raw[:32])


if __name__ == "__main__":
    if sys.argv[1] == "pubkey":
        print(base64.b64encode(key().public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)).decode())
    elif sys.argv[1] == "sign":
        print(base64.b64encode(key().sign(open(sys.argv[2], "rb").read())).decode())
