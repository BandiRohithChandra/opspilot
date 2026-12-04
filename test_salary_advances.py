
from app.tools.salary_advances.tools import (
    get_salary_advance_summary,
    query_salary_advances,
    get_salary_advance_deduction_exceptions,
)

print("\n--- SALARY ADVANCE SUMMARY ---")
print(get_salary_advance_summary())

print("\n--- SALARY ADVANCE RECORDS ---")
print(query_salary_advances(limit=10))

print("\n--- DEDUCTION EXCEPTIONS ---")
print(get_salary_advance_deduction_exceptions())
