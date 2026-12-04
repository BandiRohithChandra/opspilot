
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

from tools import get_low_stock_items

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

# 1. Declare the ERP function
get_low_stock_declaration = types.FunctionDeclaration(
    name="get_low_stock_items",
    description="Fetch low-stock items from the ERP database.",
    parameters={
        "type": "OBJECT",
        "properties": {
            "threshold": {
                "type": "NUMBER",
                "description": "Stock quantity threshold"
            },
            "limit": {
                "type": "INTEGER",
                "description": "Maximum number of items"
            }
        },
        "required": []
    }
)

erp_tool = types.Tool(
    function_declarations=[get_low_stock_declaration]
)

# 2. Ask Gemini
prompt = "Show me the 5 most critical low-stock items."

response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=prompt,
    config=types.GenerateContentConfig(
        tools=[erp_tool]
    )
)

# 3. Get Gemini's function call
function_call = response.function_calls[0]

print("Gemini requested:", function_call.name)
print("Arguments:", function_call.args)

# 4. Execute the actual Python function
function_result = get_low_stock_items(
    **function_call.args
)

print("\nActual ERP database results:")
for item in function_result:
    print(item)

# 5. Send database results back to Gemini
function_response_part = types.Part.from_function_response(
    name=function_call.name,
    response={"result": function_result}
)

function_response_content = types.Content(
    role="user",
    parts=[function_response_part]
)

# 6. Gemini generates a human-readable answer
final_response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=[
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)]
        ),
        response.candidates[0].content,
        function_response_content
    ],
    config=types.GenerateContentConfig(
        tools=[erp_tool]
    )
)

print("\nOpsPilot AI Answer:")
print(final_response.text)
