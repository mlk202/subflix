"""Scoring, explanations and summaries used by the SUBFLIX console."""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from app.store import NotificationLog, Subscriber, format_name
from src.features import MODEL_FEATURES, dataset_hours_from_monthly
from src.notify_rules import get_notification_action

# Display-only thresholds for the churn probability; they do not affect the notification rules.
RISK_LEVELS = [(0.70, "High"), (0.40, "Medium"), (0.0, "Low")]

ACTIONS = {
    "CANCEL_OR_PAUSE_REMINDER": {"label": "Pause or cancel reminder", "tone": "high"},
    "DOWNGRADE_PLAN_SUGGESTION": {"label": "Downgrade suggestion", "tone": "medium"},
    "CONTENT_RECOMMENDATION": {"label": "Content recommendation", "tone": "low"},
    "UPGRADE_PLAN_SUGGESTION": {"label": "Upgrade suggestion", "tone": "positive"},
    "NO_NOTIFICATION": {"label": "No notification", "tone": "none"},
}

FEATURE_LABELS = {
    "Age": "Age",
    "subscription_tier": "Plan",
    "Watch_Time_Hours": "Watch time",
    "days_since_last_login": "Days since last login",
}


def risk_level(probability: float) -> str:
    for threshold, name in RISK_LEVELS:
        if probability >= threshold:
            return name
    return "Low"


def rule_reason(action: str, days: float, monthly_hours: float) -> str:
    if action == "CANCEL_OR_PAUSE_REMINDER":
        return f"No login for {int(days)} days (rule: 30 days or more)"
    if action == "DOWNGRADE_PLAN_SUGGESTION" and days >= 20:
        return f"No login for {int(days)} days (rule: 20 to 29 days)"
    if action == "CONTENT_RECOMMENDATION":
        return f"No login for {int(days)} days (rule: 10 to 19 days)"
    if action == "DOWNGRADE_PLAN_SUGGESTION":
        return f"Active, but only {monthly_hours:.1f} h watched this month (rule: 4 h or less)"
    if action == "UPGRADE_PLAN_SUGGESTION":
        return f"Active with {monthly_hours:.1f} h this month and not on Premium (rule: 20 h or more)"
    return "Active user: no notification rule applies"


def personalize(message: str, name: str | None) -> str:
    first_name = format_name(name).split(" ")[0]
    if first_name == "New":
        return message
    return f"Hi {first_name}, {message[:1].lower()}{message[1:]}"


def features_frame(users: list[Subscriber]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Age": [u.age for u in users],
            "subscription_tier": [u.subscription_tier for u in users],
            "Watch_Time_Hours": [dataset_hours_from_monthly(u.monthly_watch_time_hours) for u in users],
            "days_since_last_login": [u.days_since_last_login for u in users],
        },
        columns=MODEL_FEATURES,
    )


def decide(user: Subscriber) -> dict:
    action, message = get_notification_action(
        days_since_last_login=user.days_since_last_login,
        monthly_watch_time_hours=user.monthly_watch_time_hours,
        subscription_tier=user.subscription_tier,
    )
    sends = action != "NO_NOTIFICATION"
    return {
        "action": action,
        **ACTIONS[action],
        "rule": rule_reason(action, user.days_since_last_login, user.monthly_watch_time_hours),
        "sends": sends,
        "message": personalize(message, user.name) if sends else message,
    }


class Scorer:
    """Caches model probabilities per user, so the overview does not re-score everyone."""

    def __init__(self, model, reference: list[Subscriber] | None = None):
        self.model = model
        self._cache: dict[tuple, float] = {}
        self.averages = averages(reference or [])
        self.reference_size = len(reference or [])

    @staticmethod
    def _key(user: Subscriber) -> tuple:
        return (user.age, user.subscription_tier, user.monthly_watch_time_hours, user.days_since_last_login)

    def probabilities(self, users: list[Subscriber]) -> dict[int, float]:
        missing = [u for u in users if self._key(u) not in self._cache]
        if missing:
            probs = self.model.predict_proba(features_frame(missing))[:, 1]
            self._cache.update({self._key(u): float(p) for u, p in zip(missing, probs, strict=True)})
        return {u.user_id: self._cache[self._key(u)] for u in users}

    def explain(self, user: Subscriber) -> list[dict]:
        """Per-feature contributions to this user's prediction (XGBoost SHAP values)."""
        try:
            import xgboost

            booster = self.model.get_booster()
            contribs = booster.predict(xgboost.DMatrix(features_frame([user])), pred_contribs=True)[0]
        except (ImportError, AttributeError, ValueError):
            return []

        values = {
            "Age": f"{user.age} years",
            "subscription_tier": user.plan,
            "Watch_Time_Hours": f"{user.monthly_watch_time_hours:.1f} h / month",
            "days_since_last_login": f"{user.days_since_last_login} days",
        }
        avg = self.averages
        typical = {
            "Age": f"{avg['age']:.0f} years" if avg else None,
            "subscription_tier": avg.get("plan") if avg else None,
            "Watch_Time_Hours": f"{avg['monthly_watch_time_hours']:.1f} h / month" if avg else None,
            "days_since_last_login": f"{avg['days_since_last_login']:.0f} days" if avg else None,
        }
        factors = [
            {
                "feature": FEATURE_LABELS[name],
                "value": values[name],
                "average": typical[name],
                "impact": round(float(impact), 4),
                "effect": "raises" if impact > 0 else "lowers",
            }
            for name, impact in zip(MODEL_FEATURES, contribs[: len(MODEL_FEATURES)], strict=True)
        ]
        return sorted(factors, key=lambda f: abs(f["impact"]), reverse=True)


