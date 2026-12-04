
from tools import get_remaining_shortages

items = get_remaining_shortages()

print(f"\nTotal remaining shortages: {len(items)}\n")

for item in items:
    print(
        f"Item: {item['item']} | "
        f"Size: {item['size']} | "
        f"Available: {item['qty_available']} | "
        f"Incoming: {item['in_transit']} | "
        f"Expected balance: {item['net_after_incoming']}"
    )
