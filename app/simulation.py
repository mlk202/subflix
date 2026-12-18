"""Simulated subscriber activity for demos: logins, watching, time passing and plan changes.

The dataset is never modified. Changes are stored in data/console/simulation.json as
per-subscriber overrides plus a global "days passed" offset, and are applied on top of
the original values when subscribers are loaded. Everything can be reset.
"""

import json
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from app.store import TIER_NAMES, Subscriber, data_dir

MAX_MONTHLY_HOURS = 744.0
_lock = threading.Lock()


class Simulation:
    def __init__(self, base: Path | None = None):
        self.path = (base or data_dir()) / "console" / "simulation.json"

    # ---------- storage ----------
    def _read(self) -> dict:
        if not self.path.exists():
            return {"days_offset": 0, "overrides": {}, "events": []}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---------- reading ----------
    @property
    def days_offset(self) -> int:
        return int(self._read()["days_offset"])

    def events(self) -> list[dict]:
        return self._read()["events"]

    def changed_count(self, total: int) -> int:
        """How many subscribers have simulated values (everyone once time has passed)."""
        data = self._read()
        return total if data["days_offset"] else len(data["overrides"])

    def is_active(self) -> bool:
        data = self._read()
        return bool(data["days_offset"] or data["overrides"])

    def apply(self, users: list[Subscriber]) -> list[Subscriber]:
        """Returns the subscribers with simulated changes applied."""
        data = self._read()
        return [self._apply_one(user, data) for user in users]

    @staticmethod
    def _apply_one(user: Subscriber, data: dict) -> Subscriber:
        offset = int(data["days_offset"])
        override = data["overrides"].get(str(user.user_id))
        if override is None:
            if not offset:
                return user
            return replace(
                user, days_since_last_login=user.days_since_last_login + offset, last_login="", simulated=True
            )

        values = {k: v for k, v in override.items() if k in ("subscription_tier", "monthly_watch_time_hours")}
        days = override.get("days_since_last_login", user.days_since_last_login)
        # Days stored for one subscriber keep counting when time passes for everyone afterwards
        days += offset - int(override.get("offset_at", 0))
        # The original last login date no longer applies once activity is simulated
        return replace(user, **values, days_since_last_login=days, last_login="", simulated=True)

    # ---------- changes ----------
    def change(self, user: Subscriber, kind: str, amount: float | None = None) -> tuple[Subscriber, str]:
        """Applies one activity to an (already simulated) subscriber and returns it with a description."""
        if kind == "login":
            changes, text = {"days_since_last_login": 0}, "Logged in"
        elif kind == "watch":
            hours = float(amount or 0)
            watched = min(user.monthly_watch_time_hours + hours, MAX_MONTHLY_HOURS)
            changes = {"days_since_last_login": 0, "monthly_watch_time_hours": round(watched, 2)}
            text = f"Watched {hours:g} h"
        elif kind == "advance":
            days = int(amount or 0)
            changes = {"days_since_last_login": user.days_since_last_login + days}
            text = f"{days} days passed without a login"
        elif kind == "plan":
            tier = int(amount or user.subscription_tier)
            changes, text = {"subscription_tier": tier}, f"Changed plan to {TIER_NAMES[tier]}"
        else:
            raise ValueError(f"Unknown activity: {kind}")

        with _lock:
            data = self._read()
            current = data["overrides"].get(str(user.user_id), {})
            current.update(
                {
                    "subscription_tier": user.subscription_tier,
                    "monthly_watch_time_hours": user.monthly_watch_time_hours,
                    "days_since_last_login": user.days_since_last_login,
                    **changes,
                    "offset_at": data["days_offset"],
                }
            )
            data["overrides"][str(user.user_id)] = current
            self._write(data)
        return replace(user, **changes, last_login="", simulated=True), text

    def reset_user(self, user_id: int) -> bool:
        with _lock:
            data = self._read()
            removed = data["overrides"].pop(str(user_id), None) is not None
            if removed:
                self._write(data)
        return removed

    def advance_all(self, days: int) -> int:
        with _lock:
            data = self._read()
            data["days_offset"] = int(data["days_offset"]) + days
            self._write(data)
            return data["days_offset"]

    def reset_all(self) -> None:
        with _lock:
            self._write({"days_offset": 0, "overrides": {}, "events": []})

    def log(self, event: dict) -> dict:
        entry = {"time": datetime.now().isoformat(timespec="seconds"), **event}
        with _lock:
            data = self._read()
            data["events"] = [entry] + data["events"][:499]
            self._write(data)
        return entry
