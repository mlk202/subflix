import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


class TestApi(unittest.TestCase):
    def test_root_returns_service_info(self):
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "running")

    def test_health_reports_model_loaded(self):
        response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "healthy")
        self.assertTrue(response.json()["model_loaded"])

    def test_predict_returns_churn_and_notification(self):
        payload = {
            "user_id": 42,
            "age": 30,
            "subscription_tier": 2,
            "monthly_watch_time_hours": 2.0,
            "days_since_last_login": 45,
        }
        response = client.post("/predict", json=payload)
        self.assertEqual(response.status_code, 200)

        body = response.json()
        self.assertEqual(body["user_id"], 42)
        self.assertIn(body["churn_prediction"], (0, 1))
        self.assertGreaterEqual(body["churn_probability"], 0.0)
        self.assertLessEqual(body["churn_probability"], 1.0)
        self.assertEqual(body["notification_action"], "CANCEL_OR_PAUSE_REMINDER")

    def test_predict_active_user_gets_upgrade_suggestion(self):
        payload = {
            "user_id": 7,
            "age": 25,
            "subscription_tier": 1,
            "monthly_watch_time_hours": 25.0,
            "days_since_last_login": 2,
        }
        response = client.post("/predict", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["notification_action"], "UPGRADE_PLAN_SUGGESTION")

    def test_predict_rejects_invalid_subscription_tier(self):
        response = client.post("/predict", json={"subscription_tier": 4})
        self.assertEqual(response.status_code, 422)

    def test_predict_rejects_negative_watch_time(self):
        response = client.post("/predict", json={"monthly_watch_time_hours": -1})
        self.assertEqual(response.status_code, 422)

    def test_predict_returns_503_when_model_missing(self):
        with patch("app.main.get_model", return_value=None):
            response = client.post("/predict", json={})
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
