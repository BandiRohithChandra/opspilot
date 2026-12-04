from tools import get_low_stock_items

for item in get_low_stock_items(threshold=10, limit=5):
    print(item)