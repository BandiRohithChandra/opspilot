import json

from app.tools.inventory.queries.article_queries import (
    search_articles,
    get_article_by_id,
    get_article_soles,
    get_article_raw_materials,
    get_article_processes,
    get_article_production_history,
    get_batch_employee_details,
    get_batch_production_anomalies,
    get_batch_process_summary,
    get_batch_details,
)

def parse_json_field(value):
    if not isinstance(value, str):
        return value

    try:
        parsed = json.loads(value)

        # Handle double-encoded JSON
        if isinstance(parsed, str):
            try:
                parsed = json.loads(parsed)
            except json.JSONDecodeError:
                pass

        return parsed

    except json.JSONDecodeError:
        return value


def search_articles_service(
    search=None,
    category=None,
    color=None,
    size=None,
    limit=20,
):
    limit = max(1, min(int(limit), 100))

    articles = search_articles(
        search=search,
        category=category,
        color=color,
        size=size,
        limit=limit,
    )

    for article in articles:
        variations = article.get("variations")

        if isinstance(variations, str):
            try:
                article["variations"] = json.loads(variations)
            except json.JSONDecodeError:
                article["variations"] = []

    return articles


def get_article_details_service(article_id):
    article = get_article_by_id(article_id)

    if not article:
        return None

    # Parse article variations
    variations = article.get("variations")

    if isinstance(variations, str):
        try:
            article["variations"] = json.loads(variations)
        except json.JSONDecodeError:
            article["variations"] = []

    # Fetch associated soles
    article["soles"] = get_article_soles(article_id)

    # Normalize sole JSON fields
    for sole in article["soles"]:
        sole["sizes_qty"] = parse_json_field(
            sole.get("sizes_qty")
        )
        sole["pairs_per_sheet_qty"] = parse_json_field(
            sole.get("pairs_per_sheet_qty")
        )

    # Fetch associated raw materials
    article["raw_materials"] = get_article_raw_materials(article_id)

    article["production_processes"] = get_article_processes(article_id)

    article["production_history"] = get_article_production_history(
        article_id
    )

    return article

def get_batch_employee_details_service(batch_id):
    return get_batch_employee_details(batch_id)

def get_batch_production_anomalies_service(batch_id):
    return get_batch_production_anomalies(batch_id)

def get_batch_process_summary_service(batch_id):
    return get_batch_process_summary(batch_id)

def get_batch_production_report_service(batch_id):
    batch = get_batch_details(batch_id)

    if not batch:
        return None

    employees = get_batch_employee_details(batch_id)
    process_summary = get_batch_process_summary(batch_id)
    anomalies = get_batch_production_anomalies(batch_id)

    return {
        "batch": batch,
        "employee_assignments": {
            "count": len(employees),
            "data": employees,
        },
        "process_summary": {
            "count": len(process_summary),
            "data": process_summary,
        },
        "anomalies": {
            "count": len(anomalies),
            "data": anomalies,
        },
        "data_quality_warning": (
            "Employee-process quantities are not verified finished-goods output. "
            "Do not use them to calculate available finished stock."
        ),
    }