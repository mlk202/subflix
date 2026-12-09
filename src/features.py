"""Shared feature definitions for the model, the API and the console.

The dataset's Watch_Time_Hours column covers one year: values range from 0 to 1,000 hours
and the last logins span exactly one year (2024-03-08 to 2025-03-08). The model is trained
on this yearly value, while the notification rules use monthly watch time.
"""

import pandas as pd

MONTHS_PER_YEAR = 12
MODEL_FEATURES = ["Age", "subscription_tier", "Watch_Time_Hours", "days_since_last_login"]


def monthly_from_yearly(yearly_hours: float) -> float:
    return yearly_hours / MONTHS_PER_YEAR


def model_features(
    age: float,
    subscription_tier: int,
    monthly_watch_time_hours: float,
    days_since_last_login: float,
) -> pd.DataFrame:
    """One-row feature frame in the format the model was trained on (yearly watch time)."""
    return pd.DataFrame(
        [
            {
                "Age": age,
                "subscription_tier": subscription_tier,
                "Watch_Time_Hours": monthly_watch_time_hours * MONTHS_PER_YEAR,
                "days_since_last_login": days_since_last_login,
            }
        ],
        columns=MODEL_FEATURES,
    )
