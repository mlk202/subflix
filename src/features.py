"""Shared feature definitions for the model, the API and the console.

Watch time scaling
------------------
The dataset documentation (Kaggle: smayanj/netflix-users-database) defines Watch_Time_Hours
as "Total hours watched in the last month". The dataset is synthetic, though: values are spread
evenly between 0 and 1,000 hours, while a month has at most 744 hours, so many values are
impossible as monthly figures.

To keep the documented meaning (monthly) with realistic numbers, every value is divided by
WATCH_TIME_SCALE. With a scale of 12 the dataset average (~500 h) becomes ~42 h per month
(about 1.4 h per day), in line with real-world Netflix viewing (~40 h per month), and the
largest value becomes ~83 h per month. All users are scaled by the same factor, so their
order is unchanged.

* The notification rules, the API and the console use the realistic monthly hours.
* The model was trained on the dataset values, so its input is converted back with
  dataset_hours_from_monthly(). Tree models only use the order of values, so the scale does
  not change its predictions for dataset users.
"""

import pandas as pd

WATCH_TIME_SCALE = 12
MODEL_FEATURES = ["Age", "subscription_tier", "Watch_Time_Hours", "days_since_last_login"]


def monthly_hours_from_dataset(dataset_hours: float) -> float:
    """Dataset Watch_Time_Hours -> realistic monthly watch time."""
    return dataset_hours / WATCH_TIME_SCALE


def dataset_hours_from_monthly(monthly_hours: float) -> float:
    """Realistic monthly watch time -> the dataset scale the model was trained on."""
    return monthly_hours * WATCH_TIME_SCALE


def model_features(
    age: float,
    subscription_tier: int,
    monthly_watch_time_hours: float,
    days_since_last_login: float,
) -> pd.DataFrame:
    """One-row feature frame in the format the model was trained on."""
    return pd.DataFrame(
        [
            {
                "Age": age,
                "subscription_tier": subscription_tier,
                "Watch_Time_Hours": dataset_hours_from_monthly(monthly_watch_time_hours),
                "days_since_last_login": days_since_last_login,
            }
        ],
        columns=MODEL_FEATURES,
    )
