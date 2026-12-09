"""Static regression checks for Android Provider API-key encryption at rest.

These checks protect the existing Keystore-backed storage contract. They do
not replace Android-device or hardware-backed Keystore verification.
"""
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STORE_PATH = ROOT / "android-app/app/src/main/java/com/dsh017/android/ApiKeyStore.java"


class AndroidKeystoreAtRestSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = STORE_PATH.read_text(encoding="utf-8")

    def method(self, signature, next_signature):
        start = self.source.index(signature)
        end = self.source.index(next_signature, start)
        return self.source[start:end]

    def test_provider_key_preferences_store_ciphertext_not_plaintext(self):
        save = self.method(
            "synchronized boolean saveProviderKey(",
            "\n    private String encrypt(",
        )
        self.assertIn(
            "preferences.edit().putString(prefKey, encrypt(value)).apply();",
            save,
        )
        self.assertNotIn(
            "preferences.edit().putString(prefKey, value).apply();",
            save,
        )

    def test_provider_key_encryption_uses_aes_gcm_and_keystore_key(self):
        encrypt = self.method(
            "private String encrypt(",
            "\n    private String decrypt(",
        )
        self.assertIn('Cipher.getInstance("AES/GCM/NoPadding")', encrypt)
        self.assertIn("cipher.init(Cipher.ENCRYPT_MODE, getKey())", encrypt)
        self.assertIn(
            "cipher.doFinal(value.getBytes(java.nio.charset.StandardCharsets.UTF_8))",
            encrypt,
        )

    def test_keystore_key_is_generated_in_android_keystore_with_randomized_encryption(self):
        get_key = self.method(
            "private SecretKey getKey()",
            "\n}",
        )
        self.assertIn('KeyStore.getInstance("AndroidKeyStore")', get_key)
        self.assertIn(
            'KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")',
            get_key,
        )
        self.assertIn(".setBlockModes(KeyProperties.BLOCK_MODE_GCM)", get_key)
        self.assertIn(
            ".setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)",
            get_key,
        )
        self.assertIn(".setRandomizedEncryptionRequired(true)", get_key)

    def test_provider_key_decryption_authenticates_gcm_ciphertext(self):
        decrypt = self.method(
            "private String decrypt(",
            "\n    private SecretKey getKey()",
        )
        self.assertIn('Cipher.getInstance("AES/GCM/NoPadding")', decrypt)
        self.assertIn(
            "new GCMParameterSpec(128, iv)",
            decrypt,
        )
        self.assertIn("cipher.doFinal(ciphertext)", decrypt)


if __name__ == "__main__":
    unittest.main()
