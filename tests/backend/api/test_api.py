import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import app


class AnalyzeApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        self.fixture_path = Path("data/test/23844981214_ACTIVITY.fit")

    def test_analyze_upload_returns_expected_payload(self) -> None:
        with self.fixture_path.open("rb") as fit_file:
            response = self.client.post(
                "/analyze",
                files={"file": (self.fixture_path.name, fit_file, "application/octet-stream")},
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()

        self.assertIn("sport", payload)
        self.assertIn("verdict", payload)
        self.assertIn("hero", payload)
        self.assertIn("key_metrics", payload)
        self.assertIn("intervals", payload)
        self.assertIn("observations", payload)
        self.assertIn("recommendation", payload)
        self.assertIn("workout_structure", payload)
        self.assertIn("similar_workout_ranking", payload)
        self.assertIsInstance(payload["intervals"], list)
        self.assertIsInstance(payload["observations"], list)
        self.assertIsInstance(payload["key_metrics"], dict)
