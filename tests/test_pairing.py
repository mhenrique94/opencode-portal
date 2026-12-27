import unittest

from helpers import load_portal


class PairingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portal = load_portal()

    def assert_error(self, func, value, kind, contains=None):
        with self.assertRaises(self.portal.PortalError) as ctx:
            func(value)
        self.assertEqual(ctx.exception.kind, kind)
        if contains is not None:
            self.assertIn(contains, ctx.exception.message)

    def test_extracts_code_and_base_from_link(self):
        result = self.portal.parse_pair_input(
            "Use https://abc.opentunnel.xyz/auth/connect/CODE123 para parear."
        )
        self.assertEqual(result["code"], "CODE123")
        self.assertEqual(result["urls"], ["https://abc.opentunnel.xyz"])

    def test_strips_ansi_before_parsing(self):
        result = self.portal.parse_pair_input(
            "\x1b[32mhttps://host.example/auth/connect/abc\x1b[0m"
        )
        self.assertEqual(result["code"], "abc")
        self.assertEqual(result["urls"], ["https://host.example"])

    def test_parses_json_payload_in_priority_order(self):
        text = (
            '{"code": "abc123", "urls": ["http://127.0.0.1:4096", '
            '"https://public.example", "http://192.168.0.10:4096"]}'
        )
        result = self.portal.parse_pair_input(text)
        self.assertEqual(result["code"], "abc123")
        self.assertEqual(
            result["urls"],
            [
                "https://public.example",
                "http://192.168.0.10:4096",
                "http://127.0.0.1:4096",
            ],
        )

    def test_parses_json_payload_embedded_in_text(self):
        text = 'Payload do QR: {"code": "abc", "urls": ["https://public.example"]} fim'
        result = self.portal.parse_pair_input(text)
        self.assertEqual(result["code"], "abc")
        self.assertEqual(result["urls"], ["https://public.example"])

    def test_orders_multiple_links_public_private_loopback(self):
        text = (
            "http://127.0.0.1:4096/auth/connect/C1 "
            "https://pub.example/auth/connect/C1 "
            "http://10.0.0.5:4096/auth/connect/C1"
        )
        result = self.portal.parse_pair_input(text)
        self.assertEqual(result["code"], "C1")
        self.assertEqual(
            result["urls"],
            [
                "https://pub.example",
                "http://10.0.0.5:4096",
                "http://127.0.0.1:4096",
            ],
        )

    def test_link_with_query_still_extracts_code(self):
        result = self.portal.parse_pair_input(
            "https://host.example/auth/connect/C2?source=qr"
        )
        self.assertEqual(result["code"], "C2")
        self.assertEqual(result["urls"], ["https://host.example"])

    def test_link_with_trailing_punctuation_extracts_clean_code(self):
        result = self.portal.parse_pair_input(
            "Pareie com https://host.example/auth/connect/C3."
        )
        self.assertEqual(result["code"], "C3")
        self.assertEqual(result["urls"], ["https://host.example"])

    def test_rejects_loopback_only_link(self):
        self.assert_error(
            self.portal.parse_pair_input,
            "http://127.0.0.1:4096/auth/connect/C1",
            "invalid_url",
            "opencode pair --remote",
        )

    def test_rejects_deep_links_with_specific_error(self):
        for text in ("opencode://pair?code=abc", "opencode-ios://pair?code=abc"):
            with self.subTest(text=text):
                self.assert_error(
                    self.portal.parse_pair_input, text, "invalid_usage", "opencode pair"
                )

    def test_rejects_web_pairing_page_with_specific_error(self):
        self.assert_error(
            self.portal.parse_pair_input,
            "https://opencode.ai/pair#abc",
            "invalid_usage",
            "link ou QR",
        )

    def test_rejects_image_payloads(self):
        for text in ("\x89PNG\r\n\x1a\nconteudo", "data:image/png;base64,iVBORw0KGgo="):
            with self.subTest(text=text):
                self.assert_error(
                    self.portal.parse_pair_input, text, "invalid_usage", "imagem"
                )

    def test_rejects_plain_text_with_hint_for_pair_url(self):
        self.assert_error(
            self.portal.parse_pair_input,
            "token-super-secreto-sem-link",
            "invalid_usage",
            "pair --url",
        )

    def test_rejects_json_without_code_or_urls(self):
        for text in (
            '{"urls": ["https://example.com"]}',
            '{"code": "abc", "urls": []}',
        ):
            with self.subTest(text=text):
                self.assert_error(
                    self.portal.parse_pair_input, text, "invalid_usage"
                )

    def test_normalize_url_removes_trailing_slash_and_lowercases_host(self):
        self.assertEqual(
            self.portal.normalize_url("https://Example.COM/"), "https://example.com"
        )
        self.assertEqual(
            self.portal.normalize_url("https://example.com/base/"),
            "https://example.com/base",
        )

    def test_normalize_url_accepts_loopback_and_private_http(self):
        for url in (
            "http://127.0.0.1:4096/",
            "http://localhost:4096",
            "http://192.168.1.10:4096",
            "http://10.0.0.5",
            "http://172.16.0.1",
            "http://100.64.0.1",
            "http://169.254.1.1",
            "http://myhost.local:4096",
            "http://[::1]:4096",
            "http://[fe80::1]:4096",
        ):
            with self.subTest(url=url):
                self.assertEqual(
                    self.portal.normalize_url(url), url.rstrip("/")
                )

    def test_normalize_url_rejects_public_http(self):
        self.assert_error(
            self.portal.normalize_url,
            "http://example.com",
            "invalid_url",
            "https",
        )

    def test_normalize_url_rejects_http_on_non_lan_ranges(self):
        for url in (
            "http://192.0.2.10",
            "http://198.18.0.1",
            "http://203.0.113.5",
            "http://[fd00::1]",
        ):
            with self.subTest(url=url):
                self.assert_error(
                    self.portal.normalize_url, url, "invalid_url", "https"
                )

    def test_normalize_url_rejects_userinfo(self):
        self.assert_error(
            self.portal.normalize_url,
            "https://user:pass@example.com",
            "invalid_url",
            "credenciais",
        )

    def test_normalize_url_strips_query_and_fragment(self):
        self.assertEqual(
            self.portal.normalize_url("https://example.com/?x=1"),
            "https://example.com",
        )
        self.assertEqual(
            self.portal.normalize_url("https://example.com/path/?x=1#frag"),
            "https://example.com/path",
        )

    def test_normalize_url_rejects_bad_scheme_or_host(self):
        for url in ("ftp://example.com", "https://", "https://example.com:bad"):
            with self.subTest(url=url):
                self.assert_error(
                    self.portal.normalize_url, url, "invalid_url"
                )


if __name__ == "__main__":
    unittest.main()
