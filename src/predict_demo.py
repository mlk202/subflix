"""Prints churn predictions and notification decisions for a few sample users."""

import joblib

from src.features import model_features
from src.notify_rules import get_notification_action

TIER_NAMES = {1: "Basic", 2: "Standard", 3: "Premium"}

model = joblib.load("models/churn_model.joblib")

sample_users = [
    {"age": 28, "subscription_tier": 2, "monthly_watch_time_hours": 2.0, "days_since_last_login": 45},
    {"age": 35, "subscription_tier": 3, "monthly_watch_time_hours": 28.5, "days_since_last_login": 3},
    {"age": 22, "subscription_tier": 1, "monthly_watch_time_hours": 1.5, "days_since_last_login": 5},
]

for idx, user in enumerate(sample_users, start=1):
    features = model_features(**user)
    probability = float(model.predict_proba(features)[0][1]) * 100
    action, message = get_notification_action(
        days_since_last_login=user["days_since_last_login"],
        monthly_watch_time_hours=user["monthly_watch_time_hours"],
        subscription_tier=user["subscription_tier"],
    )
    print(
        f"User #{idx} | {TIER_NAMES[user['subscription_tier']]} | "
        f"Watch: {user['monthly_watch_time_hours']} h/month | "
        f"Last login: {user['days_since_last_login']} days ago -> "
        f"Churn probability: {probability:.1f}% | [{action}] {message}"
    )
