import pandas as pd


def get_notification_action(
    days_since_last_login: float,
    monthly_watch_time_hours: float,
    subscription_tier: int,
) -> tuple[str, str]:
    """
    Returns the notification action and its message, in order of priority, based on
    days since last login (10-20-30 day risk tiers) and monthly watch time.
    """
    if days_since_last_login >= 30:
        return (
            "CANCEL_OR_PAUSE_REMINDER",
            (
                "We miss you! You have not logged in for 30 or more days. "
                "If you are taking a break, you can cancel or pause your subscription anytime."
            ),
        )

    elif days_since_last_login >= 20:
        return (
            "DOWNGRADE_PLAN_SUGGESTION",
            (
                "You have not logged in for 20 to 29 days. "
                "A smaller plan may suit you better; you can downgrade anytime."
            ),
        )

    elif days_since_last_login >= 10:
        return (
            "CONTENT_RECOMMENDATION",
            (
                "You have not logged in for 10 to 19 days. "
                "New titles are waiting: check out your personalized content recommendations."
            ),
        )

    elif monthly_watch_time_hours <= 4:
        return (
            "DOWNGRADE_PLAN_SUGGESTION",
            (
                "You have watched 4 hours or less this month. "
                "You can downgrade your plan to fit your budget."
            ),
        )

    elif monthly_watch_time_hours >= 20 and subscription_tier < 3:
        return (
            "UPGRADE_PLAN_SUGGESTION",
            (
                "You have been very active this month! "
                "Upgrade your plan for higher quality and extra screens."
            ),
        )

    else:
        return ("NO_NOTIFICATION", "No notification needed.")


if __name__ == "__main__":
    sample_users = pd.DataFrame([
        {
            "User_ID": 99001,
            "subscription_tier": 2,
            "monthly_watch_time_hours": 2.0,
            "days_since_last_login": 45,
        },
        {
            "User_ID": 99002,
            "subscription_tier": 2,
            "monthly_watch_time_hours": 8.0,
            "days_since_last_login": 24,
        },
        {
            "User_ID": 99003,
            "subscription_tier": 1,
            "monthly_watch_time_hours": 3.0,
            "days_since_last_login": 14,
        },
        {
            "User_ID": 99004,
            "subscription_tier": 1,
            "monthly_watch_time_hours": 24.0,
            "days_since_last_login": 2,
        },
        {
            "User_ID": 99005,
            "subscription_tier": 3,
            "monthly_watch_time_hours": 28.5,
            "days_since_last_login": 3,
        },
    ])

    for _, user in sample_users.iterrows():
        action, message = get_notification_action(
            days_since_last_login=user["days_since_last_login"],
            monthly_watch_time_hours=user["monthly_watch_time_hours"],
            subscription_tier=int(user["subscription_tier"]),
        )
        print(
            f"User {int(user['User_ID'])} | Watch: {user['monthly_watch_time_hours']}h | "
            f"Last login: {int(user['days_since_last_login'])}d | Tier: {int(user['subscription_tier'])} "
            f"-> [{action}] {message}"
        )
