"""Data access for the SUBFLIX control panel (no Streamlit code here, so it can be unit tested)."""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

TIER_NAMES = {1: "Basic", 2: "Standard", 3: "Premium"}
TIER_VALUES = {name: value for value, name in TIER_NAMES.items()}

# Display-only thresholds for the churn probability; they do not affect the notification rules.
RISK_LEVELS = [(0.70, "High"), (0.40, "Medium"), (0.0, "Low")]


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

    @property
    def plan(self) -> str:
        return TIER_NAMES.get(self.subscription_tier, "Unknown")

    def label(self) -> str:
        tag = " · New" if self.is_new else ""
        place = f" · {self.country}" if self.country else ""
        return f"{self.name} · #{self.user_id}{place}{tag}"

    def to_api_payload(self) -> dict:
        return {
            "user_id": self.user_id,
            "age": self.age,
            "subscription_tier": self.subscription_tier,
            "monthly_watch_time_hours": self.monthly_watch_time_hours,
            "days_since_last_login": self.days_since_last_login,
        }


def risk_level(probability: float) -> str:
    for threshold, name in RISK_LEVELS:
        if probability >= threshold:
            return name
    return "Low"


def load_test_subscribers(base: Path | None = None) -> list[Subscriber]:
    """Subscribers from the held-out test split (never seen by the model during training)."""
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
            monthly_watch_time_hours=float(row.Watch_Time_Hours),
            days_since_last_login=int(row.days_since_last_login),
            country=str(row.Country),
            favorite_genre=str(row.Favorite_Genre),
            last_login=str(row.Last_Login),
        )
        for row in df.itertuples(index=False)
    ]


def dataset_max_user_id(base: Path | None = None) -> int:
    raw_path = (base or data_dir()) / "raw" / "netflix_users.csv"
    if not raw_path.exists():
        return 25000
    return int(pd.read_csv(raw_path, usecols=["User_ID"])["User_ID"].max())


class NewUserStore:
    """Users added by hand in the panel, saved to data/panel/new_users.json."""

    def __init__(self, base: Path | None = None):
        self.path = (base or data_dir()) / "panel" / "new_users.json"
        self._dataset_max = dataset_max_user_id(base)

    def load(self) -> list[Subscriber]:
        if not self.path.exists():
            return []
        items = json.loads(self.path.read_text(encoding="utf-8"))
        return [Subscriber(**item) for item in items]

    def next_user_id(self) -> int:
        """Continues the dataset numbering: 25001, 25002, ..."""
        existing = [user.user_id for user in self.load()]
        return max([self._dataset_max, *existing]) + 1

    def add(
        self,
        name: str,
        age: int,
        subscription_tier: int,
        monthly_watch_time_hours: float,
        days_since_last_login: int,
    ) -> Subscriber:
        user = Subscriber(
            user_id=self.next_user_id(),
            name=name.strip() or "New user",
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
    """History of notifications sent from the panel, saved to data/panel/notifications.json."""

    def __init__(self, base: Path | None = None):
        self.path = (base or data_dir()) / "panel" / "notifications.json"

    def load(self) -> list[dict]:
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text(encoding="utf-8"))

    def add(self, user: Subscriber, action: str, message: str) -> dict:
        entry = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user_id": user.user_id,
            "name": user.name,
            "action": action,
            "message": message,
        }
        entries = [entry] + self.load()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
        return entry


def validate_new_user(age, watch_hours, days) -> dict[str, str]:
    """Returns field -> error message for invalid manual input (empty dict when valid)."""
    errors = {}
    if age is None or not 13 <= age <= 120:
        errors["age"] = "Age must be between 13 and 120."
    if watch_hours is None or watch_hours < 0:
        errors["watch"] = "Watch time cannot be negative."
    if days is None or days < 0:
        errors["days"] = "Days since last login cannot be negative."
    return errors
