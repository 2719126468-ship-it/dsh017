"""Static regression checks for the Android Provider Key JavaScript bridge.

These checks complement device testing: they ensure the bridge exposes no
credential-reading method to WebView JavaScript and remains scoped to the
exact local Provider settings page.
"""
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAIN_ACTIVITY = ROOT / "android-app/app/src/main/java/com/dsh017/android/MainActivity.java"


class AndroidProviderKeyBridgeSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = MAIN_ACTIVITY.read_text(encoding="utf-8")
        start = cls.source.index("private final class ProviderKeyBridge")
        end = cls.source.index("private void showApiKeyDialog", start)
        cls.bridge = cls.source[start:end]

    def test_webview_bridge_exposes_only_write_only_save_method(self):
        methods = re.findall(
            r"@JavascriptInterface\s+public\s+([A-Za-z0-9_<>, ?]+?)\s+([A-Za-z0-9_]+)\s*\(",
            self.bridge,
        )
        self.assertEqual(methods, [("boolean", "save")])

    def test_bridge_does_not_return_or_read_provider_credentials(self):
        self.assertNotRegex(
            self.bridge,
            r"@JavascriptInterface[\s\S]{0,160}\b(?:String|char\[\]|JSONObject|Map)\s+(?:get|read|load|export)",
        )
        self.assertIn("apiKeyStore.saveProviderKey(providerId, apiKey)", self.bridge)
        self.assertIn("return true;", self.bridge)

    def test_bridge_is_restricted_to_exact_loopback_provider_settings_route(self):
        start = self.source.index("private boolean isProviderSettingsPage()")
        end = self.source.index("private final class ProviderKeyBridge", start)
        guard = self.source[start:end]
        for required in (
            '"http".equalsIgnoreCase(uri.getScheme())',
            '"127.0.0.1".equalsIgnoreCase(uri.getHost())',
            "uri.getPort() == 8092",
            '"/providers".equals(uri.getPath())',
            "uri.getUserInfo() == null",
            "uri.getQuery() == null",
            "uri.getFragment() == null",
        ):
            with self.subTest(required=required):
                self.assertIn(required, guard)

    def test_bridge_rejects_missing_values_and_oversized_keys_before_persisting(self):
        guard = re.search(
            r"if\s*\(providerId == null \|\| apiKey == null \|\| apiKey\.length\(\) > 4096\)\s*return false;",
            self.bridge,
        )
        self.assertIsNotNone(guard)
        persist = self.bridge.index("apiKeyStore.saveProviderKey(providerId, apiKey)")
        self.assertLess(guard.start(), persist)

    def test_keystore_rejects_invalid_provider_ids_before_writing_preferences(self):
        store_path = ROOT / "android-app/app/src/main/java/com/dsh017/android/ApiKeyStore.java"
        store = store_path.read_text(encoding="utf-8")
        start = store.index("synchronized boolean saveProviderKey(")
        end = store.index("\n    private String encrypt(", start)
        method = store[start:end]
        self.assertRegex(
            method,
            r'providerId\.matches\("\[a-z0-9\]\[a-z0-9_\-\]\{0,47\}"\)',
        )
        validation = method.index('providerId.matches(')
        write = method.index("preferences.edit()")
        self.assertLess(validation, write)
        self.assertIn("return false;", method[:write])


if __name__ == "__main__":
    unittest.main()
