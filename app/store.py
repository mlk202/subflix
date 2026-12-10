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


def dataset_max_user_id(base: Path | None = None) -> int:
    raw_path = (base or data_dir()) / "raw" / "netflix_users.csv"
    if not raw_path.exists():
        return 25000
    return int(pd.read_csv(raw_path, usecols=["User_ID"])["User_ID"].max())


class NewUserStore:
    """Users added by hand in the console, saved to data/console/new_users.json."""

    def __init__(self, base: Path | None = None):
        self.base = base or data_dir()
        self.path = self.base / "console" / "new_users.json"

    def load(self) -> list[Subscriber]:
        if not self.path.exists():
            return []
        return [Subscriber(**item) for item in json.loads(self.path.read_text(encoding="utf-8"))]

    def next_user_id(self) -> int:
        """Continues the dataset numbering: 25001, 25002, ..."""
        existing = [user.user_id for user in self.load()]
        return max([dataset_max_user_id(self.base), *existing]) + 1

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
                name=(name or "").strip() or "New user",
                age=age,
                subscription_tier=subscription_tier,
                monthly_watch_time_hours=monthly_watch_time_hours,
                days_since_last_login=days_since_last_login,
                is_new=True,
            )
            users = self.load() + [user]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps([asdict(u) for u in users], indent=2), encoding="utf-8")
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
