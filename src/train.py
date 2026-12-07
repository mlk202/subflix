import os
import joblib
import mlflow
import mlflow.xgboost
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split

data_path = "data/processed/clean_netflix_users.csv"
if not os.path.exists(data_path):
    data_path = "data/processed/clean_netfix_users.csv"

df = pd.read_csv(data_path)

X = df.drop(columns=["is_churn", "User_ID"], errors="ignore")
y = df["is_churn"]

X_temp, X_test, y_temp, y_test = train_test_split(
    X, y, test_size=0.10, random_state=42, stratify=y
)

X_train, X_val, y_train, y_val = train_test_split(
    X_temp, y_temp, test_size=1/3, random_state=42, stratify=y_temp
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

os.makedirs("models", exist_ok=True)
mlflow.set_experiment("Netflix_Churn_Model_Comparison")

for name, model in models.items():
    with mlflow.start_run(run_name=name):
        print(f"\n--- Training {name} ---")

        model.fit(X_train, y_train)

        val_preds = model.predict(X_val)
        val_accuracy = accuracy_score(y_val, val_preds)

        test_preds = model.predict(X_test)
        test_accuracy = accuracy_score(y_test, test_preds)

        print(f"[{name}] Validation Accuracy: {val_accuracy * 100:.2f}%")
        print(f"[{name}] Test Accuracy: {test_accuracy * 100:.2f}%")

        mlflow.log_metric("val_accuracy", val_accuracy)
        mlflow.log_metric("test_accuracy", test_accuracy)
        mlflow.log_param("model_type", name)

        candidate_path = f"models/{name.lower()}_model.joblib"
        joblib.dump(model, candidate_path)
        mlflow.log_artifact(candidate_path, artifact_path="model")

        if val_accuracy > best_accuracy:
            best_accuracy = val_accuracy
            best_model = model
            best_model_name = name

model_path = "models/churn_model.joblib"
joblib.dump(best_model, model_path)

print(f"\n[INFO] Winning model ({best_model_name}) successfully saved to: {model_path}")
