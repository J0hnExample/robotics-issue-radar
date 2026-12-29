"""Synthetic public-field screening checks."""
import unittest

from privacy import sensitive


# Technical text, current withholding decision, fictional contact control.
# Some technical strings are ambiguous. A positive here records an omission.
PAIRS = (
    ("@dataclass", True, "@demo-user"),
    ("@pytest.mark", True, "@demo-user.test"),
    ("@override", True, "＠demo-user"),
    ("pkg@1.2.3", True, "pkg@example.invalid"),
    ("topic name: /cmd_vel", True, "name: Example Person"),
    ("node name=foo", True, "user name=demo"),
    ("timeout 1000000", True, "call 555-0101"),
    ("timestamp 1700000000", True, "call 2025550101"),
    ("error code 12345678", True, "call +1 202 555 0101"),
    ("tag v1.23.4567", False, "202.555.0101"),
    ("2026-12-28", False, "202-555-0101"),
    ("#12345678", False, "phone: 5550101"),
    ("build1234567", False, "mobile=5550101"),
    ("timeout 1000000ms", False, "tel:5550101"),
)


class PrivacyTest(unittest.TestCase):
    def test_paired_technical_and_contact_examples(self):
        for technical, blocked, contact in PAIRS:
            with self.subTest(technical=technical):
                self.assertEqual(sensitive(technical), blocked)
                self.assertTrue(sensitive(contact))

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
