import os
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

    def test_model_info_returns_metrics(self):
        response = client.get("/model/info")
        self.assertEqual(response.status_code, 200)
        self.assertIn("test", response.json())
        self.assertIn("accuracy", response.json()["test"])

    def test_notify_requires_topic(self):
        with patch.dict(os.environ, {"NTFY_TOPIC": ""}):
            response = client.post("/notify", json={"days_since_last_login": 40})
        self.assertEqual(response.status_code, 503)

    def test_notify_sends_personalized_message(self):
        with patch.dict(os.environ, {"NTFY_TOPIC": "test-topic"}), patch(
            "app.main.send_push_notification"
        ) as send:
            response = client.post(
                "/notify", json={"user_id": 3, "name": "Emma Davis", "days_since_last_login": 40}
            )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["sent"])
        self.assertEqual(body["notification_action"], "CANCEL_OR_PAUSE_REMINDER")
        self.assertTrue(body["message"].startswith("Hi Emma, we miss you! You have not logged in"))
        send.assert_called_once()
        self.assertEqual(send.call_args.kwargs["topic"], "test-topic")

    def test_notify_skips_when_no_notification_needed(self):
        payload = {"days_since_last_login": 2, "monthly_watch_time_hours": 10, "subscription_tier": 2}
        with patch.dict(os.environ, {"NTFY_TOPIC": "test-topic"}), patch(
            "app.main.send_push_notification"
        ) as send:
            response = client.post("/notify", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["sent"])
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
