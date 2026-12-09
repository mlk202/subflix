import os

import numpy as np
import pandas as pd


def load_data(file_path: str) -> pd.DataFrame:
    """Loads raw dataset from the given CSV path."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Source file not found at: {file_path}")
    df = pd.read_csv(file_path)
    print(f"[INFO] Raw records loaded successfully: {len(df)}")
    return df


def preprocess_data(df: pd.DataFrame) -> pd.DataFrame:
    """Cleans data and engineers realistic probabilistic churn targets."""
    df = df.copy()
    df = df.dropna()

    df["Last_Login"] = pd.to_datetime(df["Last_Login"])
    reference_date = df["Last_Login"].max()
    df["days_since_last_login"] = (reference_date - df["Last_Login"]).dt.days

    subscription_mapping = {"Basic": 1, "Standard": 2, "Premium": 3}
    df["subscription_tier"] = (
        df["Subscription_Type"].map(subscription_mapping).fillna(1).astype(int)
    )

    rng = np.random.default_rng(42)
    login_z = (df["days_since_last_login"] - df["days_since_last_login"].mean()) / (
        df["days_since_last_login"].std() + 1e-8
    )
    watch_z = (df["Watch_Time_Hours"] - df["Watch_Time_Hours"].mean()) / (
        df["Watch_Time_Hours"].std() + 1e-8
    )
    tier_effect = (df["subscription_tier"] - 2) * 0.35
    age_effect = (35 - df["Age"]) * 0.015
    noise = rng.normal(0.0, 0.65, size=len(df))

    logit = -0.35 + (1.35 * login_z) - (1.15 * watch_z) + tier_effect + age_effect + noise
    churn_prob = 1.0 / (1.0 + np.exp(-logit))
    df["is_churn"] = rng.binomial(1, churn_prob).astype(int)

    selected_features = [
        "User_ID",
        "Age",
        "subscription_tier",
        "Watch_Time_Hours",
        "days_since_last_login",
        "is_churn",
    ]
    processed_df = df[selected_features]

    churn_rate = processed_df["is_churn"].mean() * 100
    print(
        f"[INFO] Processed {len(processed_df)} rows. Realistic Churn target rate: {churn_rate:.2f}%"
    )
    return processed_df


def save_processed_data(df: pd.DataFrame, output_path: str) -> None:
    """Persists cleaned and engineered dataframe to CSV."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False, lineterminator="\n")
    print(f"[INFO] Processed dataset saved to: {output_path}")


if __name__ == "__main__":
    raw_csv_path = "data/raw/netflix_users.csv"
    processed_csv_path = "data/processed/clean_netflix_users.csv"

    raw_data = load_data(raw_csv_path)
    cleaned_data = preprocess_data(raw_data)
    save_processed_data(cleaned_data, processed_csv_path)
