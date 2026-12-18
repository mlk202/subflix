import json
import os
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Literal

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from app import insights, monitoring
from app.simulation import Simulation
from app.store import NewUserStore, NotificationLog, Subscriber, data_dir, load_test_subscribers
from src.features import model_features, monthly_hours_from_dataset
from src.notify_rules import get_notification_action

MODEL_PATH = Path("models/churn_model.joblib")
METRICS_PATH = Path("models/metrics.json")
STATIC_DIR = Path(__file__).parent / "static"
NTFY_SERVER = os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
_cached_model = None
_scorer = None

app = FastAPI(
    title="SUBFLIX Churn & Notification API",
    description="Predicts churn risk, evaluates subscription notifications and serves the SUBFLIX console.",
    version="2.0.0",
)


class UserRequest(BaseModel):
    user_id: int = 101
    age: int = Field(default=28, ge=13, le=120)
    subscription_tier: int = Field(default=3, ge=1, le=3)
    monthly_watch_time_hours: float = Field(default=2.0, ge=0.0, le=744.0)
    days_since_last_login: float = Field(default=32.0, ge=0.0)


class NotifyRequest(UserRequest):
    name: str | None = Field(default=None, max_length=100)


class ActivityRequest(BaseModel):
    type: Literal["login", "watch", "advance", "plan"]
    hours: float | None = Field(default=None, gt=0, le=24)
    days: int | None = Field(default=None, ge=1, le=365)
    subscription_tier: int | None = Field(default=None, ge=1, le=3)

    @model_validator(mode="after")
    def check_amount(self):
        needed = {"watch": "hours", "advance": "days", "plan": "subscription_tier"}.get(self.type)
        if needed and getattr(self, needed) is None:
            raise ValueError(f"'{needed}' is required for '{self.type}'")
        return self


class AdvanceRequest(BaseModel):
    days: int = Field(ge=1, le=365)


