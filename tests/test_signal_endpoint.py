"""Flask integration: historical evaluation only available to the private owner."""
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
from test_personal_access import PASSWORD, authorization
from test_signal_lab import row


class SignalEndpointTests(unittest.TestCase):
    def test_private_endpoint_and_legacy_mode(self):
        path = "/api/analytics/signals/evaluate-history"
        payload = {"sport": "nba", "market": "synthetic",
                   "model_version": "test", "records": [row()]}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD,
            "COMMERCIAL_ENABLED": "0", "DI_DSN": "",
            "GOLDEN_DATA_PRODUCTION_DB": "", "GOLDEN_DATA_LAB_DB": "",
            "AUTO_SYNC": "0", "GOLDEN_SYNC": "0",
        }):
            config = {"TESTING": True,
                      "DATABASE_TARGET": str(Path(directory) / "real.db"),
                      "DEMO_TARGET": str(Path(directory) / "demo.db")}
            client = create_app(config).test_client()
            self.assertEqual(client.post(path, json=payload).status_code, 401)
            headers = {"Authorization": authorization()}
            response = client.post(path, json=payload, headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["qualification"], "not_certified")
            self.assertEqual(response.json["status"], "insufficient_sample")
            self.assertEqual(client.post(path, json={}, headers=headers).status_code, 400)
            # Existing public/legacy deployment must not expose the new evaluator.
            os.environ["GOLDEN_PERSONAL_MODE"] = "0"
            legacy = create_app(config).test_client()
            self.assertEqual(legacy.post(path, json=payload, headers=headers).status_code, 403)


if __name__ == "__main__":
    unittest.main()
