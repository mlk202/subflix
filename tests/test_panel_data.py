import tempfile
import unittest
from pathlib import Path

from panel.data import (
    NewUserStore,
    NotificationLog,
    load_test_subscribers,
    risk_level,
    validate_new_user,
)
from tests.panel_fixtures import write_fake_data


class TestPanelData(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        write_fake_data(self.base)

    def tearDown(self):
        self._tmp.cleanup()

    def test_loads_only_test_split_users_with_names(self):
        users = load_test_subscribers(self.base)
        self.assertEqual([u.user_id for u in users], [3, 1])  # sorted by name
        emma = users[0]
        self.assertEqual(emma.name, "Emma Davis")
        self.assertEqual(emma.country, "UK")
        self.assertEqual(emma.plan, "Basic")
        self.assertEqual(emma.days_since_last_login, 36)

    def test_missing_data_returns_empty_list(self):
        self.assertEqual(load_test_subscribers(self.base / "nothing"), [])

    def test_new_user_ids_continue_dataset_numbering(self):
        store = NewUserStore(self.base)
        self.assertEqual(store.next_user_id(), 25001)
        first = store.add("Ayşe Yılmaz", 28, 2, 12.5, 35)
        second = store.add("", 30, 1, 1.0, 2)
        self.assertEqual((first.user_id, second.user_id), (25001, 25002))
        self.assertTrue(first.is_new)
        self.assertEqual(second.name, "New user")

    def test_new_users_persist_between_sessions(self):
        NewUserStore(self.base).add("Ayşe Yılmaz", 28, 2, 12.5, 35)
        reloaded = NewUserStore(self.base)
        self.assertEqual([u.name for u in reloaded.load()], ["Ayşe Yılmaz"])
        self.assertEqual(reloaded.next_user_id(), 25002)

    def test_label_marks_new_users(self):
        user = NewUserStore(self.base).add("Ayşe Yılmaz", 28, 2, 12.5, 35)
        self.assertEqual(user.label(), "Ayşe Yılmaz · #25001 · New")

    def test_notification_log_keeps_newest_first(self):
        log = NotificationLog(self.base)
        user = load_test_subscribers(self.base)[0]
        log.add(user, "A", "first")
        log.add(user, "B", "second")
        self.assertEqual([e["message"] for e in log.load()], ["second", "first"])

    def test_validation_messages(self):
        self.assertEqual(validate_new_user(28, 12.5, 35), {})
        errors = validate_new_user(5, -1, None)
        self.assertEqual(set(errors), {"age", "watch", "days"})

    def test_risk_levels(self):
        self.assertEqual(risk_level(0.75), "High")
        self.assertEqual(risk_level(0.5), "Medium")
        self.assertEqual(risk_level(0.1), "Low")


if __name__ == "__main__":
    unittest.main()
