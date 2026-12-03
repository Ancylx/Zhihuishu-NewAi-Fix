import io
import os
import unittest
from contextlib import redirect_stdout

from modules import updater
from modules.banner import print_banner
from modules.configs import Config
from tests.test_updater import FakeLogger

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class BrandingAndCleanupTests(unittest.TestCase):
    def test_banner_shows_loory_only(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            print_banner()
        output = buf.getvalue()
        self.assertIn("by loory", output)
        self.assertNotIn("CXRunfree", output)

    def test_donate_assets_and_support_module_removed(self):
        self.assertFalse(os.path.exists(os.path.join(PROJECT_ROOT, "modules", "support.py")))
        self.assertFalse(os.path.exists(os.path.join(PROJECT_ROOT, "resources", "QRcode.jpg")))
        self.assertFalse(os.path.exists(os.path.join(PROJECT_ROOT, "resources", "markdown", "donate.png")))

    def test_example_config_loads_without_show_donate_code(self):
        config = Config(
            os.path.join(PROJECT_ROOT, "config.ini.example"),
            os.path.join(PROJECT_ROOT, "data", "mirrors.json"),
        )
        self.assertFalse(hasattr(config, "showDonateCode"))
        self.assertTrue(config.enableMastery)
        self.assertEqual(config.masteryTarget, 100.0)

    def test_updater_skips_when_repo_unconfigured(self):
        logger = FakeLogger()
        self.assertIsNone(updater.check_for_update(logger))
        self.assertIn("跳过更新检查", logger.text("DEBUG"))


if __name__ == "__main__":
    unittest.main()
