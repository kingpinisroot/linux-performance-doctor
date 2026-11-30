"""Regression tests for the 0.3.0 visual-identity logic (GTK-free).

Covers: brand asset integrity, accent palette/CSS generation, preference
persistence round-trips and invalid-value normalisation. These modules are
pure Python by design so the identity system stays testable without GTK.
"""

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from linux_performance_doctor import __version__
from linux_performance_doctor.gui import identity


class TestBrandAssets(unittest.TestCase):
    def test_app_icon_asset_exists_and_is_svg(self) -> None:
        root = ET.parse(identity.APP_ICON_ASSET).getroot()
        self.assertEqual(root.tag.rsplit("}", 1)[-1], "svg")

    def test_brand_mark_svg_source_exists(self) -> None:
        root = ET.parse(identity.BRAND_MARK_SVG_ASSET).getroot()
        self.assertEqual(root.tag.rsplit("}", 1)[-1], "svg")

    def test_brand_mark_runtime_asset_is_png(self) -> None:
        data = identity.BRAND_MARK_ASSET.read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")

    def test_theme_icon_installed_under_hicolor_apps(self) -> None:
        self.assertTrue(identity.APP_ICON_THEME_FILE.exists())
        self.assertEqual(identity.APP_ICON_THEME_FILE.stem, identity.APP_ID)

    def test_png_fallbacks_exist(self) -> None:
        self.assertTrue(identity.APP_ICON_PNG_ASSET.exists())
        self.assertTrue(identity.BRAND_MARK_ASSET.exists())
        self.assertTrue(identity.BRAND_MARK_SVG_ASSET.exists())
        self.assertTrue(identity.APP_ICON_THEME_PNG_FILE.exists())
        # PNG fallback mirrors the SVG sources
        self.assertEqual(identity.BRAND_MARK_ASSET.stem.replace("-64", ""),
                         identity.BRAND_MARK_SVG_ASSET.stem)
        self.assertEqual(identity.APP_ICON_PNG_ASSET.stem.replace("-256", ""),
                         identity.APP_ICON_ASSET.stem)


class TestAccents(unittest.TestCase):
    def test_default_accent_is_violet(self) -> None:
        self.assertEqual(identity.DEFAULT_ACCENT, "violet")
        self.assertEqual(identity.accent(None), identity.ACCENTS["violet"])

    def test_unknown_accent_falls_back_to_default(self) -> None:
        self.assertEqual(identity.accent("hot-pink"), identity.ACCENTS["violet"])

    def test_accent_css_overrides_all_three_named_colors(self) -> None:
        css = identity.accent_css("teal")
        for colour in ("accent_color", "accent_bg_color", "accent_fg_color"):
            self.assertIn(f"@define-color {colour}", css)
        teal = identity.ACCENTS["teal"]
        self.assertIn(teal.accent_bg_color, css)

    def test_every_accent_css_is_wellformed(self) -> None:
        for key in identity.ACCENTS:
            css = identity.accent_css(key)
            self.assertEqual(len(css.strip().splitlines()), 3)
            for line in css.strip().splitlines():
                self.assertTrue(line.startswith("@define-color "))
                self.assertTrue(line.rstrip().endswith(";"))

    def test_accent_fg_is_white_for_contrast(self) -> None:
        for a in identity.ACCENTS.values():
            self.assertEqual(a.accent_fg_color.lower(), "#ffffff")


class TestPreferences(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.dir = Path(self.tmp)

    def test_missing_file_yields_defaults(self) -> None:
        prefs = identity.load_preferences(self.dir)
        self.assertEqual(prefs.scheme, "system")
        self.assertEqual(prefs.accent, "violet")
        self.assertEqual(prefs.window_width, 1200)
        self.assertEqual(prefs.window_height, 780)
        self.assertFalse(prefs.maximized)

    def test_round_trip(self) -> None:
        prefs = identity.Preferences(scheme="dark", accent="teal",
                                     window_width=1000, window_height=700,
                                     maximized=True)
        self.assertTrue(identity.save_preferences(prefs, self.dir))
        loaded = identity.load_preferences(self.dir)
        self.assertEqual(loaded, prefs)

    def test_invalid_json_yields_defaults(self) -> None:
        path = identity.preferences_path(self.dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{not json", encoding="utf-8")
        prefs = identity.load_preferences(self.dir)
        self.assertEqual(prefs.scheme, identity.DEFAULT_SCHEME)

    def test_non_dict_json_yields_defaults(self) -> None:
        path = identity.preferences_path(self.dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("[1, 2, 3]", encoding="utf-8")
        self.assertEqual(identity.load_preferences(self.dir).scheme,
                         identity.DEFAULT_SCHEME)

    def test_normalization_rejects_unknown_values(self) -> None:
        prefs = identity.Preferences(scheme="neon", accent="hot-pink",
                                     window_width=10, window_height=10,
                                     maximized=None)
        fixed = prefs.normalized()
        self.assertEqual(fixed.scheme, identity.DEFAULT_SCHEME)
        self.assertEqual(fixed.accent, identity.DEFAULT_ACCENT)
        self.assertEqual(fixed.window_width, 1200)
        self.assertEqual(fixed.window_height, 780)
        self.assertFalse(fixed.maximized)

    def test_saved_file_is_valid_json_dict(self) -> None:
        identity.save_preferences(identity.Preferences(), self.dir)
        data = json.loads(identity.preferences_path(self.dir).read_text())
        self.assertIsInstance(data, dict)
        self.assertIn("scheme", data)


class TestVersionBump(unittest.TestCase):
    def test_version_is_0_3_0(self) -> None:
        self.assertEqual(__version__, "0.3.0")


if __name__ == "__main__":
    unittest.main()
