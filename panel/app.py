"""SUBFLIX Control Panel: churn risk and notification decisions for the platform team.

Run with:  streamlit run panel/app.py
"""

import html
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from panel import api_client  # noqa: E402
from panel.data import (  # noqa: E402
    TIER_VALUES,
    NewUserStore,
    NotificationLog,
    Subscriber,
    load_test_subscribers,
    risk_level,
    validate_new_user,
)

st.set_page_config(page_title="SUBFLIX Control Panel", page_icon="📺", layout="wide")

st.markdown(
    """
    <style>
      .block-container { padding-top: 2rem; }
      .sx-card { border: 1px solid rgba(128,128,128,.25); border-radius: 14px; padding: 1.1rem 1.2rem; }
      .sx-muted { opacity: .65; font-size: .85rem; }
      .sx-badge { display: inline-block; padding: .2rem .65rem; border-radius: 999px;
                  font-weight: 600; font-size: .85rem; }
      .sx-High { background: #fde2e1; color: #b42318; }
      .sx-Medium { background: #fef0c7; color: #93370d; }
      .sx-Low { background: #dcfae6; color: #067647; }
      .sx-action { background: rgba(128,128,128,.15); }
      .sx-prob { font-size: 2.6rem; font-weight: 700; line-height: 1.1; }
      .sx-phone { width: 270px; margin: 0 auto; background: #111; border-radius: 34px;
                  padding: 18px 12px 26px; border: 4px solid #2b2b2b; color: #fff; }
      .sx-phone-time { text-align: center; font-size: 2.2rem; font-weight: 300; margin: 6px 0 2px; }
      .sx-phone-date { text-align: center; font-size: .75rem; opacity: .7; margin-bottom: 16px; }
      .sx-notif { background: rgba(255,255,255,.14); border-radius: 16px; padding: 10px 12px;
                  font-size: .8rem; line-height: 1.35; }
      .sx-notif-head { display: flex; justify-content: space-between; opacity: .75;
                       font-size: .7rem; margin-bottom: 4px; }
      .sx-empty { text-align: center; opacity: .55; font-size: .8rem; padding: 18px 6px; }
    </style>
    """,
    unsafe_allow_html=True,
)

RULE_REASONS = {
    "CANCEL_OR_PAUSE_REMINDER": "No login for 30 or more days",
    "CONTENT_RECOMMENDATION": "No login for 10 to 19 days",
    "UPGRADE_PLAN_SUGGESTION": "Active user: 20+ hours this month and not on Premium",
    "NO_NOTIFICATION": "Active user: no rule was triggered",
}


def rule_reason(action: str, days: float) -> str:
    if action == "DOWNGRADE_PLAN_SUGGESTION":
        return "No login for 20 to 29 days" if days >= 20 else "Watched 4 hours or less this month"
    return RULE_REASONS.get(action, "")


def personalize(message: str, name: str) -> str:
    first = name.split(" ")[0] if name else ""
    return f"Hi {first}, {message[:1].lower()}{message[1:]}" if first else message


@st.cache_data(show_spinner=False)
def cached_test_subscribers() -> list[Subscriber]:
    return load_test_subscribers()


def get_health() -> dict | None:
    try:
        return api_client.health()
    except api_client.ApiError:
        return None


def get_prediction(user: Subscriber) -> dict:
    cache = st.session_state.setdefault("predictions", {})
    key = tuple(sorted(user.to_api_payload().items()))
    if key not in cache:
        cache[key] = api_client.predict(user.to_api_payload())
    return cache[key]


def phone_preview(text: str | None) -> str:
    body = (
        f"""<div class="sx-notif"><div class="sx-notif-head"><span>📺 SUBFLIX</span><span>now</span></div>
        <b>SUBFLIX</b><br>{html.escape(text)}</div>"""
        if text
        else '<div class="sx-empty">No notification will be sent to this user.</div>'
    )
    return f"""<div class="sx-phone"><div class="sx-phone-time">9:41</div>
    <div class="sx-phone-date">Lock screen preview</div>{body}</div>"""


