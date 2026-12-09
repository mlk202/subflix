import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import panel.api_client  # noqa: F401  (patched below)
from tests.panel_fixtures import write_fake_data

APP = str(Path(__file__).resolve().parents[1] / "panel" / "app.py")
HEALTH = {"status": "healthy", "model_loaded": True, "notifications_enabled": True}
PREDICTION = {
    "user_id": 3,
    "notification_action": "CANCEL_OR_PAUSE_REMINDER",
    "notification_message": "You have not logged in for 30 or more days.",
    "churn_prediction": 1,
    "churn_probability": 0.8123,
}
METRICS = {"model": "XGBoost", "validation": {"accuracy": 0.7472}, "test": {"accuracy": 0.7448}}


def page_text(at: AppTest) -> str:
    return " ".join(str(m.value) for m in at.markdown)


class TestPanelApp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        write_fake_data(self.base)
        self._env = patch.dict(os.environ, {"SUBFLIX_DATA_DIR": str(self.base)})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()

    def test_shows_error_when_api_is_offline(self):
        at = AppTest.from_file(APP, default_timeout=30).run()
        self.assertFalse(at.exception)
        self.assertTrue(any("not reachable" in e.value for e in at.error))

    @patch("panel.api_client.model_info", return_value=METRICS)
    @patch("panel.api_client.predict", return_value=PREDICTION)
    @patch("panel.api_client.health", return_value=HEALTH)
    def test_find_subscriber_shows_risk_and_preview(self, *_):
        at = AppTest.from_file(APP, default_timeout=30).run()
        self.assertFalse(at.exception)
        at.selectbox[0].set_value(3).run()
        self.assertFalse(at.exception)
        text = page_text(at)
        self.assertIn("Emma Davis", text)
        self.assertIn("81.2%", text)
        self.assertIn("High risk", text)
        self.assertIn("Hi Emma, you have not logged in", text)

    @patch("panel.api_client.model_info", return_value=METRICS)
    @patch("panel.api_client.predict", return_value=PREDICTION)
    @patch("panel.api_client.health", return_value=HEALTH)
    def test_new_user_form_validates_and_assigns_next_id(self, *_):
        at = AppTest.from_file(APP, default_timeout=30).run()
        self.assertEqual(at.text_input[0].value, "25001")
        submit = next(b for b in at.button if b.label == "Add user and predict")

        at.number_input[0].set_value(5)
        submit.click().run()
        self.assertTrue(any("between 13 and 120" in e.value for e in at.error))

        at.text_input[1].set_value("Ayşe Yılmaz")
        at.number_input[0].set_value(28)
        at.number_input[1].set_value(12.5)
        at.selectbox[1].set_value("Standard")
        at.number_input[2].set_value(35)
        next(b for b in at.button if b.label == "Add user and predict").click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("User #25001 added" in s.value for s in at.success))
        self.assertTrue((self.base / "panel" / "new_users.json").exists())


if __name__ == "__main__":
    unittest.main()
