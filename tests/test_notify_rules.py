import unittest

from app.main import evaluate_user
from src.notify_rules import get_notification_action


class TestNotifyRules(unittest.TestCase):
    def test_high_risk_30_plus_days_cancel_or_pause(self):
        action, message = get_notification_action(
            days_since_last_login=30,
            monthly_watch_time_hours=1.5,
            subscription_tier=1,
        )
        self.assertEqual(action, "CANCEL_OR_PAUSE_REMINDER")
        self.assertIn("30 or more days", message)
        self.assertIn("cancel or pause", message.lower())

    def test_medium_risk_20_to_29_days_downgrade(self):
        action, message = get_notification_action(
            days_since_last_login=25,
            monthly_watch_time_hours=10.0,
            subscription_tier=2,
        )
        self.assertEqual(action, "DOWNGRADE_PLAN_SUGGESTION")
        self.assertIn("20 to 29 days", message)
        self.assertIn("downgrade", message.lower())

    def test_low_risk_10_to_19_days_content_recommendation(self):
        action, message = get_notification_action(
            days_since_last_login=15,
            monthly_watch_time_hours=2.0,
            subscription_tier=2,
        )
        self.assertEqual(action, "CONTENT_RECOMMENDATION")
        self.assertIn("10 to 19 days", message)
        self.assertIn("content recommendations", message.lower())

    def test_active_user_low_watch_time_downgrade(self):
        action, message = get_notification_action(
            days_since_last_login=5,
            monthly_watch_time_hours=4.0,
            subscription_tier=2,
        )
        self.assertEqual(action, "DOWNGRADE_PLAN_SUGGESTION")
        self.assertIn("4 hours or less", message)
        self.assertIn("downgrade", message.lower())

    def test_upgrade_plan_when_high_watch_time_and_tier_below_3(self):
        action, message = get_notification_action(
            days_since_last_login=2,
            monthly_watch_time_hours=20.0,
            subscription_tier=2,
        )
        self.assertEqual(action, "UPGRADE_PLAN_SUGGESTION")
        self.assertIn("upgrade", message.lower())

    def test_no_notification_for_tier_3_even_with_high_watch_time(self):
        action, message = get_notification_action(
            days_since_last_login=3,
            monthly_watch_time_hours=28.5,
            subscription_tier=3,
        )
        self.assertEqual(action, "NO_NOTIFICATION")
        self.assertEqual(message, "No notification needed.")

    def test_evaluate_user_returns_expected_fields(self):
        result = evaluate_user(
            user_id=205,
            days_since_last_login=4,
            monthly_watch_time_hours=25.0,
            subscription_tier=1,
        )
        self.assertEqual(result["user_id"], 205)
        self.assertEqual(result["notification_action"], "UPGRADE_PLAN_SUGGESTION")
        self.assertGreater(len(result["notification_message"]), 0)


if __name__ == "__main__":
    unittest.main()