def averages(users: list[Subscriber]) -> dict:
    """Typical values of the reference subscribers, used to explain "compared with whom"."""
    if not users:
        return {}
    plans = pd.Series([u.plan for u in users])
    return {
        "age": float(np.mean([u.age for u in users])),
        "monthly_watch_time_hours": float(np.mean([u.monthly_watch_time_hours for u in users])),
        "days_since_last_login": float(np.mean([u.days_since_last_login for u in users])),
        "plan": str(plans.mode().iloc[0]),
    }


def subscriber_detail(user: Subscriber, scorer: Scorer, log: NotificationLog) -> dict:
    probability = scorer.probabilities([user])[user.user_id]
    return {
        "profile": user.profile(),
        "prediction": {
            "probability": round(probability, 4),
            "risk": risk_level(probability),
            "churn_prediction": int(probability >= 0.5),
        },
        "decision": decide(user),
        "factors": scorer.explain(user),
        "history": log.for_user(user.user_id),
    }


def overview(users: list[Subscriber], scorer: Scorer, log: NotificationLog, top: int = 10) -> dict:
    probs = scorer.probabilities(users)
    decisions = {u.user_id: decide(u) for u in users}
    risks = {uid: risk_level(p) for uid, p in probs.items()}
    values = np.array(list(probs.values())) if probs else np.array([])

    action_counts = {action: 0 for action in ACTIONS}
    for decision in decisions.values():
        action_counts[decision["action"]] += 1

    entries = log.load()
    today = date.today().isoformat()
    ranked = sorted(users, key=lambda u: probs[u.user_id], reverse=True)[:top]

    return {
        "total_subscribers": len(users),
        "new_users": sum(u.is_new for u in users),
        "average_probability": round(float(values.mean()), 4) if len(values) else 0.0,
        "risk_counts": {level: sum(r == level for r in risks.values()) for _, level in RISK_LEVELS},
        "probability_histogram": np.histogram(values, bins=10, range=(0, 1))[0].tolist(),
        "action_counts": [
            {"action": action, "label": meta["label"], "tone": meta["tone"], "count": action_counts[action]}
            for action, meta in ACTIONS.items()
        ],
        "notifications": {
            "total": len(entries),
            "today": sum(e["time"].startswith(today) for e in entries),
        },
        "top_at_risk": [
            {
                **u.summary(),
                "probability": round(probs[u.user_id], 4),
                "risk": risks[u.user_id],
                "days_since_last_login": u.days_since_last_login,
                "action": decisions[u.user_id]["action"],
                "action_label": decisions[u.user_id]["label"],
                "tone": decisions[u.user_id]["tone"],
                "sends": decisions[u.user_id]["sends"],
            }
            for u in ranked
        ],
    }


def model_report(model, metrics: dict, test_users: list[Subscriber], model_path: Path) -> dict:
    report = {
        "model": metrics.get("model", type(model).__name__),
        "validation": metrics.get("validation", {}),
        "test": metrics.get("test", {}),
        "trained_at": None,
        "feature_importance": [],
        "confusion_matrix": None,
    }
    if model_path.exists():
        report["trained_at"] = date.fromtimestamp(model_path.stat().st_mtime).isoformat()

    importances = getattr(model, "feature_importances_", None)
    if importances is not None:
        total = float(np.sum(importances)) or 1.0
        report["feature_importance"] = sorted(
            [
                {"feature": FEATURE_LABELS[name], "importance": round(float(v) / total, 4)}
                for name, v in zip(MODEL_FEATURES, importances, strict=True)
            ],
            key=lambda item: item["importance"],
            reverse=True,
        )

    labelled = [u for u in test_users if u.churn_label is not None]
    if labelled:
        predicted = model.predict(features_frame(labelled))
        actual = np.array([u.churn_label for u in labelled])
        report["confusion_matrix"] = {
            "true_negative": int(np.sum((actual == 0) & (predicted == 0))),
            "false_positive": int(np.sum((actual == 0) & (predicted == 1))),
            "false_negative": int(np.sum((actual == 1) & (predicted == 0))),
            "true_positive": int(np.sum((actual == 1) & (predicted == 1))),
        }
    return report
