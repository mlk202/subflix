"""Subscriber data for the SUBFLIX console: held-out test users, manually added users and
the notification log. Everything is read from (and written to) the data directory."""

import json
import os
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.features import monthly_hours_from_dataset

TIER_NAMES = {1: "Basic", 2: "Standard", 3: "Premium"}

_lock = threading.Lock()


def data_dir() -> Path:
    return Path(os.getenv("SUBFLIX_DATA_DIR", "data"))


@dataclass
class Subscriber:
    user_id: int
    name: str
    age: int
    subscription_tier: int
    monthly_watch_time_hours: float
    days_since_last_login: int
    country: str = ""
    favorite_genre: str = ""
    last_login: str = ""
    is_new: bool = False
    churn_label: int | None = None
    simulated: bool = False

    @property
    def plan(self) -> str:
        return TIER_NAMES.get(self.subscription_tier, "Unknown")

    def summary(self) -> dict:
        return {
            "user_id": self.user_id,
            "name": self.name,
            "country": self.country,
            "plan": self.plan,
            "is_new": self.is_new,
        }

    def profile(self) -> dict:
        data = asdict(self)
        data.pop("churn_label")
        data["plan"] = self.plan
        data["monthly_watch_time_hours"] = round(self.monthly_watch_time_hours, 1)
        return data


def load_test_subscribers(base: Path | None = None) -> list[Subscriber]:
    """Subscribers from the held-out test split: the model never saw them during training."""
    base = base or data_dir()
    raw_path = base / "raw" / "netflix_users.csv"
    processed_path = base / "processed" / "clean_netflix_users.csv"
    test_ids_path = base / "processed" / "test_users.csv"
    if not (raw_path.exists() and processed_path.exists() and test_ids_path.exists()):
        return []

    test_ids = pd.read_csv(test_ids_path)["User_ID"]
    processed = pd.read_csv(processed_path)
    raw = pd.read_csv(raw_path, usecols=["User_ID", "Name", "Country", "Favorite_Genre", "Last_Login"])
    df = processed[processed["User_ID"].isin(test_ids)].merge(raw, on="User_ID", how="left")
    df = df.sort_values("Name", kind="stable")

    return [
        Subscriber(
            user_id=int(row.User_ID),
            name=str(row.Name),
            age=int(row.Age),
            subscription_tier=int(row.subscription_tier),
            monthly_watch_time_hours=monthly_hours_from_dataset(float(row.Watch_Time_Hours)),
            days_since_last_login=int(row.days_since_last_login),
            country=str(row.Country),
            favorite_genre=str(row.Favorite_Genre),
            last_login=str(row.Last_Login),
            churn_label=int(row.is_churn),
        )
        for row in df.itertuples(index=False)
    ]


def format_name(name: str | None) -> str:
    """Capitalizes the first letter of each word (Turkish-aware: i -> İ, ı -> I)."""

    def capitalize(word: str) -> str:
        first = {"i": "İ", "ı": "I"}.get(word[:1], word[:1].upper())
        return first + word[1:]

    words = (name or "").split()
    return " ".join(capitalize(word) for word in words) or "New user"


def dataset_max_user_id(base: Path | None = None) -> int:
    raw_path = (base or data_dir()) / "raw" / "netflix_users.csv"
    if not raw_path.exists():
        return 25000
    return int(pd.read_csv(raw_path, usecols=["User_ID"])["User_ID"].max())


class NewUserStore:
    """Users added by hand in the console, saved to data/console/new_users.json.

    The file also keeps the last assigned ID, so a removed user's ID is never reused.
    """

    def __init__(self, base: Path | None = None):
        self.base = base or data_dir()
        self.path = self.base / "console" / "new_users.json"

    def _read(self) -> dict:
        if not self.path.exists():
            return {"last_user_id": 0, "users": []}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if isinstance(data, list):  # older format: a plain list of users
            data = {"last_user_id": max((u["user_id"] for u in data), default=0), "users": data}
        return data

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def load(self) -> list[Subscriber]:
        return [Subscriber(**item) for item in self._read()["users"]]

    def next_user_id(self) -> int:
        """Continues the dataset numbering: 25001, 25002, ... IDs of removed users are not reused."""
        data = self._read()
        existing = [u["user_id"] for u in data["users"]]
        return max([dataset_max_user_id(self.base), data["last_user_id"], *existing]) + 1

    def remove(self, user_id: int) -> bool:
        with _lock:
            data = self._read()
            remaining = [u for u in data["users"] if u["user_id"] != user_id]
            if len(remaining) == len(data["users"]):
                return False
            data["last_user_id"] = max([data["last_user_id"], *(u["user_id"] for u in data["users"])])
            data["users"] = remaining
            self._write(data)
        return True

    def add(
        self,
        name: str | None,
        age: int,
        subscription_tier: int,
        monthly_watch_time_hours: float,
        days_since_last_login: int,
    ) -> Subscriber:
        with _lock:
            user = Subscriber(
                user_id=self.next_user_id(),
                name=format_name(name),
                age=age,
                subscription_tier=subscription_tier,
                monthly_watch_time_hours=monthly_watch_time_hours,
                days_since_last_login=days_since_last_login,
                is_new=True,
            )
            data = self._read()
            data["users"].append(asdict(user))
            data["last_user_id"] = max(data["last_user_id"], user.user_id)
            self._write(data)
        return user


class NotificationLog:
    """Notifications sent from the console, saved to data/console/notifications.json."""

    def __init__(self, base: Path | None = None):
        self.path = (base or data_dir()) / "console" / "notifications.json"

    def load(self) -> list[dict]:
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text(encoding="utf-8"))

    def for_user(self, user_id: int) -> list[dict]:
        return [entry for entry in self.load() if entry["user_id"] == user_id]

    def add(self, user: Subscriber, action: str, message: str) -> dict:
        entry = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "user_id": user.user_id,
            "name": user.name,
            "action": action,
            "message": message,
        }
        with _lock:
            entries = [entry] + self.load()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
        return entry
