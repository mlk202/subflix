import json
import os

import joblib
import mlflow
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier


def compute_metrics(model, X, y) -> dict:
    """Computes the key churn metrics in addition to accuracy."""
    preds = model.predict(X)
    probs = model.predict_proba(X)[:, 1]
    return {
        "accuracy": accuracy_score(y, preds),
        "precision": precision_score(y, preds, zero_division=0),
        "recall": recall_score(y, preds, zero_division=0),
        "f1": f1_score(y, preds, zero_division=0),
        "roc_auc": roc_auc_score(y, probs),
    }


data_path = "data/processed/clean_netflix_users.csv"

df = pd.read_csv(data_path)

X = df.drop(columns=["is_churn", "User_ID"], errors="ignore")
y = df["is_churn"]

X_temp, X_test, y_temp, y_test = train_test_split(
    X, y, test_size=0.10, random_state=42, stratify=y
)

X_train, X_val, y_train, y_val = train_test_split(
    X_temp, y_temp, test_size=1/3, random_state=42, stratify=y_temp
)

# Users the model never sees during training; the control panel uses them as "current subscribers"
df.loc[X_test.index, ["User_ID"]].to_csv(
    "data/processed/test_users.csv", index=False, lineterminator="\n"
)

print(f"Training Set: {X_train.shape[0]} rows (60%)")
print(f"Validation Set: {X_val.shape[0]} rows (30%)")
print(f"Test Set: {X_test.shape[0]} rows (10%)")

models = {
    "RandomForest": RandomForestClassifier(n_estimators=100, random_state=42),
    "XGBoost": XGBClassifier(n_estimators=100, random_state=42, eval_metric="logloss")
}

best_model = None
best_accuracy = 0.0
best_model_name = ""
best_metrics = {}

os.makedirs("models", exist_ok=True)
mlflow.set_experiment("Netflix_Churn_Model_Comparison")

for name, model in models.items():
    with mlflow.start_run(run_name=name):
        print(f"\n--- Training {name} ---")

        model.fit(X_train, y_train)

        val_metrics = compute_metrics(model, X_val, y_val)
        test_metrics = compute_metrics(model, X_test, y_test)
        val_accuracy = val_metrics["accuracy"]

        for split, metrics in (("Validation", val_metrics), ("Test", test_metrics)):
            print(
                f"[{name}] {split} -> "
                + " | ".join(f"{k}: {v * 100:.2f}%" for k, v in metrics.items())
            )

        for key, value in val_metrics.items():
            mlflow.log_metric(f"val_{key}", value)
        for key, value in test_metrics.items():
            mlflow.log_metric(f"test_{key}", value)
        mlflow.log_param("model_type", name)

        candidate_path = f"models/{name.lower()}_model.joblib"
        joblib.dump(model, candidate_path)
        mlflow.log_artifact(candidate_path, artifact_path="model")

        if val_accuracy > best_accuracy:
            best_accuracy = val_accuracy
            best_model = model
            best_model_name = name
            best_metrics = {"validation": val_metrics, "test": test_metrics}

model_path = "models/churn_model.joblib"
joblib.dump(best_model, model_path)

with open("models/metrics.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(
        {"model": best_model_name, **best_metrics},
        f,
        indent=2,
    )
    f.write("\n")

print(f"\n[INFO] Winning model ({best_model_name}) successfully saved to: {model_path}")
