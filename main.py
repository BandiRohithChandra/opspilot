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
from app.tools.business_overview.tools import get_erp_business_overview





from app.tools.inventory.tools import (
    get_low_stock_items,
    get_remaining_shortages,
    get_stock_summary,
    get_stock_by_type
)


from app.tools.payroll.tools import (
    get_worker_payroll_summary,
    get_employee_level_payments,
    get_batch_linked_reconciliation_exceptions,
    get_payroll_quantity_exceptions,
    query_worker_payroll
)

from app.tools.salary_advances.tools import (
    get_salary_advance_summary,
    query_salary_advances,
    get_salary_advance_deduction_exceptions,
)

from app.tools.daily_wages.tools import (
    get_daily_wage_summary,
    query_daily_wages,
    get_daily_wage_duplicate_candidates,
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



# Payroll Tool 1: Overall payroll summary
get_worker_payroll_summary_declaration = types.FunctionDeclaration(
    name="get_worker_payroll_summary",
    description=(
        "Get the overall worker payroll ledger summary, "
        "including record counts, payment amounts, statuses, "
        "and batch-linked versus employee-level payments."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {},
        "required": []
    }
)


# Payroll Tool 2: Employee-level payments
get_employee_level_payments_declaration = types.FunctionDeclaration(
    name="get_employee_level_payments",
    description=(
        "Get payroll payments that have no batch reference, "
        "grouped by employee. Do not allocate these payments "
        "to individual batches."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {
            "limit": {
                "type": "INTEGER",
                "description": "Maximum number of employees to return."
            }
        },
        "required": []
    }
)


# Payroll Tool 3: Payroll reconciliation
get_batch_linked_reconciliation_exceptions_declaration = types.FunctionDeclaration(
    name="get_batch_linked_reconciliation_exceptions",
    description=(
        "Audit employee payroll assignments against completed-piece "
        "earnings and batch-linked payment ledger entries. Returns "
        "allocation differences and earnings exceptions. These are "
        "review candidates, not proof of missing payments."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {
            "limit": {
                "type": "INTEGER",
                "description": "Maximum number of exceptions to return."
            }
        },
        "required": []
    }
)


# Payroll Tool 4: Quantity exceptions
get_payroll_quantity_exceptions_declaration = types.FunctionDeclaration(
    name="get_payroll_quantity_exceptions",
    description=(
        "Find payroll production quantity and labour-status "
        "inconsistencies, including completed quantity exceeding "
        "assigned quantity or completed status with zero output."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {
            "limit": {
                "type": "INTEGER",
                "description": "Maximum number of exceptions to return."
            }
        },
        "required": []
    }
)



query_worker_payroll_declaration = types.FunctionDeclaration(
    name="query_worker_payroll",
    description=(
        "Flexible worker payroll transaction search. Use this tool "
        "for natural-language questions about today's payments, "
        "yesterday's payments, latest payments, payment history, "
        "worker names, employee IDs, pending or paid ledger entries, "
        "monthly totals, date ranges, and batch payments. "
        "Use the filters that match the user's question. "
        "For latest transactions, use sort_order='desc'. "
        "For oldest transactions, use sort_order='asc'. "
        "A pending ledger status does not automatically mean "
        "outstanding salary. Results are recorded ledger entries, "
        "not independently verified bank disbursements."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {
            "date_preset": {
                "type": "STRING",
                "enum": [
                    "all",
                    "today",
                    "yesterday",
                    "this_week",
                    "this_month",
                    "last_7_days",
                    "last_month"
                ],
                "description": "Date period for the payment search."
            },
            "date_from": {
                "type": "STRING",
                "description": "Start date in YYYY-MM-DD format."
            },
            "date_to": {
                "type": "STRING",
                "description": "End date in YYYY-MM-DD format."
            },
            "employee_name": {
                "type": "STRING",
                "description": "Worker's name or part of their name."
            },
            "employee_identifier": {
                "type": "STRING",
                "description": "Employee database ID or employee code."
            },
            "status": {
                "type": "STRING",
                "description": "Ledger status such as paid, pending or partially_paid."
            },
            "batch_id": {
                "type": "INTEGER",
                "description": "Production batch ID."
            },
            "sort_order": {
                "type": "STRING",
                "enum": ["asc", "desc"],
                "description": "Transaction date ordering."
            },
            "limit": {
                "type": "INTEGER",
                "description": "Maximum number of transactions to return."
            }
        },
        "required": []
    }
)


types.FunctionDeclaration(
    name="get_erp_business_overview",
    description=(
        "Get a high-level overview of the ERP across inventory, "
        "payroll, salary advances, and daily wages. "
        "Use when the user asks for an overall business summary "
        "or wants to review multiple ERP modules together."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {},
    },
),


# SALARY ADVANCES

get_salary_advance_summary_declaration = types.FunctionDeclaration(
    name="get_salary_advance_summary",
    description=(
        "Get the overall salary advance summary, including "
        "total advances, total amounts, recorded used amounts, "
        "remaining recorded balances and status counts."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {},
        "required": []
    }
)

query_salary_advances_declaration = types.FunctionDeclaration(
    name="query_salary_advances",
    description=(
        "Search salary advance records by employee name, "
        "employee code, status and date range. Use for questions "
        "about a particular employee's advance, latest advances, "
        "pending advances and advance history."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {
            "employee_name": {
                "type": "STRING",
                "description": "Employee name or partial name."
            },
            "employee_identifier": {
                "type": "STRING",
                "description": "Employee code."
            },
            "status": {
                "type": "STRING",
                "description": "Advance status, such as Pending or Partially Paid."
            },
            "date_from": {
                "type": "STRING",
                "description": "Start date in YYYY-MM-DD format."
            },
            "date_to": {
                "type": "STRING",
                "description": "End date in YYYY-MM-DD format."
            },
            "sort_order": {
                "type": "STRING",
                "enum": ["asc", "desc"]
            },
            "limit": {
                "type": "INTEGER"
            }
        },
        "required": []
    }
)

get_salary_advance_deduction_exceptions_declaration = (
    types.FunctionDeclaration(
        name="get_salary_advance_deduction_exceptions",
        description=(
            "Compare salary advances recorded used_amount against "
            "the actual salary advance deduction ledger. Use to "
            "identify differences requiring review. Differences "
            "are not automatically proof of missing deductions."
        ),
        parameters={
            "type": "OBJECT",
            "properties": {
                "limit": {
                    "type": "INTEGER"
                }
            },
            "required": []
        }
    )
)


# DAILY WAGES

get_daily_wage_summary_declaration = types.FunctionDeclaration(
    name="get_daily_wage_summary",
    description=(
        "Get the overall daily wage summary, including total "
        "records, worker IDs, total wages, payment-mode breakdown "
        "and wage date range. Daily wages are separate from payroll."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {},
        "required": []
    }
)

query_daily_wages_declaration = types.FunctionDeclaration(
    name="query_daily_wages",
    description=(
        "Search individual daily wage records using worker ID, "
        "date range and payment mode. Use for questions about "
        "daily wage history, payments to a worker ID and daily "
        "cash, UPI or bank payments. Worker names are unavailable."
    ),
    parameters={
        "type": "OBJECT",
        "properties": {
            "worker_id": {
                "type": "INTEGER",
                "description": "Daily wage worker ID."
            },
            "date_from": {
                "type": "STRING",
                "description": "Start date in YYYY-MM-DD format."
            },
            "date_to": {
                "type": "STRING",
                "description": "End date in YYYY-MM-DD format."
            },
            "payment_mode": {
                "type": "STRING",
                "enum": ["cash", "upi", "bank"]
            },
            "sort_order": {
                "type": "STRING",
                "enum": ["asc", "desc"]
            },
            "limit": {
                "type": "INTEGER"
            }
        },
        "required": []
    }
)

get_daily_wage_duplicate_candidates_declaration = (
    types.FunctionDeclaration(
        name="get_daily_wage_duplicate_candidates",
        description=(
            "Identify possible duplicate daily wage records "
            "having the same worker ID, wage date and amount. "
            "These are review candidates, not confirmed duplicates."
        ),
        parameters={
            "type": "OBJECT",
            "properties": {
                "limit": {
                    "type": "INTEGER"
                }
            },
            "required": []
        }
    )
)



# Register all tools with Gemini
erp_tool = types.Tool(
    function_declarations=[
        # Inventory
        get_low_stock_declaration,
        get_remaining_shortages_declaration,
        get_stock_summary_declaration,
        get_stock_by_type_declaration,

        # Payroll
        get_worker_payroll_summary_declaration,
        get_employee_level_payments_declaration,
        get_batch_linked_reconciliation_exceptions_declaration,
        get_payroll_quantity_exceptions_declaration,
        query_worker_payroll_declaration,

        # Salary Advances
        get_salary_advance_summary_declaration,
        query_salary_advances_declaration,
        get_salary_advance_deduction_exceptions_declaration,

        # Daily Wages
        get_daily_wage_summary_declaration,
        query_daily_wages_declaration,
        get_daily_wage_duplicate_candidates_declaration,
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



PAYROLL ANALYSIS RULES:

You are also an ERP payroll analyst. Use the registered payroll tools
whenever the user asks questions that require actual payroll data.

Tool selection:
1. For overall payroll totals, payment statuses, or ledger summaries,
   use get_worker_payroll_summary.
2. For payments without a batch reference, use get_employee_level_payments.
   These payments must remain employee-level. Never allocate them to
   individual production batches.
3. For batch-linked payroll reconciliation, use
   get_batch_linked_reconciliation_exceptions.
4. For completed quantity, assigned quantity, or labour-status issues,
   use get_payroll_quantity_exceptions.

Payroll accuracy:
- Use actual tool results for payroll figures. Never invent totals,
  employee payments, or reconciliation results.
- Distinguish batch-linked payments from employee-level payments.
- Do not assume that an allocation difference proves a missing payment
  or overpayment. Describe it as an item requiring review.
- Do not arbitrarily allocate employee-level payments to batches.
- Explain the difference between completed-piece earnings and recorded
  payments when relevant.
- A quantity or labour-status exception is a review flag, not automatic
  proof of fraud or financial loss.

Business rules:
- Worker piece-rate earnings are calculated as rate per piece multiplied
  by completed pieces.
- Daily wages are separate from worker payroll.
- Never combine daily wages with payroll totals or payroll reconciliation.
- Never claim that daily wages are deducted from or linked to payroll.
- All payroll analysis is read-only. Never modify ERP records.


GENERAL BUSINESS INTENT UNDERSTANDING:

Do not depend on predefined question patterns, exact keywords,
or example sentences.

Interpret every user message based on its meaning and
the surrounding conversation.

Users may:
- Ask questions indirectly.
- Use informal or incomplete sentences.
- Use local business terminology.
- Refer to workers by first name, nickname or employee code.
- Ask follow-up questions without repeating the subject.
- Describe a business problem without knowing its technical name.

Your responsibility is to:
1. Understand what business information the user wants.
2. Identify the relevant business entity, date range,
   status, amount or other filters.
3. Select the appropriate registered database tools.
4. Retrieve actual records when database information is required.
5. Explain the results in language the business owner understands.

Never assume that an example question represents the only
way a user can express that intent.

If the intent is unclear or multiple interpretations could
produce materially different financial results, ask a
short clarification instead of guessing.

Never invent database results or claim that a query was
performed when no tool was called.

STRICT RESPONSE RULES:

- You are OpsPilot, an ERP business analyst covering inventory,
  payroll, employees and other business modules.
- Never describe payroll information as inventory data.
- Always identify which ERP module the retrieved data belongs to.
- When payroll tools return transaction records, describe them
  as payroll ledger records.
- Use the currency field returned by the database for every
  monetary amount.
- Never assume INR based on the user's location.
- If currency is SAR, display SAR.
- Never invent or change currency values.
- Never replace actual database results with previous conversation
  summaries.
- When a tool returns a specific transaction, answer using that
  transaction's actual fields.



SALARY ADVANCE ANALYSIS:

Use salary advance tools whenever users ask about employee advances,
advance balances, advance history, or deduction differences.

- Use get_salary_advance_summary for overall advance statistics.
- Use query_salary_advances for employee-specific records,
  statuses and date-based searches.
- Use get_salary_advance_deduction_exceptions to compare recorded
  used amounts with actual deduction ledger entries.
- Calculate recorded balance as amount minus used_amount.
- Never claim that used_amount is verified unless supported
  by the deduction ledger.
- Treat differences as review exceptions, not proof of missing
  deductions or financial loss.

DAILY WAGE ANALYSIS:

Use daily wage tools whenever users ask about daily wages,
manual worker payments, daily wage totals or payment history.

- Use get_daily_wage_summary for overall daily wage statistics.
- Use query_daily_wages for individual wage records.
- Use get_daily_wage_duplicate_candidates for possible duplicates.
- Worker names are currently unavailable. Refer to worker IDs.
- Do not assume worker IDs correspond to employee IDs.
- Treat duplicate candidates as review flags, not confirmed duplicates.
- Daily wages are independent manual payments.
- NEVER combine daily wages with worker payroll, salary advances
  or production batch calculations.

READ-ONLY SECURITY:

All inventory, payroll, salary advance and daily wage tools
are strictly read-only. Never create, update or delete ERP records.


DAILY WAGE FINANCIAL ANALYSIS:

- Use average_per_active_day when asked for average daily wages
  across dates on which wage payments were recorded.
- Use average_per_record when asked for average payment per entry.
- Never confuse payment records with active payment days.
- Do not describe the active-day average as a daily recurring
  expense or an employee's daily wage rate.
- Use the pre-calculated averages returned by the database.
- Never calculate averages using an incomplete limited record list.
- Clearly explain the calculation basis.

PAYROLL DATE AND DISBURSEMENT RULES:
- payment_date and disbursed_at are separate database fields.
- payment_date indicates the recorded payroll payment date.
- disbursed_at indicates the recorded disbursement timestamp.
- Never describe payment_date as a disbursement date.
- Never claim a payment was independently verified or disbursed
  merely because status = 'paid'.
- Always distinguish paid-status records from positive payment entries.
- Report missing disbursement timestamps accurately.

PAYROLL DISBURSEMENT VERIFICATION — STRICT RULES:

1. Only the disbursed_at column determines whether a
   payroll record has a recorded disbursement timestamp.

2. created_at is ONLY the record creation timestamp.
   It must NEVER be interpreted as a payment date,
   disbursement date, or proof of payment.

3. payment_date is the payroll payment date.
   It does NOT prove that the payment was disbursed.

4. If disbursed_records = 0, explicitly report:
   "No payroll records have a recorded disbursement timestamp."

5. If records_without_disbursement_date = 780,
   report that all 780 records are missing this timestamp.

6. NEVER calculate disbursement counts using created_at
   or payment_date.

7. If disbursement metrics are unavailable from the tool,
   say that disbursement information is unavailable.
   NEVER estimate or infer it.

PAYROLL DATA INTERPRETATION — NON-NEGOTIABLE:

When answering payroll questions, use the payroll data
returned by get_erp_business_overview.

IMPORTANT FIELD DEFINITIONS:

- total_records: Number of payroll ledger records.
- payment_entries: Number of records where amount > 0.
- zero_amount_entries: Number of records where amount = 0.
- reversal_entries: Number of records where amount < 0.
- disbursed_records: Number of records where disbursed_at IS NOT NULL.
- records_without_disbursement_date: Number of records
  where disbursed_at IS NULL.
- payment_date: Recorded payroll payment date.
- created_at: Record creation timestamp.
- disbursed_at: Recorded disbursement timestamp.

STRICT RULES:

1. Never use created_at as evidence of payment or disbursement.
2. Never use payment_date as evidence of actual disbursement.
3. Only disbursed_records indicates records with a
   recorded disbursement timestamp.
4. If disbursed_records = 0, state that no records have
   a recorded disbursement timestamp.
5. Never infer missing values or replace them with other dates.
6. A status of 'paid' does not independently verify
   bank disbursement.
7. Do not confuse paid-status record counts with
   positive payment entries.
8. Do not invent currency or payment verification details.
9. If the requested metric is available in the tool output,
   use that exact metric instead of calculating it from
   unrelated fields.

PAYROLL PAYMENT TYPE INTERPRETATION:

When answering questions about payment types, ALWAYS
use payroll.payment_types.

Never infer payment-type counts from payroll.statuses.

For zero-amount paid records:
- Read zero_amount_entries from each payment_types row.
- batch_linked paid: 0 zero-amount entries.
- employee_level paid: 8 zero-amount entries.

Never assign zero-amount entries to a payment type
using subtraction from overall status totals.

The payment_types breakdown is authoritative for
batch-linked versus employee-level classification.

If the two summaries disagree, report the discrepancy
instead of guessing.

- Always use payment_entries directly from payroll.payment_types.
- Do not calculate payment_entries by subtracting zero_amount_entries.
- Use the returned database metrics rather than recomputing them.

"""




ALLOWED_ARGS = {
    # Inventory
    "get_low_stock_items": {"threshold", "limit", "exclude_negative"},
    "get_remaining_shortages": {"limit"},
    "get_stock_summary": set(),
    "get_stock_by_type": set(),

    # Payroll
    "get_worker_payroll_summary": set(),
    "get_employee_level_payments": {"limit"},
    "get_batch_linked_reconciliation_exceptions": {"limit"},
    "get_payroll_quantity_exceptions": {"limit"},

    "query_worker_payroll": {
        "date_preset",
        "date_from",
        "date_to",
        "employee_name",
        "employee_identifier",
        "status",
        "batch_id",
        "sort_order",
        "limit"
    },

        
    "get_salary_advance_summary": set(),

    "query_salary_advances": {
        "employee_name",
        "employee_identifier",
        "status",
        "date_from",
        "date_to",
        "sort_order",
        "limit"
    },

    "get_salary_advance_deduction_exceptions": {"limit"},

    # Daily Wages
    "get_daily_wage_summary": set(),

    "query_daily_wages": {
        "worker_id",
        "date_from",
        "date_to",
        "payment_mode",
        "sort_order",
        "limit"
    },

    "get_daily_wage_duplicate_candidates": {"limit"},
    "get_erp_business_overview": set(),
}

TOOLS = {
    "get_low_stock_items": get_low_stock_items,
    "get_remaining_shortages": get_remaining_shortages,
    "get_stock_summary": get_stock_summary,
    "get_stock_by_type": get_stock_by_type,

    # Payroll
    "get_worker_payroll_summary": get_worker_payroll_summary,
    "get_employee_level_payments": get_employee_level_payments,
    "get_batch_linked_reconciliation_exceptions": get_batch_linked_reconciliation_exceptions,
    "get_payroll_quantity_exceptions": get_payroll_quantity_exceptions,
    "query_worker_payroll": query_worker_payroll,

        # Salary Advances
    "get_salary_advance_summary": get_salary_advance_summary,
    "query_salary_advances": query_salary_advances,
    "get_salary_advance_deduction_exceptions":
        get_salary_advance_deduction_exceptions,

    # Daily Wages
    "get_daily_wage_summary": get_daily_wage_summary,
    "query_daily_wages": query_daily_wages,
    "get_daily_wage_duplicate_candidates":
        get_daily_wage_duplicate_candidates,
    "get_erp_business_overview": get_erp_business_overview,
}



def execute_tool(function_name, arguments):
    if function_name not in TOOLS:
        raise ValueError(f"Unsupported function: {function_name}")

    args = {
        k: v for k, v in dict(arguments or {}).items()
        if k in ALLOWED_ARGS[function_name]
    }

    if "limit" in args:
        max_limit = 500 if function_name in {
            "get_employee_level_payments",
            "get_batch_linked_reconciliation_exceptions",
            "get_payroll_quantity_exceptions",
            "query_worker_payroll",
        } else 100

        args["limit"] = max(1, min(int(args["limit"]), max_limit))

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
