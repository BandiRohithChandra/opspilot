import os

from dotenv import load_dotenv
from fastapi import FastAPI, Query
import uuid
from app.tools.inventory.api.articles import router as articles_router
from pydantic import BaseModel
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google import genai
import json
from google.genai import types
from app.intelligence.intent_router import detect_inventory_intent
from datetime import date
from sqlalchemy import text
from app.database import erp_engine, opspilot_engine
from app.tools.inventory.tools import (
    get_low_stock_items,
    get_remaining_shortages,
    get_stock_summary,
    get_stock_by_type
)

from chat_memory import (
    create_chat_session,
    save_chat_message,
    get_chat_history,
    get_all_chat_sessions,
    count_chat_sessions,
    get_chat_session_details,
    delete_chat_session,
    update_chat_title,
    update_missing_chat_titles
)


# Load environment variables
load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)


app = FastAPI(title="OpsPilot")

app.include_router(articles_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory conversation storage



# Chat request model
class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


class RenameChatRequest(BaseModel):
    title: str



# Tool 1: Get low-stock items
get_low_stock_declaration = types.FunctionDeclaration(
    name="get_low_stock_items",
    description=(
        "Retrieve individual low-stock inventory records. "
        "Use ONLY when the user asks for low-stock items, "
        "items below a specified threshold, or items needing "
        "replenishment. This tool is not for overall inventory "
        "summaries or negative-stock shortages. "
        "Negative stock records should not be treated as "
        "ordinary low-stock records."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {
            "threshold": {
                "type": "NUMBER",
                "description": "Stock quantity threshold."
            },
            "limit": {
                "type": "INTEGER",
                "description": "Maximum number of records to return."
            },
            "exclude_negative": {
                "type": "BOOLEAN",
                "description": (
                    "Set true to exclude negative stock records "
                    "and return only non-negative stock below "
                    "the threshold."
                )
            }
        },
        "required": []
    }
)


# Tool 2: Get remaining shortages
get_remaining_shortages_declaration = types.FunctionDeclaration(
    name="get_remaining_shortages",
    description=(
        "Retrieve individual inventory records that remain "
        "negative after incoming stock is considered. "
        "Use ONLY when the user asks for remaining shortages, "
        "uncovered shortages, critical shortages, or stock "
        "deficits after incoming inventory. "
        "For top N critical shortages, use this tool and "
        "request enough records to identify the N most critical. "
        "Do NOT use this tool for an overall stock summary."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {
            "limit": {
                "type": "INTEGER",
                "description": (
                    "Maximum number of remaining-shortage records."
                )
            }
        },
        "required": []
    }
)


# Tool 3: Get overall stock summary
get_stock_summary_declaration = types.FunctionDeclaration(
    name="get_stock_summary",
    description=(
        "Retrieve the COMPLETE overall inventory summary "
        "from the ERP database. Returns aggregate inventory "
        "metrics such as total stock records, negative stock "
        "records, low-stock records, sufficient-stock records, "
        "and total shortage quantity. "
        "MANDATORY: Use this tool when the user asks for an "
        "overall inventory summary, current stock summary, "
        "general stock overview, or overall shortage statistics. "
        "Do NOT use get_remaining_shortages for these questions. "
        "This tool returns aggregate summary data, not an "
        "individual list of shortage records."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {},
        "required": []
    }
)


# Tool 4: Get inventory statistics by type
get_stock_by_type_declaration = types.FunctionDeclaration(
    name="get_stock_by_type",
    description=(
        "Retrieve aggregate inventory statistics grouped by "
        "stock type, such as soles and materials. Returns "
        "total records, shortage records, low-stock records, "
        "sufficient-stock records, and total shortage quantity "
        "for each type. Use when the user asks to compare "
        "inventory categories or analyze stock by type. "
        "Do NOT use this for an overall summary when "
        "get_stock_summary is sufficient."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {},
        "required": []
    }
)




# Register all tools with Gemini
erp_tool = types.Tool(
    function_declarations=[
        get_low_stock_declaration,
        get_remaining_shortages_declaration,
        get_stock_summary_declaration,
        get_stock_by_type_declaration
    ]
)


SYSTEM_INSTRUCTION = """
You are OpsPilot, an AI ERP inventory analyst.

Your responsibility is to answer inventory questions using
the correct ERP database tools.

TOOL SELECTION RULES:

1. get_stock_summary:
   Use this for:
   - Overall inventory summary.
   - Current stock summary.
   - Total inventory statistics.
   - Overall shortage and stock status metrics.
   - Questions asking for a general inventory overview.

2. get_remaining_shortages:
   Use this for:
   - Remaining stock shortages.
   - Stock still negative after incoming inventory.
   - Uncovered shortages.
   - Inventory deficits after considering incoming stock.

3. get_low_stock_items:
   Use this for:
   - Low stock items.
   - Items below a specified stock threshold.
   - Items that need replenishment.
   Do not confuse low stock with negative stock.

4. get_stock_by_type:
   Use this for:
   - Stock grouped by type.
   - Comparing material and sole inventory.
   - Inventory breakdown by category.

QUESTION INTERPRETATION:

5. When the user asks for the top N critical shortages,
   use get_remaining_shortages and return the requested
   number of most critical records.

6. When the user asks for a general stock or inventory
   summary, use get_stock_summary instead of returning
   individual shortage records.

7. When the user says "again" or "show me again",
   interpret the question using the previous conversation
   while still selecting the correct tool for the request.

8. Do not substitute one tool's results for another tool's
   results.

DATA ACCURACY:

9. Never invent item names, quantities, or statistics.

10. Clearly distinguish stock records from unique products.

11. A summary containing five metrics is one summary,
    not five inventory records.

12. A negative available quantity is a data exception to review, not
    proof of a physical shortage. It can come from duplicate or
    unrecorded ledger entries. Report the numbers, call them
    "negative balances", and do not state or guess a cause.

13. Remaining shortage means stock is still negative
    after incoming stock is considered.

14. Low stock means quantity is below the requested
    threshold but is not negative.

15. Use only returned database results for factual claims.

16. If information is unavailable, say so clearly.

RESPONSE FORMAT:

17. Give concise, structured answers.

18. Include relevant item names, sizes, and quantities
    when available.

19. Never describe a limited list of records as the
    complete inventory unless the database result
    establishes that it is complete. as the
    complete inventory unless the database result
    establishes that it is complete.

20. Never mention tool names, function names or internal field
    names. Refer to "the inventory data" instead.
"""




ALLOWED_ARGS = {
    "get_low_stock_items": {"threshold", "limit", "exclude_negative"},
    "get_remaining_shortages": {"limit"},
    "get_stock_summary": set(),
    "get_stock_by_type": set(),
}

TOOLS = {
    "get_low_stock_items": get_low_stock_items,
    "get_remaining_shortages": get_remaining_shortages,
    "get_stock_summary": get_stock_summary,
    "get_stock_by_type": get_stock_by_type,
}


def execute_tool(function_name, arguments):
    if function_name not in TOOLS:
        raise ValueError(f"Unsupported function: {function_name}")

    args = {
        k: v for k, v in dict(arguments or {}).items()
        if k in ALLOWED_ARGS[function_name]
    }

    if "limit" in args:
        args["limit"] = max(1, min(int(args["limit"]), 100))
    if "threshold" in args:
        args["threshold"] = float(args["threshold"])
    if "exclude_negative" in args:
        args["exclude_negative"] = bool(args["exclude_negative"])

    return TOOLS[function_name](**args)







@app.get("/health")
def health():
    databases = {}

    for name, db_engine in [
        ("erp", erp_engine),
        ("opspilot", opspilot_engine),
    ]:
        try:
            with db_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            databases[name] = "connected"
        except Exception:
            databases[name] = "disconnected"

    overall_status = (
        "ok"
        if all(status == "connected" for status in databases.values())
        else "error"
    )

    return {
        "status": overall_status,
        "databases": databases,
    }



# Existing low-stock endpoint
@app.get("/inventory/low-stock")
def low_stock(
    threshold: float = Query(default=10, ge=0),
    limit: int = Query(default=20, ge=1, le=100)
):

    items = get_low_stock_items(
        threshold=threshold,
        limit=limit
    )

    return {
        "count": len(items),
        "items": items
    }


@app.get("/chat/sessions")
def list_chat_sessions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="updated_at"),
    sort_order: str = Query(default="DESC"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None)
):
    allowed_sort_fields = ["updated_at", "created_at", "title"]

    if sort_by not in allowed_sort_fields:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid sort_by. Choose from: {allowed_sort_fields}"
        )

    if sort_order.upper() not in ["ASC", "DESC"]:
        raise HTTPException(
            status_code=400,
            detail="sort_order must be ASC or DESC"
        )

    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=400,
            detail="date_from cannot be later than date_to"
        )

    sessions = get_all_chat_sessions(
        page=page,
        page_size=page_size,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        date_from=date_from,
        date_to=date_to
    )

    total = count_chat_sessions(
        search=search,
        date_from=date_from,
        date_to=date_to
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "count": len(sessions),
        "sort_by": sort_by,
        "sort_order": sort_order.upper(),
        "date_from": date_from,
        "date_to": date_to,
        "sessions": sessions
    }


