import json
import os
import urllib.error
import urllib.request
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.notify_rules import get_notification_action

MODEL_PATH = Path("models/churn_model.joblib")
METRICS_PATH = Path("models/metrics.json")
NTFY_SERVER = os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
_cached_model = None

app = FastAPI(
    title="SUBFLIX Churn & Notification API",
    description="Predicts probabilistic churn risk and evaluates subscription notifications.",
    version="1.0.0",
)


class UserRequest(BaseModel):
    user_id: int = 101
    age: int = Field(default=28, ge=13, le=120)
    subscription_tier: int = Field(default=3, ge=1, le=3)
    monthly_watch_time_hours: float = Field(default=2.0, ge=0.0)
    days_since_last_login: float = Field(default=32.0, ge=0.0)


class NotifyRequest(UserRequest):
    name: str | None = Field(default=None, max_length=100)


def get_model():
    global _cached_model
    if _cached_model is not None:
        return _cached_model
    if not MODEL_PATH.exists():
        return None
    _cached_model = joblib.load(MODEL_PATH)
    return _cached_model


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


@app.get("/")
def root():
    return {"service": "SUBFLIX MLOps API", "status": "running", "docs": "/docs"}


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
    model = get_model()
    if model is None:
        raise HTTPException(
            status_code=503,
            detail="Trained model not found. Run src/train.py first.",
        )

    features = pd.DataFrame(
        [
            {
                "Age": user.age,
                "subscription_tier": user.subscription_tier,
                "Watch_Time_Hours": user.monthly_watch_time_hours,
                "days_since_last_login": user.days_since_last_login,
            }
        ]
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


def get_ntfy_topic() -> str:
    return os.getenv("NTFY_TOPIC", "").strip()


def personalize_message(message: str, name: str | None) -> str:
    """Adds a greeting with the user's first name, e.g. 'Hi Emma, you have ...'."""
    first_name = (name or "").strip().split(" ")[0]
    if not first_name:
        return message
    return f"Hi {first_name}, {message[:1].lower()}{message[1:]}"


def send_push_notification(topic: str, title: str, message: str) -> None:
    request = urllib.request.Request(
        f"{NTFY_SERVER}/{topic}",
        data=message.encode("utf-8"),
        headers={"Title": title, "Tags": "tv", "Priority": "high"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        response.read()


@app.post("/notify")
def notify_user(user: NotifyRequest):
    topic = get_ntfy_topic()
    if not topic:
        raise HTTPException(
            status_code=503,
            detail="Notifications are not configured. Set the NTFY_TOPIC environment variable.",
        )

    action, message = get_notification_action(
        days_since_last_login=user.days_since_last_login,
        monthly_watch_time_hours=user.monthly_watch_time_hours,
        subscription_tier=user.subscription_tier,
    )
    if action == "NO_NOTIFICATION":
        return {"user_id": user.user_id, "sent": False, "notification_action": action, "message": message}

    text = personalize_message(message, user.name)
    try:
        send_push_notification(topic=topic, title="SUBFLIX", message=text)
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(
            status_code=502, detail=f"Could not reach the notification service: {exc}"
        ) from exc

    return {"user_id": user.user_id, "sent": True, "notification_action": action, "message": text}


def evaluate_dataset_notifications(
    csv_path: str = "data/processed/clean_netflix_users.csv",
) -> pd.DataFrame:
    df = pd.read_csv(Path(csv_path))

    results = [
        evaluate_user(
            user_id=int(row["User_ID"]),
            days_since_last_login=float(row["days_since_last_login"]),
            monthly_watch_time_hours=float(row["Watch_Time_Hours"]),
            subscription_tier=int(row["subscription_tier"]),
        )
        for _, row in df.iterrows()
    ]
    return pd.DataFrame(results)


def preview_dataset_notifications(
    csv_path: str = "data/processed/clean_netflix_users.csv",
    limit: int = 10,
) -> pd.DataFrame:
    return evaluate_dataset_notifications(csv_path=csv_path).head(limit)


def export_notifications_to_csv(
    input_csv: str = "data/processed/clean_netflix_users.csv",
    output_csv: str = "data/processed/user_notifications.csv",
) -> Path:
    out_path = Path(output_csv)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    notifications_df = evaluate_dataset_notifications(csv_path=input_csv)
    notifications_df.to_csv(out_path, index=False)
    return out_path


if __name__ == "__main__":
    print("--- Single User Check ---")
    sample = evaluate_user(
        user_id=101,
        days_since_last_login=5,
        monthly_watch_time_hours=24.0,
        subscription_tier=2,
    )
    print(sample)

    print("\n--- Dataset Preview (First 10 Users) ---")
    preview_df = preview_dataset_notifications(limit=10)
    print(
        preview_df[
            [
                "user_id",
                "subscription_tier",
                "monthly_watch_time_hours",
                "days_since_last_login",
                "notification_action",
                "notification_message",
            ]
        ].to_string(index=False)
    )

    saved_path = export_notifications_to_csv()
    print(f"\nSaved full notifications CSV to: {saved_path}")
