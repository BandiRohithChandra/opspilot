from tools import get_stock_by_type

results = get_stock_by_type()

print("\n===== STOCK SUMMARY BY TYPE =====")

for item in results:
    print(f"\nType: {item['type']}")
    print(f"Total records: {item['total_records']}")
    print(f"Shortage records: {item['shortage_records']}")
    print(f"Low-stock records: {item['low_stock_records']}")
    print(f"Sufficient-stock records: {item['sufficient_stock_records']}")
    print(f"Total shortage quantity: {item['total_shortage_quantity']}")