def subscriber_card(user: Subscriber) -> None:
    tag = ' <span class="sx-badge sx-action">New</span>' if user.is_new else ""
    rows = [
        ("User ID", f"#{user.user_id}"),
        ("Plan", user.plan),
        ("Age", str(user.age)),
        ("Monthly watch time", f"{user.monthly_watch_time_hours:g} h"),
        ("Days since last login", str(user.days_since_last_login)),
    ]
    if user.country:
        rows.insert(3, ("Country", user.country))
    if user.favorite_genre:
        rows.insert(4, ("Favorite genre", user.favorite_genre))
    if user.last_login:
        rows.append(("Last login", user.last_login))
    details = "".join(
        f'<div style="display:flex;justify-content:space-between;padding:.25rem 0">'
        f'<span class="sx-muted">{label}</span><span>{html.escape(value)}</span></div>'
        for label, value in rows
    )
    st.markdown(
        f'<div class="sx-card"><div style="font-size:1.25rem;font-weight:700">'
        f"{html.escape(user.name)}{tag}</div>{details}</div>",
        unsafe_allow_html=True,
    )


def show_result(user: Subscriber, notifications_enabled: bool) -> None:
    try:
        result = get_prediction(user)
    except api_client.ApiError as exc:
        st.error(f"Prediction failed: {exc}")
        return

    probability = result["churn_probability"]
    level = risk_level(probability)
    action = result["notification_action"]
    sends = action != "NO_NOTIFICATION"
    text = personalize(result["notification_message"], user.name) if sends else None
    reason_text = html.escape(rule_reason(action, user.days_since_last_login))

    col_user, col_risk, col_phone = st.columns([1.1, 1.2, 1])
    with col_user:
        subscriber_card(user)
    with col_risk:
        st.markdown(
            f'<div class="sx-card"><div class="sx-muted">Churn probability</div>'
            f'<div class="sx-prob">{probability * 100:.1f}%</div>'
            f'<span class="sx-badge sx-{level}">{level} risk</span>'
            f'<div style="margin-top:1rem" class="sx-muted">Notification decision</div>'
            f'<div style="margin:.3rem 0"><span class="sx-badge sx-action">{action}</span></div>'
            f'<div class="sx-muted">Rule: {reason_text}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )
        st.progress(min(max(probability, 0.0), 1.0))
    with col_phone:
        st.markdown(phone_preview(text), unsafe_allow_html=True)
        st.write("")
        reason = None
        if not sends:
            reason = "No notification is needed for this user."
        elif not notifications_enabled:
            reason = "Phone notifications are off. Set NTFY_TOPIC for the API."
        if st.button(
            "📲 Send to phone",
            key=f"send_{user.user_id}",
            type="primary",
            disabled=reason is not None,
            help=reason or "Sends this notification to the phones subscribed to the ntfy topic.",
            width="stretch",
        ):
            try:
                sent = api_client.notify(user.to_api_payload(), user.name)
            except api_client.ApiError as exc:
                st.error(f"Could not send: {exc}")
            else:
                if sent.get("sent"):
                    NotificationLog().add(user, sent["notification_action"], sent["message"])
                    st.toast(f"Notification sent to {user.name}", icon="📲")
                    st.success("Sent. Check your phone.")


# ---------- Sidebar ----------
health = get_health()
with st.sidebar:
    st.markdown("## 📺 SUBFLIX")
    st.caption("Churn & notification control panel")
    st.divider()
    if health is None:
        st.error(f"API offline\n\n{api_client.api_url()}")
        notifications_enabled = False
    else:
        st.success("API online" + (" · model loaded" if health.get("model_loaded") else ""))
        notifications_enabled = bool(health.get("notifications_enabled"))
        if notifications_enabled:
            st.info("Phone notifications: on")
        else:
            st.warning("Phone notifications: off")
    st.divider()
    st.caption(
        "Subscribers come from the held-out test split: the model never saw them during training."
    )

st.title("Subscriber churn control panel")
st.caption("Find a subscriber or add a new user to see their churn risk and the notification they get.")

if health is None:
    st.error(
        "The API is not reachable. Start it with `uvicorn app.main:app` "
        "or `docker compose up`, then refresh this page."
    )
    st.stop()

store = NewUserStore()
tab_find, tab_new, tab_log, tab_model = st.tabs(
    ["🔎 Find subscriber", "➕ Add new user", "🔔 Sent notifications", "📊 Model"]
)

# ---------- Find subscriber ----------
with tab_find:
    subscribers = cached_test_subscribers() + store.load()
    if not subscribers:
        st.warning(
            "Subscriber data not found. Run `dvc pull` and `dvc repro` so that "
            "`data/raw` and `data/processed` exist."
        )
    else:
        by_id = {user.user_id: user for user in subscribers}
        selected_id = st.selectbox(
            "Subscriber",
            options=list(by_id),
            index=None,
            format_func=lambda uid: by_id[uid].label(),
            placeholder="Type a name or ID",
            help=f"{len(by_id):,} subscribers: the model's test users plus users added in this panel.",
        )
        if selected_id is not None:
            st.write("")
            show_result(by_id[selected_id], notifications_enabled)

# ---------- Add new user ----------
with tab_new:
    st.text_input(
        "User ID",
        value=str(store.next_user_id()),
        disabled=True,
        help="Assigned automatically, continuing the dataset numbering.",
    )
    with st.form("new_user_form", border=True):
        name = st.text_input(
            "Name (optional)",
            max_chars=100,
            help="Used in the notification greeting, e.g. Ayşe Yılmaz → 'Hi Ayşe, ...'.",
        )
        col_a, col_b = st.columns(2)
        with col_a:
            age = st.number_input("Age", value=None, step=1, help="Whole number between 13 and 120. e.g. 28")
            age_error = st.empty()
            watch = st.number_input(
                "Monthly watch time (hours)",
                value=None,
                step=0.5,
                format="%.1f",
                help="Hours watched this month, 0 or more. e.g. 12.5",
            )
            watch_error = st.empty()
        with col_b:
            plan = st.selectbox(
                "Plan",
                options=list(TIER_VALUES),
                index=None,
                placeholder="Choose a plan",
                help="Basic, Standard or Premium.",
            )
            plan_error = st.empty()
            days = st.number_input(
                "Days since last login",
                value=None,
                step=1,
                help="Whole days since the last login, 0 or more. e.g. 35",
            )
            days_error = st.empty()
        submitted = st.form_submit_button("Add user and predict", type="primary")

    if submitted:
        errors = validate_new_user(age, watch, days)
        if plan is None:
            errors["plan"] = "Choose a plan."
        placeholders = {"age": age_error, "watch": watch_error, "days": days_error, "plan": plan_error}
        for field, message in errors.items():
            placeholders[field].error(message)
        if not errors:
            new_user = store.add(
                name=name,
                age=int(age),
                subscription_tier=TIER_VALUES[plan],
                monthly_watch_time_hours=float(watch),
                days_since_last_login=int(days),
            )
            st.session_state["last_new_user"] = new_user.user_id
            st.rerun()

    last_id = st.session_state.get("last_new_user")
    if last_id is not None:
        last_user = next((user for user in store.load() if user.user_id == last_id), None)
        if last_user is not None:
            st.success(f"User #{last_user.user_id} added. You can also find them in Find subscriber.")
            show_result(last_user, notifications_enabled)

# ---------- Sent notifications ----------
with tab_log:
    entries = NotificationLog().load()
    if not entries:
        st.info("No notifications sent yet.")
    else:
        st.dataframe(pd.DataFrame(entries), hide_index=True, width="stretch")

# ---------- Model ----------
with tab_model:
    try:
        info = api_client.model_info()
    except api_client.ApiError as exc:
        st.warning(f"Model metrics are not available: {exc}")
    else:
        st.subheader(f"Selected model: {info.get('model', 'unknown')}")
        rows = []
        for split in ("validation", "test"):
            metrics = info.get(split, {})
            rows.append(
                {"Split": split.capitalize(), **{k.upper(): f"{v * 100:.2f}%" for k, v in metrics.items()}}
            )
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.subheader("Notification rules")
    st.dataframe(
        pd.DataFrame(
            [
                ("30+ days without login", "CANCEL_OR_PAUSE_REMINDER"),
                ("20–29 days without login", "DOWNGRADE_PLAN_SUGGESTION"),
                ("10–19 days without login", "CONTENT_RECOMMENDATION"),
                ("Active, 4 hours or less this month", "DOWNGRADE_PLAN_SUGGESTION"),
                ("Active, 20+ hours this month, not Premium", "UPGRADE_PLAN_SUGGESTION"),
                ("Any other active user", "NO_NOTIFICATION"),
            ],
            columns=["Condition", "Action"],
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption("Risk levels shown in the panel (Low < 40%, Medium 40–70%, High ≥ 70%) are for display only.")
