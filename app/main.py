from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.notify_rules import get_notification_action

MODEL_PATH = Path("models/churn_model.joblib")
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
    }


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
