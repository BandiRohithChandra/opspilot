from app.tools.inventory.queries.article_queries import search_articles


def run_test(label, **filters):
    print(f"\n--- {label} ---")

    results = search_articles(**filters)

    print(f"Found: {len(results)} articles")

    for article in results[:5]:
        print({
            "id": article["id"],
            "name": article["name"],
            "sku": article["sku"],
            "category": article["category"],
        })


run_test("Filter by color", color="BLACK", limit=100)

run_test("Filter by size", size="39", limit=100)

run_test(
    "Combined filters",
    category="WOMEN",
    color="BLACK",
    size="39",
    limit=100,
)