class NewUserRequest(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    age: int = Field(ge=13, le=120)
    subscription_tier: int = Field(ge=1, le=3)
    monthly_watch_time_hours: float = Field(ge=0.0, le=744.0)
    days_since_last_login: int = Field(ge=0, le=3650)


def get_model():
    global _cached_model
    if _cached_model is not None:
        return _cached_model
    if not MODEL_PATH.exists():
        return None
    _cached_model = joblib.load(MODEL_PATH)
    return _cached_model


def require_model():
    model = get_model()
    if model is None:
        raise HTTPException(status_code=503, detail="Trained model not found. Run src/train.py first.")
    return model


def get_scorer() -> insights.Scorer:
    global _scorer
    model = require_model()
    reference = list(_test_subscribers(str(data_dir().resolve())))
    if _scorer is None or _scorer.model is not model or _scorer.reference_size != len(reference):
        _scorer = insights.Scorer(model, reference)
    return _scorer


def evaluate_user(
    user_id: int,
    days_since_last_login: float,
    monthly_watch_time_hours: float,
    subscription_tier: int,
) -> dict:
    action, message = get_notification_action(
        days_since_last_login=days_since_last_login,
        monthly_watch_time_hours=monthly_watch_time_hours,
        subscription_tier=subscription_tier,
    )
    return {
        "user_id": user_id,
        "subscription_tier": subscription_tier,
        "monthly_watch_time_hours": monthly_watch_time_hours,
        "days_since_last_login": days_since_last_login,
        "notification_action": action,
        "notification_message": message,
    }


def get_ntfy_topic() -> str:
    return os.getenv("NTFY_TOPIC", "").strip()


def send_push_notification(topic: str, title: str, message: str) -> None:
    request = urllib.request.Request(
        f"{NTFY_SERVER}/{topic}",
        data=message.encode("utf-8"),
        headers={"Title": title, "Tags": "tv", "Priority": "high"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        response.read()


def require_topic() -> str:
    topic = get_ntfy_topic()
    if not topic:
        raise HTTPException(
            status_code=503,
            detail="Phone notifications are not configured. Set the NTFY_TOPIC environment variable.",
        )
    return topic


def push(message: str) -> None:
    topic = require_topic()
    try:
        send_push_notification(topic=topic, title="SUBFLIX", message=message)
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(
            status_code=502, detail=f"Could not reach the notification service: {exc}"
        ) from exc


# ---------- Core API ----------


@app.get("/")
def root():
    return {"service": "SUBFLIX MLOps API", "status": "running", "docs": "/docs", "console": "/app/"}


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "model_loaded": get_model() is not None,
        "notifications_enabled": bool(get_ntfy_topic()),
    }


@app.get("/model/info")
def model_info():
    if not METRICS_PATH.exists():
        raise HTTPException(status_code=404, detail="Model metrics not found. Run src/train.py first.")
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


@app.post("/predict")
def predict_user(user: UserRequest):
    model = require_model()
    features = model_features(
        age=user.age,
        subscription_tier=user.subscription_tier,
        monthly_watch_time_hours=user.monthly_watch_time_hours,
        days_since_last_login=user.days_since_last_login,
    )
    churn_pred = int(model.predict(features)[0])
    churn_prob = float(model.predict_proba(features)[0][1])

    notification = evaluate_user(
        user_id=user.user_id,
        days_since_last_login=user.days_since_last_login,
        monthly_watch_time_hours=user.monthly_watch_time_hours,
        subscription_tier=user.subscription_tier,
    )
    return {
        **notification,
        "churn_prediction": churn_pred,
        "churn_probability": round(churn_prob, 4),
    }


@app.post("/notify")
def notify_user(user: NotifyRequest):
    require_topic()
    action, message = get_notification_action(
        days_since_last_login=user.days_since_last_login,
        monthly_watch_time_hours=user.monthly_watch_time_hours,
        subscription_tier=user.subscription_tier,
    )
    if action == "NO_NOTIFICATION":
        return {"user_id": user.user_id, "sent": False, "notification_action": action, "message": message}

    text = insights.personalize(message, user.name)
    push(text)
    return {"user_id": user.user_id, "sent": True, "notification_action": action, "message": text}


# ---------- Console API ----------


@lru_cache(maxsize=4)
def _test_subscribers(base: str) -> tuple[Subscriber, ...]:
    return tuple(load_test_subscribers(Path(base)))


def original_subscribers() -> list[Subscriber]:
    base = data_dir()
    return list(_test_subscribers(str(base.resolve()))) + NewUserStore(base).load()


def all_subscribers() -> list[Subscriber]:
    """Subscribers with any simulated activity applied."""
    return Simulation().apply(original_subscribers())


def find_subscriber(user_id: int) -> Subscriber:
    for user in all_subscribers():
        if user.user_id == user_id:
            return user
    raise HTTPException(status_code=404, detail=f"Subscriber #{user_id} not found.")


@app.get("/api/status")
def console_status():
    users = all_subscribers()
    return {
        "model_loaded": get_model() is not None,
        "notifications_enabled": bool(get_ntfy_topic()),
        "subscribers": len(users),
        "data_available": len(users) > 0,
        "next_user_id": NewUserStore().next_user_id(),
        "simulation_active": Simulation().is_active(),
    }


@app.get("/api/overview")
def console_overview():
    return insights.overview(all_subscribers(), get_scorer(), NotificationLog())


@app.get("/api/subscribers")
def search_subscribers(q: str = "", limit: int = 8):
    query = q.strip().lower()
    users = all_subscribers()
    if query:
        users = [
            u
            for u in users
            if query in u.name.lower() or query == str(u.user_id) or query in u.country.lower()
        ]
        users.sort(key=lambda u: (not u.name.lower().startswith(query), u.name))
    return [u.summary() for u in users[: max(1, min(limit, 50))]]


@app.get("/api/subscribers/{user_id}")
def subscriber_detail(user_id: int):
    return insights.subscriber_detail(find_subscriber(user_id), get_scorer(), NotificationLog())


@app.post("/api/subscribers", status_code=201)
def create_subscriber(request: NewUserRequest):
    user = NewUserStore().add(**request.model_dump())
    return insights.subscriber_detail(user, get_scorer(), NotificationLog())


@app.delete("/api/subscribers/{user_id}")
def remove_subscriber(user_id: int):
    user = find_subscriber(user_id)
    if not user.is_new:
        raise HTTPException(
            status_code=403,
            detail="Only users added in the console can be removed. Dataset subscribers are kept.",
        )
    NewUserStore().remove(user_id)
    Simulation().reset_user(user_id)
    return {"removed": True, "user_id": user_id, "name": user.name}


@app.post("/api/subscribers/{user_id}/notify")
def notify_subscriber(user_id: int):
    user = find_subscriber(user_id)
    decision = insights.decide(user)
    if not decision["sends"]:
        raise HTTPException(status_code=409, detail="No notification is needed for this subscriber.")
    push(decision["message"])
    entry = NotificationLog().add(user, decision["action"], decision["message"])
    return {"sent": True, "entry": entry}


@app.get("/api/notifications")
def notification_history(limit: int = 200):
    existing = {user.user_id for user in all_subscribers()}
    entries = NotificationLog().load()[: max(1, min(limit, 1000))]
    return [{**entry, "removed": entry["user_id"] not in existing} for entry in entries]


def _snapshot(user: Subscriber) -> dict:
    probability = get_scorer().probabilities([user])[user.user_id]
    decision = insights.decide(user)
    return {
        "probability": round(probability, 4),
        "risk": insights.risk_level(probability),
        "action": decision["action"],
        "label": decision["label"],
    }


@app.post("/api/subscribers/{user_id}/activity")
def simulate_activity(user_id: int, request: ActivityRequest):
    user = find_subscriber(user_id)
    amount = {"watch": request.hours, "advance": request.days, "plan": request.subscription_tier}
    before = _snapshot(user)
    updated, description = Simulation().change(user, request.type, amount.get(request.type))
    after = _snapshot(updated)
    event = Simulation().log(
        {
            "user_id": user.user_id,
            "name": user.name,
            "type": request.type,
            "description": description,
            "before": before,
            "after": after,
        }
    )
    return {"event": event, "detail": insights.subscriber_detail(updated, get_scorer(), NotificationLog())}


@app.post("/api/subscribers/{user_id}/reset")
def reset_subscriber(user_id: int):
    user = find_subscriber(user_id)
    before = _snapshot(user)
    simulation = Simulation()
    simulation.reset_user(user_id)
    restored = find_subscriber(user_id)
    simulation.log(
        {
            "user_id": user.user_id,
            "name": user.name,
            "type": "reset",
            "description": "Reset to original data",
            "before": before,
            "after": _snapshot(restored),
        }
    )
    return insights.subscriber_detail(restored, get_scorer(), NotificationLog())


@app.get("/api/activity")
def activity_log(limit: int = 200):
    return Simulation().events()[: max(1, min(limit, 500))]


@app.post("/api/simulation/advance")
def advance_time(request: AdvanceRequest):
    scorer = get_scorer()
    before = scorer.probabilities(all_subscribers())
    simulation = Simulation()
    offset = simulation.advance_all(request.days)
    after = scorer.probabilities(all_subscribers())
    high = lambda probs: sum(p >= 0.70 for p in probs.values())  # noqa: E731
    simulation.log(
        {
            "user_id": None,
            "name": "All subscribers",
            "type": "advance_all",
            "description": f"{request.days} days passed for everyone (total {offset} days)",
            "summary": {"high_risk_before": high(before), "high_risk_after": high(after)},
        }
    )
    return {"days_offset": offset, "high_risk_before": high(before), "high_risk_after": high(after)}


@app.post("/api/simulation/reset")
def reset_simulation():
    Simulation().reset_all()
    return {"reset": True}


@app.get("/api/monitoring")
def monitoring_report():
    scorer = get_scorer()
    originals = list(_test_subscribers(str(data_dir().resolve())))
    current = all_subscribers()
    simulation = Simulation()
    return monitoring.build_report(
        reference=monitoring.load_training_reference(),
        current_users=current,
        baseline_probs=list(scorer.probabilities(originals).values()),
        current_probs=list(scorer.probabilities(current).values()),
        days_offset=simulation.days_offset,
        changed_subscribers=simulation.changed_count(len(current)),
    )


@app.get("/api/model")
def console_model():
    model = require_model()
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8")) if METRICS_PATH.exists() else {}
    test_users = list(_test_subscribers(str(data_dir().resolve())))
    return insights.model_report(model, metrics, test_users, MODEL_PATH)


# ---------- Console UI ----------


@app.get("/app", include_in_schema=False)
def console_redirect():
    return RedirectResponse(url="/app/")


app.mount("/app", StaticFiles(directory=STATIC_DIR, html=True), name="console")


# ---------- Dataset helpers ----------


def evaluate_dataset_notifications(
    csv_path: str = "data/processed/clean_netflix_users.csv",
) -> pd.DataFrame:
    df = pd.read_csv(Path(csv_path))
    results = [
        evaluate_user(
            user_id=int(row["User_ID"]),
            days_since_last_login=float(row["days_since_last_login"]),
            monthly_watch_time_hours=monthly_hours_from_dataset(float(row["Watch_Time_Hours"])),
            subscription_tier=int(row["subscription_tier"]),
        )
        for _, row in df.iterrows()
    ]
    return pd.DataFrame(results)


def export_notifications_to_csv(
    input_csv: str = "data/processed/clean_netflix_users.csv",
    output_csv: str = "data/processed/user_notifications.csv",
) -> Path:
    out_path = Path(output_csv)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    evaluate_dataset_notifications(csv_path=input_csv).to_csv(out_path, index=False, lineterminator="\n")
    return out_path


if __name__ == "__main__":
    print(evaluate_user(101, days_since_last_login=5, monthly_watch_time_hours=24.0, subscription_tier=2))
    print(f"Saved notifications CSV to: {export_notifications_to_csv()}")
