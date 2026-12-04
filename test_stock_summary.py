from tools import get_stock_summary

summary = get_stock_summary()

print("\n===== ERP STOCK SUMMARY =====")

for key, value in summary.items():
    print(f"{key}: {value}")