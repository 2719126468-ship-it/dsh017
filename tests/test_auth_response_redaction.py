import tempfile
import unittest

from flask import Flask, jsonify

from app.auth import install_auth


class AuthResponseRedactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="dsh017-auth-redaction-")
        self.normal_token = "normal-redaction-test-" + "n" * 40
        self.admin_token = "admin-redaction-test-" + "a" * 40
        self.invalid_token = "invalid-redaction-test-" + "x" * 40

        app = Flask(__name__)

        @app.get("/health")
        def health():
            return jsonify(ok=True)

        @app.post("/api/admin-operation")
        def admin_operation():
            return jsonify(ok=True)

        install_auth(
            app,
            auth_token=self.normal_token,
            admin_token=self.admin_token,
            data_dir=self.temp.name,
            local_ips=[],
        )
        self.client = app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def remote(self, method, path, token=None):
        headers = {}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        return self.client.open(
            path,
            method=method,
            headers=headers,
            environ_overrides={"REMOTE_ADDR": "198.51.100.77"},
        )

    def assert_credentials_not_reflected(self, response, *credentials):
        rendered = response.get_data(as_text=True) + repr(dict(response.headers))
        for credential in credentials:
            with self.subTest(credential=credential[:12]):
                self.assertNotIn(credential, rendered)

    def test_invalid_bearer_token_is_not_reflected_in_auth_challenge(self):
        response = self.remote("GET", "/health", self.invalid_token)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertIn("Basic realm=", response.headers.get("WWW-Authenticate", ""))
        self.assert_credentials_not_reflected(
            response, self.invalid_token, self.normal_token, self.admin_token
        )

    def test_normal_token_denied_admin_operation_is_not_reflected(self):
        response = self.remote("POST", "/api/admin-operation", self.normal_token)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assert_credentials_not_reflected(
            response, self.normal_token, self.admin_token, self.invalid_token
        )


if __name__ == "__main__":
    unittest.main()
