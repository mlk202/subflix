# SUBFLIX

[![CI](https://github.com/mlk202/subflix/actions/workflows/ci.yml/badge.svg)](https://github.com/mlk202/subflix/actions/workflows/ci.yml)

A customer churn prediction service that combines an **XGBoost** model trained on 25,000 user records (74.48% accuracy) with **10–20–30 day** tiered notification rules.

> **Note:** The dataset has no real churn label, so the `is_churn` target is generated in `src/data_prep.py` by a probabilistic formula based on days since last login, watch time, subscription tier and age.

## Model Performance

Both models are trained on the same split; the winner is chosen by validation accuracy. Results from `dvc repro` (`models/metrics.json`):

| Model | Split | Accuracy | Precision | Recall | F1 | ROC-AUC |
|---|---|---|---|---|---|---|
| **XGBoost** (selected) | Validation | 74.72% | 71.35% | 66.69% | 68.94% | 82.70% |
| **XGBoost** (selected) | Test | 74.48% | 69.80% | 69.27% | 69.53% | 81.48% |
| RandomForest | Validation | 74.56% | 70.94% | 66.94% | 68.88% | 81.68% |
| RandomForest | Test | 73.28% | 68.72% | 66.89% | 67.79% | 80.46% |

The churn rate in the generated target is 42.06%.

## Notification Rules

Based on the time since the user's last login, the system produces the following actions in order of priority:

* **No login for 30+ days (High Risk):** Subscription cancel or pause reminder (`CANCEL_OR_PAUSE_REMINDER`)
* **No login for 20–29 days (Medium Risk):** Downgrade plan suggestion (`DOWNGRADE_PLAN_SUGGESTION`)
* **No login for 10–19 days (Low Risk):** Personalized content recommendation (`CONTENT_RECOMMENDATION`)
* **0–9 days (Active User):** Based on monthly watch time:
  * 4 hours or less → Downgrade plan suggestion (`DOWNGRADE_PLAN_SUGGESTION`)
  * 20 hours or more and not Premium → Upgrade plan suggestion (`UPGRADE_PLAN_SUGGESTION`)
  * Otherwise → No notification is sent (`NO_NOTIFICATION`)

## How It Works

1. `src/data_prep.py` cleans the raw data, computes days since last login and the subscription tier, and generates the churn target.
2. `src/train.py` splits the data into 60% train / 30% validation / 10% test, compares RandomForest and XGBoost, logs the results to MLflow and saves the winner as `models/churn_model.joblib`.
3. `app/main.py` loads the model; on a `/predict` request it computes the churn probability and applies the notification rules.

## API Usage

```bash
curl -X POST http://127.0.0.1:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"user_id": 101, "age": 28, "subscription_tier": 2, "monthly_watch_time_hours": 2.0, "days_since_last_login": 32}'
```

Example response:

```json
{
  "user_id": 101,
  "subscription_tier": 2,
  "monthly_watch_time_hours": 2.0,
  "days_since_last_login": 32.0,
  "notification_action": "CANCEL_OR_PAUSE_REMINDER",
  "notification_message": "You have not logged in for 30 or more days (high churn risk); you can cancel or pause your subscription.",
  "churn_prediction": 1,
  "churn_probability": 0.6735
}
```

| Field | Description |
|---|---|
| `age` | 13–120 |
| `subscription_tier` | 1 = Basic, 2 = Standard, 3 = Premium |
| `monthly_watch_time_hours` | Monthly watch time (hours, ≥ 0) |
| `days_since_last_login` | Days since last login (≥ 0) |

## Control Panel

A Streamlit panel for the platform team (`panel/app.py`), running as a separate service that calls the API:

* **Find subscriber:** search the 2,500 held-out test users (never seen by the model during training) by name or ID.
* **Add new user:** enter a user by hand; IDs continue the dataset numbering (25001, 25002, ...).
* For each user: churn probability, risk level, the triggered notification rule and a lock-screen preview of the notification.
* **Send to phone:** sends the notification as a real push notification through [ntfy](https://ntfy.sh).
* **Sent notifications** history and a **Model** tab with the metrics and the rules.

### Phone notifications (ntfy)

1. Install the **ntfy** app on your phone and subscribe to a hard-to-guess topic name.
2. Copy `.env.example` to `.env` and set `NTFY_TOPIC` to that topic name (`.env` is not committed).

Anyone who knows the topic name can read its messages, so only use demo data.

### Running the panel

With Docker (API + panel):
```bash
docker compose up --build
```
Then open `http://localhost:8501`. The panel reads the data from `data/` (run `dvc pull` and `dvc repro` first).

Locally, in two terminals:
```bash
# Terminal 1 (PowerShell: $env:NTFY_TOPIC="your-topic")
NTFY_TOPIC=your-topic uvicorn app.main:app
# Terminal 2
streamlit run panel/app.py
```

## Running

### With Docker
```bash
docker build -t subflix-api .
docker run -d -p 8000:8000 --name subflix-container subflix-api
```
Once the service is running, it can be tested at `http://127.0.0.1:8000/docs`. To stop it:
```bash
docker stop subflix-container && docker rm subflix-container
```

### Locally
```bash
poetry install                     # or: pip install -r requirements-dev.txt
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m unittest discover tests
uvicorn app.main:app --reload
```
Run `pre-commit install` once to enable automatic checks before each commit.

### Retraining the Model (DVC)
```bash
dvc repro            # data_prep.py -> train.py
dvc metrics show     # models/metrics.json
python -m src.predict_demo
```
The raw data (`data/raw/netflix_users.csv`) is tracked with DVC and is not committed to Git.

### Data Storage (DVC Remote on Google Drive)

The data is stored in the `subflix-data` Google Drive folder (default remote `gdrive` in `.dvc/config`).

One-time setup on each machine:

1. Ask the project owner for access to the `subflix-data` Drive folder and for the Google OAuth client ID and secret.
2. Install the Google Drive plugin and save the credentials locally (they are written to `.dvc/config.local`, which is not committed):
   ```bash
   pip install dvc-gdrive
   dvc remote modify --local gdrive gdrive_client_id "<client-id>"
   dvc remote modify --local gdrive gdrive_client_secret "<client-secret>"
   ```
3. Download the data, or upload new data:
   ```bash
   dvc pull     # download data from Google Drive
   dvc push     # upload data to Google Drive
   ```
   The first command opens a browser window to sign in with Google.

## Project Structure

* `app/main.py` — FastAPI service (`/health`, `/predict`, `/notify`, `/model/info`)
* `panel/` — Streamlit control panel for the platform team
* `src/data_prep.py` — Data cleaning and churn target generation
* `src/train.py` — RandomForest / XGBoost comparison, MLflow logging
* `src/notify_rules.py` — 10–20–30 day notification rules
* `src/predict_demo.py` — Prediction demo with sample users
* `models/churn_model.joblib` — The winning model used by the service
* `tests/` — Notification rule and API tests
* `dvc.yaml` — Data preparation and training pipeline
* `requirements.txt` / `requirements-dev.txt` — Service and development dependencies
* `Dockerfile`, `panel/Dockerfile`, `docker-compose.yml` — Container configuration
* `.github/workflows/ci.yml` — Lint, tests and Docker checks on every push/PR
