import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import insights
from app.main import app
from app.store import NewUserStore, NotificationLog, format_name, load_test_subscribers
from tests.data_fixtures import write_fake_data

client = TestClient(app)


class ConsoleTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        write_fake_data(self.base)
        self._env = patch.dict(os.environ, {"SUBFLIX_DATA_DIR": str(self.base), "NTFY_TOPIC": "test-topic"})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()


class TestStore(ConsoleTestCase):
    def test_loads_only_test_split_users_with_scaled_watch_time(self):
        users = load_test_subscribers(self.base)
        self.assertEqual([u.user_id for u in users], [3, 1])  # sorted by name
        emma = users[0]
        self.assertEqual((emma.name, emma.country, emma.plan), ("Emma Davis", "UK", "Basic"))
        self.assertAlmostEqual(emma.monthly_watch_time_hours, 35.89 / 12)
        self.assertEqual(emma.churn_label, 1)

    def test_missing_data_returns_empty_list(self):
        self.assertEqual(load_test_subscribers(self.base / "nothing"), [])

    def test_new_user_ids_continue_dataset_numbering_and_persist(self):
        store = NewUserStore(self.base)
        self.assertEqual(store.next_user_id(), 25001)
        first = store.add("Ayşe Yılmaz", 28, 2, 12.5, 35)
        second = store.add("", 30, 1, 1.0, 2)
        self.assertEqual((first.user_id, second.user_id), (25001, 25002))
        self.assertEqual(second.name, "New user")
        self.assertEqual(NewUserStore(self.base).next_user_id(), 25003)

    def test_removed_user_ids_are_not_reused(self):
        store = NewUserStore(self.base)
        first = store.add("a", 28, 2, 12.5, 35)
        second = store.add("b", 28, 2, 12.5, 35)
        self.assertTrue(store.remove(second.user_id))
        self.assertFalse(store.remove(second.user_id))
        self.assertEqual([u.user_id for u in store.load()], [first.user_id])
        self.assertEqual(store.next_user_id(), 25003)

    def test_reads_the_older_list_format(self):
        path = self.base / "console" / "new_users.json"
        path.parent.mkdir(parents=True)
        old = {"user_id": 25001, "name": "Old", "age": 30, "subscription_tier": 1,
               "monthly_watch_time_hours": 3.0, "days_since_last_login": 2, "is_new": True}
        path.write_text(json.dumps([old]), encoding="utf-8")
        store = NewUserStore(self.base)
        self.assertEqual([u.name for u in store.load()], ["Old"])
        self.assertEqual(store.next_user_id(), 25002)

    def test_notification_log_keeps_newest_first(self):
        log = NotificationLog(self.base)
        user = load_test_subscribers(self.base)[0]
        log.add(user, "A", "first")
        log.add(user, "B", "second")
        self.assertEqual([e["message"] for e in log.load()], ["second", "first"])
        self.assertEqual(len(log.for_user(user.user_id)), 2)


class TestInsights(unittest.TestCase):
    def test_risk_levels(self):
        self.assertEqual(insights.risk_level(0.75), "High")
        self.assertEqual(insights.risk_level(0.5), "Medium")
        self.assertEqual(insights.risk_level(0.1), "Low")

    def test_format_name(self):
        self.assertEqual(format_name("alperen"), "Alperen")
        self.assertEqual(format_name("  ayşe   yılmaz "), "Ayşe Yılmaz")
        self.assertEqual(format_name("irem ılgaz"), "İrem Ilgaz")
        self.assertEqual(format_name(""), "New user")
        self.assertEqual(format_name(None), "New user")

    def test_personalize(self):
        self.assertEqual(insights.personalize("You have.", "Emma Davis"), "Hi Emma, you have.")
        self.assertEqual(insights.personalize("You have.", "New user"), "You have.")
        self.assertEqual(insights.personalize("You have.", "alperen"), "Hi Alperen, you have.")
        self.assertEqual(insights.personalize("You have.", None), "You have.")

    def test_rule_reason_matches_action(self):
        self.assertIn("rule: 30 days", insights.rule_reason("CANCEL_OR_PAUSE_REMINDER", 45, 10))
        self.assertIn("4 h or less", insights.rule_reason("DOWNGRADE_PLAN_SUGGESTION", 3, 2))
        self.assertIn("20 to 29", insights.rule_reason("DOWNGRADE_PLAN_SUGGESTION", 25, 2))