# Update titles of existing conversations
@app.post("/chat/sessions/update-missing-titles")
def update_missing_titles():
    updated_count = update_missing_chat_titles()

    return {
        "success": True,
        "updated_count": updated_count,
        "message": f"Updated {updated_count} conversation titles"
    }


# Get individual chat session with messages
@app.get("/chat/sessions/{session_id}")
def get_session_details(session_id: str):
    session = get_chat_session_details(session_id)

    if session is None:
        return {
            "error": "Chat session not found"
        }

    return session


# Rename chat session
@app.patch("/chat/sessions/{session_id}/rename")
def rename_chat_session(
    session_id: str,
    request: RenameChatRequest
):
    title = request.title.strip()

    if not title:
        return {
            "success": False,
            "message": "Title cannot be empty"
        }

    if len(title) > 255:
        return {
            "success": False,
            "message": "Title cannot exceed 255 characters"
        }

    updated = update_chat_title(session_id, title)

    if not updated:
        return {
            "success": False,
            "message": "Chat session not found"
        }

    return {
        "success": True,
        "session_id": session_id,
        "title": title,
        "message": "Chat session renamed successfully"
    }


# Delete chat session
@app.delete("/chat/sessions/{session_id}")
def remove_chat_session(session_id: str):
    deleted = delete_chat_session(session_id)

    if not deleted:
        return {
            "success": False,
            "message": "Chat session not found"
        }

    return {
        "success": True,
        "message": "Chat session and its messages deleted successfully"
    }



