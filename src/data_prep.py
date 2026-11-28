import os
import pandas as pd


def load_data(file_path: str) -> pd.DataFrame:
    """Loads raw dataset from the given CSV path."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Source file not found at: {file_path}")
    df = pd.read_csv(file_path)
    print(f"[INFO] Raw records loaded successfully: {len(df)}")
    return df


def preprocess_data(df: pd.DataFrame) -> pd.DataFrame:
    """Cleans data and engineers features for churn/notification prediction."""
    df = df.copy()


    df = df.dropna()

    df["Last_Login"] = pd.to_datetime(df["Last_Login"])
    reference_date = df["Last_Login"].max()
    df["days_since_last_login"] = (reference_date - df["Last_Login"]).dt.days

    subscription_mapping = {"Basic": 1, "Standard": 2, "Premium": 3}
    df["subscription_tier"] = (
        df["Subscription_Type"].map(subscription_mapping).fillna(1)
    )

    df["is_churn"] = (
        (df["days_since_last_login"] > 29) | (df["Watch_Time_Hours"] <= 4)
    ).astype(int)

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
        f"[INFO] Processed {len(processed_df)} rows. Notification/Churn target rate: {churn_rate:.2f}%"
    )
    return processed_df


def save_processed_data(df: pd.DataFrame, output_path: str) -> None:
    """Persists cleaned and engineered dataframe to CSV."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"[INFO] Processed dataset saved to: {output_path}")


if __name__ == "__main__":
    raw_csv_path = "data/raw/netflix_users.csv"
    processed_csv_path = "data/processed/clean_netflix_users.csv"

    raw_data = load_data(raw_csv_path)
    cleaned_data = preprocess_data(raw_data)
    save_processed_data(cleaned_data, processed_csv_path)
