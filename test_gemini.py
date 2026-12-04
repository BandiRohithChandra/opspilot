
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

print("Sending request to Gemini...", flush=True)

response = client.interactions.create(
    model="gemini-3.5-flash-lite",
    input="You are OpsPilot, an AI assistant for ERP systems. Introduce yourself in 3 sentences.",
    timeout=30
)

print("\nOpsPilot AI Response:\n")
print(response.output_text)
