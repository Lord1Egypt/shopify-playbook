"""What an ordinary laptop lacks: a new Python, openssl, a certificate store, a UTF-8 pipe."""
import hashlib
import os
import ssl
import subprocess
import sys
import unittest
import urllib.error
from unittest import mock

from playbook import ROOT
from playbook.ops import rsa, shopify


class Laptop(unittest.TestCase):
    def test_signature_without_openssl(self):
        pem = rsa.throwaway(1024)
        n, _ = rsa.load(pem)
        back = pow(int.from_bytes(rsa.sign(pem, b"text"), "big"), 65537, n).to_bytes((n.bit_length() + 7) // 8, "big")
        self.assertEqual(back[-32:], hashlib.sha256(b"text").digest())
        self.assertEqual(back[:4], b"\x00\x01\xff\xff")

    def test_a_broken_key_is_a_clear_line(self):
        for x in ("", "-----BEGIN PRIVATE KEY-----\nMAA=\n-----END PRIVATE KEY-----"):
            with self.assertRaises(ValueError):
                rsa.load(x)

    def test_old_python_is_told_what_to_do(self):
        text = (ROOT / "playbook" / "__init__.py").read_text(encoding="utf-8").replace("sys.version_info", "OLD")
        with self.assertRaisesRegex(SystemExit, "3.9 is too old"):
            exec("OLD = (3, 9, 6)\n" + text, {"__file__": str(ROOT / "playbook" / "__init__.py")})

    def test_missing_certificates_are_not_a_long_wait(self):
        no = urllib.error.URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate"))
        with mock.patch("urllib.request.urlopen", side_effect=no) as net, self.assertRaisesRegex(shopify.NoTrust, "Install Certificates"):
            shopify.Shopify("x.myshopify.com", "a", "b").token()
        self.assertEqual(net.call_count, 1)

    def test_no_net_is_named(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("no route")), self.assertRaisesRegex(shopify.ShopifyError, "no answer.*no route"):
            shopify.Shopify("x.myshopify.com", "a", "b", sleep=lambda s: None).token()

    def test_arabic_through_a_pipe_that_speaks_latin(self):
        r = subprocess.run([sys.executable, "-m", "playbook", "ops", "rehearse", "--days", "3", "--lang", "ar-EG", "--incident", "1=wrong_price"], cwd=ROOT, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp1252"})
        self.assertEqual(r.returncode, 0, r.stderr[-300:])
        self.assertRegex(r.stdout.decode("utf-8"), "[\u0600-\u06ff]")
