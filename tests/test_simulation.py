import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from app import monitoring
from app.main import app
from app.simulation import Simulation
from app.store import load_test_subscribers
from tests.data_fixtures import write_fake_data

client = TestClient(app)


class SimulationTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        write_fake_data(self.base)
        self._env = patch.dict(os.environ, {"SUBFLIX_DATA_DIR": str(self.base), "NTFY_TOPIC": "test-topic"})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()


class TestSimulation(SimulationTestCase):
    def test_activity_changes_values_without_touching_the_dataset(self):
        sim = Simulation(self.base)
        emma = load_test_subscribers(self.base)[0]  # 36 days since last login
        updated, text = sim.change(emma, "login")
        self.assertEqual((updated.days_since_last_login, text), (0, "Logged in"))
        self.assertTrue(updated.simulated)

        watched, _ = sim.change(updated, "watch", 2)
        self.assertAlmostEqual(watched.monthly_watch_time_hours, round(emma.monthly_watch_time_hours + 2, 2))

        reloaded = sim.apply(load_test_subscribers(self.base))[0]
        self.assertEqual(reloaded.days_since_last_login, 0)
        self.assertEqual(reloaded.last_login, "")
        self.assertEqual(load_test_subscribers(self.base)[0].days_since_last_login, 36)

    def test_time_passing_applies_to_everyone_and_after_a_login(self):
        sim = Simulation(self.base)
        users = load_test_subscribers(self.base)
        sim.change(users[0], "login")
        sim.advance_all(10)
        applied = sim.apply(users)
        self.assertEqual(applied[0].days_since_last_login, 10)
        self.assertEqual(applied[1].days_since_last_login, users[1].days_since_last_login + 10)
        self.assertEqual(sim.changed_count(len(users)), len(users))

    def test_reset(self):
        sim = Simulation(self.base)
        user = load_test_subscribers(self.base)[0]
        sim.change(user, "plan", 3)
        self.assertTrue(sim.reset_user(user.user_id))
        self.assertFalse(sim.is_active())
        sim.advance_all(5)
        sim.reset_all()
        self.assertFalse(sim.is_active())
        self.assertEqual(sim.apply([user])[0], user)


class TestMonitoring(unittest.TestCase):
    def test_psi_is_zero_for_identical_and_large_for_shifted_data(self):
        rng = np.random.default_rng(0)
        reference = pd.Series(rng.uniform(0, 365, 5000))
        same = monitoring.psi_from_counts(*monitoring.numeric_bins(reference, reference)[:2])
        shifted = monitoring.psi_from_counts(*monitoring.numeric_bins(reference, reference + 90)[:2])
        self.assertLess(same, 0.001)
        self.assertGreater(shifted, monitoring.WATCH)

    def test_status_thresholds(self):
        self.assertEqual(monitoring.status(0.05), "Stable")
        self.assertEqual(monitoring.status(0.15), "Watch")
        self.assertEqual(monitoring.status(0.30), "Drift")


class TestSimulationApi(SimulationTestCase):
    def test_activity_endpoint_returns_before_and_after(self):
        response = client.post("/api/subscribers/3/activity", json={"type": "login"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["event"]["before"]["action"], "CANCEL_OR_PAUSE_REMINDER")
        self.assertNotEqual(body["event"]["after"]["action"], "CANCEL_OR_PAUSE_REMINDER")
        self.assertEqual(body["detail"]["profile"]["days_since_last_login"], 0)
        self.assertTrue(body["detail"]["profile"]["simulated"])
        self.assertEqual(client.get("/api/activity").json()[0]["description"], "Logged in")
        self.assertTrue(client.get("/api/status").json()["simulation_active"])

    def test_activity_validation(self):
        self.assertEqual(client.post("/api/subscribers/3/activity", json={"type": "watch"}).status_code, 422)
        self.assertEqual(
            client.post("/api/subscribers/3/activity", json={"type": "advance", "days": 0}).status_code, 422
        )
        self.assertEqual(client.post("/api/subscribers/3/activity", json={"type": "dance"}).status_code, 422)
        missing = client.post("/api/subscribers/999/activity", json={"type": "login"})
        self.assertEqual(missing.status_code, 404)

    def test_reset_subscriber(self):
        client.post("/api/subscribers/3/activity", json={"type": "advance", "days": 30})
        body = client.post("/api/subscribers/3/reset").json()
        self.assertEqual(body["profile"]["days_since_last_login"], 36)
        self.assertFalse(body["profile"]["simulated"])

    def test_advance_and_monitoring(self):
        before = client.get("/api/monitoring").json()
        self.assertTrue(before["available"])
        self.assertEqual(before["days_offset"], 0)
        self.assertEqual(len(before["features"]), 4)

        response = client.post("/api/simulation/advance", json={"days": 300})
        self.assertEqual(response.status_code, 200)
        after = client.get("/api/monitoring").json()
        days = next(f for f in after["features"] if f["feature"] == "Days since last login")
        self.assertEqual(after["days_offset"], 300)
        self.assertEqual(days["status"], "Drift")
        self.assertEqual(after["status"], "Drift")
        self.assertIn("dvc repro", after["message"])

        client.post("/api/simulation/reset")
        self.assertEqual(client.get("/api/monitoring").json()["days_offset"], 0)
        self.assertEqual(client.get("/api/activity").json(), [])

    def test_removing_a_user_clears_its_simulation(self):
        payload = {"age": 30, "subscription_tier": 1, "monthly_watch_time_hours": 5}
        payload["days_since_last_login"] = 3
        user_id = client.post("/api/subscribers", json=payload).json()["profile"]["user_id"]
        client.post(f"/api/subscribers/{user_id}/activity", json={"type": "login"})
        client.delete(f"/api/subscribers/{user_id}")
        self.assertFalse(Simulation(self.base).is_active())


if __name__ == "__main__":
    unittest.main()
