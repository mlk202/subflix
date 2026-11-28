import pandas as pd


def get_notification_action(
    days_since_last_login: float,
    monthly_watch_time_hours: float,
    subscription_tier: int,
) -> tuple[str, str]:
  """
    Son giriş tarihinden itibaren geçen gün sayısına ve son 29 günlük izleme süresine göre
    öncelik sırasıyla bildirim aksiyonu ve İngilizce mesajı döndürür.
    """
  if days_since_last_login > 29:
    return (
        "CANCEL_OR_PAUSE_REMINDER",
        (
            "It has been more than 29 days since your last login; you can"
            " cancel or pause your subscription."
        ),
    )

  if monthly_watch_time_hours <= 4:
    return (
        "DOWNGRADE_PLAN_SUGGESTION",
        (
            "You have watched less than 4 hours in the last 29 days; you can"
            " downgrade your plan to fit your budget."
        ),
    )

  if monthly_watch_time_hours >= 20 and subscription_tier < 3:
    return (
        "UPGRADE_PLAN_SUGGESTION",
        (
            "You have been very active in the last 29 days; you can upgrade"
            " your plan for higher quality or extra screens."
        ),
    )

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
          "subscription_tier": 3,
          "monthly_watch_time_hours": 28.5,
          "days_since_last_login": 3,
      },
      {
          "User_ID": 99003,
          "subscription_tier": 1,
          "monthly_watch_time_hours": 1.5,
          "days_since_last_login": 5,
      },
      {
          "User_ID": 99004,
          "subscription_tier": 1,
          "monthly_watch_time_hours": 24.0,
          "days_since_last_login": 2,
      },
  ])

  for _, user in sample_users.iterrows():
    action, message = get_notification_action(
        days_since_last_login=user["days_since_last_login"],
        monthly_watch_time_hours=user["monthly_watch_time_hours"],
        subscription_tier=int(user["subscription_tier"]),
    )
    print(
        f"Kullanıcı {int(user['User_ID'])} | Son 29 Gün İzleme:"
        f" {user['monthly_watch_time_hours']}s | Son Giriş:"
        f" {int(user['days_since_last_login'])}g | Paket:"
        f" {int(user['subscription_tier'])} -> [{action}] {message}"
    )
