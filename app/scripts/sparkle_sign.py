#!/usr/bin/env python3
"""Sparkle EdDSA helpers for CI. The private key comes from the SPARKLE_ED_PRIVATE_KEY secret (base64 Ed25519 seed,
32 bytes; a 64-byte export is cut to its seed) and is never written to disk or printed.

  sparkle_sign.py pubkey                      -> the base64 public key (goes into the app's Info.plist)
  sparkle_sign.py sign FILE                   -> the base64 signature of FILE
  sparkle_sign.py appcast OUT TAG ZIP NOTES REPO BUNDLE_ID
                                              -> writes a signed appcast.xml for one release: the zip's signature in
                                                 the enclosure, the release notes inline, the app's bundle id, and
                                                 Sparkle's signed-feed block at the end, so a changed feed (other
                                                 version, link or notes) is refused by the app
  sparkle_sign.py verify-feed FILE PUBKEY     -> exits non-zero unless FILE carries a valid feed signature
  sparkle_sign.py verify FILE SIG PUBKEY      -> exits non-zero unless SIG is a valid signature of FILE"""
import base64, html, os, sys, time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization as s

FEED_PREFIX = b"<!-- sparkle-signatures:\n"


def key():
    raw = base64.b64decode(os.environ["SPARKLE_ED_PRIVATE_KEY"].strip())
    return Ed25519PrivateKey.from_private_bytes(raw[:32])


def sign(data):
    return base64.b64encode(key().sign(data)).decode()


def sign_feed(body):
    """Sparkle 2.11 signed-feed format: the signature of every byte before the block, and their count."""
    return body + f"<!-- sparkle-signatures:\nedSignature: {sign(body)}\nlength: {len(body)}\n-->\n".encode()


def appcast(tag, zip_path, notes_path, repo, bundle_id):
    v = tag.lstrip("v")
    notes = open(notes_path, encoding="utf-8").read().strip().splitlines()
    items = "".join(f"<li>{html.escape(l[2:] if l.startswith('- ') else l)}</li>" for l in notes if l.strip())
    zip_data = open(zip_path, "rb").read()
    e = html.escape
    body = f"""<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:sparkle="http://www.andymatuschak.org/xml-namespaces/sparkle">
<channel><title>LocalLlmBench</title>
<sparkle:bundleIdentifier>{e(bundle_id)}</sparkle:bundleIdentifier>
<item><title>{e(tag)}</title><sparkle:version>{e(v)}</sparkle:version><sparkle:shortVersionString>{e(v)}</sparkle:shortVersionString>
<sparkle:minimumSystemVersion>14.0</sparkle:minimumSystemVersion>
<description><![CDATA[<ul>{items}</ul>]]></description>
<pubDate>{time.strftime('%a, %d %b %Y %H:%M:%S +0000', time.gmtime())}</pubDate>
<enclosure url="https://github.com/{e(repo)}/releases/download/{e(tag)}/LocalLlmBench.zip" length="{len(zip_data)}" type="application/octet-stream" sparkle:edSignature="{sign(zip_data)}"/>
</item></channel></rss>
""".encode()
    return sign_feed(body)  # notes are escaped, so they can't close the CDATA block


def verify(pub_b64, sig_b64, data):
    Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64)).verify(base64.b64decode(sig_b64), data)


def verify_feed(data, pub_b64):
    i = data.rfind(FEED_PREFIX)
    if i <= 0:
        raise ValueError("no feed signature block")
    fields = dict(l.split(": ", 1) for l in data[i:].decode().splitlines()[1:] if ": " in l)
    body = data[:i]
    if int(fields["length"]) != len(body):
        raise ValueError("feed length doesn't match")
    verify(pub_b64, fields["edSignature"].strip(), body)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "pubkey":
        print(base64.b64encode(key().public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)).decode())
    elif cmd == "sign":
        print(sign(open(sys.argv[2], "rb").read()))
    elif cmd == "appcast":
        out, tag, zip_path, notes, repo, bundle_id = sys.argv[2:8]
        open(out, "wb").write(appcast(tag, zip_path, notes, repo, bundle_id))
    elif cmd == "verify-feed":
        verify_feed(open(sys.argv[2], "rb").read(), sys.argv[3])
        print("feed signature ok")
    elif cmd == "verify":
        verify(sys.argv[4], sys.argv[3], open(sys.argv[2], "rb").read())
        print("signature ok")
    else:
        sys.exit(f"unknown command {cmd}")
