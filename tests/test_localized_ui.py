"""Check the three secondary loads without requiring a ROM or artwork."""

from pathlib import Path
from struct import pack_into, unpack_from
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from localized_ui import install_reloads


class ReloadTests(unittest.TestCase):
    def setUp(self):
        self.image = bytearray(0xA57000)
        for site, value in (
            (0xA55E00, 4000), (0xA54000, 2176), (0x314A0, 0x08A55E00),
            (0x31314, 0x083AD5F8), (0x57C68, 0x083AD5F8), (0x13800C, 0x083B53A4),
        ):
            pack_into("<I", self.image, site, value)
        for site, code in (
            (0x313F0, "82f316ff"),
            (0x312F4, "0749201cd4f7a0f8"),
            (0x57C02, "1949201cadf719fc862109016018"),
            (0x137FA8, "1849201ccdf646fa"),
        ):
            original = bytes.fromhex(code)
            self.image[site:site + len(original)] = original

    def test_source_register_slice_and_resume(self):
        result = install_reloads(self.image)
        for site, register, pointer, resume in (
            (0x312F4, 4, 0x08A55E04, 0x312FC),
            (0x57C02, 0, 0x08A56664, 0x57C10),
            (0x137FA8, 4, 0x08A54004, 0x137FB0),
        ):
            load, branch = unpack_from("<HH", result, site)
            self.assertEqual(load >> 8, 0x48 + register)
            literal = ((site + 4) & ~3) + (load & 255) * 4
            self.assertEqual(unpack_from("<I", result, literal)[0], pointer)
            self.assertEqual(branch & 0xF800, 0xE000)
            self.assertEqual(site + 6 + (branch & 0x7FF) * 2, resume)
            self.assertEqual(result[site + 4:resume + 4], self.image[site + 4:resume + 4])

    def test_rejects_incompatible_sources_without_writing(self):
        for at in (0x314A0, 0xA55E00, 0xA54000, 0x312F4, 0x57C68, 0x137FA8):
            with self.subTest(at=at):
                self.image[at] ^= 1
                before = bytes(self.image)
                with self.assertRaises(ValueError):
                    install_reloads(self.image)
                self.assertEqual(self.image, before)
                self.image[at] ^= 1