class TestConsoleApi(ConsoleTestCase):
    def test_status(self):
        body = client.get("/api/status").json()
        self.assertTrue(body["model_loaded"])
        self.assertTrue(body["notifications_enabled"])
        self.assertEqual(body["subscribers"], 2)
        self.assertEqual(body["next_user_id"], 25001)

    def test_overview(self):
        body = client.get("/api/overview").json()
        self.assertEqual(body["total_subscribers"], 2)
        self.assertEqual(sum(body["risk_counts"].values()), 2)
        self.assertEqual(sum(body["probability_histogram"]), 2)
        self.assertEqual(sum(a["count"] for a in body["action_counts"]), 2)
        self.assertEqual(len(body["top_at_risk"]), 2)
        probs = [u["probability"] for u in body["top_at_risk"]]
        self.assertEqual(probs, sorted(probs, reverse=True))

    def test_search(self):
        self.assertEqual([u["user_id"] for u in client.get("/api/subscribers?q=emma").json()], [3])
        self.assertEqual([u["user_id"] for u in client.get("/api/subscribers?q=1").json()], [1])
        self.assertEqual(len(client.get("/api/subscribers").json()), 2)

    def test_subscriber_detail(self):
        body = client.get("/api/subscribers/3").json()
        self.assertEqual(body["profile"]["name"], "Emma Davis")
        self.assertEqual(body["profile"]["monthly_watch_time_hours"], 3.0)
        self.assertGreaterEqual(body["prediction"]["probability"], 0.0)
        self.assertLessEqual(body["prediction"]["probability"], 1.0)
        self.assertEqual(body["decision"]["action"], "CANCEL_OR_PAUSE_REMINDER")
        self.assertTrue(body["decision"]["message"].startswith("Hi Emma, we miss you!"))
        self.assertEqual(len(body["factors"]), 4)
        watch = next(f for f in body["factors"] if f["feature"] == "Watch time")
        self.assertIn("h / month", watch["average"])

    def test_unknown_subscriber_returns_404(self):
        self.assertEqual(client.get("/api/subscribers/999").status_code, 404)

    def test_create_subscriber(self):
        payload = {
            "name": "Ayşe Yılmaz",
            "age": 28,
            "subscription_tier": 1,
            "monthly_watch_time_hours": 25,
            "days_since_last_login": 2,
        }
        response = client.post("/api/subscribers", json=payload)
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["profile"]["user_id"], 25001)
        self.assertTrue(body["profile"]["is_new"])
        self.assertEqual(body["decision"]["action"], "UPGRADE_PLAN_SUGGESTION")
        self.assertEqual(client.get("/api/subscribers/25001").status_code, 200)

    def test_remove_added_subscriber(self):
        payload = {"name": "alperen", "age": 21, "subscription_tier": 2, "monthly_watch_time_hours": 30}
        payload["days_since_last_login"] = 4
        created = client.post("/api/subscribers", json=payload).json()["profile"]
        self.assertEqual(created["name"], "Alperen")
        with patch("app.main.send_push_notification"):
            client.post(f"/api/subscribers/{created['user_id']}/notify")

        response = client.delete(f"/api/subscribers/{created['user_id']}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(client.get(f"/api/subscribers/{created['user_id']}").status_code, 404)
        history = client.get("/api/notifications").json()
        self.assertTrue(history[0]["removed"])
        self.assertEqual(client.get("/api/status").json()["next_user_id"], 25002)

    def test_dataset_subscribers_cannot_be_removed(self):
        self.assertEqual(client.delete("/api/subscribers/3").status_code, 403)
        self.assertEqual(client.get("/api/subscribers/3").status_code, 200)

    def test_remove_unknown_subscriber_returns_404(self):
        self.assertEqual(client.delete("/api/subscribers/999").status_code, 404)

    def test_create_subscriber_validates_input(self):
        payload = {"age": 5, "subscription_tier": 4, "monthly_watch_time_hours": -1}
        payload["days_since_last_login"] = 1
        self.assertEqual(client.post("/api/subscribers", json=payload).status_code, 422)

    def test_notify_subscriber_sends_and_logs(self):
        with patch("app.main.send_push_notification") as send:
            response = client.post("/api/subscribers/3/notify")
        self.assertEqual(response.status_code, 200)
        send.assert_called_once()
        self.assertIn("Hi Emma", send.call_args.kwargs["message"])
        history = client.get("/api/notifications").json()
        self.assertEqual(history[0]["user_id"], 3)
        self.assertEqual(len(client.get("/api/subscribers/3").json()["history"]), 1)

    def test_notify_returns_409_when_no_notification_is_planned(self):
        payload = {"age": 30, "subscription_tier": 3, "monthly_watch_time_hours": 10}
        payload["days_since_last_login"] = 1
        user_id = client.post("/api/subscribers", json=payload).json()["profile"]["user_id"]
        with patch("app.main.send_push_notification") as send:
            response = client.post(f"/api/subscribers/{user_id}/notify")
        self.assertEqual(response.status_code, 409)
        send.assert_not_called()

    def test_notify_requires_topic(self):
        with patch.dict(os.environ, {"NTFY_TOPIC": ""}):
            self.assertEqual(client.post("/api/subscribers/3/notify").status_code, 503)

    def test_model_report(self):
        body = client.get("/api/model").json()
        self.assertEqual(body["model"], "XGBoost")
        self.assertIn("accuracy", body["test"])
        self.assertEqual(len(body["feature_importance"]), 4)
        self.assertAlmostEqual(sum(f["importance"] for f in body["feature_importance"]), 1.0, places=2)
        self.assertEqual(sum(body["confusion_matrix"].values()), 2)

    def test_console_page_is_served(self):
        response = client.get("/app/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("SUBFLIX Retention Console", response.text)
        self.assertEqual(client.get("/app/app.js").status_code, 200)


if __name__ == "__main__":
    unittest.main()
