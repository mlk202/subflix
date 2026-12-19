# SUBFLIX

[![CI](https://github.com/mlk202/subflix/actions/workflows/ci.yml/badge.svg)](https://github.com/mlk202/subflix/actions/workflows/ci.yml)

A customer churn prediction service that combines an **XGBoost** model trained on 25,000 user records (74.48% accuracy) with **10–20–30 day** tiered notification rules.

> **Note:** The dataset has no real churn label, so the `is_churn` target is generated in `src/data_prep.py` by a probabilistic formula based on days since last login, watch time, subscription tier and age.

> **Watch time:** The [dataset documentation](https://www.kaggle.com/datasets/smayanj/netflix-users-database) defines `Watch_Time_Hours` as the total hours watched in the last month. Because the dataset is synthetic, its values are spread evenly between 0 and 1,000 hours, while a month has at most 744 hours. We keep the monthly meaning and scale every value by the same factor (÷ 12): the average becomes ~42 hours per month (about 1.4 hours per day), in line with real-world Netflix viewing, and the maximum ~83 hours. The notification rules, the API and the console use these monthly hours; the model receives the original dataset scale, so its predictions are unchanged. The conversion lives in `src/features.py`.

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
3. `app/main.py` loads the model; on a `/predict` request it computes the churn probability and applies the notification rules. It also serves the SUBFLIX console at `/app/`.

The churn probability and the notification are two separate signals: the model estimates how likely a subscriber is to leave, while the notification is chosen by the activity rules above.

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
  "notification_message": "We miss you! You have not logged in for 30 or more days. If you are taking a break, you can cancel or pause your subscription anytime.",
  "churn_prediction": 1,
  "churn_probability": 0.5497
}
```

| Field | Description |
|---|---|
| `age` | 13–120 |
| `subscription_tier` | 1 = Basic, 2 = Standard, 3 = Premium |
| `monthly_watch_time_hours` | Watch time in the last month (hours, 0–744) |
| `days_since_last_login` | Days since last login (≥ 0) |

## SUBFLIX Console

A web console for the retention team, served by the API at **`http://localhost:8000/app/`** (plain HTML, CSS and JavaScript in `app/static/`, no build step):

* **Overview:** key figures, churn probability distribution, planned notifications and the subscribers who need attention first.
* **Subscribers:** search the 2,500 held-out test users (never seen by the model during training) and the users added in the console.
* **Subscriber page:** churn probability, the factors behind it compared with a typical subscriber (XGBoost SHAP values), the planned notification with a lock-screen preview, **Send to phone**, and the notification history.
* **Add user:** enter a subscriber by hand; IDs continue the dataset numbering (25001, 25002, ...). Added users can be removed from their page; their IDs are not reused and their notification history is kept.
* **Notifications:** every notification sent from the console.
* **Simulate activity** (on each subscriber page): logged in today, watched hours, days passing without a login, plan change. The churn probability and the planned notification update immediately; changes are stored apart from the dataset and can be reset.
* **Activity:** every simulated change and how it moved the churn probability and the planned notification.
* **Monitoring:** compares today's subscriber data with the training data using the Population Stability Index (PSI) for each model input and for the predictions (below 0.10 stable, 0.10–0.25 watch, above 0.25 drift), and recommends retraining when the data has drifted. *Let days pass for everyone* shows how a model ages.
* **Model:** validation and test metrics, test-set outcomes, feature importance and the notification rules.

Users added by hand, the notification history and the simulation are saved in `data/console/` (not committed).

### Phone notifications (ntfy)

1. Install the **ntfy** app on your phone and subscribe to a hard-to-guess topic name.
2. Start the API with `NTFY_TOPIC` set to that topic name. With Docker, copy `.env.example` to `.env` and set it there (`.env` is not committed).

Anyone who knows the topic name can read its messages, so only use demo data.

### Console API

| Endpoint | Description |
|---|---|
| `GET /api/status` | Model, notification and data status |
| `GET /api/overview` | Key figures and the subscribers who need attention |
| `GET /api/subscribers?q=` | Search subscribers by name, ID or country |
| `GET /api/subscribers/{id}` | Profile, prediction, explanation, planned notification and history |
| `POST /api/subscribers` | Add a subscriber |
| `DELETE /api/subscribers/{id}` | Remove a subscriber added in the console |
| `POST /api/subscribers/{id}/notify` | Send the planned notification to the phone |
| `POST /api/subscribers/{id}/activity` | Simulate activity (`login`, `watch`, `advance`, `plan`) |
| `POST /api/subscribers/{id}/reset` | Reset a subscriber's simulated changes |
| `GET /api/activity` | Simulated activity log |
| `POST /api/simulation/advance` | Let days pass for every subscriber |
| `POST /api/simulation/reset` | Reset the whole simulation |
| `GET /api/monitoring` | Data and prediction drift (PSI) against the training data |
| `GET /api/notifications` | Notification history |
| `GET /api/model` | Metrics, feature importance and test-set confusion matrix |

## Running

### With Docker
```bash
docker compose up --build
```
Open the console at `http://localhost:8000/app/` and the API docs at `http://localhost:8000/docs`. The console reads subscriber data from `data/` (run `dvc pull` and `dvc repro` first). Stop it with `docker compose down`.

### Desktop shortcut

Create a **SUBFLIX** shortcut on your desktop once; after that, double-clicking it gets the latest version (`git pull`), starts the API with your `NTFY_TOPIC` from `.env`, and opens the console in your browser. If SUBFLIX is already running, it only opens the console.

```bash
# Windows (PowerShell, in the project folder)
powershell -ExecutionPolicy Bypass -File scripts\install-desktop-shortcut.ps1
# macOS (Terminal, in the project folder)
bash scripts/install-desktop-shortcut.sh
```
The installer asks for your ntfy topic the first time and saves it to `.env`. Keep the window that opens while you use SUBFLIX; closing it stops the service. The project's virtual environment (`.venv`) and data (`dvc pull`) must be set up first.

### Locally
```bash
poetry install                     # or: pip install -r requirements-dev.txt
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m unittest discover tests
uvicorn app.main:app --reload     # console: http://localhost:8000/app/
```
To enable phone notifications locally, set `NTFY_TOPIC` first (PowerShell: `$env:NTFY_TOPIC="your-topic"`).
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

* `app/main.py` — FastAPI service: prediction API, console API and the console itself
* `app/store.py`, `app/insights.py` — Subscriber data, scoring, explanations and summaries for the console
* `app/simulation.py`, `app/monitoring.py` — Activity simulation and drift monitoring
* `app/static/` — The SUBFLIX console (HTML, CSS, JavaScript)
* `src/features.py` — Shared feature definitions and the watch time scaling
* `src/data_prep.py` — Data cleaning and churn target generation
* `src/train.py` — RandomForest / XGBoost comparison, MLflow logging
* `src/notify_rules.py` — 10–20–30 day notification rules
* `src/predict_demo.py` — Prediction demo with sample users
* `models/churn_model.joblib` — The winning model used by the service
* `tests/` — Notification rule, API, console, simulation and monitoring tests
* `dvc.yaml` — Data preparation and training pipeline
* `requirements.txt` / `requirements-dev.txt` — Service and development dependencies
* `scripts/` — Desktop launchers for Windows and macOS
* `Dockerfile`, `docker-compose.yml` — Container configuration
* `.github/workflows/ci.yml` — Lint, tests and Docker checks on every push/PR

## Authors

- [Melike Çelen](https://github.com/mlk202)
- [Ahmet Alperen Doğan](https://github.com/alperen101)

MLOps course project.
