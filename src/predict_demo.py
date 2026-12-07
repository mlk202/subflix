import joblib
import pandas as pd

from src.notify_rules import get_notification_action

model = joblib.load("models/churn_model.joblib")

new_users = pd.DataFrame([
    {
        "Age": 28,
        "subscription_tier": 2,  # Standard
        "Watch_Time_Hours": 2.0,
        "days_since_last_login": 45,
    },
    {
        "Age": 35,
        "subscription_tier": 3,  # Premium
        "Watch_Time_Hours": 28.5,
        "days_since_last_login": 3,
    },
    {
        "Age": 22,
        "subscription_tier": 1,  # Basic
        "Watch_Time_Hours": 1.5,
        "days_since_last_login": 5,
    },
])

predictions = model.predict(new_users)
probabilities = model.predict_proba(new_users)[:, 1]

for idx, row in new_users.iterrows():
    pred = predictions[idx]
    prob = probabilities[idx] * 100
    status = "Churn risk (1)" if pred == 1 else "No churn risk (0)"
    action, message = get_notification_action(
        days_since_last_login=float(row["days_since_last_login"]),
        monthly_watch_time_hours=float(row["Watch_Time_Hours"]),
        subscription_tier=int(row["subscription_tier"]),
    )
    print(
        f"User #{idx+1} | Watch: {row['Watch_Time_Hours']}h | "
        f"Last login: {int(row['days_since_last_login'])} days ago | "
        f"Tier: {int(row['subscription_tier'])} -> "
        f"{status} (Probability: {prob:.1f}%) | "
        f"[{action}] {message}"
    )