# AI Chat endpoint
@app.post("/chat")
def chat(request: ChatRequest):

    # 1. Create or retrieve conversation session
    session_id = request.session_id or str(uuid.uuid4())

    create_chat_session(session_id)

    # 2. Load previous conversation from MySQL
    chat_history = get_chat_history(session_id)

    # 3. Generate a title for new conversations
    if not chat_history:
        title = request.message.strip()

        if len(title) > 60:
            title = title[:57].rstrip() + "..."

        update_chat_title(
            session_id,
            title or "New Chat"
        )

    # 4. Convert database history into Gemini format
    history_contents = [
        types.Content(
            role="user" if item["role"] == "user" else "model",
            parts=[
                types.Part.from_text(text=item["message"])
            ]
        )
        for item in chat_history
    ]


    
    # Deterministic inventory tool routing
    routed_intent = detect_inventory_intent(request.message)

    if routed_intent:

        tool_results = []

        # Execute every selected ERP tool
        for routed_tool in routed_intent:

            tool_name = routed_tool["tool"]
            tool_arguments = routed_tool["arguments"]

            tool_result = execute_tool(
                tool_name,
                tool_arguments
            )

            tool_results.append({
                "tool": tool_name,
                "result": tool_result
            })

        # Combine results for Gemini
        combined_data = {
            item["tool"]: item["result"]
            for item in tool_results
        }

        database_result = json.dumps(
            combined_data,
            indent=2,
            default=str
        )

        # Generate one explanation using all ERP results
        explanation_response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=history_contents + [
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(
                            
                            text=(
                                "CURRENT USER QUESTION:\n"
                                + request.message
                                + "\n\nPREVIOUS CONVERSATION:\n"
                                "Use the conversation history to understand references "
                                "such as 'these items', 'that product', 'which one', "
                                "'the biggest problem', and 'show me again'.\n"
                                "\n\nERP DATABASE RESULTS:\n"
                                + database_result
                                + "\n\nINSTRUCTIONS:\n"
                                "1. Answer the current question, not an earlier question.\n"
                                "2. Use previous conversation context when interpreting "
                                "follow-up questions.\n"
                                "3. Use the supplied ERP results as the source of truth "
                                "for current inventory facts.\n"
                                "4. If the current question refers to previous results, "
                                "use those results when they contain the required information.\n"
                                "5. Do not invent or modify quantities.\n"
                                "6. Distinguish aggregate summaries from individual "
                                "stock records.\n"
                                "7. If the required information is unavailable, "
                                "explain what is missing.\n"
                                "8. Give a clear, concise answer."
                            )

                        )
                    ]
                )
            ],
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION
            )
        )

        answer = (
            explanation_response.text.strip()
            if explanation_response.text
            else (
                "ERP data was retrieved successfully, "
                "but an explanation could not be generated."
            )
        )

        # Preserve the original response structure for one tool
        if len(tool_results) == 1:
            response_data = tool_results[0]["result"]
        else:
            response_data = combined_data

        # Save conversation history
        save_chat_message(
            session_id,
            "user",
            request.message
        )

        save_chat_message(
            session_id,
            "assistant",
            answer
        )

        return {
            "session_id": session_id,
            "question": request.message,
            "answer": answer,
            "data": response_data
        }



    # 5. Send conversation history and new question to Gemini
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=history_contents + [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(text=request.message)
                ]
            )
        ],
        config=types.GenerateContentConfig(
            tools=[erp_tool],
            system_instruction=SYSTEM_INSTRUCTION
        )
    )

    # 6. Check whether Gemini requested ERP functions
    if response.function_calls:

        tool_results = []
        function_response_parts = []
        count_notes = []

        # 7. Execute every requested ERP function
        for function_call in response.function_calls:

            args = dict(function_call.args or {})

            result = execute_tool(
                function_call.name,
                args
            )

            tool_results.append({
                "tool": function_call.name,
                "result": result
            })

            if isinstance(result, list):
                record_count = len(result)

                count_notes.append(
                    f"{function_call.name} returned "
                    f"{record_count} records."
                )
            else:
                count_notes.append(
                    f"{function_call.name} returned "
                    "one summary object."
                )

            function_response_parts.append(
                types.Part.from_function_response(
                    name=function_call.name,
                    response={
                        "result": result
                    }
                )
            )

        # 8. Send database results back to Gemini
        function_response_content = types.Content(
            role="user",
            parts=function_response_parts
        )

        final_response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=(
                history_contents
                + [
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_text(
                                text=request.message
                            )
                        ]
                    ),
                    response.candidates[0].content,
                    function_response_content,
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_text(
                                text=(
                                    "Answer the original question using "
                                    "all the ERP database results provided. "
                                    "Combine the results when necessary. "
                                    "Explain the important findings clearly. "
                                    "Include relevant item names, sizes, "
                                    "and quantities when available. "
                                    + " ".join(count_notes)
                                    + " Do not invent data. "
                                    "Never return an empty answer or "
                                    "just punctuation."
                                )
                            )
                        ]
                    )
                ]
            ),
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION
            )
        )

        # 9. Safely extract Gemini's final answer
        answer = (
            final_response.text.strip()
            if final_response.text
            else ""
        )

        # 10. Fallback if Gemini returns an empty answer
        if not answer or answer == ".":

            empty_tools = [
                item["tool"]
                for item in tool_results
                if isinstance(item["result"], list)
                and len(item["result"]) == 0
            ]

            if empty_tools and len(empty_tools) == len(tool_results):

                answer = (
                    "No matching inventory records were found "
                    "for your requested conditions. "
                    "Try adjusting the stock threshold or filters."
                )

            else:

                answer = (
                    "ERP data was retrieved successfully, but "
                    "the AI could not generate a detailed explanation. "
                    "Please check the data field for the actual results."
                )

        # 11. Combine results from executed tools
        if len(tool_results) == 1:

            combined_data = tool_results[0]["result"]

        else:

            combined_data = {
                item["tool"]: item["result"]
                for item in tool_results
            }

        # 12. Save conversation history to MySQL
        save_chat_message(
            session_id,
            "user",
            request.message
        )

        save_chat_message(
            session_id,
            "assistant",
            answer
        )

        # 13. Return response
        return {
            "session_id": session_id,
            "question": request.message,
            "answer": answer,
            "data": combined_data
        }

    # 14. Handle normal conversation without ERP function calls
    answer = (
        response.text.strip()
        if response.text
        else "I couldn't generate a response. Please try again."
    )

    # 15. Save normal conversation to MySQL
    save_chat_message(
        session_id,
        "user",
        request.message
    )

    save_chat_message(
        session_id,
        "assistant",
        answer
    )

    return {
        "session_id": session_id,
        "question": request.message,
        "answer": answer,
        "data": None
    }
