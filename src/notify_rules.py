import pandas as pd


def get_notification_action(
    days_since_last_login: float,
    monthly_watch_time_hours: float,
    subscription_tier: int,
) -> tuple[str, str]:
    """
    Son giriş tarihinden itibaren geçen gün sayısına (10-20-30 gün risk kademeleri)
    ve aylık izleme süresine göre öncelik sırasıyla bildirim aksiyonu ile mesajını döndürür.
    """
    if days_since_last_login >= 30:
        return (
            "CANCEL_OR_PAUSE_REMINDER",
            (
                "You have not logged in for 30 or more days (high churn risk); "
                "you can cancel or pause your subscription."
            ),
        )

    elif days_since_last_login >= 20:
        return (
            "DOWNGRADE_PLAN_SUGGESTION",
            (
                "You have not logged in for 20 to 29 days (medium churn risk); "
                "you can downgrade your plan to fit your budget."
            ),
        )

    elif days_since_last_login >= 10:
        return (
            "CONTENT_RECOMMENDATION",
            (
                "You have not logged in for 10 to 19 days (low churn risk); "
                "check out new personalized content recommendations."
            ),
        )

    elif monthly_watch_time_hours <= 4:
        return (
            "DOWNGRADE_PLAN_SUGGESTION",
            (
                "You have watched 4 hours or less this month; "
                "you can downgrade your plan to fit your budget."
            ),
        )

    elif monthly_watch_time_hours >= 20 and subscription_tier < 3:
        return (
            "UPGRADE_PLAN_SUGGESTION",
            (
                "You have been very active this month; "
                "you can upgrade your plan for higher quality or extra screens."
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
            f"Kullanıcı {int(user['User_ID'])} | İzleme: {user['monthly_watch_time_hours']}s | "
            f"Son Giriş: {int(user['days_since_last_login'])}g | Paket: {int(user['subscription_tier'])} "
            f"-> [{action}] {message}"
        )
