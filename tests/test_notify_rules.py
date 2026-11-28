import unittest

from app.main import evaluate_user
from src.notify_rules import get_notification_action


class TestNotifyRules(unittest.TestCase):
    def test_cancel_or_pause_takes_priority_over_low_watch_time(self):
        action, message = get_notification_action(
            days_since_last_login=30,
            monthly_watch_time_hours=1.5,
            subscription_tier=1,
        )
        self.assertEqual(action, "CANCEL_OR_PAUSE_REMINDER")
        self.assertIn("29 days", message)
        self.assertIn("cancel or pause", message.lower())

    def test_downgrade_plan_when_active_and_low_watch_time(self):
        action, message = get_notification_action(
            days_since_last_login=10,
            monthly_watch_time_hours=4.0,
            subscription_tier=2,
        )
        self.assertEqual(action, "DOWNGRADE_PLAN_SUGGESTION")
        self.assertIn("4 hours", message)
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
