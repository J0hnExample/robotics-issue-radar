"""Synthetic public-field screening checks."""
import unittest

from privacy import sensitive


class PrivacyTest(unittest.TestCase):
    def test_withhold(self):
        for text in (
            "Ping demo@example.invalid", "mailto:demo%40example.invalid",
            "demo [at] example [dot] invalid", "demo (at) example.invalid",
            "demo at example dot invalid", "demo at example.invalid",
            "demo&#64;example.invalid", "demo%40example.invalid",
            "cc @demo-user", "cc ＠demo-user", "Owner (＠demo)",
            "Name: Example Person", "first_name=Demo", "userName=demo", "Kontakt: Demo",
            "Reported by Example Person", "trace /home/demo/log",
            r"error in C:\Users\Demo\log", "/Users/demo/build", "~demo/src",
            "+49 (0)30 1234 5678", "030/123456", "(202) 555-0101",
            "202.555.0101", "555-0101", "555–0101", "030.123456", "+12025550101", "tel:123",
            "tag\nline", "x\x00y", "x\u202ey", "x\u200by", "x%0Dy",
        ):
            with self.subTest(text=text):
                self.assertTrue(sensitive(text))

    def test_technical(self):
        for text in (
            "Crash with Python 3.13", "Update to 1.23.4567", "version 10.20.3045",
            "ros-lyrical-demo=0.4.7-1resolute.20260901.221631",
            "ROS 2 topic /camera/color/image_raw", "bridge /clock to /sim/clock",
            "Build fails in /usr/local/include", "Use ~/workspace as default",
            "Connect to 192.168.100.123:9090", "CI failure 2026-12-23",
            "Depends on #12345678", "type: bug", "good first issue", "C++",
        ):
            with self.subTest(text=text):
                self.assertFalse(sensitive(text))
