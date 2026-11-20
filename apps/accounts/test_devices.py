from django.test import SimpleTestCase

from .devices import device_type


class DeviceTypeTests(SimpleTestCase):
    def test_common_browser_families(self):
        cases = [
            ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36", "desktop"),
            ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15", "desktop"),
            ("Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0", "desktop"),
            ("Mozilla/5.0 (X11; CrOS x86_64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36", "desktop"),
            ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1", "mobile"),
            ("Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36", "mobile"),
            ("Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1", "tablet"),
            ("Mozilla/5.0 (Linux; Android 15; SM-X710) AppleWebKit/537.36 Chrome/140.0 Safari/537.36", "tablet"),
        ]
        for agent, expected in cases:
            with self.subTest(agent=agent):
                self.assertEqual(device_type(agent), expected)

    def test_missing_oversized_and_automated_agents_remain_unknown(self):
        for agent in (None, "", "custom-client", "curl/8.0", "python-requests/2.32", "Mozilla/5.0 Googlebot", "Mozilla/5.0 (Windows NT)" + "x" * 1024):
            with self.subTest(agent=str(agent)[:50]):
                self.assertEqual(device_type(agent), "unknown")
