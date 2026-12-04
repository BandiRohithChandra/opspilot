
from app.tools.daily_wages.tools import (
    get_daily_wage_summary,
    query_daily_wages,
    get_daily_wage_duplicate_candidates,
)

print("\n--- DAILY WAGE SUMMARY ---")
print(get_daily_wage_summary())

print("\n--- DAILY WAGE RECORDS ---")
print(query_daily_wages(limit=10))

print("\n--- DAILY WAGE DUPLICATE CANDIDATES ---")
print(get_daily_wage_duplicate_candidates())
