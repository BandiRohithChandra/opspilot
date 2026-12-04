
from app.tools.payroll.tools import (
    get_worker_payroll_summary,
    get_payroll_reconciliation_exceptions
)


print("\n========== WORKER PAYROLL SUMMARY ==========")

summary = get_worker_payroll_summary()
print(summary)


print("\n========== PAYROLL RECONCILIATION ==========")

exceptions = get_payroll_reconciliation_exceptions(limit=50)
print(exceptions)
