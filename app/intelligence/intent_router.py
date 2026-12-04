
import re


def detect_inventory_intent(message: str, history=None):
    """
    Detect inventory questions and select one or more ERP tools.
    """

    text = message.lower().strip()
        # Let Gemini handle payroll questions using payroll function calling.
    payroll_keywords = [
        "payroll",
        "salary",
        "salaries",
        "employee payment",
        "worker payment",
        "wages",
        "piece rate",
        "completed pieces",
        "employee-level payment",
        "batch-linked payment",
        "payroll reconciliation",
        "payroll summary",
        "salary advance",
        "daily wage"
    ]

    if any(keyword in text for keyword in payroll_keywords):
        return None
    selected_tools = []

    # 1. Overall inventory summary
    summary_patterns = [
        r"\boverall\b.*\b(summary|stock|inventory)\b",
        r"\b(stock|inventory)\b.*\b(summary|overview)\b",
        r"\btotal inventory\b",
        r"\bcurrent stock summary\b",
        r"\binventory statistics\b",
        r"\bgeneral inventory overview\b",
        r"\btotal\b.*\bshortage\b",
        r"\bshortage\b.*\btotal\b",
        r"\btotal shortage quantity\b",
        r"\btotal shortage records\b",
        r"\boverall shortage\b",
        r"\bhow many\b.*\bshortages\b"
    ]

    if any(re.search(pattern, text) for pattern in summary_patterns):
        selected_tools.append({
            "tool": "get_stock_summary",
            "arguments": {}
        })

    # 2. Remaining or critical shortages
    shortage_patterns = [
        r"\bshortage\b",
        r"\bshortages\b",
        r"\bcritical stock\b",
        r"\bremaining deficit\b",
        r"\buncovered stock\b",
        r"\bnegative stock\b"
    ]

    if any(re.search(pattern, text) for pattern in shortage_patterns):

        limit_match = re.search(r"\btop\s+(\d+)\b", text)
        limit = int(limit_match.group(1)) if limit_match else 100

        # Avoid treating aggregate-only questions as individual shortages
        aggregate_only = any(
            re.search(pattern, text)
            for pattern in summary_patterns
        )

        explicit_shortage_list = (
            re.search(r"\b(top\s+\d+|list|show me the shortages)\b", text)
            or re.search(r"\bcritical stock\b", text)
            or re.search(r"\bremaining shortages\b", text)
        )

        if not aggregate_only or explicit_shortage_list:
            selected_tools.append({
                "tool": "get_remaining_shortages",
                "arguments": {
                    "limit": limit
                }
            })

    # 3. Low-stock items
    low_stock_patterns = [
        r"\blow stock\b",
        r"\blow-stock\b",
        r"\bbelow threshold\b",
        r"\breplenishment\b",
        r"\breorder\b"
    ]

    if any(re.search(pattern, text) for pattern in low_stock_patterns):
        selected_tools.append({
            "tool": "get_low_stock_items",
            "arguments": {
                "threshold": 10,
                "limit": 20,
                "exclude_negative": True
            }
        })

    # 4. Inventory grouped by type
    type_patterns = [
        r"\bby type\b",
        r"\bgrouped by type\b",
        r"\bby category\b",
        r"\bcompare.*(sole|material)\b",
        r"\b(sole|material).*comparison\b"
    ]

    if any(re.search(pattern, text) for pattern in type_patterns):
        selected_tools.append({
            "tool": "get_stock_by_type",
            "arguments": {}
        })

    # Remove duplicate tool selections
    unique_tools = []
    seen_tools = set()

    for item in selected_tools:
        if item["tool"] not in seen_tools:
            unique_tools.append(item)
            seen_tools.add(item["tool"])

    # 5. Detect contextual follow-up questions
    if not unique_tools and history:

        followup_patterns = [
            r"\bwhich one\b",
            r"\bwhich product\b",
            r"\bwhich size\b",
            r"\bbiggest problem\b",
            r"\bmost severe\b",
            r"\bworst\b",
            r"\bthese items\b",
            r"\bthose items\b",
            r"\bthat product\b",
            r"\bthat summary\b",
            r"\bshow me again\b",
            r"\bexplain that\b"
        ]

        is_followup = any(
            re.search(pattern, text)
            for pattern in followup_patterns
        )

        if is_followup:

            # Look at the previous user questions
            previous_user_messages = [
                item["message"].lower()
                for item in reversed(history)
                if item["role"] == "user"
            ]

            for previous_message in previous_user_messages:

                if any(word in previous_message for word in [
                    "shortage", "shortages", "critical stock",
                    "remaining deficit", "negative stock"
                ]):
                    return [{
                        "tool": "get_remaining_shortages",
                        "arguments": {"limit": 100}
                    }]

                if any(word in previous_message for word in [
                    "overall inventory", "inventory summary",
                    "stock summary", "total inventory"
                ]):
                    return [{
                        "tool": "get_stock_summary",
                        "arguments": {}
                    }]

                if any(word in previous_message for word in [
                    "low stock", "low-stock", "replenishment"
                ]):
                    return [{
                        "tool": "get_low_stock_items",
                        "arguments": {
                            "threshold": 10,
                            "limit": 20,
                            "exclude_negative": True
                        }
                    }]

                if any(word in previous_message for word in [
                    "compare soles", "compare materials",
                    "by type", "by category"
                ]):
                    return [{
                        "tool": "get_stock_by_type",
                        "arguments": {}
                    }]

    # No confident match: allow Gemini to decide
    return unique_tools if unique_tools else None
