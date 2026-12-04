from fastapi import APIRouter, Query

from app.tools.inventory.services.article_service import (
    search_articles_service,
    get_article_details_service,
    get_batch_employee_details_service,
    get_batch_production_anomalies_service,
    get_batch_process_summary_service,
    get_batch_production_report_service,
)


router = APIRouter(
    prefix="/inventory/articles",
    tags=["Inventory - Articles"],
)


@router.get("/search")
def search_articles_endpoint(
    search: str | None = None,
    category: str | None = None,
    color: str | None = None,
    size: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
):
    articles = search_articles_service(
        search=search,
        category=category,
        color=color,
        size=size,
        limit=limit,
    )

    return {
        "success": True,
        "count": len(articles),
        "data": articles,
    }


@router.get("/{article_id}")
def get_article_details_endpoint(article_id: int):
    article = get_article_details_service(article_id)

    if not article:
        return {
            "success": False,
            "message": "Article not found",
        }

    return {
        "success": True,
        "data": article,
    }


@router.get("/batches/{batch_id}/employees")
def get_batch_employees_endpoint(batch_id: int):
    employees = get_batch_employee_details_service(batch_id)

    return {
        "success": True,
        "batch_id": batch_id,
        "count": len(employees),
        "data": employees,
    }

@router.get("/batches/{batch_id}/anomalies")
def get_batch_anomalies_endpoint(batch_id: int):
    anomalies = get_batch_production_anomalies_service(batch_id)

    return {
        "success": True,
        "batch_id": batch_id,
        "count": len(anomalies),
        "data": anomalies,
    }

@router.get("/batches/{batch_id}/process-summary")
def get_batch_process_summary_endpoint(batch_id: int):
    summary = get_batch_process_summary_service(batch_id)

    return {
        "success": True,
        "batch_id": batch_id,
        "count": len(summary),
        "data": summary,
    }

@router.get("/batches/{batch_id}/production-report")
def get_batch_production_report_endpoint(batch_id: int):
    report = get_batch_production_report_service(batch_id)

    if not report:
        return {
            "success": False,
            "message": "Batch not found",
        }

    return {
        "success": True,
        "data": report,
    }