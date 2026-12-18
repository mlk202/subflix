"""Model monitoring: compares today's subscriber data with the data the model was trained on.

For every model input and for the model's predictions it computes the Population Stability
Index (PSI), a standard drift measure:

    PSI = sum over bins of (current% - reference%) * ln(current% / reference%)

Rule of thumb: below 0.10 the data is stable, 0.10 to 0.25 needs watching, above 0.25 the
data has shifted and the model should be retrained.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from app.store import TIER_NAMES, Subscriber, data_dir
from src.features import monthly_hours_from_dataset

STABLE, WATCH = 0.10, 0.25
EPS = 1e-4

FEATURES = [
    ("days_since_last_login", "Days since last login", "days"),
    ("monthly_watch_time_hours", "Watch time", "h / month"),
    ("age", "Age", "years"),
    ("subscription_tier", "Plan", ""),
]


def status(psi: float) -> str:
    if psi < STABLE:
        return "Stable"
    if psi < WATCH:
        return "Watch"
    return "Drift"


def load_training_reference(base: Path | None = None) -> pd.DataFrame | None:
    """The processed dataset the model was trained on, in console units."""
    path = (base or data_dir()) / "processed" / "clean_netflix_users.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    return pd.DataFrame(
        {
            "days_since_last_login": df["days_since_last_login"],
            "monthly_watch_time_hours": monthly_hours_from_dataset(df["Watch_Time_Hours"]),
            "age": df["Age"],
            "subscription_tier": df["subscription_tier"],
        }
    )


def frame(users: list[Subscriber]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "days_since_last_login": [u.days_since_last_login for u in users],
            "monthly_watch_time_hours": [u.monthly_watch_time_hours for u in users],
            "age": [u.age for u in users],
            "subscription_tier": [u.subscription_tier for u in users],
        }
    )


def _shares(counts: np.ndarray) -> np.ndarray:
    total = counts.sum()
    return np.clip(counts / total, EPS, None) if total else np.full(len(counts), EPS)


def psi_from_counts(reference: np.ndarray, current: np.ndarray) -> float:
    ref, cur = _shares(reference), _shares(current)
    return float(np.sum((cur - ref) * np.log(cur / ref)))


def numeric_bins(reference: pd.Series, current: pd.Series, bins: int = 10):
    """Bins from the reference's deciles, open at both ends so new extremes are counted."""
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    ref_counts = np.histogram(reference, bins=edges)[0]
    cur_counts = np.histogram(current, bins=edges)[0]
    labels = [f"{edges[i]:.0f}+" if np.isfinite(edges[i]) else "min" for i in range(len(edges) - 1)]
    return ref_counts, cur_counts, labels


def feature_report(reference: pd.DataFrame, current: pd.DataFrame) -> list[dict]:
    report = []
    for column, label, unit in FEATURES:
        if column == "subscription_tier":
            tiers = sorted(TIER_NAMES)
            ref_counts = np.array([(reference[column] == t).sum() for t in tiers])
            cur_counts = np.array([(current[column] == t).sum() for t in tiers])
            bin_labels = [TIER_NAMES[t] for t in tiers]
            ref_value = cur_value = None  # shown as the share of each plan
            summary = "share of each plan"
        else:
            ref_counts, cur_counts, bin_labels = numeric_bins(reference[column], current[column])
            ref_value = round(float(reference[column].mean()), 1)
            cur_value = round(float(current[column].mean()), 1) if len(current) else None
            summary = "average"
        psi = psi_from_counts(ref_counts, cur_counts)
        report.append(
            {
                "feature": label,
                "unit": unit,
                "summary": summary,
                "training": ref_value,
                "current": cur_value,
                "psi": round(psi, 4),
                "status": status(psi),
                "bins": bin_labels,
                "training_share": [round(float(x), 4) for x in _shares(ref_counts)],
                "current_share": [round(float(x), 4) for x in _shares(cur_counts)],
            }
        )
    return report


def prediction_report(baseline_probs: list[float], current_probs: list[float]) -> dict:
    edges = np.linspace(0, 1, 11)
    ref_counts = np.histogram(baseline_probs, bins=edges)[0]
    cur_counts = np.histogram(current_probs, bins=edges)[0]
    psi = psi_from_counts(ref_counts, cur_counts)
    high = lambda probs: float(np.mean(np.array(probs) >= 0.70)) if len(probs) else 0.0  # noqa: E731
    return {
        "psi": round(psi, 4),
        "status": status(psi),
        "baseline_average": round(float(np.mean(baseline_probs)), 4) if baseline_probs else 0.0,
        "current_average": round(float(np.mean(current_probs)), 4) if current_probs else 0.0,
        "baseline_high_share": round(high(baseline_probs), 4),
        "current_high_share": round(high(current_probs), 4),
        "baseline_share": [round(float(x), 4) for x in _shares(ref_counts)],
        "current_share": [round(float(x), 4) for x in _shares(cur_counts)],
    }


def build_report(
    reference: pd.DataFrame | None,
    current_users: list[Subscriber],
    baseline_probs: list[float],
    current_probs: list[float],
    days_offset: int,
    changed_subscribers: int,
) -> dict:
    if reference is None or not current_users:
        return {"available": False}

    features = feature_report(reference, frame(current_users))
    predictions = prediction_report(baseline_probs, current_probs)
    worst = max([f["psi"] for f in features] + [predictions["psi"]])
    overall = status(worst)
    drifted = [f["feature"] for f in features if f["status"] == "Drift"]
    messages = {
        "Stable": "Subscriber data still looks like the training data. No action needed.",
        "Watch": "Some inputs are starting to move away from the training data. Keep an eye on them.",
        "Drift": "Subscriber data has changed since training"
        + (f" ({', '.join(drifted)})" if drifted else "")
        + ". Retrain the model on recent data with dvc repro.",
    }
    return {
        "available": True,
        "status": overall,
        "message": messages[overall],
        "max_psi": round(worst, 4),
        "thresholds": {"stable": STABLE, "watch": WATCH},
        "reference_rows": int(len(reference)),
        "current_rows": len(current_users),
        "days_offset": days_offset,
        "changed_subscribers": changed_subscribers,
        "features": features,
        "predictions": predictions,
    }
