"""Small fake dataset used by the console tests."""

from pathlib import Path

RAW = """User_ID,Name,Age,Country,Subscription_Type,Watch_Time_Hours,Favorite_Genre,Last_Login
1,James Martinez,18,France,Premium,80.26,Drama,2024-05-12
2,John Miller,23,USA,Premium,321.75,Sci-Fi,2025-02-05
3,Emma Davis,60,UK,Basic,35.89,Comedy,2025-01-24
25000,Last User,40,Germany,Standard,10.0,Action,2025-03-01
"""

PROCESSED = """User_ID,Age,subscription_tier,Watch_Time_Hours,days_since_last_login,is_churn
1,18,3,80.26,293,1
2,23,3,321.75,24,0
3,60,1,35.89,36,1
25000,40,2,10.0,0,0
"""

TEST_USERS = """User_ID
3
1
"""


def write_fake_data(base: Path) -> None:
    (base / "raw").mkdir(parents=True)
    (base / "processed").mkdir(parents=True)
    (base / "raw" / "netflix_users.csv").write_text(RAW, encoding="utf-8")
    (base / "processed" / "clean_netflix_users.csv").write_text(PROCESSED, encoding="utf-8")
    (base / "processed" / "test_users.csv").write_text(TEST_USERS, encoding="utf-8")
